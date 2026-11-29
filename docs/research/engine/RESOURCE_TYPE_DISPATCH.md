# Resource dispatch research: native resource type registration and archive selection

Continues [pass 005](005_RESOURCE_BLOCK_STREAMING.md). The original
DX2Main.exe and dx2.exe hashes were independently checked again against
the repository's pinned manifest. Observations below refer to the main
image at preferred base 0x00400000, SHA-256
f31db8c8d5c6ce33a4d8f4e0025e246dd3823026518f01f8bfa731a38f446692.
No original-runtime execution or complete C++ source recovery is claimed.
This work is on a separate resource-dispatch branch to preserve concurrent
engine-core changes (passes 006 and 007).

## Original resource type names

The initialization code registers numeric resource kinds through the global
resource manager returned by 0x0084CA10. The registration sequence at
0x005DAAC3–0x005DACD3 passes each numeric kind and a descriptive string to
virtual slot +0x0C. The following eight names correspond to every kind
observed in the supplied Seattle map IBD corpus.

| Decimal ID | Original registration label | Registration call site | Records | Part entries |
| ---: | --- | --- | ---: | ---: |
| 4 | Static Meshes | 0x005DAAF7 | 2514 | 68602 |
| 5 | Physics Hulls | 0x005DAB0C | 5358 | 21432 |
| 6 | Ragdoll Info | 0x005DAB21 | 99 | 792 |
| 8 | Textures | 0x005DABE2 | 4163 | 244632 |
| 10 | Material Library | 0x005DAC0C | 3864 | 154560 |
| 16 | Skeletal Meshes | 0x005DAB79 | 137 | 3288 |
| 17 | Skeletal Animations | 0x005DABB1 | 93 | 651 |
| 21 | Trigger Script Defs | 0x005DACBB | 1674 | 3348 |
| Total | | | 17902 | 497305 |

The source of the names is native registration, not the historical SDK
TYPES dictionary. That dictionary's labels for the eight observed kinds
are broadly consistent. Additional registrations include 0 (Bitmaps),
9 (Video Textures), 11 (Font Info), 12 (Sound Samples), 13 (Sound
Schemas), 15 (Sound Schema Metafiles), 18 (Skeletal Animation Infos),
19 (Conversations), 22 (Static Mesh Infos), 23 (Static Mesh Folder),
24 (Skeletal Mesh Infos), 26–28 (LIPSinc bone poses, animations and
mappings). These are not observed in the supplied map bundles.

A contiguous 30-entry pointer array at 0x009C13C8–0x009C1440 has a
matching index order for the eight observed kinds, including the
short labels _STM, _PHY, _TXR, _MTL, _SKL, _ANM and _TSD. SHA-256
of the 120-byte pointer span:
565ed86fae48096809bddf6c52760572d99b9edf15a301949aa7d35ad830a339.
The table also has an _SDR entry at index 29; a direct type-29 selection
call occurs at 0x004D8526. The earlier SDK's "fleshshader" label is not
independently established by this table. No code reference to the base
of this pointer array was established, so its original variable name
and actual runtime consumer remain unknown. Do not equate every string
in it with an original enum identifier.

## Native dispatch and part views

The global resource reader wrappers are now independently bounded:

- 0x00866990: conditionally open reader and return open status.
- 0x008669E0: obtain the five-word resource information view with a
  caller-supplied type filter. Nine direct call sites, eight with
  constant types.
- 0x00866A80: wildcard variant, one direct call site.
- 0x00866BC0: obtain the three-word next-part view; 123 direct calls.
- 0x00866B10: accumulate counts from the active reader and close it.
- 0x00866C40: assemble a nine-word global loading-status snapshot.
- 0x0084CA10: return the global resource manager pointer.
- 0x0084CB30: select a supplied type and dispatch resource manager
  virtual slot +0x3C. The routine has no direct CALL references in
  the linear disassembly; the virtual call path remains to be mapped.

