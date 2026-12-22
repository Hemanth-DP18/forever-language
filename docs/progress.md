# Forever engineering progress

**Audit date:** 2026-12-21  
**Audited baseline:** `main` at `e4eff8c3cdb9a72c93c84f288ad8fa3eaf1fd997`  
**Document purpose:** Record verified repository state and the next engineering gate. This file is an audit log, not a claim that unfinished implementation work is complete.

## Verified baseline

- README identifies the project as Forever 1.31.0.
- FLS 1.0 defines the Python reference-language profile; it does not claim full C11 parity.
- The Python interpreter remains the complete reference implementation.
- The C11 runtime executes a deliberately supported subset of `.fr`.
- The native IR v1 has numeric and typed Boolean operations, forward-only conditional branch/jump operations, a verifier, and a typed executor.
- The native source-to-IR compiler supports a bounded numeric/Boolean multi-statement subset and a first source-level `if/else` form. It is not a full compiler for FLS 1.0.
- The feature-parity matrix explicitly distinguishes shared, Python-only, native-only, partial, and missing capabilities.
- The shared fixture file contains 46 cases at this audit baseline. The Python runner executes the full fixture set; the native runner uses an explicit supported-case allowlist.
- The workflow runs Python unit tests, CLI version checks, native build/smoke tests, native IR tests, and native shared-conformance checks.

## CI evidence

The latest observed GitHub Actions run at audit time was run **1619**, for commit `e4eff8c3cdb9a72c93c84f288ad8fa3eaf1fd997`. Its conclusion was **success**.

A passing workflow proves only that the checks configured in that workflow passed. It does not prove complete FLS 1.0 conformance, full native parity, self-hosting, or Python independence.

## Current engineering risks

1. **Control-flow verification is intentionally restrictive.** The IR verifier rejects register definitions after the first control-flow instruction. This supports the current simple branch shape but blocks general nested control flow and branch-local value production.
2. **No general control-flow graph (CFG) validation exists yet.** The next compiler milestone needs explicit basic-block boundaries, successor validation, reachability checks, and definite-definition analysis before nested branches and value merging are safe.
3. **Native feature parity is incomplete.** The parity matrix lists Python-only classes/object features and agent/task APIs, as well as missing function values, closures, string slicing/interpolation, concurrency, package management, and hardware APIs.
4. **Native AI/ML training is narrower than the reference implementation.** Multi-hidden-layer training, softmax classifier training, mini-batch/Adam optimizers, and early stopping are not yet available natively.
5. **Self-hosting has not started as a verified bootstrap.** No compiler-in-Forever bootstrap or deterministic rebuild gate is established.

## Next implementation milestone

**Native compiler: general CFG verification and nested conditional support.**

Required order:

1. Define and document the IR control-flow invariants without changing existing IR v1 opcode values or existing valid program behavior.
2. Add verifier tests for invalid branch targets, malformed control-flow layouts, unreachable blocks, and registers used before definition on any incoming path.
3. Implement CFG construction and forward data-flow analysis for definite register initialization.
4. Extend execution tests to nested conditionals and both branch outcomes.
5. Extend source lowering only after verifier/executor invariants are proven.
6. Add shared `.fr` fixtures only for syntax whose behavior is supported by both runtimes; keep native-only tests clearly labelled.
7. Run the complete CI workflow and update the feature-parity matrix and roadmap only for verified behavior.

## Completion policy

Do not mark a feature complete because it parses or because one happy-path example runs. Require positive, negative, boundary, and diagnostic tests; compatibility with existing fixtures; documentation; and passing CI. Do not claim self-hosting or Python independence until a reproducible bootstrap passes in CI.


## Follow-up audit — 2026-12-21

### PR #65 result

