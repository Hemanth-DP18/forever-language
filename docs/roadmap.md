# Forever engineering roadmap

**Baseline:** Forever 1.31.0  
**Planning status:** Directional plan. A milestone is complete only when its implementation, documentation, shared conformance tests and CI checks are all present. FLS 1.0 is now the authoritative documented contract for the 1.31.0 baseline; parser/grammar differential validation remains open.

The roadmap follows the project's priority order. Core language work receives the largest share of effort; hardware remains a small optional module.

## Workstream allocation

| Priority | Workstream | Approximate effort |
|---|---|---:|
| 1 | Core language and compiler architecture | 45% |
| 2 | Everyday standard library | 25% |
| 3 | AI/ML and controlled agents | 15% |
| 4 | Optional hardware module | 10–15% |

## Milestone 0 — Contract and architecture baseline

- [x] Record compatibility, implementation, permission and bootstrap decisions.
- [x] Establish the prioritized roadmap and completion gates.
- [x] Publish FLS 1.0 for the 1.31.0 reference baseline, including a parser-aligned grammar and explicit implementation profiles.
- [ ] Complete automated parser/grammar differential validation and expand native shared-fixture coverage.
- [x] Inventory Python/native feature parity and make the gap machine-readable (see feature-parity.md).
- [x] Require CI to run shared conformance cases against every implementation that claims support; the existing workflow runs the Python fixture suite and the native runner's explicit shared-fixture allowlist.

**Exit gate:** No ambiguity about which behavior is already implemented, planned, or implementation-specific.

## Milestone 1 — Core language completeness

Deliver incrementally, with shared tests and matching diagnostics:

1. Loop control and selection: [x] foreach over lists, strings and dictionaries plus break/continue parity; [x] literal match with primitive cases and default in both runtimes; [x] native C-style three-part for parity; [ ] general destructuring/type-pattern matching.
2. Numeric and binary data: explicit-width integers, floating-point semantics, bytes, bitwise operators and radix literals.
3. Text: slicing, formatting, interpolation and fully specified Unicode behavior.
4. Data types: tuples, sets, optionals, enums and structs.
5. Functions: function values, lambdas, closures and higher-order calls.
6. Generics: collection and function type parameters with compile-time or well-defined runtime checking.
7. Modules: explicit exports, package manifest, dependency/version resolution and deterministic import behavior.
8. Errors: structured error values, source spans, line/column diagnostics and stack traces.
9. Concurrency: a small, deterministic task/channel model with documented cancellation and failure propagation.
10. Formal language definition: FLS 1.0 now defines the current reference profile; automated grammar/parser differential validation and future static typing semantics remain open.

**Exit gate:** A portable core program has the same specified result and error behavior on every conforming runtime.

## Milestone 2 — Everyday standard library

- Math, strings, collections, date/time and random.
- Safe path operations and file I/O.
- JSON and CSV compatibility.
- Regex, logging and built-in testing.
- HTTP client/server and networking under explicit capabilities.
- Process and environment access under explicit capabilities.

**Exit gate:** Common application programs can be written without reaching into the host implementation.

## Milestone 3 — Native runtime parity and compiler foundation

- Modularize native lexer, parser, value model, evaluator, memory manager and runtime APIs.
- Use shared fixtures for all portable behavior.
- [x] Define versioned register-based native IR v1 and a verifier for core register invariants.
- [x] Execute verified numeric IR v1 with an explicit host print callback.
- [x] Lower a bounded additive numeric-expression subset of Forever source into executable IR.
- [x] Add multiplication/division opcodes and precedence-aware numeric-expression lowering, retaining the previous compiler API as a compatibility wrapper.
- [x] Enforce finite numeric constants at IR verification boundaries and cover NaN/infinity rejection.
- [x] Bound recursive parenthesis nesting in the native numeric-expression compiler.
- [x] Lower a single numeric print expression into explicit callback-backed IR.
- [x] Bound native IR register allocation using the single-assignment instruction-count invariant.
- [x] Compile bounded multi-statement numeric programs with immutable local bindings and print statements.
- [x] Lower mutable `var` declarations and reassignment through new single-assignment IR register versions.
- [x] Accept newline/semicolon statement separators and line comments in the bounded native source compiler.
- [x] Add a typed register metadata and verification boundary alongside stable IR v1.
- [x] Add typed Boolean constants, numeric comparison opcodes, typed verification and typed execution.
- [x] Add typed Boolean NOT, AND and OR operations with truth-table and type-mismatch tests.
- [x] Lower Boolean literals and logical expressions (!, &&, ||) into typed IR with precedence, grouping and strict rejection of numeric truthiness. Numeric comparisons in Boolean source expressions, including fully parenthesized numeric left operands, are supported; Boolean variables in multi-statement programs and a full source type-checking boundary remain open.
- [x] Add read-only managed-heap statistics and regression coverage for object-kind counts.
- [x] Lower bounded straight-line `let`/`var`, mutable reassignment and typed `print` statements into IR v2; add branch-aware CFG source lowering only after this statement layer is validated.
- Add deterministic native builds, diagnostics and runtime API tests.
- Keep the Python reference runtime working during migration.

