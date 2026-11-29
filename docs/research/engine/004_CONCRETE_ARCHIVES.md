# Pass 004: concrete archives and Windows file I/O

## Evidence and scope

Original DX2Main.exe SHA-256: f31db8c8d5c6ce33a4d8f4e0025e246dd3823026518f01f8bfa731a38f446692. Preferred image base 0x00400000. Static disassembly, imported API names, vtable pointers and call-site inspection; no original-runtime verification. All research names are descriptive, not recovered original symbols. No original executable or reconstructed implementation is committed.

## File-manager dispatch

The startup call at 0x004022A8 targets 0x005DA530, which publishes the sixth argument (0x009B8B54) to global 0x009BA468 at 0x005DA550. The static object vtable is 0x009086E8: slot +04 points to reader factory 0x005E1D90, +08 to writer factory 0x005E0E50, +0C to file-size-by-path 0x005E0FB0. The earlier default manager at 0x009BA5E4 has vtable 0x00934ED0 and diagnostic strings identifying FFileManagerError methods. ULinkerLoad dispatches the real manager reader slot at 0x005F5BD7 and stores the result at full object +0x500.

## Concrete mapped reader

Factory checks the path using FindFirstFileA/FindClose and allocates 0x4C bytes. Constructor 0x005E1A10 installs vtable 0x00935DC0, sets archive loading flag +0x14 and field +0x20, opens the file and obtains its size. CreateFileMappingA at 0x005E1C34 and MapViewOfFile at 0x005E1C60 establish the mapped view. Zero-length input has a separate close path.

| Offset | Observed field |
|---|---|
| +34 | mapped view |
| +38 | second constructor argument, semantics unresolved |
| +3C | length |
| +40 | cursor |
| +44 | file handle |
| +48 | mapping handle |

Transfer 0x008AFAD0, for valid in-range cursor and nonnegative request, copies the lesser of requested and remaining bytes and advances cursor by bytes copied. Short reads on this path do not set archive +30. Tell 0x00863740; size 0x005F9E70; seek 0x0077E2D0 assigns the cursor without a bounds check. Close 0x005E1CE0 unmaps and closes handles, clears associated fields, returns the predicate on archive +30. This is distinct from the memory reader at 0x005F80F0, which copies the requested count; behavior for invalid inputs is outside this research model.

## Buffered writer

Factory 0x005E0E50 uses CreateFileA, optionally seeks to end, allocates 0x40048 bytes. Constructor 0x005E0DE0 installs vtable 0x00935C28 and sets saving +18 and field +20.

| Offset | Observed field |
|---|---|
| +34 | file handle |
| +38 | diagnostic context argument |
| +3C | logical cursor |
| +40 | buffer base |
| +44 | buffered extent |
| +48 | inline 0x40000-byte buffer |

Transfer 0x005E1550 has buffered, fill/flush, direct WriteFile and remainder paths. Seek 0x005E13C0 changes cursor within the buffer or flushes and uses SetFilePointer. Flush 0x005E16F0 writes pending bytes, advances buffer base by the extent, sets cursor to base and clears extent. Close 0x005E1490 flushes and closes. The large direct-write branch has not been fully modeled, particularly cursor accounting; do not assume conventional writer semantics. The writer size slot +2C points to 0x005B5DE0 (returns -1), not actual file size. Seek/write failure paths set archive +30; together with the prior predicate 0x005B5E20 this strongly supports an error-state interpretation.

## Other loader archives

Wrapper constructor 0x005F00B0 installs vtable 0x00938280. Underlying archive pointer +40; transfer/tell/size/seek/end forward through it, size returns zero if absent. ULinkerLoad alternative at 0x005F5A15 checks size. Close 0x005F0030 conditionally closes the owned archive and deletes recorded names. Naming and ownership policy are not fully recovered.

Alternate constructor 0x005F8180 installs table 0x00939138 and embeds a memory reader at +34. The ULinkerLoad branch at 0x005F5B32, associated with flag 0x800, tests status 0x005F7E60 before storing archive +500. Transfer forwards to the embedded reader; tell/size add logical base +8C; seek subtracts it; end forwards; status reads byte +88. File-buffer object at +84 and helper 0x00878E10 remain unresolved. Do not assign a compression format.

## Preload virtual operation resolved

All eight examined tables point slot +40 to 0x006BDBA0, a one-argument no-op (return with four bytes of stack cleanup).

| Archive | Vtable |
|---|---|
| Base | 0x009314C0 |
| Linker load | 0x009321E0 |
| Linker save | 0x009322D0 |
| Wrapper | 0x00938280 |
| Memory reader | 0x009390E0 |
| Mapped reader | 0x00935DC0 |
| Buffered writer | 0x00935C28 |
| Alternate | 0x00939138 |

This explains the call at 0x005F4BFF noted in pass 003 for the three observed ULinkerLoad underlying reader variants. It does not prove that every possible archive implementation treats this operation as a no-op. Slot +44 dispatches writer flush; the shared target elsewhere has not been classified. Slot +48 is close or the archive +30 predicate depending on the table.

## Shared transfer semantics

Revisiting prior entries 0x005B6B80 and 0x005B6BD0: the former transfers the rounded-up byte count for nonnegative bit counts, then in loading mode applies the low-bit mask at floor(bits/8). For byte-aligned counts including zero this writes zero into the following scratch byte. The behavioral test explicitly allocates that byte. Saving mode does not apply the mask. The latter dereferences the first stack argument once and forwards a fixed four-byte transfer; its second stack argument is not used as a length. Original type names remain unknown. No ABI equivalence claimed.

## Audit and testing

All 44 previously recorded span fingerprints matched. The memory-reader seek entry in pass 002 ended before its return instruction at 0x005F80C7; the ledger now includes it, ending exclusively at 0x005F80CA. The former hash was accurate for its incomplete range. 31 new unique spans yield 75 unique ledger entries across the four passes; this is not a count of fully decompiled functions.

A private standalone C++17 behavioral model compiled with strict warnings and passed 45 valid-range mapped-reader cases and 258 bit-transfer cases (129 loading, 129 saving). It does not execute original machine code. A minimal 32-bit ELF smoke test failed to launch in the current environment (Exec format error), so no differential native execution is claimed. Writer direct-write accounting, full file-buffer semantics, summary +2C and original names remain open.

## Next investigation

Trace the alternate reader's file-buffer object and the large writer path, then follow package deserialization into object properties. Keep evidence independent of speculative SDK implementations.
