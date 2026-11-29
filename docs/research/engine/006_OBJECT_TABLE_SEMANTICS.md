# Pass 006: Native import/export records and object-index resolution

Continues [pass 005](005_RESOURCE_BLOCK_STREAMING.md). The target remains the
SHA-256-pinned `DX2Main.exe` image
`f31db8c8d5c6ce33a4d8f4e0025e246dd3823026518f01f8bfa731a38f446692`.

This pass resolves the native 28-byte import and 36-byte export records used by
`ULinkerLoad`, and follows object-index resolution far enough to identify the
runtime-only fields and export hash chain. It is static-binary research plus
read-only validation of owner-supplied packages. Original engine execution is
still not claimed.

## Loader construction gives the wire/native correspondence

Inside the already-fingerprinted `ULinkerLoad` constructor at 0x005F57B0,
the import loop at 0x005F60C0 allocates 0x1C bytes per entry and transfers:

| Native offset | Wire operation | Evidence-backed interpretation |
| --- | --- | --- |
| +0x00 | name reference | ClassPackage |
| +0x04 | name reference | ClassName |
| +0x08 | raw 4 bytes | PackageIndex / outer reference |
| +0x0C | name reference | ObjectName |
| +0x10 | not serialized; zeroed on load | resolved UObject cache |
| +0x14 | runtime-only | source linker |
| +0x18 | not serialized; initialized to -1 | source export index |

The field labels are supported by the resolver behavior below, not merely by
similarity to another Unreal version.

The export loop at 0x005F61C0 allocates 0x24 bytes per entry and transfers:

| Native offset | Wire operation | Evidence-backed interpretation |
| --- | --- | --- |
| +0x00 | compact object reference | ClassIndex |
| +0x04 | compact object reference | SuperIndex |
| +0x08 | raw 4 bytes | PackageIndex / outer reference |
| +0x0C | name reference | ObjectName |
| +0x10 | raw 4 bytes | ObjectFlags |
| +0x14 | compact signed index | SerialSize |
| +0x18 | compact signed index when size != 0 | SerialOffset |
| +0x1C | runtime-only; initialized to zero | resolved/created UObject |
| +0x20 | runtime-only; initialized to -1 | export hash-chain next index |

The existing preload/create-export work from pass 003 independently uses
+0x14/+0x18 as the serialized payload extent and +0x1C as the object pointer.

## Export hash table is explicit in the binary

After all export records are loaded, 0x005F625F initializes 256 linker words
at +0xF4 to -1. The loop at 0x005F627F computes an 8-bit bucket using:

- the export's class package name;
- the export's class name;
- the export's object name.

The exact arithmetic is native-name-handle dependent, but the construction is
observable: the previous bucket head is written to export +0x20, and the
current export ordinal becomes the new linker bucket head. Import verification
later walks this same +0x20 field as a collision chain. This resolves +0x20 as
the export hash-chain link rather than an unknown runtime word.

The class package/name lookup handles three class-reference cases:

- negative reference: derive class/package names from ImportMap;
- positive reference: derive names from ExportMap / already loaded object state;
- zero reference: use the native class defaults used for class exports.

Those default native FName values are not assigned source-level enum names in
this pass.

## Per-import verification: 0x005F3860

0x005F3860 takes an import ordinal and works on the corresponding 0x1C-byte
record. If import +0x18 is already different from -1 it returns immediately.

For unresolved imports it:

1. requires ClassPackage, ClassName and ObjectName handles to be nonzero;
2. follows import +0x08 recursively when it is a negative package reference;
3. stores the enclosing import's resolved source linker into current +0x14;
4. computes the same class-package/class-name/object-name hash used by the
   target linker's export hash;
5. walks that target linker's bucket through ExportMap[*].+0x20;
6. compares object name, class identity and package/outer relationship;
7. stores the matching export ordinal into current import +0x18;
8. emits existing diagnostics such as `Failed import: %s %s (file %s)`,
   `Broken import: %s %s (file %s)` and `FailedImportPrivate` on relevant
   failure paths.