- PR #65, **feat(native): verify forward control flow and branch-safe registers**, was squash-merged into `main`.
- Merge commit: `562f88c1c81853164b71e67470fb648ab88c2962`.
- GitHub Actions run **1631** for head commit `0584026010d075bba9e2a04f248d433348860267` completed with conclusion **success**.
- The verifier now checks forward branch/jump targets, reachable control flow, terminal return behavior, globally unique register definitions, and definite initialization across incoming branch paths.
- The former blanket restriction against definitions after control flow has been removed. A register read is rejected if it is not initialized on every path reaching that read.
- This is an IR verifier improvement. It does not, by itself, add nested source-level conditional syntax or expand native FLS 1.0 conformance.

### Next gate

1. Add positive and negative verifier tests for branch-local definitions, valid joins, invalid joins, and unreachable instructions.
2. Verify the typed executor's behavior for nested branch paths and confirm all existing IR tests remain compatible.
3. Only then extend source-to-IR lowering for nested conditional blocks and branch-local statements.
4. Keep the Python reference interpreter and existing `.fr` behavior unchanged.
5. Update feature parity and roadmap only after the new source syntax is exercised by tests and CI.

### Evidence boundary

The successful run proves that the configured workflow passed for PR #65. No claim is made here that native compilation is complete, that the native runtime matches the Python reference implementation, or that Forever is self-hosting or Python-independent.


## Follow-up audit — 2026-12-21 (PR #66)

### Native nested conditional lowering

- PR #66, **feat(native): support nested Boolean conditionals**, was squash-merged into `main`.
- Merge commit: `8bd7f817cb9467ddf46850817af46fbc679ac393`.
- GitHub Actions run **1640** completed with conclusion **success**. The configured workflow passed Python unit tests, CLI version check, native build, native smoke tests, native IR verifier/compiler/executor tests, and native shared-language conformance checks.
- The typed Boolean source compiler now lowers one final top-level `if/else` with nested `if/else` blocks. Conditional blocks support multiple print statements and nested conditionals; expressions are emitted within the selected branch.
- Conditional block nesting is capped at 128. Empty blocks and missing else blocks are rejected. Block-local declarations/assignments, branch value merging, and statements after the top-level conditional remain unsupported.
- Existing IR v1 opcodes and public compiler APIs are unchanged; the Python reference interpreter and standalone native runtime source parser were not modified by this increment.

### Next engineering gate

1. Extend the typed source compiler from print-only blocks to block-local declarations and assignments with explicit lexical scope rules.
2. Design value merging at conditional joins (or define a deliberate no-merge rule) before exposing expressions after conditionals.
3. Add shared source fixtures only when the same behavior is supported by the Python and native runtimes.
4. Continue reducing native/reference feature gaps without claiming full native parity or Python independence.

### Evidence boundary

Run 1640 proves the configured checks passed for PR #66. It does not prove complete native FLS 1.0 conformance, self-hosting, or Python independence.


## Follow-up audit — 2026-12-21 (PR #67)

### Scoped Boolean block variables

- PR #67, **feat(native): support scoped Boolean block variables**, was squash-merged into `main`.
- Merge commit: `9e2408b9f0b73fe589f114286162432b0e96be3d`.
- GitHub Actions run **1652** completed with conclusion **success**. Python tests, CLI check, standalone native build and smoke tests, native IR compiler/verifier/executor tests, and native shared-language conformance all passed.
- Conditional blocks now accept Boolean `let` and `var` declarations, assignments to mutable bindings declared in the same block, and nested shadowing. Identifier lookup resolves the nearest visible binding. Block-local bindings are removed from the visible environment on block exit.
- Mutating an outer-scope variable from a conditional branch is explicitly rejected because the current IR source compiler does not yet implement branch value merging. Block-local names cannot leak into sibling branches or following code.
- Public IR v1 opcodes and function signatures are unchanged. The Python reference interpreter and standalone native source parser were not modified.

### Next engineering gate

1. Design and implement branch value merging for mutable outer-scope bindings (or define a documented restriction that is consistent with the source language).
2. Permit statements after a conditional only when the verifier and compiler can prove the required values are initialized on every incoming path.
3. Add negative tests for incomplete branch initialization and positive tests for values assigned on both branches.
4. Continue expanding native source compilation in small tested increments; do not claim complete native parity or Python independence.

