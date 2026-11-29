# Pass 007: Level serialization and navigation-like graph wire transfers

Continues the engine-first work on the same SHA-256-pinned DX2Main.exe
(`f31db8c8d5c6ce33a4d8f4e0025e246dd3823026518f01f8bfa731a38f446692`).
This investigation ran alongside passes 003–006; those ledgers were
checked for overlap before adding the 16 new function observations.
All names are research labels unless supported by original diagnostics.
No original engine execution or complete native implementation is claimed.

## Package summary +0x2C points to the graph count

Pass 002 found the transferred summary member +0x2C (file offset 36
for the tested package versions) inside the Level payload. Its
destination is now established for all 19 Seattle GMP files.

The existing read-only Level parser identifies a direct Model reference.
Independently parsing the triangle/edge graph and comparing its count
address with the summary word gives an exact match in 19/19 maps:

- Model reference occupies two compact-index bytes in every tested map.
- Following zero-valued region is 30 bytes in 18 maps, 31 in one.
- The summary offset points at the first four-byte triangle count,
  immediately after that region, rather than at the Model reference.
- It selects 28,993 triangle records and 61,622 edge records in total.
- All 123,244 triangle-to-edge references match the redundant 61,622
  edge-owner pairs. No input files were modified.

The original name of summary +0x2C and the exact code that assigns
this offset on the save path are still unresolved. The data-backed
interpretation is graph count offset for this corpus, not proof that
all engine versions or package types use it this way.

## Level serializer and native call chain

The constructor at 0x00606BC0 installs table 0x0093A4A8, whose slot
+0x20 points to 0x00606C50. Pass 003 independently established
object slot +0x20 as Serialize. Embedded ULevel::Serialize diagnostics
referenced at 0x00606D00, 0x00606DA6, 0x00606DB6 further support
this identification. The routine calls 0x006068E0, then serializes
a direct object reference at Level +0x90 (0x00606CF5).

0x006068E0 calls base object serialization, then counts nonnull
members of the pointer array at +0x2C, transfers two count words
and serializes object references through archive slot +0x18. It
calls 0x006CCE70 on Level +0x40. That helper transfers four string
members, a string-array candidate and two words, corresponding
to the existing FURL wire interpretation. Native relative member
offsets in its actual transfer order: +0x00, +0x0C, +0x1C, +0x34
(strings); +0x28 (array); +0x18, +0x40 (words).
The semantic labels for the strings and words remain the FURL
hypothesis, not recovered source names.

At 0x00607138 the Level serializer records the current archive
position. For licensee versions >=29 on the loading branch it
invokes the graph serializer at 0x00607317, using a graph object
obtained through the global manager chain. The separate archive
path mentions MapStaticData at 0x006072BD. All three direct calls
to 0x0045FFD0 (0x00606F48, 0x00607053, 0x00607317) occur in this
Level serialization routine. Additional version-gated data and
the alternate archive path are not reconstructed.

## Native graph object and record transfer

0x0045FFD0 dispatches graph transfers according to archive mode.
Observed graph object fields:

| Offset | Static role |
| --- | --- |
| +0x0C | polygon count |
| +0x14 | array of polygon pointers |
| +0x18 | edge count |
| +0x20 | array of edge pointers |
| +0x04, +0x08 | additional graph objects, incomplete semantics |

The save branch transfers polygon count, polygon records, edge count,
edge records, per-polygon edge lists, and edge-to-polygon owner pairs,
in that order. The load branch uses the complementary readers.
The overall routine also handles subsequent optional graph data;
only the above prefix is reconstructed. The save branch has a separate
path writing zero counts, so the private model's nonempty-corpus
constraint must not be interpreted as native behavior.

| VA | Observed operation |
| --- | --- |
| 0045FFD0 | graph transfer orchestration |
| 0045EFF0 | save polygon records through 0049AD30 |
| 0045F390 | load polygon objects through 0049AF40 |
| 0045F020 | save edge records |
| 0045F490 | load edge objects |
| 0045F950 | save per-polygon edge lists |
| 0045F0C0 | load per-polygon edge lists |
| 0045F050 | save two owner indices per edge |
| 0045F150 | load two owner references per edge |
| 0049AD30 | polygon transfer, save side |
| 0049AF40 | polygon construction and load |
| 0045EE80 | edge transfer |
| 005EA0E0 | three consecutive word transfers (vector helper) |

The polygon saver transfers a count from native +0x14; vertex
data at +0x1C has 12-byte stride. It transfers a three-component
normal, using +0x10 pointer or default (0,0,1) if absent, then
the four-byte field at +0x04 for licensee >=2, and the byte at
+0x0C. The loader independently follows the same transfer order
and calls a normal-setting helper. All polygons in this corpus
have exactly three vertices, giving 57-byte records. The native
routine permits variable vertex counts; do not generalize the
private model's triangle-only restriction to the engine.

The extra four-byte polygon field remains semantically unknown;
its float interpretation is supported by observed file values
but its native use needs analysis.

The edge transfer (0045EE80) conditionally transfers native
byte +0x18 when engine version >=74, then two vectors at +0x00
and +0x0C, then bytes +0x1E, +0x1F, +0x20. For licensee >=12,
five more bytes follow in order +0x19 through +0x1D. Modern
records therefore occupy 33 wire bytes. The formerly opaque
eight-byte tail now has a specific native field transfer order,
not yet semantic names. The older version branch transfers
three bytes instead and has additional load-side assignments;
not covered by the modern private model.

The owner serializer accesses two pointers at edge +0x24 and
+0x28 and transfers their ordinal values. The load counterpart
resolves ordinals through the graph polygon pointer array.
These operations and the separate polygon edge-list loop explain
the redundant ownership relationship verified in the retail files.

## Private C++17 behavioral model and checks

An independently authored host-side model of the observed modern
graph wire prefix was compiled with -std=c++17 -Wall -Wextra
-Wpedantic -Werror -O2 and separately with undefined-behavior
sanitizer instrumentation. Both builds passed synthetic field-order
and ownership checks plus all 19 original graph slice read/rewrite
comparisons.

| Check | Result |
| --- | ---: |
| Exact original graph slices | 19/19 |
| Triangle records | 28,993 |
| Edge records | 61,622 |
| Redundant owner pairs checked | 61,622 |
| Graph bytes round-tripped | 4,788,203 |
| Byte mismatches | 0 |

The independently calculated input span starts at the summary
offset and ends after the edge-owner pairs. It excludes the
571 zero-prefix bytes of the earlier graph audit. The original
graph decoder was used to independently establish the slice ends
and validate ownership, not to generate the reconstructed bytes.

Model SHA-256:
`b47c2df5ae40aa0f9ab8d0a318abe88c2d7c817df8f9a41aeff189297c8cf8c5`.

The model preserves word bit patterns and explicit byte order.
Its checked host memory transfers, graph validation and fixed
modern triangle-only scope are research conveniences, not
claims about the original ABI or native allocator/exception
behavior. It does not instantiate engine objects, run the game,
rebuild a navigation mesh or modify a GMP. No native semantics
beyond the observed transfer behavior are asserted. Keep the
model private pending licensing/provenance review; the public
commit contains only research notes and address/hash metadata.

## Next targets

Identify the native graph class using constructor/vtable
cross-references, recover the polygon and edge metadata semantics
from ordinary pathfinding callers, and resolve additional graph
sections following the owner pairs. Find the save-path assignment
to summary +0x2C and identify the remaining Level prefix fields.
Original-runtime verification remains outstanding.
