# Pass 005: DX2 resource-block streaming and IBD integrity

Continues [pass 004](004_CONCRETE_ARCHIVES.md). The target remains the
SHA-256-pinned DX2Main.exe image
`f31db8c8d5c6ce33a4d8f4e0025e246dd3823026518f01f8bfa731a38f446692`.
This pass resolves the alternate archive's file object as the DX2 resource-block
reader used for `.ibd` / `.ibdm` data and reconstructs the corresponding
writer-side container layout. Findings are based on static binary analysis plus
read-only validation of owner-supplied files. No original runtime execution is
claimed.

## Resource-block feature boundary

The original binary contains the diagnostic/configuration strings
`LoadFromResourceBlockFiles`, `WriteResourceBlockFiles`, `LoadFromBlockFiles`,
`.ibd`, `.ibdm`, and `Kernel`. The command-line/configuration path around
0x00866600 controls separate resource-block load/write flags. When resource
loading is enabled, the initialization path at 0x008668D4 opens `Kernel`
through 0x00866500.

0x00866500 owns a global reader pointer at 0x00A8A198. It allocates 0x1B8 bytes,
constructs the reader at 0x008793F0, tests it through 0x00878890, and registers
0x008664C0 as cleanup when the first successful global reader is installed.
Other callers pass bundle names dynamically.

The pass-004 "alternate archive" constructor at 0x005F8180 also allocates the
same 0x1B8-byte reader and opens it with validation disabled. Its resource walk
is now visible in 0x005F7E70: it advances records, obtains resource metadata,
consumes resource parts, derives a logical base, and exposes selected data
through its embedded memory archive at +0x34. This is resource-block-backed
archive behavior, not evidence for a generic compression archive.

## Reader object

Reader constructor: 0x008793F0. The object installs table/data pointer
0x00976954 and occupies at least 0x1B8 bytes.

| Offset | Static observation |
| --- | --- |
| +0x04 | optional integrity-validation byte |
| +0x05 | 0x105-byte path/name buffer |
| +0x10C | prefetch/work-buffer capacity |
| +0x110 | disk/alignment quantity; defaults to 0x800 and may be updated from GetDiskFreeSpaceA |
| +0x114 | prefetch data buffer |
| +0x118 | resource-record table base |
| +0x11C | part-size table base |
| +0x120 | metadata/header buffer |
| +0x124 | Win32 file handle; -1 when closed |
| +0x128 | cumulative bytes read/prefetched |
| +0x12C | current resource index |
| +0x130 | current part index |
| +0x134 | current part-data cursor |
| +0x138 | first resource in current prefetched window |
| +0x13C | last resource in current prefetched window |
| +0x140 | SHA-1 context |

Important routines:

- 0x00878E10 opens the file, accepts `.ibd` fallback naming, obtains disk
  geometry, reads the metadata area, validates magic/file extent, establishes
  record/part pointers, optionally validates metadata integrity, and has a
  special `.ibdm` prefetch path.
- 0x008789A0 builds a bounded prefetch window using resource
  `logical_size + padding_size` extents.
- 0x00878900 returns a 12-byte part view containing part length, a zero word,
  and the current data pointer, then advances the part cursor.
- 0x00878BA0 advances the resource index, skips zero-sized records, optionally
  invokes a progress callback, then triggers prefetch.
- 0x00878C70 exposes current resource index, logical size, part count, type byte
  and name pointer, with an optional type filter. 0x00878D50 supplies the
  wildcard form.

Both direct construction/open paths currently observed pass zero for the
integrity-validation byte: the resource-backed ULinker archive at 0x005F8180
and the global loader at 0x00866500. This fact matters for the checksum-path
incompatibility described below.

## Exact observed IBD metadata layout

The independent audit of all 19 owner-supplied Seattle IBD files establishes
the following layout for this corpus, matching the original reader/writer code:

Header, 0x34 bytes:

| Offset | Size | Meaning |
| --- | ---: | --- |
| +0x00 | 4 | magic 0xC0000001 |
| +0x04 | 4 | alignment |
| +0x08 | 4 | data start |
| +0x0C | 4 | data size |
| +0x10 | 4 | maximum logical resource size |
| +0x14 | 4 | maximum part size |
| +0x18 | 4 | resource-record count |
| +0x1C | 4 | part-size count |
| +0x20 | 20 | metadata SHA-1 |

Resource records immediately follow the header and are 0x130 bytes each:

| Offset | Size | Meaning |
| --- | ---: | --- |
| +0x00 | 4 | absolute data offset |
| +0x04 | 4 | logical resource size |
| +0x08 | 4 | alignment padding size |
| +0x0C | 4 | first part index |
| +0x10 | 4 | part count |
| +0x14 | 20 | resource SHA-1 |
| +0x28 | 1 | resource type byte |
| +0x29 | 263 | NUL-terminated resource name storage |