### Evidence boundary

Run 1652 proves the configured workflow passed for PR #67. It does not establish full FLS 1.0 native conformance, self-hosting, or Python independence.


## Follow-up audit — 2026-12-21 (PR #68)

### Statements after conditional joins

- PR #68, **feat(native): allow statements after Boolean conditionals**, was squash-merged into `main`.
- Merge commit: `4abd88ca92d2a802937e69fcceb78f04253962e5`.
- GitHub Actions run **1663** completed with conclusion **success**. Python tests, CLI check, standalone native build and smoke tests, native IR compiler/verifier/executor tests, and native shared-language conformance passed.
- The typed Boolean source compiler now accepts ordinary top-level statements and additional conditionals after a completed branch join. Code after the join executes regardless of which branch was selected.
- Block-local names remain scoped to their block. Mutation of outer-scope bindings from inside a conditional remains rejected pending branch value merging.
- No IR opcode values or public compiler signatures changed.

### Next engineering gate

1. Specify branch value merging and how mutable outer bindings are represented across control-flow joins.
2. Add verifier/compiler tests for values initialized on both branches and rejected when initialized on only one path.
3. Only then enable conditional updates to outer variables and use of branch-produced values after the join.

### Evidence boundary

Run 1663 proves the configured workflow passed for PR #68. It does not prove full native source compilation, complete FLS 1.0 parity, self-hosting, or Python independence.


## Follow-up audit — 2026-12-21 (branch value-merging design)

### Decision and implementation boundary

- Recorded ADR-0036: branch-produced values will use a separately versioned IR v2 with explicit basic blocks, predecessor identities and typed block parameters.
- IR v1 remains unchanged. Its current all-predecessor definite-initialization intersection is correct for the existing instruction model and must not be weakened to make branch assignments appear to work.
- The current Boolean source compiler still rejects mutation of outer-scope bindings inside conditional blocks. This is intentional until the v2 verifier can prove each incoming value is defined on its corresponding predecessor edge.

### Next engineering gates

1. Add IR v2 block/terminator/value data structures while preserving all v1 public layouts and opcode values.
2. Test malformed blocks, invalid edges, duplicate/missing predecessor inputs, unreachable blocks and invalid terminators.
3. Implement edge-sensitive definite-definition and type verification for block parameters.
4. Implement typed execution and test both outcomes of simple and nested joins.
5. Only then lower branch assignments for mutable outer bindings and permit the resulting source variable after the join.

### Evidence boundary

This design record is not an implementation claim. No branch-value merging syntax is enabled by this change, and no new native test result is claimed.


## Follow-up implementation — native IR v2 structural foundation (2026-12-21)

- Added `native/ir_v2.h` as a separate public API with version 2 block, instruction, terminator, value and block-parameter structures. Existing `native/ir.h` and IR v1 layouts/opcodes were not changed.
- Added `native/ir_v2.c` structural verification for unique block IDs, valid branch/jump targets, valid terminators, entry block predecessor constraints, reachable blocks, unique SSA value definitions, referenced value existence, and exact one-per-predecessor block parameter inputs.
- Added `tests/native_ir_v2_test.c` with a valid two-way merge and negative cases for duplicate block IDs, unknown targets, missing predecessor inputs, duplicate predecessor inputs, unreachable blocks and invalid terminators.
- Added `make native-ir-v2-test` and a dedicated GitHub Actions step. GitHub Actions run **1694** completed with conclusion **success**.
- **Still not implemented:** `.fr` source lowering into IR v2 or enabling outer-scope mutation in the existing source compiler.


## Follow-up implementation — IR v2 edge-sensitive verifier (2026-12-21)

- Added `forever_ir_v2_verify`, retaining `forever_ir_v2_verify_structure` as the first independent validation pass.
- The full verifier computes block dominators and checks same-block instruction order plus cross-block dominance for all uses.
- Block-parameter incoming values are checked at the end of their named predecessor edge, with exact static type matching.
- Static types are checked for F64 arithmetic, F64 equality to BOOL, Boolean NOT, print operations, branch conditions and return terminators.
- Added tests for a valid merge, branch-input type mismatch, sibling-branch value leakage, and use-before-definition within a block.
- GitHub Actions run **1709** completed with conclusion **success**. IR v2 execution was implemented in the following increment; `.fr` source lowering remains unimplemented. IR v1 and its existing source restrictions remain unchanged.


