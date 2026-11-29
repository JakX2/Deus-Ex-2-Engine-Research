# Pass 008: UObject, UClass and tagged-property serialization

Continues [pass 007](007_LEVEL_GRAPH_SERIALIZATION.md) against the same
SHA-256-pinned `DX2Main.exe`
(`f31db8c8d5c6ce33a4d8f4e0025e246dd3823026518f01f8bfa731a38f446692`).
This pass follows the preload boundary from pass 003 into native object/class
serialization and the property-tag codec. Evidence is static disassembly,
embedded diagnostics/native-name registration, vtable topology, read-only
package validation, and a related Thief 3 build used only as a secondary
cross-check. No original DX2 function was executed and no proprietary function
body or raw disassembly is committed.

## Correction: 0x009F1B84 is the UClass class descriptor

Earlier work left 0x00401090 as a generic/default-class getter. It can now be
resolved much more tightly. The lazy getter reads global 0x009F1B84 and, when
null, calls 0x005CD1F0 with package name `Core`, stores the result, then calls
0x005CD460.

0x005CD1F0 allocates exactly 0x114 bytes and constructs a class descriptor using
native name `Class`, config name `System`, and constructor 0x005CC730. That
constructor installs vtable 0x00933580 and initializes arrays whose embedded
diagnostics identify `UClass::ClassReps`, `UClass::NetFields`,
`UClass::Dependencies`, `UClass::PackageImports`, `UClass::Defaults`, and
`UClass::ClassVisibleName`. The native object is therefore a `UClass`, not the
`UObject` class descriptor as an early working hypothesis suggested.

0x005CD460 then initializes the class relationship. It writes another class
object to +0x2C, writes the class-within candidate to +0xA4, and most decisively
writes the UClass descriptor's own address to its object-class field at +0x24.
The resulting interpretation is strong:

- 0x009F1B84: UClass private/static class object candidate;
- 0x00401090: lazy `UClass::StaticClass()`-like getter;
- 0x005CD1F0: private-static UClass descriptor construction candidate;
- 0x005CD460: private-static UClass initialization candidate.

This also closes an open question from pass 003: when an export has zero
ClassIndex, CreateExport's fallback through 0x00401090 supplies the UClass class
descriptor, consistent with creating class exports.

As secondary corroboration only, the related Thief 3 decompilation records a
0x114-byte UClass, `InitializePrivateStaticClassUClass` with size 0xB4, and the
same object-class/self relationship. DX2's 0x005CD460 span is also exactly
0xB4 bytes. The DX2 binary remains authoritative.

## UObject native fields and Serialize

0x005BFE50 is now a strong `UObject::Serialize(FArchive&)` identification.
It is reached directly by the parent serializer at 0x005CB660, appears in 35
observed class vtables at virtual offset +0x20, and operates on the same core
object fields already established independently by passes 003 and 006.

| UObject offset | DX2 evidence in this pass / prior passes |
| --- | --- |
| +0x0C | Optional frame-like object allocated and serialized when object flag 0x02000000 is set; `StateFrame` interpretation is strong but the complete frame type is not reconstructed |
| +0x10 | Linker pointer; independently established by pass 003 |
| +0x14 | Linker/export index; independently established by pass 003 |
| +0x18 | Object reference transferred through archive object-reference slot |
| +0x1C | Object flags; manipulated by pass-003 flag helpers and tested throughout this routine |
| +0x20 | Name handle transferred through archive name-reference slot |
| +0x24 | UClass pointer; compared to the UClass static descriptor and used for class virtual dispatch |

The routine first marks the object with flag 0x40000000 and preloads its class
unless the class object is UClass itself. For archives that are neither loading
nor saving it additionally transfers object name, outer/class references and
the linker-like field. For normal package loading/saving it reaches the class
serialization virtuals instead.

When object flag 0x02000000 is present, +0x0C owns a 0x2C-byte frame-like
structure. The routine serializes several object references/raw fields and a
compact code offset into that structure. The detailed frame layout and flag's
original symbolic name remain open; the public property audit therefore skips
these payloads instead of guessing their prefix length.

The property dispatch at the end is now significant:

- class vslot +0x90 -> 0x005CB1C0, direct binary property walk;
- class vslot +0x94 -> 0x005CA200, alternate property walk, not yet named;
- class vslot +0x98 -> 0x005CB260, tagged-property serialization candidate;
- class vslot +0x9C -> 0x005CD630, second property/reference walk, semantics still incomplete;
- class vslot +0xB8 -> 0x005CBBE0, archive-mode-specific property operation, semantics still incomplete.

This is enough to identify the tagged and direct property paths while leaving
the other virtuals provisional.

## UClass::Serialize identified