**Exit gate:** The native runtime passes the complete supported core conformance suite and has no undocumented semantic differences.

## Milestone 4 — AI/ML and controlled agents

- Preserve existing neural-network, regression, agent, task, allowlist and reviewable-update behavior.
- Add tensor values and efficient numerical storage.
- Add useful layers, optimizers, model persistence and integration interfaces.
- Let agents invoke any permitted standard-library or hardware capability through the same allowlist and permission mechanism.

**Exit gate:** AI/ML and agents are ordinary Forever programs using shared types, errors, modules and capability controls.

## Milestone 5 — Optional hardware module

Expose hardware through an optional ordinary module, planned as `import "hw"`:

- GPIO mode/read/write, PWM and ADC.
- I²C, SPI and UART.
- Sleep and monotonic millisecond clock.
- Optional pin-change callbacks built on the general event/task model.

**Exit gate:** Core programs run without the hardware module; hardware APIs use ordinary Forever types, errors and permissions.

## Milestone 6 — Self-hosting and controlled self-upgrade

- Implement the compiler in Forever.
- Bootstrap it with the trusted reference/native toolchain.
- Rebuild the compiler with itself and compare deterministic outputs.
- Run the complete conformance suite against bootstrap stages.
- Sign/version release artifacts and preserve rollback.
- Keep generated updates reviewable; a running program cannot silently replace its own trusted toolchain.

**Exit gate:** A reproducible self-hosting bootstrap passes in CI and can be independently repeated from a tagged source release.

## Versioning policy

The repository's existing 1.x releases are preserved. New milestones are delivered as small, backward-compatible releases rather than one large rewrite. Exact release numbers are assigned when each milestone's scope and compatibility tests are ready. A feature is never called complete merely because it parses; it must execute correctly, have conformance coverage, be documented and pass CI.


## Native typed-IR compiler increment

- [x] Boolean names in a typed multi-statement IR source program.
- [x] Immutable `let`, mutable `var`, reassignment, Boolean expression use, and typed Boolean printing.
- [x] Add forward-only conditional branch and jump instructions to typed IR, with target/type checks and execution tests.
- [x] Lower a first Boolean source-level `if/else` subset to typed branch/jump IR (one final conditional with one print expression per branch).
- [x] Add forward CFG verification with definite register initialization across branch joins.
- [x] Lower nested source-level Boolean `if/else` blocks with branch-local print effects.
- [x] Add lexical block scope, local `let`/`var` declarations, local mutable assignments, nearest-binding lookup and nested shadowing to the Boolean IR source compiler.
- [x] Permit top-level statements and sequential conditionals after a completed conditional join.
- [x] Add a separately versioned IR v2 API with explicit blocks, predecessor edges and typed block parameters (ADR-0036); implement its structural verifier and regression target.
- [x] Implement edge-sensitive definition/dominance and static type verification for IR v2 block parameters, instructions and terminators.\n- [x] Implement typed IR v2 execution with predecessor-selected block parameters and bounded execution steps.
- [x] Extend IR v2 with all six numeric comparisons and Boolean AND/OR, including typed verification and execution tests.
- [x] Lower bounded numeric and Boolean source expressions into single-block IR v2 and verify/execute the results.
- [x] Add an explicit F64 SSA binding environment to the IR v2 numeric expression lowerer (Stage A first slice).\n- [x] Extend typed binding-aware Boolean expression lowering to numeric comparisons over F64 bindings and compose them with BOOL identifiers and logical operators.\n- [ ] Lower source-level declarations, assignments and conditional branches into IR v2 block parameters.\n- [ ] Lower source-level outer-scope mutable updates into verified IR v2 joins.
- [ ] Add block-scoped declarations, branch-produced value merging, and general source-level conditional statements.


