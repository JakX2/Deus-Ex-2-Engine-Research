#!/usr/bin/env python3
"""Read-only DX2 resource-block integrity audit.

This deliberately validates only format facts recovered from the pinned
DX2Main.exe and independently corroborated on owner-supplied .ibd files. It
does not interpret resource payload types or modify input files.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from dataclasses import asdict, dataclass
from pathlib import Path
import struct
from typing import Iterable

MAGIC = 0xC0000001
HEADER_SIZE = 0x34
RECORD_SIZE = 0x130
DIGEST_OFFSET = 0x20
DIGEST_SIZE = 20


@dataclass(frozen=True)
class AuditResult:
    path: str
    size: int
    alignment: int
    data_start: int
    data_size: int
    resources: int
    parts: int
    header_sha1_ok: bool
    resource_sha1_ok: int
    part_sum_ok: int
    aligned_offsets: int
    aligned_extents: int
    zero_size_resources: int
    zero_padding_resources: int
    max_resource_header: int
    max_resource_actual: int
    max_part_header: int
    max_part_actual: int

    @property
    def ok(self) -> bool:
        return (
            self.header_sha1_ok
            and self.resource_sha1_ok == self.resources
            and self.part_sum_ok == self.resources
            and self.aligned_offsets == self.resources
            and self.aligned_extents == self.resources
            and self.data_start + self.data_size == self.size
            and self.max_resource_header == self.max_resource_actual
            and self.max_part_header == self.max_part_actual
        )


def audit_bytes(data: bytes, label: str = "<memory>") -> AuditResult:
    if len(data) < HEADER_SIZE:
        raise ValueError(f"{label}: truncated header")
    (
        magic,
        alignment,
        data_start,
        data_size,
        max_resource,
        max_part,
        nres,
        nparts,
    ) = struct.unpack_from("<8I", data, 0)
    if magic != MAGIC:
        raise ValueError(f"{label}: unexpected magic {magic:#x}")
    if alignment == 0:
        raise ValueError(f"{label}: zero alignment")
    record_end = HEADER_SIZE + nres * RECORD_SIZE
    part_end = record_end + nparts * 4
    if record_end > len(data) or part_end > len(data) or part_end > data_start:
        raise ValueError(f"{label}: metadata tables exceed data_start/file")
    if data_start + data_size != len(data):
        raise ValueError(f"{label}: data_start + data_size does not equal file size")

    header = bytearray(data[:data_start])
    expected_header_digest = bytes(
        header[DIGEST_OFFSET : DIGEST_OFFSET + DIGEST_SIZE]
    )
    header[DIGEST_OFFSET : DIGEST_OFFSET + DIGEST_SIZE] = b"\x00" * DIGEST_SIZE
    header_sha_ok = hashlib.sha1(header).digest() == expected_header_digest

    parts = (
        struct.unpack_from(f"<{nparts}I", data, record_end) if nparts else ()
    )
    resource_sha_ok = 0
    part_sum_ok = 0
    aligned_offsets = 0
    aligned_extents = 0
    zero_size = 0
    zero_padding = 0
    actual_max_resource = 0

    for index in range(nres):
        at = HEADER_SIZE + index * RECORD_SIZE
        offset, size, padding, first_part, part_count = struct.unpack_from(
            "<5I", data, at
        )
        digest = data[at + 0x14 : at + 0x28]
        if first_part + part_count > nparts:
            raise ValueError(f"{label}: resource {index} part range out of bounds")
        if offset > len(data) or size + padding > len(data) - offset:
            raise ValueError(f"{label}: resource {index} data range out of bounds")

        actual_max_resource = max(actual_max_resource, size)
        zero_size += size == 0
        zero_padding += padding == 0
        part_sum_ok += sum(parts[first_part : first_part + part_count]) == size
        aligned_offsets += offset % alignment == 0
        aligned_extents += (size + padding) % alignment == 0
        resource_sha_ok += (
            hashlib.sha1(data[offset : offset + size + padding]).digest()
            == digest
        )

    return AuditResult(
        path=label,
        size=len(data),
        alignment=alignment,
        data_start=data_start,
        data_size=data_size,
        resources=nres,
        parts=nparts,
        header_sha1_ok=header_sha_ok,
        resource_sha1_ok=resource_sha_ok,
        part_sum_ok=part_sum_ok,
        aligned_offsets=aligned_offsets,
        aligned_extents=aligned_extents,
        zero_size_resources=zero_size,
        zero_padding_resources=zero_padding,
        max_resource_header=max_resource,
        max_resource_actual=actual_max_resource,
        max_part_header=max_part,
        max_part_actual=max(parts, default=0),
    )


def audit_file(path: Path) -> AuditResult:
    return audit_bytes(path.read_bytes(), str(path))


def iter_inputs(values: Iterable[Path]) -> Iterable[Path]:
    for value in values:
        if value.is_dir():
            yield from sorted(value.glob("*.ibd"))
        else:
            yield value


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "inputs", nargs="+", type=Path, help=".ibd files or directories"
    )
    parser.add_argument("--json", action="store_true", help="emit JSON")
    args = parser.parse_args()

    results = [audit_file(path) for path in iter_inputs(args.inputs)]
    if args.json:
        print(
            json.dumps(
                [{**asdict(result), "ok": result.ok} for result in results],
                indent=2,
            )
        )
    else:
        for result in results:
            status = "OK" if result.ok else "FAIL"
            print(
                f"{status} {result.path}: {result.resources} resources, "
                f"{result.parts} parts, "
                f"header_sha1={'ok' if result.header_sha1_ok else 'bad'}, "
                f"resource_sha1={result.resource_sha1_ok}/{result.resources}"
            )
    return 0 if all(result.ok for result in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
