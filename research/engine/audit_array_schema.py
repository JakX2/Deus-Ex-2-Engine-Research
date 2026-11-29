#!/usr/bin/env python3
"""Read-only cross-package audit of observed Seattle root array payloads."""
from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

from research.engine.audit_property_descriptors import (
    EXTRA_REFS, Descriptor, read_descriptor, read_tables,
)
from research.engine.audit_property_tags import (
    Cursor, HAS_STATEFRAME_FLAG, _valid_object_ref, read_stateframe_prefix,
)
from research.engine.audit_property_values import read_values


class Package:
    def __init__(self, path, data):
        self.data = data
        self.licensee, self.names, self.imports, self.exports = read_tables(data)
        self.root = (Path(path).stem.casefold(),)
        self._paths = {0: self.root}

    def object_path(self, ref, seen=frozenset()):
        if ref in self._paths:
            return self._paths[ref]
        if ref in seen or len(seen) >= 64:
            raise ValueError("cyclic or excessive outer chain")
        if ref < 0:
            _, _, outer, name = self.imports[-ref - 1]
            base = self.object_path(outer, seen | {ref}) if outer else ()
        else:
            exp = self.exports[ref - 1]
            name = exp.name
            base = self.object_path(exp.outer, seen | {ref})
        path = (*base, self.names[name].casefold())
        self._paths[ref] = path
        return path

    def property_kind(self, exp):
        if exp.class_ref >= 0:
            return None
        package, cls, outer, name = self.imports[-exp.class_ref - 1]
        kind = self.names[name]
        if (kind in EXTRA_REFS and self.names[package] == "Core"
                and self.names[cls] == "Class"
                and outer and self.object_path(outer) == ("core",)):
            return kind
        return None


@dataclass(frozen=True)
class Definition:
    kind: str
    descriptor: Descriptor
    package: Package
    ref: int


class Schema:
    def __init__(self, packages):
        self.classes = defaultdict(list)
        self.properties = defaultdict(list)
        self.by_ref = {}
        for package in packages:
            for ref, exp in enumerate(package.exports, 1):
                if exp.class_ref == 0:
                    parent = package.object_path(exp.super_ref) if exp.super_ref else None
                    self.classes[package.object_path(ref)].append(parent)
                kind = package.property_kind(exp)
                if kind is None:
                    continue
                if exp.flags & HAS_STATEFRAME_FLAG:
                    raise ValueError("unexpected descriptor StateFrame")
                desc = read_descriptor(
                    package.data, exp.offset, exp.offset + exp.size,
                    package.names, kind, package.licensee,
                    len(package.imports), len(package.exports),
                )
                definition = Definition(kind, desc, package, ref)
                self.by_ref[package, ref] = definition
                owner = package.object_path(exp.outer)
                self.properties[owner, package.names[exp.name].casefold()].append(definition)

    def lookup(self, cls, name):
        seen = set()
        while cls is not None:
            if cls in seen:
                return None, "class_cycle"
            seen.add(cls)
            candidates = self.classes.get(cls, [])
            if len(candidates) != 1:
                return None, "ambiguous_class" if candidates else "missing_class"
            definitions = self.properties.get((cls, name.casefold()), [])
            if len(definitions) > 1:
                return None, "ambiguous_property"
            if definitions:
                return definitions[0], "resolved"
            cls = candidates[0]
        return None, "missing_property"

    def array_inner(self, definition):
        if definition.kind != "ArrayProperty":
            raise ValueError("property is not ArrayProperty")
        ref = definition.descriptor.extra_refs[0]
        inner = self.by_ref.get((definition.package, ref))
        if (inner is None or ref <= 0
                or definition.package.exports[ref - 1].outer != definition.ref):
            raise ValueError("array Inner not owned descriptor")
        return inner


def read_array(data, start, end, names, nimports, nexports, inner_kind):
    """Only observed Seattle element types; tagged struct boundaries, not values."""
    if inner_kind not in {"StructProperty", "ObjectProperty"}:
        raise ValueError("array inner type not supported by this audit")
    if not 0 <= start <= end <= len(data):
        raise ValueError("array span outside input")
    r = Cursor(data, start, end)
    count = r.ci()
    if not 0 <= count <= 100000:
        raise ValueError("array count outside audit limit")
    for _ in range(count):
        if inner_kind == "ObjectProperty":
            if not _valid_object_ref(r.ci(), nimports, nexports):
                raise ValueError("object element reference outside tables")
        else:
            _, r.at = read_values(data, r.at, end, names)
    if r.at != end:
        raise ValueError("array did not consume full payload")
    return count


def audit(package, schema):
    counts, types = Counter(), Counter()
    ni, ne = len(package.imports), len(package.exports)
    for exp in package.exports:
        if not exp.size:
            continue
        start, end = exp.offset, exp.offset + exp.size
        try:
            if exp.flags & HAS_STATEFRAME_FLAG:
                start += read_stateframe_prefix(
                    Cursor(package.data, start, end), ni, ne
                ).bytes_consumed
            values, _ = read_values(package.data, start, end, package.names)
        except ValueError:
            counts["prefix_misses"] += 1
            continue
        for tag, begin, finish in values:
            if tag.type_id != 9:
                continue
            counts["array_tags"] += 1
            if exp.class_ref == 0:
                counts["class_export_unsupported"] += 1
                continue
            definition, status = schema.lookup(
                package.object_path(exp.class_ref), tag.name
            )
            if definition is None:
                counts[status] += 1
                continue
            try:
                inner = schema.array_inner(definition)
                count = read_array(package.data, begin, finish, package.names,
                                   ni, ne, inner.kind)
            except ValueError:
                counts["unvalidated"] += 1
                continue
            counts["exact_arrays"] += 1
            counts["exact_elements"] += count
            types[inner.kind] += 1
    return {"counts": dict(counts), "inner_types": dict(types)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--schemas", nargs="+", required=True, type=Path)
    parser.add_argument("--maps", nargs="+", required=True, type=Path)
    args = parser.parse_args()
    schema = Schema([Package(p, p.read_bytes()) for p in args.schemas])
    failed = False
    for p in args.maps:
        report = audit(Package(p, p.read_bytes()), schema)
        print(json.dumps({"path": str(p), **report}))
        c = report["counts"]
        failed |= c.get("array_tags", 0) != c.get("exact_arrays", 0)
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
