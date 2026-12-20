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
