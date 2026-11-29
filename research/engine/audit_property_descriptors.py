#!/usr/bin/env python3
"""Read-only audit of DX2 v95 property descriptor exports.

Scoped to Core property classes and the observed empty auxiliary lists.
Unknown layout variants fail explicitly; this is not a native implementation.
"""
from __future__ import annotations

import argparse
import json
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from research.engine.audit_property_tags import (
    Cursor, TAG, HAS_STATEFRAME_FLAG, _valid_object_ref, read_tag_stream,
)

EXTRA_REFS = {
    "ByteProperty": 1, "IntProperty": 0, "BitfieldProperty": 1,
    "BoolProperty": 0, "FloatProperty": 0, "ObjectProperty": 1,
    "ClassProperty": 2, "NameProperty": 0, "StrProperty": 0,
    "ArrayProperty": 1, "MapProperty": 2, "StructProperty": 1,
}


@dataclass(frozen=True)
class Descriptor:
    field_2c: int
    next_field: int
    array_dim: int
    flags_3c: int
    flags_40: int
    name_44: int
    word_58: int
    has_optional_string: bool
    extra_refs: tuple[int, ...]


def read_descriptor(data, start, end, names, kind, licensee, nimports, nexports):
    if licensee < 23 or kind not in EXTRA_REFS:
        raise ValueError("unsupported descriptor variant")
    if not 0 <= start <= end <= len(data):
        raise ValueError("descriptor span outside package")
    stream = read_tag_stream(data, start, end, names)
    r = Cursor(data, start + stream.bytes_through_terminator, end)
    if r.u32() or r.u32():
        raise ValueError("nonempty auxiliary list not yet supported")
    field_2c, next_field = r.ci(), r.ci()
    dim, flags1, flags2 = r.u32(), r.u32(), r.u32()
    name_44, word_58 = r.ci(), r.u32()
    if not dim or not 0 <= name_44 < len(names):
        raise ValueError("invalid descriptor dimension or name")
    optional = bool(flags1 & 0x02000000)
    if optional:
        r.fstr()
    extra = tuple(r.ci() for _ in range(EXTRA_REFS[kind]))
    if not all(_valid_object_ref(x, nimports, nexports)
               for x in (field_2c, next_field, *extra)):
        raise ValueError("descriptor reference outside object tables")
    if r.at != end:
        raise ValueError("descriptor did not consume full export")
    return Descriptor(field_2c, next_field, dim, flags1, flags2,
                      name_44, word_58, optional, extra)


@dataclass(frozen=True)
class Export:
    class_ref: int
    super_ref: int
    outer: int
    name: int
    flags: int
    size: int
    offset: int


def read_tables(data):
    """Retain class and owner refs, omitted by the earlier tag-only audit."""
    r = Cursor(data)
    if r.u32() != TAG:
        raise ValueError("wrong package signature")
    version, licensee = r.u16(), r.u16()
    if version != 95 or licensee < 23:
        raise ValueError("unsupported package version")
    r.u32()
    nn, no, ne, eo, ni, io = (r.u32() for _ in range(6))
    if max(nn, ne, ni) > 3_000_000:
        raise ValueError("unreasonable table count")
    if licensee >= 29:
        r.u32()
    r.get(16)
    generations = r.u32()
    if generations > 4096:
        raise ValueError("unreasonable generation count")
    r.get(generations * 8 + 8)
    if r.at != no or not all(0 <= off <= len(data) for off in (no, eo, io)):
        raise ValueError("invalid table offset")
    r.at = no
    names = []
    for _ in range(nn):
        names.append(r.fstr())
        r.u32()

    def name_index():
        index = r.ci()
        if not 0 <= index < nn:
            raise ValueError("name index outside name table")
        return index

    def check_ref(ref):
        if not _valid_object_ref(ref, ni, ne):
            raise ValueError("reference outside object tables")
        return ref

    r.at = io
    imports = []
    for _ in range(ni):
        imports.append((name_index(), name_index(), check_ref(r.i32()), name_index()))
    r.at = eo
    exports = []
    for _ in range(ne):
        cls = check_ref(r.ci())
        super_ref = check_ref(r.ci())
        outer = check_ref(r.i32())
        name, flags, size = name_index(), r.u32(), r.ci()
        offset = r.ci() if size else 0
        if size < 0 or offset < 0 or offset + size > len(data):
            raise ValueError("export span outside package")
        exports.append(Export(cls, super_ref, outer, name, flags, size, offset))
    return licensee, names, imports, exports


def audit_bytes(data):
    licensee, names, imports, exports = read_tables(data)
    counts, inner_types = Counter(), Counter()
    descriptors = {}

    def object_name(ref):
        if ref < 0:
            return names[imports[-ref - 1][3]]
        if ref > 0:
            return names[exports[ref - 1].name]
        return None

    for idx, exp in enumerate(exports, 1):
        if exp.class_ref >= 0:
            continue
        package, cls, outer, name = imports[-exp.class_ref - 1]
        kind = names[name]
        if (kind not in EXTRA_REFS or names[package] != "Core"
                or names[cls] != "Class" or object_name(outer) != "Core"):
            continue
        counts["descriptors"] += 1
        counts["class_" + kind] += 1
        if exp.flags & HAS_STATEFRAME_FLAG:
            raise ValueError("unexpected descriptor StateFrame")
        desc = read_descriptor(data, exp.offset, exp.offset + exp.size,
                               names, kind, licensee, len(imports), len(exports))
        descriptors[idx] = (kind, desc)
        counts["exact"] += 1
        counts["optional_strings"] += desc.has_optional_string
        counts["nonzero_field_2c"] += bool(desc.field_2c)

    for idx, (kind, desc) in descriptors.items():
        owner = exports[idx - 1].outer
        if desc.next_field:
            counts["nonzero_next"] += 1
            if desc.next_field < 0 or exports[desc.next_field - 1].outer != owner:
                raise ValueError("next field does not share owner")
            counts["next_same_owner"] += 1
        if kind == "ArrayProperty":
            inner = desc.extra_refs[0]
            if inner not in descriptors or exports[inner - 1].outer != idx:
                raise ValueError("array Inner not owned property descriptor")
            counts["array_inner_exact"] += 1
            inner_types[descriptors[inner][0]] += 1
    return {"counts": dict(counts), "inner_types": dict(inner_types)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("packages", nargs="+", type=Path)
    args = parser.parse_args()
    for path in args.packages:
        print(json.dumps({"path": str(path), **audit_bytes(path.read_bytes())}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