## Follow-up implementation — native IR v2 execution (2026-12-21)

- Added `ForeverIRV2Value`, `ForeverIRV2PrintFn` and `forever_ir_v2_execute`.
- Execution always validates the program first, then follows block terminators and materializes each block parameter from the actual predecessor edge.
- Added F64 constants and arithmetic, F64 equality, Boolean constants and NOT, typed print callbacks, conditional branches, jumps and typed returns.
- Runtime errors cover division by zero, non-finite arithmetic, missing/failed print callbacks and exhausted step budgets. `max_steps` bounds loops by counting each instruction and terminator.
- Added execution tests for both outcomes of a two-way branch merge, print callback success/failure, division by zero and a bounded loop.
- GitHub Actions run **1722** completed with conclusion **success**. The native source compiler remains unchanged and still rejects mutation of outer-scope variables inside branches.


## Current native branch-merge status — 2026-12-21

- PR #69 (ADR-0036 design) merged as `83af8a370c47fdb08fd8fb506d64095f85426ebc`; its workflow passed.
- PR #70 (IR v2 structural API and verifier) merged as `fbe7b7628d732ee53592854f6c98aae4b829abb1`; run **1694** passed.
- PR #71 (edge-sensitive dominance and type verifier) merged as `9c06db8c9fd308f6291489de7cdd7d7b39f86370`; run **1709** passed.
- PR #72 (typed IR v2 executor) merged as `e98848c54bd2dd62a129a3ec274f2c722b5c4df5`; run **1722** passed.
- The low-level IR v2 can now validate and execute branch-produced merged values. The existing source compiler has not yet been migrated to emit IR v2; its outer-scope branch assignment restriction remains intentional.
- Next gate: implement and test source lowering for mutable outer-scope assignments, including nested branches and unchanged-value fall-through paths, before removing that restriction.


## Follow-up implementation — IR v2 comparison and Boolean operators (PR #73)

- Added stable additive IR v2 opcodes for numeric inequality and ordering comparisons (`!=`, `<`, `<=`, `>`, `>=`) plus Boolean AND/OR. Existing opcode values and all IR v1 interfaces remain unchanged.
- Extended structural operand validation, global SSA definition checks, dominance/availability checks, and static typing. Comparisons consume F64 and produce BOOL; AND/OR consume and produce BOOL.
- Extended the typed executor with the new comparisons and Boolean operations.
- Added regression tests for all six numeric comparison operators and Boolean AND/OR execution.
- PR #73 merged as `6fe31019187716935f8adde255ce585791d8dd50`; GitHub Actions run **1738** completed with conclusion **success**. Python tests, CLI check, standalone native build and smoke tests, native IR tests, and shared-language conformance all passed.
- This closes an IR v2 expression-capability gap before source lowering. It does not enable outer-scope branch assignments in `.fr`; the source compiler still requires a separate CFG/SSA lowering migration.


## PR #73 completion — IR v2 expression operations

- PR #73 merged: `https://github.com/Hemanth-DP18/forever-language/pull/73`.
- Merge commit: `6fe31019187716935f8adde255ce585791d8dd50`.
- GitHub Actions run **1738** completed with conclusion **success**. All configured workflow steps passed, including native IR v2 tests.
- IR v2 now has full numeric comparison operators and Boolean AND/OR alongside NOT, with matching static verification and execution.
- Next: introduce a source-level CFG/SSA lowering layer that maps `.fr` variables to current SSA values and emits block parameters at joins. Preserve IR v1 and keep branch mutation rejected until the new source API has full nested/multiple-variable/fall-through tests.


## Native IR v2 source-expression lowering (PR in progress)

