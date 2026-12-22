## Unreleased

- Added correctness-checked Python/native CLI microbenchmarks for integer loops, typed-list loops and recursion; CI prints seven-run medians.

- Added deterministic lexer/parser fuzz smoke tests and 100 seeded typed-collection property cases compared between Python and the native runtime.

- Added an exhaustive native shared-conformance supported/deferred inventory; CI now fails on untracked or overlapping fixtures and reports the explicit parity burn-down.
- Recorded the initial 14 native shared-fixture deferrals and their reasons in the feature-parity matrix.

- Added the Apache License 2.0 and declared the license in package metadata.
- Clarified that Forever is experimental, not production-ready, not self-hosting, and not yet independent of its Python reference runtime.
- Recorded the phased credibility delivery gates in the engineering roadmap.

## 1.31.0 — 2026-12-20

- Added source-level Boolean `if (condition) { print expression } else { print expression }` lowering to typed conditional-branch and jump IR.
- Both branch expressions are type-checked and evaluated before the branch; only the selected branch's print effect executes.
- Added true/false branch tests and rejection tests for missing `else` and unsupported declarations inside conditional blocks.
- Preserved the IR v1 layout and existing numeric compiler/runtime APIs. Full CFG verification, nested blocks, mixed numeric/Boolean local bindings and branch value merging remain future work.

## 1.30.0 — 2026-12-20

- Added typed IR `BRANCH_FALSE_BOOL` and `JUMP` operations with forward-only instruction targets.
- Added verifier checks for valid forward targets, BOOL branch conditions, and the safe pre-branch register-definition boundary.
- Updated the typed executor to follow conditional and unconditional control-flow edges.
- Added tests for true/false paths, jump behavior, invalid targets, undefined and non-Boolean conditions, and rejected register definitions after control flow.
- Kept the IR v1 instruction layout and existing numeric compiler/executor behavior compatible. Source-level `if/else`, backward branches and loops remain future work.

## 1.29.0 — 2026-12-20

- Added `forever_ir_compile_boolean_program` for Boolean-only typed multi-statement source programs.
- Added immutable `let`, mutable `var`, Boolean variable references, reassignment of mutable bindings, and typed Boolean `print` statements.
- Preserved the existing numeric program compiler and standalone Boolean expression API; documented that branch/jump IR and source-level `if/else` remain future work.
- Added native regression tests for declarations, reassignment, printing, invalid names, immutable assignment, and numeric-truthiness rejection.

## 1.28.0 — 2026-12-20

- Extended native Boolean source compilation with all six numeric comparison operators and arithmetic expressions on either side.
- Preserved F64 register annotations for comparison operands and BOOL annotations for comparison results.
- Added regression tests for comparison/logical composition, arithmetic precedence, negated comparisons and invalid numeric truthiness.

## 1.27.0 — 2026-12-20

- Added a typed native source compiler for Boolean literals, grouping, negation, conjunction and disjunction. It enforces operator precedence and rejects numeric truthiness.
- Added native tests for Boolean expression compilation, precedence, grouping, associativity and malformed input.

# Changelog

## 1.22.0 — 2026-12-20

### Added
- Native foreach loops over lists, UTF-8 strings by Unicode code point, and dictionary keys in insertion order.
- Native C-style three-part for loops with initializer, condition and increment, including break/continue semantics.
- Native break and continue support targeting the nearest active loop.
- Literal match statements in both Python and C11 runtimes, with primitive case labels, optional unique default, first-match selection and no fallthrough.
- Shared conformance fixtures for loop control, Unicode iteration, match behavior, diagnostics and contextual identifier compatibility.
- Architecture decision records, engineering roadmap, feature-parity matrix and a parser-aligned EBNF reference draft.

### Compatibility
- The words match, case and default are contextual rather than reserved identifiers.
- Existing 1.x syntax and behavior are retained.
- The C11 runtime remains a documented subset; C-style three-part for loops and advanced pattern matching are not yet implemented natively.

### Verification
- Python unit tests, native C11 build, native smoke tests and shared native conformance passed in GitHub Actions.
