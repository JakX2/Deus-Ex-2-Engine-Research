#!/usr/bin/env python3
"""Read-only DX2 v95 StateFrame/property-tag audit from binary-recovered rules.

The audit follows the serialized prefix observed in UObject::Serialize before
walking tagged properties. Native/custom class prefixes are reported as misses
rather than treated as package corruption. It never writes package data.
"""
from __future__ import annotations

import argparse
import json
import struct
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path

TAG = 0x9E2A83C1
HAS_STATEFRAME_FLAG = 0x02000000

PROPERTY_TYPES = {
    1: "ByteProperty",
    2: "IntProperty",
    3: "BoolProperty",
    4: "FloatProperty",
    5: "ObjectProperty",
    6: "NameProperty",
    7: "StringProperty",
    8: "ClassProperty",
    9: "ArrayProperty",
    10: "StructProperty",
    11: "VectorProperty",
    12: "RotatorProperty",
    13: "StrProperty",
    14: "MapProperty",
    15: "BitfieldProperty",
}


class Cursor:
    def __init__(self, data: bytes, at: int = 0, end: int | None = None):
        self.data = data
        self.at = at
        self.end = len(data) if end is None else end

    def get(self, size: int) -> bytes:
        if size < 0 or self.at + size > self.end:
            raise ValueError(f"out of bounds at {self.at:#x}")
        result = self.data[self.at : self.at + size]
        self.at += size
        return result

    def u8(self) -> int:
        return self.get(1)[0]

    def u16(self) -> int:
        return struct.unpack("<H", self.get(2))[0]

    def u32(self) -> int:
        return struct.unpack("<I", self.get(4))[0]

    def i32(self) -> int:
        return struct.unpack("<i", self.get(4))[0]

    def ci(self) -> int:
        first = self.u8()
        sign = first & 0x80
        value = first & 0x3F
        shift = 6
        if first & 0x40:
            for _ in range(4):
                byte = self.u8()
                value |= (byte & 0x7F) << shift
                if not byte & 0x80:
                    break
                shift += 7
            else:
                raise ValueError("compact index exceeds five bytes")
        return -value if sign else value

    def fstr(self) -> str:
        length = self.ci()
        if length > 0:
            raw = self.get(length)
            if not raw or raw[-1] != 0:
                raise ValueError("narrow string lacks terminator")
            return raw[:-1].decode("latin1")
        if length < 0:
            raw = self.get(-2 * length)
            if len(raw) < 2 or raw[-2:] != b"\0\0":
                raise ValueError("wide string lacks terminator")
            return raw[:-2].decode("utf-16le")
        return ""


def _valid_object_ref(ref: int, nimports: int, nexports: int) -> bool:
    return (
        ref == 0
        or (ref < 0 and -ref <= nimports)
        or (ref > 0 and ref <= nexports)
    )


def _array_index(r: Cursor) -> int:
    first = r.u8()
    if first < 0x80:
        return first
    if first & 0xC0 == 0x80:
        return ((first & 0x7F) << 8) | r.u8()
    return (
        ((first & 0x3F) << 24)
        | (r.u8() << 16)
        | (r.u8() << 8)
        | r.u8()
    )


def _tag_size(r: Cursor, info: int) -> int:
    code = info & 0x70
    fixed = {0x00: 1, 0x10: 2, 0x20: 4, 0x30: 12, 0x40: 16}
    if code in fixed:
        return fixed[code]
    if code == 0x50:
        return r.u8()
    if code == 0x60:
        return r.u16()
    if code == 0x70:
        return r.u32()
    raise AssertionError("unreachable size code")


@dataclass(frozen=True)
class StateFramePrefix:
    node_ref: int
    state_node_ref: int
    probe_mask: int
    trailing_word: int
    code_offset: int
    bytes_consumed: int


def read_stateframe_prefix(
    r: Cursor, nimports: int | None = None, nexports: int | None = None
) -> StateFramePrefix:
    """Read the non-null-Node StateFrame path recovered from UObject::Serialize.

    DX2 has a separate null-Node compatibility path. The audited Seattle corpus
    never exercises it, so this helper rejects it instead of guessing its wire
    shape.
    """
    start = r.at
    node_ref = r.ci()
    state_node_ref = r.ci()
    if nimports is not None and nexports is not None:
        if not _valid_object_ref(node_ref, nimports, nexports):
            raise ValueError(f"invalid StateFrame Node reference {node_ref}")
        if not _valid_object_ref(state_node_ref, nimports, nexports):
            raise ValueError(
                f"invalid StateFrame StateNode reference {state_node_ref}"
            )
    probe_mask = struct.unpack("<Q", r.get(8))[0]
    trailing_word = r.u32()
    if node_ref == 0:
        raise ValueError("StateFrame null-Node compatibility path is unsupported")
    code_offset = r.ci()
    return StateFramePrefix(
        node_ref,
        state_node_ref,
        probe_mask,
        trailing_word,
        code_offset,
        r.at - start,
    )


@dataclass(frozen=True)
class PropertyTag:
    name_index: int
    name: str
    type_id: int
    type_name: str
    size: int
    array_index: int
    struct_name_index: int | None
    struct_name: str | None
    bool_value: bool | None