- Added `forever_ir_v2_compile_expression`, a source-facing entry point that reuses the existing numeric and Boolean expression parsers and translates their typed IR v1 instructions into IR v2.
- Numeric arithmetic and Boolean expressions (comparisons, NOT, AND and OR) lower to a single-block IR v2 program with a typed return terminator.
- Added tests that verify and execute arithmetic, nested Boolean/comparison expressions, malformed source and insufficient output capacity.
- Updated the native Makefile target so the IR v2 test executable links the v1 parser, v2 verifier/executor and new lowering module.
- Scope is intentionally limited to expressions. Statements, variable environments and conditional CFG/SSA lowering are still outstanding; outer-scope branch mutation remains rejected in the existing source compiler.
- CI result is pending until the PR workflow completes.


## PR #74 completion — first source-to-IR-v2 lowering API

- PR #74 merged: `https://github.com/Hemanth-DP18/forever-language/pull/74`.
- Merge commit: `7bd1ea62b455cac01497bd1c82aad66793cf1643`.
- GitHub Actions run **1751** completed with conclusion **success** for the final PR head. Python tests, CLI check, standalone native build/smoke tests, native IR tests, IR v2 source-lowering tests, and shared-language conformance all passed.
- Added `forever_ir_v2_compile_expression`: it reuses the existing numeric and Boolean expression parsers, translates typed expression instructions to IR v2, and emits a one-block program with a typed return.
- Verified arithmetic, numeric comparisons, Boolean NOT/AND/OR, malformed input, and insufficient buffer handling.
- This is expression lowering only. It does not yet compile declarations, variables, assignments, print statements or `if/else`; the existing `.fr` source compiler still rejects outer-scope mutation inside conditionals. The next gate is source statement/CFG lowering with block-parameter merges, including nested branches, multiple variables and unchanged-value paths.


## IR v2 typed binding-aware expression lowering (Stage A)

- Added `ForeverIRV2SourceBinding` and `forever_ir_v2_compile_f64_expression_with_bindings` as an additive source-lowering fragment API.
- The bounded parser resolves previously-defined F64 SSA values by source identifier and lowers numeric literals, unary signs, parentheses, and arithmetic with the existing precedence rules.
- The API emits expression instructions only, allowing a later statement compiler to append them to a current block. Binding IDs must predate newly emitted IDs; the caller remains responsible for CFG availability and verification.
- Tests execute the exact generated instruction fragment in an IR v2 program and cover unknown names, non-F64 bindings, and capacity exhaustion.
- This is Stage A's first numeric slice only. Boolean identifier expressions and complete declaration/assignment/print statements are not implemented by this increment.


## IR v2 Boolean binding-aware expression lowering

- Added `forever_ir_v2_compile_bool_expression_with_bindings` as a separate bounded fragment API for BOOL SSA bindings.
- Supports Boolean literals, identifiers, parentheses, logical NOT, AND and OR with explicit precedence. F64 names are allowed in the typed environment but rejected when used as Boolean operands.
- Tests assemble the fragment with pre-existing BOOL SSA values, verify and execute it, and cover unknown names, wrong operand types, duplicate names and capacity exhaustion.
- This remains expression-fragment support only; declarations, assignment statements, typed mixed numeric-comparison expressions and CFG source lowering are not implemented by this increment.


## IR v2 mixed typed binding-aware Boolean expressions

- Extended the bound Boolean expression compiler to parse numeric comparisons over F64 source bindings and arithmetic expressions on both sides of the comparison.
- Comparisons support `==`, `!=`, `<`, `<=`, `>` and `>=`; results compose with BOOL bindings, `!`, `&&` and `||`.
- The numeric fragment validator now accepts a mixed F64/BOOL binding environment while still rejecting a BOOL binding when referenced as a numeric operand.
- Added native tests assembling, verifying and executing a mixed expression, plus rejection tests for bare F64 truthiness and an incomplete comparison.
- **Validation:** GitHub Actions run 1803 completed successfully on the final PR head. The workflow passed Python tests, CLI checks, standalone native build/smoke tests, native IR v1 tests, native IR v2 tests, and shared-language conformance.
- **Still outstanding:** source-level declarations, assignments, print statements and CFG lowering into IR v2.


