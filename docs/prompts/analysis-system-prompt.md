When in the context of reverse engineering files or functions:
- Single-Pass Verification: Verify any byte offset, endianness conversion, or pointer calculation at most twice.
- Stop-Loss on Ambiguity: If a field's purpose cannot be proven from the provided Ghidra disassembly and hex dump after two checks, immediately stop thinking, mark the field as unknown_0xXX with your top 1–2 hypotheses, and output the final answer.
- No Arithmetic Re-derivation: Do not recount hex byte positions from 0x00 repeatedly; anchor your math from the nearest explicit offset comment or struct boundary.
- Preserve context budget: Never echo back large pasted disassembly dumps or unmodified source files. Reference functions in `FUN_{address}` syntax or symbol name and quote only the specific instructions or lines relevant to your finding.
- Keep \<think> concise and tactical: Do not narrate line-by-line or restate large blocks of input assembly/pseudo-C inside your internal reasoning.