The function also contains compatibility/error handling that is not fully
reconstructed here. In particular, its class/object flag tests and fallback
load attempts should not yet be converted into a clean-room source body.

The short function at 0x005F4970 iterates the linker's ImportMap, calls
0x005F3860 for every import, then sets linker +0xF0 to one. The research labels
`verify_import_candidate` and `verify_all_imports_candidate` are therefore
strong semantic labels, but original symbol names have not been recovered.

## Object-index resolution closes the import loop

The already-recorded resolver at 0x005F53B0 interprets a serialized object
index in the standard signed form:

- zero -> null;
- positive N -> ExportMap[N-1];
- negative N -> ImportMap[-N-1].

For an import, it checks import +0x10 first. When no object is cached and
import +0x18 is nonnegative, it takes import +0x14 as the source linker, calls
that linker's export creation path using +0x18, and stores the returned UObject
back at import +0x10.

This independently confirms:

- +0x10 = resolved object cache;
- +0x14 = source linker;
- +0x18 = source export index.

The binary contains explicit diagnostics `ImportIndex`, `ExportIndex`,
`IndexToObject failed to find UObject for import [` and the corresponding
export message around this path.

## Package-summary size gate is no longer heuristic

All observed files use engine version 95. The upper/licensee version controls
the extra summary dword at the serializer's >=29 gate.

For licensee 27 Entry packages, the extra dword is absent and NameMap begins
at byte 72. For licensee 65/67/68/69 packages it is present and NameMap begins
at byte 76. The GUID/generation data and force-load fields then line up exactly
with the recovered serializer rules.

The independent audit therefore parses the gate directly instead of trying
multiple guessed header shapes.

## Independent 29-package object-table audit

`research/engine/audit_package_object_tables.py` is a narrow read-only audit
of the recovered v95 summary, NameMap, ImportMap and ExportMap transfer rules.
It does not parse UObject payloads and does not import the historical SDK
package parser.

Owner corpus results:

| Metric | Result |
| --- | ---: |
| packages | 29 |
| names | 69,701 |
| imports | 3,353 |
| exports | 59,920 |
| invalid name indices | 0 |
| invalid object references | 0 |
| outer-chain cycles | 0 |
| maximum outer-chain depth | 4 |

Observed outer-reference signs in this corpus:

- imports: 116 zero, 3,237 negative, 0 positive;
- exports: 53,054 zero, 0 negative, 6,866 positive.

Thus every observed import outer either terminates or points to another import,
and every observed export outer either terminates or points to another export.
This is a corpus observation, not promoted to a universal engine invariant.

Observed class references: 2,822 zero, 56,982 negative, 116 positive.
Observed superclass references: 57,086 zero, 313 negative, 2,521 positive.

All combined import/export outer chains terminate. The largest observed depth
is four; Seattle maps are at most depth three.

Three synthetic tests cover a valid 76-byte package summary, an invalid object
reference, and the licensee-27 72-byte summary gate.

## Function evidence added

| VA start | VA end | Direct call sites | Research identification |
| --- | --- | ---: | --- |
| 0x005F3860 | 0x005F4418 | 2 (one recursive) | per-import verification/resolution candidate |
| 0x005F4970 | 0x005F49FF | 1 | verify-all-imports candidate |

Both spans are fingerprinted in the accompanying ledger. The larger
ULinkerLoad constructor and object-index resolver were already fingerprinted
in pass 002 and are not duplicated.

No original package names, object names, payload bytes, executable bytes,
disassembly, or proprietary function body reconstruction is committed.

## Next targets

1. Follow export +0x1C into UObject creation/preload and recover the native
   tagged-property serializer.
2. Resolve the name-handle/hash representation well enough to reproduce the
   256-bucket export lookup independently without guessing global FName IDs.
3. Trace the resource-backed archive selector from pass 005 into the exact
   export/package relationship where it diverges from ordinary file archives.
4. Keep compatibility/error paths in 0x005F3860 provisional until their class
   flag meanings are demonstrated from callers or diagnostics.