## IR v2 typed expression dispatch

- Added `forever_ir_v2_compile_typed_expression_with_bindings`, a single source-facing API that dispatches numeric and Boolean expressions against one mixed F64/BOOL SSA environment.
- The API reports the result type, supports Boolean comparisons over F64 bindings combined with BOOL identifiers, and copies generated instructions to caller storage only after a successful parse.
- Added execution/verifier tests for numeric and mixed Boolean expressions, plus a failure test confirming no partial output is published.
- Added the new implementation to the native IR v2 test build.
- **Validation:** GitHub Actions runs 50820765503 and 50820785481 completed successfully. Python tests, CLI checks, standalone native build/smoke tests, native IR v1 tests, native IR v2 tests, and shared-language conformance passed. This remains expression-fragment support; source declarations, assignments, print statements and CFG lowering are not yet implemented in IR v2.


## Native IR v2 straight-line statement lowering (in progress)

- Added `forever_ir_v2_compile_statements` as an additive source-facing compiler API for one-block programs.
- Supports F64/BOOL `let` and `var`, same-type reassignment of mutable `var`, and typed `print` statements. Supports newline/semicolon separators and `//` comments.
- Uses the typed binding-aware expression dispatcher and assigns new SSA values on each reassignment. Immutable reassignment, duplicate declarations, unknown names, type-changing assignments and unsupported control-flow syntax are rejected.
- Compilation uses private scratch storage and only publishes caller output after the entire source succeeds.
- Added positive execution tests for numeric and Boolean variables/prints and negative/atomicity tests.
- **Validation:** GitHub Actions run 50829487049 completed successfully. Python tests, CLI checks, standalone native build/smoke tests, native IR v1 compiler/verifier/executor tests, native IR v2 verifier/executor/source-lowering tests, and shared-language conformance all passed. This is a straight-line one-block subset only; it does not add branch lowering, loops, functions, strings, collections or general native FLS 1.0 compilation.
## Native IR v2 first conditional CFG source-lowering slice (in progress)

- Added `forever_ir_v2_compile_if_else_print`, a separate caller-owned-storage API that lowers one `if (condition) { ... } else { ... }` into four IR v2 blocks: condition, then, else and join.
- The initial supported branch-body subset is deliberately limited to one or more `print` statements per branch. Conditions and printed expressions use the existing typed expression compiler; the generated CFG is checked by the full IR v2 verifier before output is published.
- Added execution tests for true and false runtime paths, multiple prints, malformed/missing `else`, non-Boolean conditions, unsupported branch statements and insufficient block capacity.
- Existing straight-line `forever_ir_v2_compile_statements` remains unchanged.
- **Not implemented by this slice:** declarations or assignments inside branches, mutable outer-binding merges, block parameters, nested/sequential conditionals and `if` without `else`. These remain required follow-up work; this is not general conditional source compilation.
- **Validation:** PR #82 merged as `bf01485b3c149fa545041b715f77131c3f03af2c`; post-merge GitHub Actions run 50832147898 passed.



## Native IR v2 first branch-value merge (in progress)

- Added `forever_ir_v2_compile_if_else_merge_f64` as a separate caller-storage API.
- Supports one initialized outer mutable F64 variable, one Boolean if/else, one same-type assignment in each branch, and a final print of the merged variable.
- Emits a typed F64 block parameter with one incoming SSA value from each branch predecessor. The full IR v2 verifier checks the generated program before success.
- Added true/false execution tests, join-edge metadata assertions, and negative tests for type-changing assignment, non-Boolean condition and incorrect final print target.
- Existing statement and print-only conditional APIs remain unchanged.
- **Not implemented:** unchanged-value edges, multiple or Boolean variables, branch-local scopes, nested/sequential conditionals, if-without-else, and general statement integration.
- **Validation:** implementation and tests are committed to the feature branch; GitHub Actions has not yet validated this branch.


