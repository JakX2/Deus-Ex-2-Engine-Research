# Pass 009: FFrame/FStateFrame serialization and full Seattle property coverage

Continues [pass 008](008_UOBJECT_PROPERTY_SERIALIZATION.md) against the same
SHA-256-pinned `DX2Main.exe`
(`f31db8c8d5c6ce33a4d8f4e0025e246dd3823026518f01f8bfa731a38f446692`).
Pass 008 deliberately skipped exports carrying object flag `0x02000000` because
`UObject::Serialize` places a frame prefix before their tagged properties. This
pass reconstructs the non-null-Node frame path far enough to parse every such
Seattle export without guessing a fixed byte count.

Evidence remains static binary analysis plus read-only owner-corpus validation.
Related Thief 3 symbols are used only as secondary cross-title corroboration.
No original DX2 function was executed and no proprietary function body or raw
disassembly is committed.

## FFrame constructor: 0x005F2210

The routine at 0x005F2210 has a strong `FFrame` constructor identification. It
returns with four arguments removed and initializes:

| Offset | Observed assignment |
| --- | --- |
| +0x00 | vtable 0x00938558 |
| +0x04 | second argument, structure/node pointer |
| +0x08 | first argument, object pointer |
| +0x0C | node +0x48 script/data base plus third integer argument |
| +0x10 | fourth argument, locals/data pointer |

Its span is exactly 0x2C bytes. The related T3 symbol map independently names a
0x2C-byte routine `FFrame::FFrame(UObject*, UStruct*, INT, void*)`, and the T3
header places Node/Object/Code/Locals at the same +0x04/+0x08/+0x0C/+0x10
offsets. That is unusually tight corroboration; the DX2 instructions remain the
primary evidence.

The frame vtable at 0x00938558 has 0x005E9920 as its first virtual function,
consistent with FFrame inheriting the output-device serialization/debug surface.

## FStateFrame constructor candidate: 0x005F2260

`UObject::Serialize` allocates exactly 0x2C bytes for object +0x0C and calls
0x005F2260 with the owning UObject. The constructor installs the same FFrame
vtable and initializes the following observed fields:

| Offset | Observed role |
| --- | --- |
| +0x04 | Node candidate, initialized from Object->Class |
| +0x08 | Object |
| +0x0C | Code, initialized NULL |
| +0x10 | Locals, initialized NULL |
| +0x18 | zeroed field, exact semantics unresolved |
| +0x1C | StateNode candidate, initialized from Object->Class |
| +0x20 | low 32 bits of all-ones 64-bit mask |
| +0x24 | high 32 bits of all-ones 64-bit mask |
| +0x28 | not initialized by this constructor; see GotoState evidence below |

The StateNode/ProbeMask interpretation is consistent with the related
Unreal-derived state-frame design, but the names are not treated as original
DX2 symbols. Offsets +0x14 and +0x18 are not required by the recovered package
wire path and remain intentionally unresolved.

## GotoState anchor: 0x005E9A80

The inherited UObject virtual at table offset +0x28 resolves to 0x005E9A80. The
routine manipulates the state frame exactly where expected for a state change:

- immediately clears frame +0x28;
- chooses a new state/class object;
- writes that object to frame +0x04 and +0x1C;
- clears frame +0x0C Code;
- recomputes the 64-bit value at +0x20/+0x24 from class/state mask fields;
- returns small state-transition result values.

The function span 0x005E9A80..0x005E9C68 is exactly 0x1E8 bytes. The related T3
symbol map names its corresponding UObject virtual `GotoState(FName)` and gives
it exactly the same 0x1E8-byte span length. Together with the DX2 vtable slot and
field behavior, `UObject::GotoState` is a strong research identification.

The +0x28 field is therefore a strong LatentAction-style candidate because it
is cleared on state changes and other DX2 code reads/writes integer action
values there. The exact original member name is not claimed. In packaged Seattle
objects its serialized values are not constrained to zero, so the audit treats
it as an opaque 32-bit word.

## Recovered serialized StateFrame prefix

Inside `UObject::Serialize`, the `0x02000000` object-flag branch serializes the
frame in this order:

1. frame +0x04 through the archive object-reference virtual;
2. frame +0x1C through the same object-reference virtual;
3. eight raw bytes from frame +0x20;
4. four raw bytes from frame +0x28;
5. when Node (+0x04) is non-null, a signed compact code offset.

