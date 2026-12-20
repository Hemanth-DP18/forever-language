# Changelog

## 1.35.0 — Bytecode compiler foundation

- Added an implementation-neutral initial bytecode contract in `docs/bytecode.md`.
- Added a deterministic AST-to-bytecode compiler for the documented initial subset.
- Added explicit compile errors for AST constructs not yet represented by the bytecode contract.
- Kept the tree-walking interpreter as the default execution path and compatibility reference.
- No bytecode VM or serialized bytecode format is included yet; those are planned for 1.36 and later.

## 1.36.0 — Python bytecode VM

- Added a Python stack VM for the v1 bytecode contract.
- Reused the reference runtime for built-ins, variables, object operations, host tools and capability checks.
- Added output-equivalence tests against the tree-walking interpreter for the compiler-supported subset.
- Added an instruction limit and VM stack/iterator integrity checks.
- The VM remains opt-in; the tree-walking interpreter remains the default.