## Native IR v2 unchanged-value branch edge (merged and CI-validated)

- Extended the bounded one-variable F64 conditional merge compiler so either branch body may be empty.
- An empty branch forwards the pre-branch SSA value as that predecessor's incoming value to the typed join; the other branch may assign a new F64 value.
- Added true-path and false-path execution cases for the unchanged edge. Existing both-branches-assign cases remain in place.
- Scope remains one outer F64 variable, one if/else and a final print; multiple bindings, BOOL merges, nested/sequential conditionals and general statement integration are not included.
- **Validation:** PR #84 merged as b2a9f3403f67285970212e1f2597348b2db46809; PR workflow run 50835882180 passed all jobs, including Python tests, CLI checks, standalone native build/smoke tests, native IR tests and shared-language conformance.


## Follow-up implementation — shared built-in conformance increment (2026-12-22)

- Added 21 implementation-neutral reference fixtures for `type_of`, `length`, `append`, `pop`, numerical aggregation, vector/matrix helpers, regression/classification metrics, and JSON parsing/stringification.
- Increased `tests/conformance/core.json` from 46 to 67 cases.
- Added all 21 new fixture names to the explicit native deferral ledger. The native inventory remains exhaustive and disjoint; these tests are not represented as native-supported until the C11 runtime is verified against them.
- Changes are on `test/phase2-builtin-conformance`, based on the Phase 2 fuzz/property/benchmark branch. CI validation is pending; no test pass is claimed yet.

### Next gate

1. Run the full Python reference suite and native conformance inventory on this branch.
2. Correct any fixture expectation that does not match the executable FLS 1.0 reference behavior.
3. Promote only verified native-supported built-ins from deferred to supported, one behavior group at a time.
4. Continue expanding toward 200 meaningful fixtures, including import, class/inheritance/super/interface, recursion, and negative/boundary cases.


## Follow-up audit — 2026-12-22 (PR #94 and native built-in parity)

### CI evidence for shared fixture expansion

- PR #94's GitHub Actions push run **1980** for commit `07231b46496d339ebcd22c73f8a6df7df221baa8` completed with conclusion **success**.
- The shared conformance inventory contains 67 cases. The successful run validates the configured Python suite, native build/smoke checks, and the native runner's explicit inventory. It does not imply that every shared case runs natively.

### Native built-in parity increment

- Source inspection found C11 implementations for `type_of`, `sum`, `mean`, `dot`, `zeros`, `shape`, `transpose`, `matmul`, regression/classification metrics, and JSON parse/stringify.
- Promoted 17 corresponding shared fixtures into the native runner's supported set so CI now executes those exact fixtures against the C11 runtime.
- Kept four new collection-operation fixtures deferred: list/string/dictionary `length`, list `append`, list `pop`, and typed-list `append`. Native implementation was not found for these operations.
- Expected inventory after this change: 67 shared fixtures, 49 native-supported, 18 explicitly deferred. The change is not considered validated until its own CI run passes.

### Next gate

Implement native collection built-ins with matching reference semantics and error contracts, then add positive, negative, and boundary fixtures before promoting them. Preserve the Python reference runtime and do not claim full native parity or Python independence.


## Native collection built-ins — 2026-12-22

- Implemented native `length` for lists, dictionaries, and UTF-8 strings (counting Unicode code points).
- Implemented native `append` and `pop` with the Python reference runtime's argument and empty-list error contracts.
- Native `append` checks the element type for aliases of typed lists before mutating the shared list.
- Promoted the four collection built-in fixtures from deferred to native-supported. Expected inventory: 67 shared fixtures, 53 native-supported, 14 deferred.
- CI validation is pending for this change; no native parity claim is made until the workflow passes.


## Shared conformance expansion — 2026-12-22

- Added 12 fixtures for recursive base cases, nested function calls, object fields/methods, inheritance, parent-method dispatch, interfaces, try/catch continuation, nested-loop control flow, and typed-list append rejection.
- Increased the shared fixture inventory from 67 to 79 cases.
- Kept all 12 additions explicitly deferred for native execution pending C11 verification.
- Updated the Phase 2 parity ledger and roadmap. CI must validate the Python fixtures and native inventory before these additions are accepted.


