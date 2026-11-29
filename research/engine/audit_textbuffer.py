#!/usr/bin/env python3
"""Read-only TextBuffer serialization framing audit (no text output)."""
from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

from research.engine.audit_array_schema import Package
from research.engine.audit_auxiliary_properties import read_records, read_reference_list
from research.engine.audit_property_tags import Cursor, HAS_STATEFRAME_FLAG
from research.engine.audit_property_values import read_values


def read_tail(r):
    first, second = r.i32(), r.i32()
    length = r.ci()
    width = 2 if length < 0 else 1
    raw = r.get(abs(length) * width)
    if length and raw[-width:] != bytes(width):
        raise ValueError("TextBuffer string missing terminator")
    if r.at != r.end:
        raise ValueError("TextBuffer trailing bytes")
    return first, second, length, len(raw)


def audit(package):
    counts = Counter()
    ni, ne = len(package.imports), len(package.exports)
    for exp in package.exports:
        if not exp.class_ref or package.object_path(exp.class_ref) != ("core", "textbuffer"):
            continue
        counts["exports"] += 1
        start, end = exp.offset, exp.offset + exp.size
        try:
            if not exp.size or exp.flags & HAS_STATEFRAME_FLAG:
                raise ValueError("unobserved TextBuffer prefix variant")
            _, after = read_values(package.data, start, end, package.names)
            r = Cursor(package.data, after, end)
            read_records(r)
            read_reference_list(r, ni, ne)
            first, second, length, size = read_tail(r)
        except ValueError:
            counts["unvalidated"] += 1
            continue
        counts["exact"] += 1
        counts["string_bytes"] += size
        counts["both_words_zero"] += int(first == second == 0)
        counts["wide" if length < 0 else "narrow" if length else "empty"] += 1
    return dict(counts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("packages", nargs="+", type=Path)
    args = parser.parse_args()
    failed = False
    for p in args.packages:
        report = audit(Package(p, p.read_bytes()))
        print(json.dumps({"path": str(p), **report}))
        failed |= bool(report.get("unvalidated"))
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
