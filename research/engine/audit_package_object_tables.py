#!/usr/bin/env python3
"""Read-only DX2 v95 package object-table audit from binary-recovered layout."""
from __future__ import annotations

import argparse
import json
import struct
from dataclasses import asdict, dataclass
from pathlib import Path

TAG = 0x9E2A83C1


class Cursor:
    def __init__(self, data: bytes, at: int = 0):
        self.data = data
        self.at = at

    def get(self, size: int) -> bytes:
        if size < 0 or self.at + size > len(self.data):
            raise ValueError(f"out of bounds at {self.at:#x}")
        result = self.data[self.at : self.at + size]
        self.at += size
        return result

    def u8(self):
        return self.get(1)[0]

    def u16(self):
        return struct.unpack("<H", self.get(2))[0]

    def u32(self):
        return struct.unpack("<I", self.get(4))[0]

    def i32(self):
        return struct.unpack("<i", self.get(4))[0]

    def ci(self):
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

    def fstr(self):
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


@dataclass(frozen=True)
class Audit:
    path: str
    version: int
    licensee: int
    names: int
    imports: int
    exports: int
    summary_bytes: int
    invalid_name_indices: int
    invalid_object_refs: int
    outer_cycles: int
    max_outer_depth: int
    import_outer_zero: int
    import_outer_negative: int
    import_outer_positive: int
    export_outer_zero: int
    export_outer_negative: int
    export_outer_positive: int
    class_zero: int
    class_negative: int
    class_positive: int
    super_zero: int
    super_negative: int
    super_positive: int

    @property
    def ok(self):
        return (
            self.invalid_name_indices == 0
            and self.invalid_object_refs == 0
            and self.outer_cycles == 0
        )


def _sign(value: int) -> str:
    return "positive" if value > 0 else "negative" if value < 0 else "zero"


def _valid_ref(ref: int, nimports: int, nexports: int) -> bool:
    return (
        ref == 0
        or (ref < 0 and -ref <= nimports)
        or (ref > 0 and ref <= nexports)
    )


def audit_bytes(data: bytes, label: str = "<memory>") -> Audit:
    r = Cursor(data)
    if r.u32() != TAG:
        raise ValueError(f"{label}: not a DX2/Unreal package")
    version, licensee = r.u16(), r.u16()
    r.u32()  # package flags
    if version != 95:
        raise ValueError(
            f"{label}: this audit is scoped to observed version 95, got {version}"
        )

    nname, nameoff, nexport, exportoff, nimport, importoff = [
        r.u32() for _ in range(6)
    ]
    if max(nname, nexport, nimport) > 3_000_000:
        raise ValueError(f"{label}: unreasonable table count")

    if licensee >= 29:
        r.u32()  # extra summary dword; semantics still unresolved
    if version >= 68:
        r.get(16)  # GUID
        generations = r.u32()
        if generations > 4096:
            raise ValueError(f"{label}: unreasonable generation count")
        for _ in range(generations):
            r.u32()
            r.u32()
    if licensee >= 22:
        r.u32()  # force-load count
        r.u32()  # force-load offset

    if r.at != nameoff:
        raise ValueError(
            f"{label}: recovered summary ends at {r.at:#x}, "
            f"NameMap starts at {nameoff:#x}"
        )
    summary_bytes = r.at

    r.at = nameoff
    for _ in range(nname):
        if version >= 64:
            r.fstr()
        r.u32()  # name flags

    r.at = importoff
    imports = []
    bad_names = 0
    bad_refs = 0
    for _ in range(nimport):
        class_package, class_name, outer, object_name = (
            r.ci(),
            r.ci(),
            r.i32(),
            r.ci(),
        )
        bad_names += not (
            0 <= class_package < nname
            and 0 <= class_name < nname
            and 0 <= object_name < nname
        )
        bad_refs += not _valid_ref(outer, nimport, nexport)
        imports.append((class_package, class_name, outer, object_name))

    r.at = exportoff
    exports = []
    for _ in range(nexport):
        class_ref, super_ref, outer, object_name, flags = (
            r.ci(),
            r.ci(),
            r.i32(),
            r.ci(),
            r.u32(),
        )
        size = r.ci()
        offset = r.ci() if size else 0
        bad_names += not (0 <= object_name < nname)
        bad_refs += sum(
            not _valid_ref(ref, nimport, nexport)
            for ref in (class_ref, super_ref, outer)
        )
        if size < 0 or offset < 0 or offset + size > len(data):
            raise ValueError(f"{label}: export payload out of bounds")
        exports.append(
            (class_ref, super_ref, outer, object_name, flags, size, offset)
        )

    counts = {
        f"{prefix}_{sign}": 0
        for prefix in ("import_outer", "export_outer", "class", "super")
        for sign in ("zero", "negative", "positive")
    }
    for _, _, outer, _ in imports:
        counts[f"import_outer_{_sign(outer)}"] += 1
    for class_ref, super_ref, outer, *_ in exports:
        counts[f"export_outer_{_sign(outer)}"] += 1
        counts[f"class_{_sign(class_ref)}"] += 1
        counts[f"super_{_sign(super_ref)}"] += 1

    cycles = 0
    max_depth = 0
    refs = list(range(1, nexport + 1)) + [
        -index for index in range(1, nimport + 1)
    ]
    for ref in refs:
        seen = set()
        depth = 0
        while ref:
            if not _valid_ref(ref, nimport, nexport):
                break
            if ref in seen:
                cycles += 1
                break
            seen.add(ref)
            depth += 1
            ref = (
                imports[-ref - 1][2]
                if ref < 0
                else exports[ref - 1][2]
            )
        max_depth = max(max_depth, depth)

    return Audit(
        label,
        version,
        licensee,
        nname,
        nimport,
        nexport,
        summary_bytes,
        int(bad_names),
        int(bad_refs),
        cycles,
        max_depth,
        **counts,
    )


def audit_file(path: Path) -> Audit:
    return audit_bytes(path.read_bytes(), str(path))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", nargs="+", type=Path)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    paths = []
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
        print(
            json.dumps(
                [{**asdict(result), "ok": result.ok} for result in results],
                indent=2,
            )
        )
    else:
        for result in results:
            print(
                "OK" if result.ok else "FAIL",
                result.path,
                f"N/I/E={result.names}/{result.imports}/{result.exports}",
                f"depth={result.max_outer_depth}",
            )
    return 0 if all(result.ok for result in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
