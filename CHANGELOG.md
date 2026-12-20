# Changelog

## 1.35.0 — Bytecode compiler foundation

- Added an implementation-neutral initial bytecode contract in `docs/bytecode.md`.
- Added a deterministic AST-to-bytecode compiler for the documented initial subset.
- Added explicit compile errors for AST constructs not yet represented by the bytecode contract.
- Kept the tree-walking interpreter as the default execution path and compatibility reference.
- No bytecode VM or serialized bytecode format is included yet; those are planned for 1.36 and later.
