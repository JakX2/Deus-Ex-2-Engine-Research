# Pass 011: property descriptor serialization

Scope: DX2Main.exe pinned build from pass 001, v95 script packages.
This pass distinguishes a property definition object from its serialized
value, and establishes the reference to an array's inner property.

## Native dispatch evidence

| VA range (end exclusive) | Observed behavior |
|---|---|
| 005C97D0..005C97F9 | Calls UObject serializer then transfers references at +2C and +30 |
| 005D1650..005D174D | Calls field serializer, transfers base property fields |
| 005D1D90..005D1DAE | Base property followed by object reference at +60 |
| 005D2090..005D20BE | Base property; +60 mask transferred only outside loading/saving |
| 005D25A0..005D25C9 | Base property followed by references at +60 and +68 |
| 005D2730..005D2735 | Tail jump to base property serializer |
| 005D2DA0..005D2DC9 | Base property followed by references at +60 and +64 |
| 005EB150..005EB3EC | Version-dependent auxiliary object reference list |

The UObject path also invokes a class virtual +9C. In the loading path
at 005CD6BB it reaches 005C9D80, whose first transfer is a four-byte word;
zero takes the early exit. [Pass 013](013_AUXILIARY_PROPERTY_SERIALIZATION.md)
identifies this word as a numeric property ID, not a count. The separate 005EB150 path, reached from
UObject::Serialize, transfers another four-byte count in the observed
modern loading branch and invokes the object-reference archive slot per
entry. These are candidate sources of the eight zero bytes following the
empty tagged-property stream in every tested descriptor. Pass 013 reconstructs the observed nonempty modern property-record sequence;
this pass's original descriptor audit is intentionally limited to empty lists.

## Base descriptor wire layout

After the tagged stream and observed empty auxiliary lists, field
serializer 005C97D0 transfers +2C and +30 as object references. Base
property serializer 005D1650 then transfers:

| Object offset | Wire representation |
|---|---|
| +34 | 32-bit array dimension |
| +3C | 32-bit flags |
| +40 | 32-bit flags |
| +44 | archive name reference |
| +58 | 32-bit word |
| conditional | string when flags +3C & 02000000 |

For licensee version below 23 and flags +3C & 20, a two-byte transfer
precedes the optional string. That old path is outside the public audit.
On load the function also clears +48 and +54 and clears bit 80 in the
flags word at +40. These are in-memory mutations, not additional wire
fields. Source-level names for unproven fields remain deliberately unset.

Subclass tails from the descriptor virtuals in pass 010:
Byte, Bitfield, Object, Array and Struct each transfer one object
reference; Class and Map transfer two; Int, Float, Name, Str and
package-mode Bool transfer none. The Array reference at +60 is the
same member used to select the element serializer in pass 010.

## Independent corpus check

A local independent read-only audit traversed the eight original D2U
packages from System.zip. Six contain the recognized Core property
descriptor types. Two contain none. All 3657 descriptors resolve to
Core.Class imports whose outer is Core, not a name-only guess.

- 3657/3657 descriptor payloads consumed exactly.
- 1235 conditional strings consumed.
- All +2C references null.
- 3082/3082 non-null +30 next-field references resolve to exports
  with the same owner. Some point to non-property field classes.
- No cycle found while following next links among property descriptors.
- 160/160 array Inner references point to an exported property
  descriptor whose export Outer is the array itself.

| Inner type | Count |
|---|---:|
| StructProperty | 90 |
| StrProperty | 17 |
| NameProperty | 14 |
| ObjectProperty | 11 |
| IntProperty | 9 |
| ByteProperty | 8 |
| FloatProperty | 6 |
| BoolProperty | 2 |
| ClassProperty | 2 |
| BitfieldProperty | 1 |

The committed audit reuses the bounded cursor and tag parser; its object
table reader retains class and outer references needed for this pass.
It intentionally rejects nonempty auxiliary lists rather than claiming
the full UObject prefix has been reconstructed. The aggregate counts
above come from the independently executed local audit, not the
committed module. No package is written or redistributed.

Next: resolve imported class ownership and inheritance across packages,
then match each observed array tag to its actual descriptor before
decoding element values. A property-name match alone is insufficient.
Original-function runtime verification remains outstanding.