The part-size table is a contiguous array of 32-bit lengths beginning at
`0x34 + resource_count * 0x130`. The writer aligns the start of resource
data after the metadata tables.

For all 19 audited files:

- alignment is 0x800;
- `data_start + data_size == file_size`;
- every resource offset is alignment-aligned;
- every `logical_size + padding_size` extent is alignment-aligned;
- every resource's selected part lengths sum exactly to its logical size;
- header +0x10 equals the largest logical resource size;
- header +0x14 equals the largest part size;
- there are 17,902 records and 497,305 part-size entries in total.

No zero-sized resource occurs in this map corpus, although the original reader
explicitly skips such records and the writer contains zero-size handling.
A parser should therefore not promote "size must be nonzero" from a corpus
property to an engine invariant.

## SHA-1 identification and metadata digest

0x0088B4F0 initializes the five standard SHA-1 state words:
67452301, EFCDAB89, 98BADCFE, 10325476 and C3D2E1F0. The transform code also
contains the standard SHA-1 round constants. This identifies the digest
algorithm independently of the files.

0x0088B950 is a tracked update wrapper: it increases the context byte count and
forwards to the lower update routine at 0x0088B530. 0x0088B960 forwards to the
finalization routine. 0x00889850 copies the resulting 20-byte digest and
0x00889810 compares five 32-bit words.

Writer finalization 0x008796D0 first clears header digest +0x20, then hashes:

1. the 0x34-byte header with that digest field zero;
2. all 0x130-byte resource records;
3. the complete part-size table;
4. zero bytes filling the gap from table end to aligned `data_start`.

It stores the resulting digest in header +0x20. Independently performing that
operation reproduces all 19 stored header SHA-1 values exactly.

## Resource digest includes alignment padding

The writer path is unambiguous. 0x00885940 starts a resource, appends its
parts through 0x0087A130, then calls 0x00879530 with alignment 0x800.
0x00879530 calls stream helper 0x0088EA90 to write zero padding, stores the
padding byte count at record +0x08, and feeds the same number of zero bytes into
the active resource SHA-1 state. Writer finalization stores that digest at
record +0x14.

The 19-file corpus independently confirms this behavior for all 17,902
resources:

`SHA1(file[offset : offset + logical_size + padding_size])`

matches every stored resource digest. Hashing only logical payload bytes
matches exactly two records, and those are the only two records with zero
padding.

## Latent reader/writer checksum incompatibility

The optional per-resource validation block in reader function 0x008789A0 does
not mirror the writer. It initializes SHA-1 and supplies record +0x04
(logical size) as the hash length. After the comparison it advances the
prefetch pointer by `logical_size + padding_size`, showing that the omitted
padding is still part of the stored/read extent.

Therefore, for a normally padded resource, enabling this particular
per-resource validation path would compare a logical-payload-only digest
against a writer-produced digest that includes zero padding.

This is recorded as a **latent integrity-path incompatibility**, not changed or
normalized in reconstructed behavior. Both direct reader initialization paths
observed in this binary pass validation flag zero, so this pass does not claim
that the incompatibility is exercised during normal shipped gameplay.

The metadata/header validator does match the writer and the original files.

## Historical parser lesson

The existing experimental SDK parser in `tools/maps/dx2bundles.py` happened
to recover several structural constants correctly, including 0x34 header and
0x130 DX2 record size, but it does not verify either SHA-1 and rejects
zero-sized records even though the original reader handles them. This is a
concrete example of why the current project treats old SDK behavior as research
input rather than engine truth.

An older public 010 Editor template independently models the DX2 variant with
304-byte records while using 308-byte records for the related Thief 3 format.
That is useful corroboration only; the engine binary and owner-file validation
remain the evidence source for the findings above.

## Reproducible read-only audit

`research/engine/audit_ibd_integrity.py` validates only the recovered
container/integrity facts. It deliberately does not interpret resource payload
types or edit files. Three synthetic tests exercise a valid padded record,
payload-only versus padded hashing, and a corrupt resource digest.

Local validation for this pass:

- 3/3 synthetic tests passed;
- 19/19 owner Seattle IBD files passed;
- 17,902/17,902 padded resource SHA-1 values matched;
- 17,902/17,902 part-range sums matched;
- 497,305 part-size entries were covered;
- 19/19 metadata SHA-1 values matched;
- 19/19 maximum-resource and maximum-part header values matched.

No original files, resource names, resource payloads, raw disassembly or
reconstructed proprietary function bodies are committed.

## Next targets

1. Trace the resource-backed ULinker selector at 0x005F7E70 far enough to
   identify the exact package/resource record relationship and selected part
   semantics.
2. Follow resource type dispatch from 0x00878C70 callers into native loaders,
   beginning with types that lead to UObject serialization.
3. Continue from pass 003 into UObject property/tag serialization now that the
   backing archive paths are understood.
4. Preserve the reader/writer checksum mismatch as evidence until original
   runtime behavior can be exercised in a compatible x86 environment.

