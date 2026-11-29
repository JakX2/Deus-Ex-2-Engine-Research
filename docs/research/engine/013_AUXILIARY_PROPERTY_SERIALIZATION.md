# Pass 013: native numeric-ID auxiliary property serialization

Continues passes 010–012 on the same SHA-pinned DX2Main.exe. The
ordinary tagged-property stream is followed by a separate native
property-record sequence. Pass 011's "first count" interpretation is
corrected: the first word is a numeric property identifier, not a count.

## Binary evidence

- UObject serializer 005BFE50 invokes class virtual +9C at 005C01B8.
  The UClass/UStruct target 005CD630 loads one record using 005C9D80,
  applies it to the object, and repeats until a zero identifier.
- 005C9D80 transfers an identifier, then (licensee >7) a four-byte
  element count. It resolves the ID through 005D8260/005D81D0,
  allocates property storage and iterates elements via property +D4.
  The load-side unknown-descriptor path calls 005D1550 to skip the
  declared number of length-prefixed elements.
- 005D8020 populates the registry from property objects whose +40 flags
  match mask 43 and whose UObject +1C flags do not include 00800000.
  Both insertion and 005D81D0 lookup index by the low 16 bits of
  property +58. This explains the previously unnamed +58 word.
- All twelve subclass vtables recovered in pass 010 use +D0 =
  005D1950 (returns C0000000) and +D4 = 005D1960. The latter compares
  the identifiers after masking those two top bits and forwards the
  modern variant to +D8.
- 005D19D0 is the common length-prefixed value transfer: checks type
  and element index, transfers a 32-bit byte length, calls the normal
  value virtual +9C, and checks/patches the length. 005D2060 is a
  tail jump to this routine. Int and Float have separate +D8 targets
  005D1F30 and 005D2430, respectively. Their comparison also excludes
  00300000; the type bits 00100000/00200000 select Float/Int wire
  representations, with float-to-int or int-to-float conversion paths.
  These conversions were not exercised in the original corpus audit.
- 005D1550 reads a 32-bit length and advances the archive by that
  amount, repeated for each skipped element. This establishes framing
  even for unknown or incompatible property descriptors.
- The separate modern 005EB150 load path transfers a 32-bit count
  followed by compact object references. Its name, archive-mode
  exclusions and older versions remain outside this audit.

## Observed modern wire shape

After the tagged None terminator (excluding UClass exports):

    repeat:
        uint32 property_identifier
        if property_identifier == 0: break
        int32 element_count
        repeat element_count times:
            int32 value_byte_length
            value bytes[value_byte_length]
    int32 auxiliary_reference_count
    compact object references[auxiliary_reference_count]
    class-specific tail (not interpreted here)

This framing is supported by the native transfer instructions and
all of the observed recognized nonclass exports. It is not a general
claim about every archive mode or old licensee version.

## Original-data validation

The independent local audit reconstructed 1,131 nonzero eligible
property IDs from the 8 D2U packages, with zero low-16-bit collisions.
Every observed auxiliary record resolves to exactly one descriptor,
matches its type bits under the native mask, and has the exact
descriptor array dimension (all observed records have one element).

| Metric | Seattle | System |
| --- | ---: | ---: |
| Recognized nonclass streams | 47,594 | 9,483 |
| Nonempty numeric-ID streams | 24,086 | 36 |
| Numeric-ID property records | 105,076 | 84 |
| Exact element value boundaries | 105,076 | 84 |
| Element payload bytes | 757,776 | 120 |
| Unknown/ambiguous IDs | 0 | 0 |
| Type-mask or dimension discrepancies | 0 | 0 |
| Nested tagged fields validated | 48,239 | 6 |
| Array values including nested arrays | 3,073 | 0 |
| Array elements consumed | 3,416 | 0 |
| Nonempty following reference lists | 1,224 | 0 |
| Following compact references | 2,689 | 0 |
| Exports ending at reference-list end | 634 | 426 |

Seattle auxiliary record types: Name 34,880; Object 31,581;
Struct 22,134; Byte 6,220; Array 3,054; Float 2,322; Bool 2,154;
Str 2,127; Int 411; Class 178; Bitfield 15. The array element
descriptors identify Object, Name, Str, Struct and Byte inners.
Nested struct fields and arrays were consumed using the recovered
tag/value rules, not lengths alone. No value contents are published.

The independent pass 012 cross-check also extends the same array
schema resolution to System: 725/725 tagged arrays, 1,598 elements
(723 Struct and 2 Object arrays). Combined with Seattle this gives
3,027/3,027 ordinary tagged arrays and 27,702 elements. Those are
separate from the numeric-ID counts above.

A subtle catalog collision was detected in the independent audit:
a class and TextBuffer shared the same qualified name. Restricting
inheritance indexing to class/struct-like exports resolved the last
Seattle array without a filename-based fallback. The branch's
existing pass-012 schema likewise indexes classes separately.

## Reusable audit and limits

    python -m research.engine.audit_auxiliary_properties --schemas System/*.d2u --packages Maps/*.gmp System/*.d2u System/Entry.*

The new audit reuses the bounded package and descriptor readers.
The counts above are from the independently executed local probes,
not a run of the exact committed module. Synthetic tests exercise
framing, length/ref bounds, identifier masking, ambiguity and
untagged Bool width. It deliberately refuses changed type flags
instead of claiming the numeric conversion paths are verified.

The 19 MyLevel native prefixes, 475 System prefix misses and 2,349
recognized System class exports remain outside this auxiliary audit.
Most other exports have native data following the reference list.
No original engine function has been executed. No editor code or
retail assets changed, and no proprietary instruction bytes or
reconstructed engine bodies are published.

Next: recover the class-specific serialization entry points and
join the modern UObject prefix to native class tails. Investigate
the numeric-ID property subsystem's native source terminology and
its storage/registration lifecycle.