The UClass constructor's vtable 0x00933580 points virtual slot +0x20 to
0x005CCF10. This routine calls 0x005CB660 first and then transfers UClass-owned
state, including fixed fields around +0x74..+0x94, object/name references around
+0xA4/+0xA8, a string at +0xAC, class arrays around +0xD0/+0xDC and class
default data at +0xE8. Loading and saving branches invoke the property
serialization virtuals above on the class defaults.

The identification as `UClass::Serialize(FArchive&)` is particularly strong:
the related Thief 3 symbol map names its corresponding UClass +0x20 virtual as
`UClass::Serialize`, and that function is exactly 0x2D5 bytes long. DX2
0x005CCF10..0x005CD1E5 is independently exactly 0x2D5 bytes long. This is
cross-title corroboration, not a substitute for the DX2 vtable/constructor
evidence.

## Direct property walk: 0x005CB1C0

The UClass vslot +0x90 target takes an archive and a data/object base. It walks
property-like fields beginning from the class/struct field chain, applies the
property eligibility helper 0x005D15A0, loops each property's array dimension
at +0x34, computes the value address from element size +0x38 and data offset
+0x48, and invokes property vslot +0x9C for each element.

That behavior is a strong `SerializeBin`-style binary property serializer.
The research label remains `serialize_bin_candidate` because the original DX2
symbol name has not been recovered.

## FPropertyTag in-memory shape

The tagged path resolves a compact 0x14-byte working record used by
0x005C9A50/0x005C9CF0/0x005CAEF0:

| Offset | Observed role |
| --- | --- |
| +0x00 | property type ID byte |
| +0x01 | packed tag info byte |
| +0x04 | property FName handle |
| +0x08 | struct FName handle when type is StructProperty |
| +0x0C | serialized value size |
| +0x10 | array index |

0x005C9A50 transfers the tag header. Loading clears +0x04 before reading the
name and stops when the resulting native FName is zero. The low nibble of the
info byte becomes the type ID. Type 10 transfers the additional struct name.
Bits 4..6 encode the payload size and bit 7 is overloaded: BoolProperty uses it
as the bool value, while non-bool properties use it to signal a serialized
array index.

### Property type IDs

A DX2 native-name initialization block registers the following fixed numeric
IDs and names. The same IDs are consumed by the tag codec and property type
virtual dispatch:

| ID | Registered name |
| ---: | --- |
| 1 | ByteProperty |
| 2 | IntProperty |
| 3 | BoolProperty |
| 4 | FloatProperty |
| 5 | ObjectProperty |
| 6 | NameProperty |
| 7 | StringProperty |
| 8 | ClassProperty |
| 9 | ArrayProperty |
| 10 | StructProperty |
| 11 | VectorProperty |
| 12 | RotatorProperty |
| 13 | StrProperty |
| 14 | MapProperty |
| 15 | BitfieldProperty |

BoolProperty type 3 is independently confirmed by the value-transfer helper:
when the property is the bool-property class it applies the tag's high bit to
the property's bit mask rather than consuming value bytes. StructProperty type
10 is independently confirmed because its tag carries and verifies the
referenced structure name.

### Size encoding

Info bits 4..6 select the following wire representation:

| Bits | Serialized size |
| --- | --- |
| 0x00 | fixed 1 |
| 0x10 | fixed 2 |
| 0x20 | fixed 4 |
| 0x30 | fixed 12 |
| 0x40 | fixed 16 |
| 0x50 | following unsigned byte |
| 0x60 | following unsigned 16-bit word |
| 0x70 | following unsigned 32-bit word |

The explicit-byte form can therefore encode zero. Real BoolProperty tags in the
Seattle corpus use a zero payload size while carrying their truth value in the
info bit.

### Array-index encoding

For a non-bool tag with info bit 7 set, the array index is serialized after the
size:

- first byte below 0x80: one-byte index;
- first byte 0x80..0xBF: 14-bit form using one following byte;
- first byte 0xC0..0xFF: 30-bit form using three following bytes.

This is a distinct format from the five-byte signed compact integer used for
package object/name counts.

## Tagged-property value transfer

0x005C9CF0 takes the decoded tag, a UProperty-like object and a value address.
For BoolProperty it sets or clears the property's bit mask according to the
packed tag bit. Otherwise it dispatches the property's +0x9C virtual to transfer
the value. This explains why a bool tag can report serialized size zero.

0x005CAEF0 is the complementary tag-construction candidate used by the save
path. It obtains the property's type through vslot +0xBC, copies the property's
name, records the struct name for StructProperty, measures the property's
serialized byte count through a temporary archive, chooses the shortest tag
size code, and sets the array/bool high bit when required.

## Tagged-property class walk: 0x005CB260

