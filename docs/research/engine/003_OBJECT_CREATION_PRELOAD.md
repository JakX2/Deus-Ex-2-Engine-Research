# Engine core pass 003: object creation and preload boundaries

Continues [pass 002](002_ARCHIVE_LINKER_LAYOUT.md). The target is the
same SHA-256-pinned DX2Main.exe. The observations below are static
disassembly findings, not proof of native runtime equivalence. The
eight pass-001 function byte-span fingerprints were independently
rechecked against the local original image.

## Original export creation

At 0x005F4F50, the method computes the zero-based export entry using
the linker member at +0x98 and stride 0x24. The embedded diagnostic
at 0x009387E0 (referenced at 0x005F501C) supports its export-creation
identification. The method is called directly at 0x005F635A by the
force-load table loop and also by the positive-reference resolution
path at 0x005F545D.

Observed checkpoints:

| Preferred VA | Observation |
| --- | --- |
| 005F4F71..005F4FAF | Select export; require underlying archive, uncached object and intersection of export flags with linker context mask |
| 005F5116..005F5136 | Resolve record +0x00 via 005F53B0; if zero, obtain default class candidate through 00401090 |
| 005F5184..005F51AE | Two special class-name values return null on separate path; otherwise invoke archive slot +0x10 on class candidate |
| 005F51B1..005F51CB | Resolve record +0x08, or use linker +0x2C root object |
| 005F51CB..005F5204 | Recheck cache following recursive resolution, return cached object when present |
| 005F5207..005F5238 | Pass class, outer, name, masked flags and other arguments to 005BFCA0; store resulting object at export +0x1C |
| 005F527E..005F5296 | For a type-tested object, resolve nonzero record +0x04 and assign object +0x2C |
| 005F5323..005F532F | Associate created object with linker and zero-based export index via 005B6CE0 |

The original flags expression at construction is
(record_flags & 0x067F00A5) | 0x01000A00. The exact symbolic flag names,
special-case class IDs, fallback class and factory function semantics
remain unresolved. Do not equate static observations with a complete
CreateExport reconstruction. The data-backed identity of the +0x1C
cache is stronger than the original parser's provisional field labels.

## Original preload path

The loading archive virtual slot +0x10 is 0x005F4A00. The diagnostic
at 0x009387A0, used at 0x005F4A67, identifies a UObject loading path.
The function verifies the object linker association and a bit in the
object flags, then resolves the corresponding export entry.

For the local-linker path, the following ordered operations are observed:

1. 0x005F4BC9..005F4BD2: obtain export record from object's index.
2. 0x005F4BDD: save current underlying archive position (slot +0x28).
3. 0x005F4BF0: seek to export +0x18 (serialized offset).
4. 0x005F4BFF: pass export +0x14 (serialized size) to underlying slot
   +0x40. Exact operation of that virtual slot is unresolved.
5. 0x005F4C09: clear flag 0x200 through 0x005ED250.
6. 0x005F4C15: set flag 0x8000 through 0x005ED240.
7. 0x005F4C25: dispatch object's virtual slot +0x20, passing archive.
8. 0x005F4C2F: clear flag 0x8000.
9. 0x005F4C38..005F4C47: compare current position minus serialized
   offset with the recorded serialized size.
10. 0x005F4C95: mismatch diagnostic path references SerialSize.
11. 0x005F4CEC: restore saved underlying archive position.

An object associated with a different linker takes a distinct path
and may forward to that linker's archive +0x10 (0x005F4F1F). The class
preload check, diagnostics and exception behavior are not recovered
as complete source. No native loader or object factory is implemented.

## Small independently bounded state helpers

| VA | Observed behavior |
| --- | --- |
| 005ED240 | OR mask into object +0x1C |
| 005ED250 | AND complement of mask into object +0x1C |
| 005B6CE0 | If object +0x10 is non-null, clear prior export's cached pointer at +0x1C using object +0x14; write new linker and index to object +0x10/+0x14 |
| 005B5DF0 | Query position via slot +0x28; if -1 return false without querying size, otherwise compare signed position >= size from slot +0x2C |
| 005B5E20 | Return whether archive +0x30 is zero (field meaning unknown) |

A private C++17 behavioral model of these five helpers compiled with
-Wall -Wextra -Wpedantic -Werror and passed 14 synthetic assertions.
The host-side Object and Linker types deliberately do not model native
memory layout. Bind validation is a test-model precondition, not an
assertion about the original routine. Original functions were not
executed; no native ABI equivalence is claimed. The model remains
outside the public repository pending licensing and provenance review.

## Independent original data corroboration

Read-only checks on 19 Seattle GMP and 10 System package files. These
are record counts, not function coverage or runtime tests.

| Serialized export field | Zero | Positive | Negative |
| --- | ---: | ---: | ---: |
| Class reference (+0x00) | 2,822 | 116 | 56,982 |
| Super reference (+0x04) | 57,086 | 2,521 | 313 |
| Outer reference (+0x08) | 53,054 | 6,866 | 0 |

All 63,273 import/export outer chains reached zero, without cycles;
maximum observed chain depth was four records. All 59,920 payloads
were nonempty and the sorted adjacent payload spans had no overlaps
or gaps. This does not establish that other packages follow that
profile.

The 611 force-load indices in five System packages are sorted and
unique within each table, all valid zero-based export ordinals.
All 611 target records have zero class reference and zero outer
reference, supporting the class-export interpretation of the original
force-load call. There are 2,822 zero-class-reference exports in the
full corpus, so a zero class reference alone does not determine the
force-load list. The runtime class types have not been independently
resolved. The observed flags intersection with 0x00070000 is nonzero
for all force targets. No original package or data content is committed.

## Remaining work

- Identify native factory 005BFCA0, the class-check helper and default
  class object returned by 00401090 from independent caller evidence.
- Recover UObject virtual serialization and underlying archive slot
  +0x40 before a faithful preload reconstruction.
- Trace the concrete file-backed archive implementation and the extra
  summary offset described in pass 002.
- Execute original helper functions in a compatible isolated x86
  environment and compare against private behavioral models.

No SDK/editor changes, game files, raw disassembly or reconstructed
proprietary function bodies are included in this commit.
