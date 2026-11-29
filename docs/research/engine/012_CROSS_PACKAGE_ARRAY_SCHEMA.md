# Pass 012: cross-package array schema resolution

This pass uses the native UArrayProperty Inner reference from pass 011,
not a guess based on serialized array lengths.

An independently executed local audit built fully qualified paths from
package export/import ownership, and an inheritance graph from each
class export's SuperIndex. Names are compared case-insensitively. The
eight System D2U files contain 2822 unique class paths and 3657 unique
property-owner/name pairs, with no duplicate keys in the tested corpus.

For each recognized Seattle root ArrayProperty tag:

1. Resolve the instance's ClassIndex to its qualified class path.
2. Walk the class's SuperIndex chain, looking for the named property on
   the actual owning class. Missing/ambiguous classes or definitions fail.
3. Require an ArrayProperty definition and follow its owned Inner export.
4. Read the compact element count, then consume exactly that many
   elements according to the observed native Inner value serializer.
5. Require the final position to equal the tag's declared end.

## Local original-data results

| Check | Result |
|---|---:|
| Seattle maps | 19 |
| Root array tags | 2302 |
| Resolved via class ancestry and owner | 2302 |
| Exact payload boundaries | 2302 |
| Unresolved/ambiguous/mismatching arrays | 0 |
| Declared and consumed elements | 26104 |
| Arrays of StructProperty | 1867 |
| Arrays of ObjectProperty | 435 |

Struct elements are consumed as nested tagged streams through their None
terminator. Object elements are compact references checked against the
containing package's import/export counts. This proves the boundaries
under the observed wire model, not semantic equality of every struct
field or runtime behavior. The result accounts for all 2302 Seattle
array prefixes from pass 010. The System package array payloads and
custom native export prefixes are not covered by this pass.

The new reusable audit is restricted to these two observed element types.
It retains SuperIndex in the shared descriptor table reader and rejects
missing schema instead of falling back to name-only inference.
Run on locally extracted original files:

    python -m research.engine.audit_array_schema --schemas System/*.d2u --maps Maps/*.gmp

The reported counts are from the independent local audit, not the
committed module. No executable bodies or original assets are included.
The original-runtime execution blocker remains. Next work should extend
value validation within the struct array elements, investigate nonempty
auxiliary lists, and resolve additional native export serialization
rather than generalizing these corpus-specific checks into an editor.