## Native parity promotion — 2026-12-22

- Promoted four existing shared fixtures already covered by native-specific behavior checks: string indexing, negative indexing, out-of-range indexing, and unary `not` precedence/truth semantics.
- Expected inventory after CI correction: 79 shared fixtures, 56 native-supported, 23 explicitly deferred.
- Full CI on the new branch must pass before considering these promotions validated.


## CI correction — unary-not fixture — 2026-12-22

- The first native parity run passed Python tests, CLI, native runtime build/smoke, numeric IR, and IR v2 checks, but failed shared native conformance on `not-unary-precedence` because the parser rejects the unparenthesized `not` expression form.
- Reverted only that unsupported promotion. Native shared support is now 56 cases with 23 explicit deferrals; the three string-indexing promotions remain.
- Next implementation task: align native unary-not parsing with the language grammar and add focused regression coverage before promoting the fixture again.


## Native logical operator increment — 2026-12-22

- Implemented native `and` / `or` parsing and precedence: `or` < `and` < comparisons < arithmetic.
- Preserved reference operand-returning truthiness semantics in the native evaluator.
- Added `logical-and-or-precedence` to shared conformance and native supported inventory.
- Important remaining gap: native currently evaluates the right operand eagerly. Reference semantics short-circuit; side-effect/error parity is still deferred and must be implemented before claiming complete logical-operator parity.


## Native logical short-circuit increment — 2026-12-22

- Implemented parser-level RHS skipping for `and` and `or`, including nested expressions, grouping, calls, and index expressions.
- Added shared fixtures for false-left `and`, true-left `or`, and a required RHS division-by-zero error; promoted the logical precedence fixture to native-supported.
- Acceptance gate: full CI on this branch. This is not evidence of full native parity or self-hosting.


## Short-circuit side-effect verification — 2026-12-22

- Added shared function-call fixtures proving skipped RHS calls do not execute for false-left `and` or true-left `or`, while a required RHS call still executes.
- Promoted `logical-and-or-precedence` to the native supported inventory.
- Current shared inventory: 86 fixtures, 64 native-supported, 22 explicitly deferred. Full CI remains the acceptance gate.


## Native object-model design — 2026-12-22

- Audited the Python reference runtime's object, constructor, inheritance, interface, `this`, and `super` semantics against the native C runtime's current value and call-frame model.
- Added ADR-0050 defining managed object representation, GC tracing requirements, parser-owned class metadata, method call-frame rules, and staged implementation gates.
- This is a design milestone only. Native classes, objects, inheritance, and interfaces remain unimplemented until code and conformance tests land.


## Native managed-object heap foundation — 2026-12-22

- Added a distinct native object value and heap kind, with an instance structure containing a managed class-name string and managed dictionary-backed fields.
- Extended mark traversal so a reachable instance retains its class-name string, field dictionary, and all values reachable through that dictionary; the normal sweep path reclaims unreachable object, field-store, and class-name heap nodes.
- Added internal C APIs to allocate an instance and read/write named fields. This is a runtime-storage foundation only: class declarations, constructors, member syntax, methods, inheritance, and interfaces are not implemented.
- The native heap currently uses parser-rooted tracing; this change does not introduce a new collector or claim a full GC-lifetime proof. CI and focused lifetime tests remain required before this phase is considered complete.


## Native class descriptor registration — 2026-12-22

- Added parser-owned class metadata retaining class name, parent name, method names, parameter names, source token storage, and method-body spans.
- Native parser validates class declaration structure, duplicate class names, parent declaration order, duplicate method names, and duplicate method parameters.
- Added four shared conformance fixtures; the supported inventory is now 68 native fixtures with 22 explicit deferrals (90 total).
- This is declaration/metadata support only. Object construction, fields in source programs, method calls, inheritance dispatch, and interfaces are not implemented yet.