For the code offset, DX2 subtracts Node +0x48 from frame Code (+0x0C), serializes
the signed result through the compact-index routine recovered in pass 001, and
on load checks it against Node +0x4C before rebuilding Code as script base plus
offset. NULL Code is represented by compact `-1`.

There is a separate native compatibility branch when serialized Node is NULL.
It involves the diagnostic string `MissingArch` and conditionally serializes a
compact value. No Seattle StateFrame export exercises that path, so the public
audit rejects null-Node frames instead of pretending their format is resolved.

Object references remain package-index compact integers. The public audit checks
both frame references against the already recovered import/export table bounds.

## Seattle corpus result

The extended `research/engine/audit_property_tags.py` was run read-only across
all 19 owner-supplied Seattle GMPs.

### StateFrame prefix validation

| Check | Result |
| --- | ---: |
| StateFrame-flagged exports | 24,101 |
| non-null-Node prefixes decoded | 24,101 |
| null-Node compatibility cases | 0 |
| invalid Node/StateNode package references | 0 |
| Node == StateNode | 24,101 / 24,101 |
| Node references | all negative/import references |
| StateNode references | all negative/import references |
| ProbeMask value | `0xFFFFFFFFFFFFFFFF` in all 24,101 |
| compact code offset | `-1` in all 24,101 |
| 15-byte frame prefixes | 22,294 |
| 17-byte frame prefixes | 1,807 |

The variable prefix length is explained by compact object-reference widths. It
is not a fixed 15/17-byte structure in memory; the in-memory frame allocation is
0x2C bytes and the archive writes selected fields using compact references.

Most importantly, after consuming this recovered prefix, **all 24,101 frame
exports immediately decode as the same tagged-property stream recovered in pass
008, with zero misses**. They contain 182,431 additional property tags.

### Combined property coverage

| Check | Result |
| --- | ---: |
| total exports | 47,613 |
| serialized exports | 47,613 |
| successfully decoded tagged-property streams | 47,594 |
| remaining prefix misses | 19 |
| decoded property tags | 200,949 |
| value bytes skipped by declared tag size | 2,148,089 |
| maximum tags in one decoded stream | 30 |

The only remaining 19 misses are still export 0 named `MyLevel`, one per map.
Pass 007 already proves that Level has a large custom native prefix, so this is
expected and the audit does not special-case the object name.

Combined decoded tag counts:

| Type | Count |
| --- | ---: |
| StructProperty | 91,653 |
| BoolProperty | 51,805 |
| ObjectProperty | 41,655 |
| ByteProperty | 4,464 |
| FloatProperty | 3,840 |
| IntProperty | 3,470 |
| ArrayProperty | 2,302 |
| StrProperty | 1,760 |

The absence of other registered property types from this corpus remains an
observation, not an engine restriction.

Eight fixture-free synthetic tests now cover the pass-008 tag rules plus a
non-null StateFrame prefix, package-reference bounds and explicit refusal of the
unrecovered null-Node compatibility path.

## Function evidence added

| VA start | VA end | Direct call sites | Research identification |
| --- | --- | ---: | --- |
| 0x005E9A80 | 0x005E9C68 | 0 direct | UObject::GotoState candidate; inherited virtual +0x28 |
| 0x005F2210 | 0x005F223C | 2 | FFrame constructor |
| 0x005F2260 | 0x005F22AA | 2 | FStateFrame constructor candidate |

The zero direct-call count for GotoState is expected because the observed path
is virtual. The function fingerprints are recorded in the accompanying ledger.

## What this does and does not establish

This pass establishes the selected package wire fields and their ordering for
the non-null-Node StateFrame path used by the complete Seattle corpus. It does
not yet establish every in-memory FStateFrame member, the original symbolic name
of object flag `0x02000000`, or the null-Node compatibility serialization.

The corpus result is a strong structural validation because a wrong compact
reference count or raw-field width would immediately desynchronize the first
property tag. It is still not an original-function differential test.

## Next targets

1. Resolve the 19 `MyLevel` native prefixes by joining the pass-007 Level graph
   serializer to the tagged-property tail rather than by object-name hacks.
2. Recover UProperty subclass +0x9C value serializers, beginning with Object,
   Struct, Array and String/Str, which dominate the observed corpus.
3. Identify the exact purpose of FStateFrame +0x14/+0x18 and confirm +0x28's
   source-level name from DX2-specific evidence if possible.
4. Recover the null-Node `MissingArch` compatibility branch only when an original
   package example or stronger binary evidence makes it testable.
5. Keep original-runtime equivalence unclaimed until the 32-bit execution
   blocker is removed in an isolated compatible environment.
