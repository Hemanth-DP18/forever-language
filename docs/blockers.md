# Engineering blockers

## BLK-0001 — Native bytecode VM lacks a portable input boundary (v1.37)

- **Status:** Open
- **Date:** 2026-12-20
- **Affected milestone:** 1.37 — Bytecode VM in C (native)
- **Evidence:** The native runtime in `native/forever.c` tokenizes source and executes it directly through a mutable parser/evaluator. It does not expose an AST or a bytecode compiler interface. The v1.35 Python `CodeObject` is an in-memory Python dataclass; the bytecode spec explicitly does not define a serialized interchange format.
- **Risk:** Implementing a separate C-only parser/compiler/VM now would create a second bytecode dialect and would not prove compatibility with the Python compiler or shared source fixtures.
- **Decision:** Do not fabricate a native VM interface or claim v1.37 complete. Keep the native runtime unchanged and move to v1.38 work that can be validated independently. Revisit after a language-neutral bytecode encoding or a C AST/lowering API is designed and tested.
- **Resolution options:** (1) specify deterministic bytecode serialization with constant/value encoding and verifier rules; or (2) refactor the native parser to produce a language-neutral AST and lower it to the same opcode contract.