The UClass vslot +0x98 routine takes three arguments and returns with 12 bytes
of caller arguments removed. Its package-load branch repeatedly:

1. reads a tag through 0x005C9A50;
2. stops at the zero/None name terminator;
3. finds a property with matching FName in the class property chain beginning
   at +0x68;
4. verifies type through property vslot +0xBC and, for StructProperty, verifies
   the struct name;
5. checks the array index and serialization eligibility;
6. transfers the value through 0x005C9CF0;
7. compares archive bytes consumed with the tag's declared size and seeks to
   the tag end when required.

Unknown, incompatible or ineligible properties are skipped using the tag's
serialized size rather than treated as valid native fields. This is the
behavior expected of a tagged-property compatibility layer and justifies the
research label `serialize_tagged_properties_candidate`.

The save side walks serializable properties and array elements, compares
against the supplied defaults context, constructs a tag through 0x005CAEF0,
transfers its header through 0x005C9A50, writes the value through 0x005C9CF0,
and finally transfers the None-name terminator. Exact default-comparison rules
and every property subclass remain future work.

## Independent Seattle package audit

`research/engine/audit_property_tags.py` is a narrow read-only validator of the
recovered v95 tag header. It does not import the historical SDK parser, does not
interpret property values, and does not modify packages. Exports with the
observed StateFrame flag 0x02000000 are deliberately skipped because their
frame prefix is not yet reconstructed. Other native/custom prefixes are
reported as prefix misses rather than corruption.

Across all 19 owner-supplied Seattle GMP files:

| Check | Result |
| --- | ---: |
| exports | 47,613 |
| serialized exports | 47,613 |
| StateFrame-flagged exports skipped | 24,101 |
| tag streams decoded from payload start | 23,493 |
| prefix misses | 19 |
| decoded property tags | 18,518 |
| property value bytes skipped by declared tag size | 653,998 |
| maximum tags in one decoded stream | 30 |

Every one of the 19 prefix misses is export 0 named `MyLevel`, one per map.
Pass 007 already establishes a substantial custom Level serialization prefix,
so these are not promoted to malformed tagged-property streams.

Decoded tag types in those 23,493 streams:

| Type | Count |
| --- | ---: |
| BoolProperty | 4,534 |
| StructProperty | 3,333 |
| FloatProperty | 2,790 |
| IntProperty | 2,024 |
| ArrayProperty | 1,893 |
| StrProperty | 1,684 |
| ObjectProperty | 1,263 |
| ByteProperty | 997 |

Absence of the other registered tag types from this particular audited subset
is a corpus observation, not an engine restriction. Five synthetic tests cover
bool zero-size encoding, struct names/fixed size, all three array-index widths,
stream termination/value skipping, and invalid type rejection.

## Function evidence added

| VA start | VA end | Direct call sites | Research identification |
| --- | --- | ---: | --- |
| 0x00401090 | 0x004010B6 | 11 | lazy UClass static-class getter candidate |
| 0x005BFE50 | 0x005C02AD | 31 | UObject::Serialize candidate |
| 0x005C9A50 | 0x005C9CED | 2 | FPropertyTag header transfer plus associated lookup tables |
| 0x005C9CF0 | 0x005C9D74 | 3 | tagged-property value transfer helper |
| 0x005CAEF0 | 0x005CB06C | 1 | FPropertyTag construction candidate |
| 0x005CB1C0 | 0x005CB253 | 0 direct | SerializeBin-style property walker, virtual +0x90 |
| 0x005CB260 | 0x005CB65C | 0 direct | tagged-property serializer candidate, virtual +0x98 |
| 0x005CC730 | 0x005CC8AC | 267 | UClass constructor candidate |
| 0x005CCF10 | 0x005CD1E5 | 0 direct | UClass::Serialize |
| 0x005CD1F0 | 0x005CD2C8 | 638 | private-static UClass descriptor construction candidate |
| 0x005CD460 | 0x005CD514 | 638 | private-static UClass initialization candidate |

The high constructor/static-class call counts reflect generated native class
registration sites. Zero direct calls for several property routines are
expected because they are reached through UClass virtual dispatch.

## Remaining work

1. Recover the 0x02000000 frame/state serialization sufficiently to reach the
   property stream in the 24,101 skipped Seattle exports.
2. Resolve UClass virtual +0x94, +0x9C and +0xB8 without assigning stock-Unreal
   names prematurely.
3. Identify UProperty subclass vtables and the +0x9C value serializers to turn
   tag type/size evidence into type-specific wire semantics.
4. Revisit `MyLevel` only through the already recovered Level serialization
   chain; do not make the tag audit special-case it by filename.
5. Continue to withhold claims of native/runtime equivalence until original
   functions can be exercised in a compatible isolated x86 environment.
