# Pass 014: UTextBuffer serialization

## Original executable evidence

DX2Main.exe SHA-256 f31db8c8d5c6ce33a4d8f4e0025e246dd3823026518f01f8bfa731a38f446692.
The TextBuffer registration references the class name at 0x009323A5 and constructor callback 0x005C1890. The callback calls 0x005C12E0, which initializes the primary vtable at 0x00931EC0. Its slot +0x20 is 0x005C0BF0.

The complete observed serializer (0x005C0BF0 through 0x005C0C2A exclusive) calls the UObject serialization routine at 0x005BFE50, serializes four bytes at object offset +0x30, then four bytes at +0x34, using the archive virtual at +0x04. It subsequently calls the string serializer at 0x005DD180 with the member at +0x38. The diagnostic referencing UTextBuffer::Text supports the identification of the latter member. The exact meanings of the first two fields are not yet established.

Function span SHA-256: 51894c6a73f3caf9f3b8260577211d96a8447e603aedab13325d88b17d0354df.

## Independent read-only corpus audit

All eight supplied D2U packages were inspected using an independent local probe. The candidate class was identified by its qualified Core.TextBuffer reference. The base object prefix was consumed using tagged-property framing, numeric-ID auxiliary record framing, and the following reference-list framing; no embedded script source was emitted.

Results:
- 2,822 TextBuffer exports; all 2,822 consumed exactly.
- Both four-byte members were zero in every observed export. This does not establish that they must be zero.
- 2,822 positive compact string lengths (single-byte strings); 966,078 stored string bytes including terminators.
- No length, terminator or end-of-export mismatch.
- No StateFrame-flagged TextBuffer exports observed.

The checked-in audit validates the same structural layout using the shared research readers. It deliberately checks framing, not semantic correctness of the base properties or the text itself. Its source is independently authored; no embedded script text or original executable bytes are included. Original-runtime equivalence has not been tested.

## Next target

Recover UStruct and UFunction native serializers and their relationship to the already identified TextBuffer references. The bytecode format and script execution are not established by this pass.
