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


## Native IR v2 merge publication hardening

- Added a private-scratch wrapper around the existing one-F64 conditional merge compiler.
- The public API now publishes caller-owned instruction, block, parameter and incoming-edge data only after full IR v2 verification succeeds. Failure keeps instruction/parameter/incoming buffers unchanged and clears the output program/blocks as before.
- Added a regression test that seeds caller buffers with sentinels, forces a type error, and checks that no partial instruction/parameter/edge output escapes.
- Capacity multiplication is checked before caller-sized block clearing and scratch allocation.
- **Validation:** GitHub Actions run `51102498516` passed the complete workflow: Python unit tests, CLI version check, standalone native build and smoke tests, native IR v1 tests, all native IR v2 tests (including the new atomic-failure regression), and native shared-language conformance. Local C execution was unavailable in this environment, so CI is the execution evidence. This does not implement multiple bindings or BOOL joins.


## IR v2 merge compiler capacity-failure atomicity test

- Extended the sentinel-buffer regression test to force instruction-capacity exhaustion in addition to a type error.
- The test asserts that caller instruction, block-parameter and incoming-edge buffers remain unchanged, while the output program and block descriptors are cleared.
- This verifies the public wrapper's transactional publication contract for both semantic and resource-capacity failures.
- Validation is pending on the updated PR head; no multi-binding or BOOL-join implementation is claimed.


## IR v2 merge compiler full storage-capacity regression coverage

- Extended the atomic-publication regression test to cover all caller-provided storage classes: fewer than four block descriptors, zero join-parameter slots, and fewer than two incoming-edge slots.
- Each case starts with sentinel-filled instruction, parameter and incoming-edge buffers. It confirms compilation fails without modifying those buffers, clears the output program, and clears the caller-provided block descriptors.
- Together with the earlier instruction-capacity case and semantic type-error case, the merge API now has failure-atomicity tests for each bounded output resource.
- **Validation:** CI for the updated PR head is pending. No multiple-binding or BOOL-join implementation is claimed.


## Initial IR v2 multi-binding join implementation (2026-12-22)

- Added the additive `forever_ir_v2_compile_if_else_merge_bindings` API and a new native compiler source file. The existing one-F64 API and IR opcode/layout definitions are unchanged.
- The initial bounded grammar supports multiple initialized mutable F64/BOOL variables, one top-level if/else, same-type branch assignments (one per variable per branch), unchanged-value edges, and final typed prints.
- Each variable is merged independently through its own typed join parameter with predecessor-specific incoming values. Compilation uses private scratch arrays and invokes the full IR v2 verifier before publishing output.
- Added native tests for mixed F64/BOOL joins, both condition outcomes, unchanged branch values, wrong-type assignments, and incoming-edge capacity failure atomicity. Added the new compiler and test to the native IR v2 Makefile target.
- **Validation:** GitHub Actions run `51108184621` passed for head commit `58fd97d4c05cafbccfe88b65ef0f93d2ad7f043e`. The workflow passed Python tests, CLI version checks, standalone native build and smoke tests, native IR v1/v2 tests (including the new multi-binding executable), and native shared-language conformance. The multi-binding test executable printed `native IR v2 multi-binding merge tests passed`. This validates only the bounded subset above. This first slice does not support nested/sequential conditionals, branch-local declarations, branch assignments that depend on another branch's newly assigned value, or general native FLS 1.0 compilation.


### Multi-binding merge follow-up — 2026-12-22

- Preserved source order for final typed print statements and added a regression where BOOL is printed before F64.
- Added failure-atomicity tests for insufficient instruction, block, join-parameter, and incoming-edge capacities. Caller data buffers remain unchanged on these failures.
- **Validation:** GitHub Actions run `51108612989` passed for commit `96cbbf7422c9eeb783667ce745704207d849774c`: Python tests, CLI checks, native runtime build/smoke tests, native IR v1/v2 tests (including the expanded multi-binding suite), and shared conformance all passed.
- The implementation remains a bounded single-if/else compiler slice; nested/sequential conditionals and general source compiler integration remain unfinished.


### Sequential branch-assignment support — 2026-12-22

- Updated the multi-binding conditional compiler to maintain an independent SSA environment for each branch. After an assignment, later expressions in that branch resolve the updated value rather than the pre-conditional value.
- Repeated assignments to the same outer variable are now supported within a branch; each new assignment receives a fresh SSA value, and the final value is used as that branch's incoming join edge.
- Added a native regression where `x` is updated twice and a BOOL assignment then compares against the updated `x`. Expected output is F64 `13` and BOOL `true`.
- **Validation:** CI has not yet run for this change. The previous successful run validates only the earlier single-assignment subset.


### Compiler-context branch merge integration — 2026-12-23

- Fixed branch-context merge to consider only bindings in the parent's active lexical scope chain. Append-only symbol records from scopes that have been popped remain available for stable IDs but are ignored by the current merge.
- Defined definite-initialization behavior: initialized on both branches receives an SSA join ID; uninitialized on both branches remains uninitialized; initialized on only one branch is rejected. Validation occurs before parent mutation.
- Added regression tests for exited scopes, active nested parent scopes, branch-local isolation, both-path uninitialized bindings, one-path initialization failures, and failure atomicity.
- Wired the context clone/assign/merge APIs into the bounded multi-binding IR v2 conditional compiler. Each branch now uses an independent context clone; branch assignments update that context; final joins are validated and published through the shared context merge API.
- Updated the Makefile so every native IR v2 target that links the multi-binding compiler also links the compiler-context implementation.
- Validation: GitHub Actions run 2195 passed on head 6e9a955560e3b79ede726739163c8f78d5051314. Python tests, CLI, standalone native build/smoke tests, native IR v1/v2 tests, compiler-context tests, and shared-language conformance passed. Native conformance reported 32 shared core cases, 29 native-specific cases, and 4 malformed UTF-8 cases.
- Remaining limits: The multi-binding source compiler is still a bounded single-conditional lowering slice. Nested/sequential conditionals, general branch-local declarations, and full source-to-IR v2 integration remain open.


### SSA join identifier validation — 2026-12-23

- Hardened compiler-context merging to reject join IDs that collide with any active branch binding value or duplicate another active join ID.
- Kept the operation failure-atomic: freshness and uniqueness checks run before any parent binding is changed.
- Added regressions for stale join IDs, duplicate join IDs, and unchanged parent state after both failures.
- Validation: GitHub Actions run 2204 passed on commit 5c66307b62bb78eb1672cdae1bdde1ee61b49019. The full workflow passed, including native IR v2 compiler-context/multi-binding tests and native shared-language conformance.