def read_property_tag(r: Cursor, names: list[str]) -> PropertyTag | None:
    name_index = r.ci()
    if not 0 <= name_index < len(names):
        raise ValueError(f"invalid tag name index {name_index}")
    name = names[name_index]
    if name == "None":
        return None

    info = r.u8()
    type_id = info & 0x0F
    if type_id not in PROPERTY_TYPES:
        raise ValueError(f"invalid property type {type_id}")

    struct_name_index = None
    struct_name = None
    if type_id == 10:
        struct_name_index = r.ci()
        if not 0 <= struct_name_index < len(names):
            raise ValueError(f"invalid struct name index {struct_name_index}")
        struct_name = names[struct_name_index]

    size = _tag_size(r, info)
    array_index = 0
    bool_value = None
    if type_id == 3:
        bool_value = bool(info & 0x80)
    elif info & 0x80:
        array_index = _array_index(r)

    return PropertyTag(
        name_index,
        name,
        type_id,
        PROPERTY_TYPES[type_id],
        size,
        array_index,
        struct_name_index,
        struct_name,
        bool_value,
    )


@dataclass(frozen=True)
class TagStream:
    tags: int
    bytes_through_terminator: int
    value_bytes: int
    type_counts: dict[str, int]


def read_tag_stream(
    data: bytes, start: int, end: int, names: list[str], max_tags: int = 100000
) -> TagStream:
    r = Cursor(data, start, end)
    type_counts: Counter[str] = Counter()
    value_bytes = 0
    for count in range(max_tags + 1):
        tag = read_property_tag(r, names)
        if tag is None:
            return TagStream(
                count,
                r.at - start,
                value_bytes,
                dict(sorted(type_counts.items())),
            )
        if r.at + tag.size > end:
            raise ValueError("property value extends beyond export payload")
        type_counts[tag.type_name] += 1
        value_bytes += tag.size
        r.at += tag.size
    raise ValueError("property tag count exceeds safety limit")


@dataclass(frozen=True)
class PackageTagAudit:
    path: str
    version: int
    licensee: int
    exports: int
    serialized_exports: int
    stateframe_exports: int
    stateframe_streams: int
    stateframe_null_node_unsupported: int
    tag_streams: int
    prefix_misses: int
    tags: int
    value_bytes: int
    max_tags_in_stream: int
    type_counts: dict[str, int]
    prefix_miss_names: tuple[str, ...]


def _parse_package(data: bytes, label: str):
    r = Cursor(data)
    if r.u32() != TAG:
        raise ValueError(f"{label}: not a DX2/Unreal package")
    version, licensee = r.u16(), r.u16()
    r.u32()
    if version != 95:
        raise ValueError(f"{label}: audit is scoped to version 95, got {version}")
    nname, nameoff, nexport, exportoff, nimport, importoff = [
        r.u32() for _ in range(6)
    ]
    if max(nname, nexport, nimport) > 3_000_000:
        raise ValueError(f"{label}: unreasonable table count")
    if licensee >= 29:
        r.u32()
    if version >= 68:
        r.get(16)
        generations = r.u32()
        if generations > 4096:
            raise ValueError(f"{label}: unreasonable generation count")
        r.get(generations * 8)
    if licensee >= 22:
        r.get(8)

    r.at = nameoff
    names = []
    for _ in range(nname):
        names.append(r.fstr())
        r.u32()

    r.at = exportoff
    exports = []
    for _ in range(nexport):
        r.ci()
        r.ci()
        r.i32()
        object_name = r.ci()
        flags = r.u32()
        size = r.ci()
        offset = r.ci() if size else 0
        if not 0 <= object_name < len(names):
            raise ValueError(f"{label}: invalid export object name")
        if size < 0 or offset < 0 or offset + size > len(data):
            raise ValueError(f"{label}: export payload out of bounds")
        exports.append((names[object_name], flags, size, offset))
    return version, licensee, nimport, nexport, names, exports


def audit_bytes(data: bytes, label: str = "<memory>") -> PackageTagAudit:
    version, licensee, nimports, nexports, names, exports = _parse_package(
        data, label
    )
    totals: Counter[str] = Counter()
    serialized = stateframes = state_streams = null_node = 0
    streams = misses = total_tags = value_bytes = max_tags = 0
    miss_names: set[str] = set()

    for object_name, flags, size, offset in exports:
        if not size:
            continue
        serialized += 1
        start = offset
        if flags & HAS_STATEFRAME_FLAG:
            stateframes += 1
            r = Cursor(data, offset, offset + size)
            try:
                prefix = read_stateframe_prefix(r, nimports, nexports)
            except ValueError as exc:
                if "null-Node" in str(exc):
                    null_node += 1
                misses += 1
                miss_names.add(object_name)
                continue
            start += prefix.bytes_consumed
            state_streams += 1

        try:
            stream = read_tag_stream(data, start, offset + size, names)
        except ValueError:
            misses += 1
            miss_names.add(object_name)
            continue
        streams += 1
        total_tags += stream.tags
        value_bytes += stream.value_bytes
        max_tags = max(max_tags, stream.tags)
        totals.update(stream.type_counts)

    return PackageTagAudit(
        label,
        version,
        licensee,
        len(exports),
        serialized,
        stateframes,
        state_streams,
        null_node,
        streams,
        misses,
        total_tags,
        value_bytes,
        max_tags,
        dict(sorted(totals.items())),
        tuple(sorted(miss_names)),
    )


def audit_file(path: Path) -> PackageTagAudit:
    return audit_bytes(path.read_bytes(), str(path))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", nargs="+", type=Path)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    paths: list[Path] = []
    for item in args.inputs:
        if item.is_dir():
            paths.extend(
                sorted(
                    path
                    for path in item.iterdir()
                    if path.suffix.lower() in {".gmp", ".unr", ".d2u"}
                )
            )
        else:
            paths.append(item)

    results = [audit_file(path) for path in paths]
    if args.json:
        print(json.dumps([asdict(result) for result in results], indent=2))
    else:
        for result in results:
            print(
                result.path,
                f"streams={result.tag_streams}",
                f"tags={result.tags}",
                f"stateframes={result.stateframe_streams}/{result.stateframe_exports}",
                f"prefix_misses={result.prefix_misses}",
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
