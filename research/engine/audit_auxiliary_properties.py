#!/usr/bin/env python3
"""Read-only v95 auxiliary property records and reference-list audit.

The numeric property registry is reconstructed from script descriptors.
This is a scoped wire audit, not a native UObject implementation.
"""
from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

from research.engine.audit_array_schema import Package, Schema
from research.engine.audit_property_tags import (
    Cursor, HAS_STATEFRAME_FLAG, _valid_object_ref, read_stateframe_prefix,
)
from research.engine.audit_property_values import read_values, validate_value

LIMIT = 100000
ID_MASK = 0x3FFFFFFF


@dataclass(frozen=True)
class Record:
    identifier: int
    elements: tuple[tuple[int, int], ...]


def read_records(r):
    """Read licensee >7 framing, excluding the legacy unsized variants."""
    records = []
    while True:
        identifier = r.u32()
        if not identifier:
            return records
        if len(records) >= LIMIT:
            raise ValueError("too many auxiliary records")
        count = r.i32()
        if not 0 <= count <= min(LIMIT, (r.end - r.at) // 4):
            raise ValueError("invalid auxiliary element count")
        spans = []
        for _ in range(count):
            size = r.i32()
            start = r.at
            r.get(size)
            spans.append((start, r.at))
        records.append(Record(identifier, tuple(spans)))


def read_reference_list(r, nimports, nexports):
    """Observed modern UObject auxiliary-reference-list branch."""
    count = r.i32()
    if not 0 <= count <= min(LIMIT, r.end - r.at):
        raise ValueError("invalid auxiliary reference count")
    for _ in range(count):
        if not _valid_object_ref(r.ci(), nimports, nexports):
            raise ValueError("auxiliary reference outside package")
    return count


class Registry:
    def __init__(self, schema, packages):
        self.schema = schema
        self.ids = defaultdict(list)
        self.owners = defaultdict(list)
        for definition in schema.by_ref.values():
            exp = definition.package.exports[definition.ref - 1]
            desc = definition.descriptor
            if desc.flags_40 & 0x43 and not exp.flags & 0x00800000:
                identifier = desc.word_58 & 0xFFFF
                if identifier:
                    self.ids[identifier].append(definition)
        for package in packages:
            for ref, exp in enumerate(package.exports, 1):
                if exp.class_ref == 0 or package.object_path(exp.class_ref) in {
                    ("core", "struct"), ("core", "function"), ("core", "state")
                }:
                    parent = package.object_path(exp.super_ref) if exp.super_ref else None
                    self.owners[package.object_path(ref)].append(parent)

    def definition(self, identifier):
        options = self.ids.get(identifier & 0xFFFF, ())
        if len(options) != 1:
            raise ValueError("missing or ambiguous native property ID")
        definition = options[0]
        if (identifier & ID_MASK) != (definition.descriptor.word_58 & ID_MASK):
            # The original Int/Float virtuals support conversions. Their
            # original-runtime semantics are not part of this exact-type audit.
            raise ValueError("nonmatching native property type bits")
        return definition

    def member(self, owner, name):
        seen = set()
        while owner is not None:
            if owner in seen or len(seen) >= 64:
                raise ValueError("cyclic or excessive owner ancestry")
            seen.add(owner)
            parents = self.owners.get(owner, ())
            if len(parents) != 1:
                return None
            definitions = self.schema.properties.get((owner, name.casefold()), ())
            if len(definitions) > 1:
                raise ValueError("ambiguous property definition")
            if definitions:
                return definitions[0]
            owner = parents[0]
        return None

    @staticmethod
    def struct_owner(definition):
        if definition is None or definition.kind != "StructProperty":
            return None
        ref = definition.descriptor.extra_refs[0]
        return definition.package.object_path(ref) if ref else None


def read_tagged(registry, package, r, owner, counts, depth):
    if depth > 32:
        raise ValueError("nested value depth exceeds audit limit")
    values, after = read_values(package.data, r.at, r.end, package.names)
    ni, ne = len(package.imports), len(package.exports)
    for tag, start, end in values:
        counts["nested_tag_fields"] += 1
        if tag.type_id == 9:
            definition = registry.member(owner, tag.name)
            if definition is None or definition.kind != "ArrayProperty":
                raise ValueError("nested array descriptor unavailable")
            sub = Cursor(package.data, start, end)
            read_element(registry, package, sub, definition, counts, depth + 1)
            if sub.at != end:
                raise ValueError("nested array boundary mismatch")
        elif tag.type_id == 10:
            definition = registry.member(owner, tag.name)
            nested_owner = registry.struct_owner(definition)
            if nested_owner and nested_owner[-1] != tag.struct_name.casefold():
                nested_owner = None
            sub = Cursor(package.data, start, end)
            read_tagged(registry, package, sub, nested_owner, counts, depth + 1)
            if sub.at != end:
                raise ValueError("nested struct boundary mismatch")
        else:
            status, _ = validate_value(
                package.data, tag, start, end, package.names, ni, ne
            )
            if status != "scalar_exact":
                raise ValueError("unsupported nested tag type")
    r.at = after


def read_element(registry, package, r, definition, counts, depth=0):
    if depth > 32:
        raise ValueError("nested element depth exceeds audit limit")
    kind = definition.kind
    if kind in {"IntProperty", "FloatProperty", "BitfieldProperty"}:
        r.get(4)
    elif kind in {"ByteProperty", "BoolProperty"}:
        r.get(1)
    elif kind in {"ObjectProperty", "ClassProperty"}:
        if not _valid_object_ref(r.ci(), len(package.imports), len(package.exports)):
            raise ValueError("object value outside package")
    elif kind == "NameProperty":
        if not 0 <= r.ci() < len(package.names):
            raise ValueError("name value outside package")
    elif kind == "StrProperty":
        r.fstr()
    elif kind == "StructProperty":
        read_tagged(registry, package, r, registry.struct_owner(definition),
                    counts, depth + 1)
    elif kind == "ArrayProperty":
        count = r.ci()
        if not 0 <= count <= LIMIT:
            raise ValueError("array count exceeds audit limit")
        inner = registry.schema.array_inner(definition)
        counts["array_values"] += 1
        counts["array_elements"] += count
        counts["array_inner_" + inner.kind] += 1
        for _ in range(count):
            read_element(registry, package, r, inner, counts, depth + 1)
    else:
        raise ValueError("unsupported auxiliary value type")


def audit(package, registry):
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
            _, after = read_values(package.data, start, end, package.names)
        except ValueError:
            counts["prefix_misses"] += 1
            continue
        # UObject::Serialize bypasses the normal tagged-property walk for
        # UClass descriptors. Their native prefix is a separate problem.
        if exp.class_ref == 0:
            counts["class_exports_skipped"] += 1
            continue
        r = Cursor(package.data, after, end)
        try:
            records = read_records(r)
            references = read_reference_list(r, ni, ne)
        except ValueError:
            counts["invalid_auxiliary_framing"] += 1
            continue
        counts["streams"] += 1
        counts["nonempty_streams" if records else "empty_streams"] += 1
        counts["reference_lists"] += 1
        counts["references"] += references
        counts["nonempty_reference_lists"] += bool(references)
        counts["ends_at_reference_list"] += r.at == end
        for record in records:
            counts["records"] += 1
            counts["elements"] += len(record.elements)
            try:
                definition = registry.definition(record.identifier)
                if len(record.elements) != definition.descriptor.array_dim:
                    raise ValueError("auxiliary element count differs from descriptor")
                local = Counter()
                for begin, finish in record.elements:
                    sub = Cursor(package.data, begin, finish)
                    read_element(registry, package, sub, definition, local)
                    if sub.at != finish:
                        raise ValueError("auxiliary element boundary mismatch")
                    local["validated_elements"] += 1
                    local["value_bytes"] += finish - begin
            except ValueError:
                counts["unvalidated_records"] += 1
                continue
            counts["validated_records"] += 1
            counts.update(local)
            types[definition.kind] += 1
    return {"counts": dict(counts), "types": dict(types)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--schemas", nargs="+", required=True, type=Path)
    parser.add_argument("--packages", nargs="+", required=True, type=Path)
    args = parser.parse_args()
    packages = [Package(p, p.read_bytes()) for p in args.schemas]
    registry = Registry(Schema(packages), packages)
    failed = False
    for p in args.packages:
        report = audit(Package(p, p.read_bytes()), registry)
        print(json.dumps({"path": str(p), **report}))
        c = report["counts"]
        failed |= bool(c.get("invalid_auxiliary_framing") or c.get("unvalidated_records"))
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
