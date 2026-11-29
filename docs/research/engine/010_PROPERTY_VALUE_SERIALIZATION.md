# Pass 010: native property subclass value serializers

Continues [pass 009](009_STATEFRAME_SERIALIZATION.md) on the same SHA-pinned
DX2Main.exe. The objective is to identify the native virtual dispatch rather
than derive value semantics solely from tag sizes.

## Native registration to instance vtable

The named class registrations in the binary pass a constructor callback to
0x005CC730. Following each callback's tail jump to the instance constructor
and reading the vtable it installs gives the following identities. The value
slot is +0x9C, identified in pass 008's FPropertyTag value transfer helper.
The +0x20 column is the property descriptor's own object serialization,
not the serialization of a property value.

| Class | Constructor callback | Instance constructor | Instance vtable | Descriptor +0x20 | Value +0x9C |
| --- | --- | --- | --- | --- | --- |
| UByteProperty | 005D45A0 | 005D3060 | 00933D68 | 005D1D90 | 005D1D70 |
| UIntProperty | 005D45B0 | 005D3100 | 0092E710 | 005D1650 | 005D2370 |
| UBitfieldProperty | 005D45C0 | 005D3130 | 00933E48 | 005D1D90 | 005D2370 |
| UBoolProperty | 005D45D0 | 005D31D0 | 0092E7F0 | 005D2090 | 005D2280 |
| UFloatProperty | 005D45E0 | 005D3200 | 0092EE58 | 005D1650 | 005D2370 |
| UObjectProperty | 005D45F0 | 005D3230 | 00933BC0 | 005D1D90 | 005D2580 |
| UClassProperty | 005D4600 | 005D3260 | 00933F28 | 005D25A0 | 005D2580 |
| UNameProperty | 005D4610 | 005CF220 | 009336B0 | 005D1650 | 005D25F0 |
| UStrProperty | 005D4620 | 005C7890 | 00932CE0 | 005D2730 | 005D2710 |
| UArrayProperty | 005D4630 | 005D3310 | 00932DC0 | 005D1D90 | 005D29C0 |
| UMapProperty | 005D4640 | 005D3340 | 00934008 | 005D2DA0 | 006A2390 |
| UStructProperty | 005D4650 | 005D33E0 | 009340E8 | 005D1D90 | 005D2E50 |

Names are supported by the native class registration arguments. The
individual method names are research descriptions, not recovered source
symbols. Constructors and vtable addresses are preferred VAs.

## Value transfer observations

- Byte: one byte through archive +0x04. Int, Float and Bitfield share a
  four-byte transfer routine. These fixed widths do not establish numeric
  range, enum membership, or the bitfield's logical interpretation.
- Bool: 0x005D2280 transfers one normalized byte and sets/clears the mask
  at property +0x60 in the value word. This is the untagged value path.
  In the normal tagged path 0x005C9CF0 handles the bool directly from the
  tag info high bit; no value byte is consumed.
- Object and Class share archive +0x18 object-reference transfer.
  Name uses archive +0x1C. For package linkers these are compact references,
  not native 32-bit pointer or FName bytes.
- Str invokes the FString-like routine 0x005DD180. The signed compact
  length selects narrow bytes or 16-bit code units; the native loading
  path maps wide code units >=256 to 0x7F and normalizes a one-character
  array to empty. The audit checks wire length/terminator only, not those
  in-memory conversions.
- Array: 0x005D29C0 reads the descriptor's +0x60 Inner pointer and its
  +0x38 element width, transfers a signed compact count from the array
  header +0x04, reallocates on loading and invokes Inner +0x9C once per
  element. Element types must be recovered from the actual descriptor;
  a declared count and total payload size are not sufficient.
- Struct: 0x005D2E50 preloads its +0x60 structure descriptor through
  archive +0x10. With archive +0x0C >=10, +0x1C zero and either loading
  or saving set, the routine calls structure +0x98, the tagged walker.
  Other archive modes use structure +0x90, the binary walker. The
  loading branch also allocates and clears temporary storage and
  invokes descriptor +0xAC; exact copy/default semantics remain open.
- Map: the registered value virtual is a shared return-only stub
  0x006A2390. This does not establish a general map wire format.

The +0xBC type-ID virtual for eleven of the above classes is 0x005D1860,
which reads the low byte of the class descriptor's FName at +0x20.
UClassProperty overrides it with 0x005D3290, returning 5 (ObjectProperty),
not 8. Therefore the native name table's ClassProperty registration at
ID 8 does not establish that the normal ClassProperty save path emits
that ID. Likewise the registered StringProperty ID 7 is not identified
with the recovered UStrProperty class (ID 13). No type-7 value codec is
claimed here.

## Independent read-only corpus checks

A local independent bounded wire audit was run against the original
19 Seattle GMP files and 10 System package files (8 D2U and the two
Entry packages). It did not import the historical editor or write files.
It reproduces pass 009's root counts and follows each StructProperty
value recursively, requiring the nested None terminator to consume the
whole declared value size.

| Metric | Seattle | System |
| --- | ---: | ---: |
| Package files | 19 | 10 |
| Export entries | 47,613 | 12,307 |
| Recognized root tag streams | 47,594 | 11,832 |
| Root prefix misses | 19 | 475 |
| Root tags | 200,949 | 10,883 |
| Nested tags | 264,152 | 9,951 |
| Struct payloads ending exactly at declared boundary | 103,238 | 4,841 |
| Struct boundary mismatches | 0 | 0 |
| Maximum nested tag depth (root=0) | 2 | 2 |
| Array count prefixes | 2,302 | 725 |
| Declared array elements | 26,104 | 1,598 |
| Array bytes still unclassified | 530,064 | 20,814 |
| Primitive/reference/string wire mismatches | 0 | 0 |

All 359,561 Seattle scalar/tagged-bool/reference/string values checked
against the corresponding size or bounds rule. The System count is 15,268.
A root stream may contain additional class-specific serialization after
the None terminator; the audit does not claim full export coverage.
The 475 System prefix misses require separate class-specific investigation.
No array elements were decoded. No equivalence to original runtime
execution is claimed.

The repository adds a reusable audit built on the existing tag reader,
plus synthetic regression tests. The reported counts above come from the
independent local cross-check, not an original-function execution or a
run of this exact committed Python module. The committed module is
available as:

    python -m research.engine.audit_property_values /path/to/packages

It reports aggregated counts and does not dump property values. Positive
array counts intentionally do not count as complete value validation.

## Next steps

Resolve the descriptor serialization routines at 0x005D1650, 0x005D1D90,
0x005D2090 and 0x005D25A0; then map each array tag to its actual owning
property descriptor in the script packages. This will give a defensible
route to array elements and the class-specific serialization tails.
Preserve separate tagged and untagged behavior and distinguish wire
validation from original runtime equivalence.