Direct calls to the filtered wrapper include:
0x004C9F51 (8), 0x004D53E6 (10), 0x004D8526 (29),
0x005B27C0 (5), 0x00657953 (16), 0x00657CD5 (17),
0x007188B9 (21), 0x0073E556 (6), and 0x0084CB70 (dynamic type).
The first eight are concrete entry points for tracing texture,
material, physics, skeletal and script payload deserialization.
The number of direct calls is not a count of complete functions or
of unique runtime callers.

The typed reader itself returns a five-word view:
resource index, logical size, part count, type, resource name pointer.
The next-part reader returns length, a zero word, and data pointer.
These are native 32-bit view layouts, not public SDK C++ classes.
The wildcard wrapper uses type -1 and does not take the filtered search
branch. The typed reader's search has additional state effects that
have not been modeled; the global wrappers also depend on configuration
and lazy global reader initialization.

## Resource-backed archive selection

The previously identified 0x005F7E70 selector has no direct CALL
reference in the linear disassembly but is present in the alternate
archive vtable at 0x0093918C (vtable 0x00939138, slot +0x54).

The constructor at 0x005F8180 opens the resource reader and, after
checking its open status, obtains the first resource's information and
first two part views. It conditionally compares the first part with
a 16-byte constant and initializes the embedded memory reader from
the second part. The meaning of the 16-byte value and the behavior for
all other layouts are not established.

The later selector advances through resource records, obtains the
wildcard information view, considers records with more than one part,
reads a length word from the first view and compares a string copied
from the second view with the supplied argument. On the observed
matching path it uses the next part view as the embedded memory
archive's payload and sets its logical base from the record's absolute
offset plus the first part's length. This logical base is not the
physical start of the selected third part. The constructor and selector
are different operations; the selected name's original semantic
meaning, complete caller chain, and container-generation path remain
open. No native package reconstruction is implemented on this evidence.

The supplied Seattle IBDs are normal resource bundles. A separate
read-only check of their part structures found no confirmed example
of this named-package selector layout. No matching .ibdm corpus has
been obtained for this pass. Do not interpret the regular map-bundle
records as the selector's special package records.

## Independent corpus observations

All 19 map bundles have contiguous ordered resource extents and part
ranges: 17,902/17,902 resource starts follow the previous aligned
extent (or data_start for the first), and 17,902/17,902 first-part
indices follow the preceding record's part range. All 19 final
extents end at EOF, and all 19 final part ranges cover the whole table.

The zero-length part observation is important: 1,180 texture parts
and 279 skeletal-mesh parts have length zero, for 1,459 total.
No other observed kind has zero-length parts. These are parts of
nonempty resources, distinct from zero-sized resource records.

| Kind | Observed part count pattern |
| --- | --- |
| 4 | variable |
| 5 | exactly 4 |
| 6 | exactly 8 |
| 8 | variable, multiples of 6 not established as universal |
| 10 | exactly 40 |
| 16 | exactly 24 |
| 17 | exactly 7 |
| 21 | exactly 2 |

These are corpus profiles, not mandatory engine invariants. A future
reconstruction must allow the original reader's valid zero-length
parts, preserve ordinal positions, and distinguish logical sizes from
alignment padding. No resource names, payloads, original instructions,
or proprietary reconstructed bodies are published.

## Evidence accounting and next work

Eight new unique bounded spans are recorded in the accompanying JSON,
bringing the base branch's 129 distinct recorded start VAs to 137. This is a static evidence inventory, not 119 fully recovered
functions. The new span hashes were calculated from the pinned local
original. The original implementation was not executed.

Next: trace the type-21 script reader around 0x007188B9 and the
type-5 physics reader around 0x005B27C0, with read-only comparisons
against their observed fixed part counts. Recover actual consumer
types before proposing source structures. Resume UObject property
serialization separately. Obtain a confirmed original .ibdm example
before attempting package-selector equivalence testing.