- [x] Add one typed expression dispatcher over mixed F64/BOOL SSA bindings; report the result type and publish output only on success.

### IR v2 binding-aware expression status

- [x] Add BOOL binding-aware expression fragments for Boolean literals, identifiers, parentheses, NOT, AND and OR.
- [x] Extend Boolean expressions to include arithmetic numeric comparisons over F64 bindings.
- [ ] Lower declarations, assignments and print statements into IR v2.


- [x] Lower one bounded source-level `if/else` with print-only branch bodies into verified IR v2 condition/then/else/join blocks.
- [ ] Merge outer mutable F64/BOOL bindings through typed IR v2 block parameters, including multiple variables and BOOL values.
- [x] Extend the bounded F64 merge to support unchanged-value edges (PR #84; CI-validated).\n- [x] Add a first bounded F64-only if/else compiler that merges one outer mutable variable through a typed block parameter; initial bounded implementation complete.
- [ ] Extend IR v2 source CFG lowering to nested/sequential conditionals, lexical branch scopes and `if` without `else`.


## Delivery program status — phased credibility work

This execution sequence is intentionally stricter than the broader milestone plan above. Later phases must not start until the preceding phase's exit checks are complete.

### Phase 1 — Legal and repository housekeeping

- [x] Add the Apache-2.0 root license and record the decision in ADR-0049.
- [x] Point Python package metadata at the license file.
- [x] Add the experimental/not-production-ready README banner and correct current-capability wording.
- [x] Keep the native subset and Python-reference limitations explicit.
- [x] Run project metadata/license regression tests in CI; PR #91 GitHub Actions completed successfully.

**Status:** Implementation and CI validation complete; PR #91 remains open for review/merge.

### Phase 2 — Native runtime parity

- [x] Re-audit the current Python/native matrix and record the initial 14-case native shared-fixture deferral ledger with reasons.
- [x] Make native supported/deferred fixture sets an exhaustive, disjoint CI inventory; untracked fixture additions now fail native conformance.
- [ ] Implement deferred native features or keep each explicit deferral with a reason; expand shared fixtures from 80 to at least 200.
- [x] Add deterministic bounded token-stream fuzz smoke tests for the Python lexer/parser and generated typed-collection property comparisons across Python and native runtimes (initial coverage; broader coverage remains open).
- [x] Add a correctness-checked, reproducible Python/native CLI benchmark harness, CI invocation and first measured results in docs/benchmarks.md (three workloads, seven-run medians).

**Status:** In progress. Initial parity audit and enforceable burn-down ledger are prepared; runtime parity, 200-case coverage, fuzzing and benchmarks remain open.

### Phase 3 — Compiler bootstrap

- [ ] Implement a Forever-in-Forever lexer, parser, and minimal code generator targeting the existing IR.
- [ ] Add bootstrap CI: compile with the Python reference runtime, then compile the compiler with its own output and compare deterministic artifacts.
- [ ] Record the bootstrap process and only mark self-hosting complete after the bootstrap job passes.

**Status:** Not started. Phase 2 must pass its exit gate first.

### Stop gate

Do not begin Phase 4 until Phase 3 is complete and its bootstrap CI is reproducible. This delivery instruction does not change the existing architecture decision that Python remains the reference implementation until bootstrap evidence exists.


Next parity increment: validate the three string-indexing promotions and implement native logical `and` / `or` parsing before promoting the unary-not fixture, then continue reducing the explicit native deferral ledger.


Next native core increment: implement true short-circuit evaluation for `and` / `or` (including nested expressions and skipped runtime errors), then add fixtures for skipped and required RHS evaluation before promoting full logical parity.


Native logical evaluation follow-up (2026-12-22): implement true short-circuiting for `and` / `or`, then validate both skipped and required RHS evaluation with shared fixtures before treating logical expression semantics as portable.


Short-circuit follow-up (2026-12-22): verify not only skipped runtime errors but also skipped function-call side effects, and keep supported/deferred fixture counts synchronized with the runner.


Next major native parity milestone: implement the object model in the order specified by ADR-0050 — managed object tracing, class metadata, construction/fields/basic methods, inheritance/`super`, then interface conformance. Promote shared class fixtures only after both runtimes pass them.
