#!/usr/bin/env python3
"""Read-only validation of observed DX2 property value wire semantics.

Scope: the tagged package path, not untagged/binary property serialization.
Arrays are counted but their element payloads remain unclassified until the
owning property's Inner metadata is resolved. No package is written.
"""
from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

from research.engine.audit_property_tags import (
    Cursor,
    HAS_STATEFRAME_FLAG,
    _parse_package,
    _valid_object_ref,
    read_property_tag,
    read_stateframe_prefix,
)


def read_values(data: bytes, start: int, end: int, names: list[str]):
    """Return bounded value spans through the None terminator."""
    if not 0 <= start <= end <= len(data):
        raise ValueError("invalid tag stream bounds")
    r = Cursor(data, start, end)
    values = []
    for _ in range(100001):
        tag = read_property_tag(r, names)
        if tag is None:
            return values, r.at
        if len(values) == 100000:
            raise ValueError("tag count exceeds audit limit")
        start_value = r.at
        if tag.size > end - start_value:
            raise ValueError("value exceeds tag stream bounds")
        r.at += tag.size
        values.append((tag, start_value, r.at))
    raise AssertionError("unreachable")


def validate_value(data, tag, start, end, names, nimports, nexports):
    """Validate one value, returning nested spans or an array count.

    'unresolved' is deliberately not a successful value validation.
    """
    r = Cursor(data, start, end)
    typ = tag.type_id
    if typ in (1, 2, 4, 15):
        expected = 1 if typ == 1 else 4
        if end - start != expected:
            raise ValueError("fixed-width value size mismatch")
        r.get(expected)
    elif typ == 3:
        if start != end:
            raise ValueError("tagged BoolProperty has nonzero payload")
    elif typ in (5, 8):
        if not _valid_object_ref(r.ci(), nimports, nexports):
            raise ValueError("object reference outside package tables")
    elif typ == 6:
        if not 0 <= r.ci() < len(names):
            raise ValueError("name reference outside package table")
    elif typ == 13:
        count = r.ci()
        width = 2 if count < 0 else 1
        raw = r.get(abs(count) * width)
        if count and raw[-width:] != bytes(width):
            raise ValueError("string lacks wire terminator")
    elif typ == 9:
        count = r.ci()
        if count < 0:
            raise ValueError("negative array count")
        if count == 0 and r.at != end:
            raise ValueError("empty array has trailing payload")
        return "array_prefix", (count, end - r.at)
    elif typ == 10:
        nested, after = read_values(data, start, end, names)
        if after != end:
            raise ValueError("struct terminator before declared end")
        return "struct_exact", nested
    else:
        return "unresolved", None

    if r.at != end:
        raise ValueError("value did not consume declared size")
    return "scalar_exact", None


def audit_stream(data, values, names, nimports, nexports, max_depth=32):
    """Count nested tagged values without inferring an array element type."""
    counts = Counter()
    stack = [(0, iter(values))]
    while stack:
        depth, items = stack[-1]
        item = next(items, None)
        if item is None:
            stack.pop()
            continue
        tag, start, end = item
        counts["root_tags" if depth == 0 else "nested_tags"] += 1
        counts["max_depth"] = max(counts["max_depth"], depth)
        counts[f"type_{tag.type_id}"] += 1
        try:
            kind, detail = validate_value(
                data, tag, start, end, names, nimports, nexports
            )
            if kind == "struct_exact" and depth >= max_depth and detail:
                raise ValueError("struct nesting exceeds audit limit")
        except ValueError:
            counts[f"invalid_type_{tag.type_id}"] += 1
            continue
        counts[kind] += 1
        if kind == "struct_exact":
            if detail:
                stack.append((depth + 1, iter(detail)))
        elif kind == "array_prefix":
            count, remaining = detail
            counts["array_elements_declared"] += count
            counts["array_max_count"] = max(counts["array_max_count"], count)
            counts["array_unclassified_bytes"] += remaining
            counts["array_empty" if count == 0 else "array_nonempty"] += 1
    return counts


def audit_bytes(data: bytes, label: str = "<memory>"):
    _, _, nimports, nexports, names, exports = _parse_package(data, label)
    totals = Counter(exports=len(exports))
    for _, flags, size, offset in exports:
        if not size:
            totals["unserialized"] += 1
            continue
        end = offset + size
        start = offset
        try:
            if flags & HAS_STATEFRAME_FLAG:
                prefix = read_stateframe_prefix(
                    Cursor(data, start, end), nimports, nexports
                )
                start += prefix.bytes_consumed
            values, _ = read_values(data, start, end, names)
        except ValueError:
            # Custom native prefixes are not established tag streams.
            totals["prefix_misses"] += 1
            continue
        totals["streams"] += 1
        counts = audit_stream(data, values, names, nimports, nexports)
        for key, value in counts.items():
            if key in {"max_depth", "array_max_count"}:
                totals[key] = max(totals[key], value)
            else:
                totals[key] += value
    return dict(sorted(totals.items()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", nargs="+", type=Path)
    args = parser.parse_args()
    paths = []
    for item in args.inputs:
        if item.is_dir():
            paths.extend(sorted(p for p in item.iterdir()
                                if p.suffix.lower() in {".gmp", ".unr", ".d2u"}))
        else:
            paths.append(item)
    reports = [{"path": str(p), **audit_bytes(p.read_bytes(), str(p))}
               for p in paths]
    print(json.dumps(reports, indent=2))
    return int(any(v for report in reports for k, v in report.items()
                   if k.startswith("invalid_type_")))


if __name__ == "__main__":
    raise SystemExit(main())
