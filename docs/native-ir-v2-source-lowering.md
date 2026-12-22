# Native IR v2 source statement and CFG lowering

## Status

Design checkpoint after the first single-expression lowering API (PR #74). This document is an implementation contract, not a claim that statement lowering is already available.

## Goal

Add a separate source-program compiler that lowers a bounded, typed subset of Forever statements into the existing IR v2 CFG. Keep IR v1 and `forever_ir_v2_compile_expression` unchanged. The new compiler must emit only programs accepted by `forever_ir_v2_verify` and executable by `forever_ir_v2_execute`.

## Public API shape

The first API should follow the existing caller-owned-storage convention:

- Input: source text and caller-provided bounded arrays for blocks, block parameters, instructions, and incoming-edge records.
- Output: a `ForeverIRV2Program` view over those arrays.
- Error: source byte offset plus a stable diagnostic message.
- No hidden global state and no ownership transfer.
- On failure, clear the output program and never return pointers to partially initialized storage.

Exact capacities should be explicit arguments (or one documented storage descriptor). Capacity arithmetic must be overflow-checked before writing.

## Source subset, in implementation order

1. Top-level `let` and `var` declarations initialized by F64 or BOOL expressions.
2. Assignment to a visible mutable `var`; reject assignment to `let`, unknown names, and type changes.
3. `print expression` for F64 and BOOL values.
4. `if (condition) { ... } else { ... }` with statement blocks.
5. Statements following a completed conditional join and sequential conditionals.
6. Nested conditionals.
7. A conditional without `else`, where the false edge carries the pre-branch value for every merged outer variable.

Do not enable an item merely because parsing succeeds; it must verify, execute on both paths, and have negative tests.

## Lowering invariants

- Every source binding has a stable symbol identity, static IR v2 type, mutability flag, and lexical scope depth.
- The source environment maps each visible symbol to its current SSA value ID.
- Expressions resolve names against the current environment and emit fresh SSA definitions. Existing expression parsing may be reused only after it is extended to resolve typed identifiers; the current expression API itself remains literal-only.
- Entering a branch snapshots the visible environment. Compile each branch from an independent copy.
- A branch assignment creates a new SSA value; it never mutates an earlier IR value.
- At a join, compare the outgoing environments for symbols visible before the conditional. If a mutable binding has a changed value on either edge, create one typed block parameter and one incoming record per predecessor. If an edge did not assign the binding, pass the incoming pre-branch SSA value on that edge.
- If both edges carry the same SSA value, the join may retain that value without a redundant block parameter.
- Branch-local symbols are removed when leaving the branch and cannot appear in sibling or parent environments.
- Nested conditionals use the same algorithm recursively. The output of an inner join becomes an ordinary current SSA value for the enclosing branch.
- For a conditional without `else`, the false predecessor is the condition block's fall-through edge and supplies the old value.
- Do not synthesize an implicit value for an uninitialized binding. Definite initialization remains enforced by the IR v2 verifier.
- Every block parameter has exactly one incoming entry for each predecessor, and predecessor IDs must match actual CFG edges.
- All generated IDs are unique and bounded by the output capacity.

## Parser and expression architecture

Use a small source cursor with byte offsets, whitespace/comment skipping, identifier parsing, keyword boundary checks, and balanced block parsing. Keep statement parsing separate from expression parsing.

The expression lowering layer should accept a read-only symbol environment and emit into the current block. It must support typed identifier references while preserving existing operator precedence and type rules. Avoid textual substitution: it can change precedence and create identifier-collision bugs.

The statement compiler should use a bounded internal builder for blocks, instructions, parameters, and incoming edges. Build mutable internal records first, then publish stable pointers into caller-owned arrays only after successful lowering and verification.

## Required tests

### Positive execution cases

- Both branches assign one outer `var`; print the merged value.
- True and false runtime paths produce their expected distinct values.
- Only one branch assigns; the other edge carries the original value.
- One branch assigns a variable while the other assigns a different variable.
- Multiple outer variables are merged independently.
- Nested if/else joins inside an outer branch.
- Sequential conditionals after a join.
- Conditional without else preserves the original value on the false path.
- Branch-local declarations and shadowing remain scoped.
- F64 and BOOL variables retain their declared types.

### Negative cases

- Assignment to `let`.
- Assignment to an unknown or out-of-scope name.
- Assignment that changes F64 to BOOL or BOOL to F64.
- Reading an uninitialized variable.
- Duplicate declarations in the same scope.
- Missing required braces or malformed condition.
- Capacity exhaustion and integer-overflow capacities.
- Invalid generated predecessor coverage must be caught before publishing output.

### Regression gates

- Existing IR v1 test target unchanged and passing.
- Existing IR v2 verifier/executor tests unchanged and passing.
- Existing native smoke tests and shared-language conformance unchanged and passing.
- Sanitizer-enabled native tests where the CI environment supports them.
- No source syntax is advertised as supported until the corresponding runtime test executes it.

## Delivery sequence

- **Stage A — typed symbol expressions:** add an internal environment-aware expression parser/lowerer, initially tested with declarations and prints in a single block.
- **Stage B — straight-line statements:** lower declarations, assignments, and print into one IR v2 block; validate mutability, type stability, scope, and capacity failures.
- **Stage C — one conditional join:** lower a single if/else and merge one or more outer mutable bindings with typed block parameters; include unchanged-value edges.
- **Stage D — nested and sequential CFG:** recursively lower nested and sequential conditionals, branch-local scopes, and if-without-else fall-through.
- **Stage E — integration:** expose the public bounded-storage API, document exact syntax, update the feature-parity matrix and conformance fixtures, and run the full workflow.

A stage is complete only when its implementation, tests, documentation, and CI evidence are all present. IR v2 source statement lowering is not complete at this design checkpoint.


## Implemented bounded branch-merge slice

The implementation branch adds `forever_ir_v2_compile_if_else_merge_f64` for one initialized outer `var` with an F64 value, one Boolean `if/else`, one assignment to that variable in each branch, and a final `print` of the variable.

- Each branch compiles its assignment expression against the pre-branch SSA binding.
- The join defines one F64 block parameter. Its incoming records identify the then and else predecessor blocks and the branch-produced SSA values.
- The generated four-block program is checked by `forever_ir_v2_verify`; tests execute both condition outcomes and inspect the join's incoming-edge metadata.
- The API requires caller-owned instruction, block, block-parameter and incoming-edge buffers.

This is only the first Stage C slice. It does not support unchanged-value edges, multiple or BOOL bindings, branch-local declarations, nested/sequential conditionals, an if without else, or integration with the ordinary multi-statement compiler. CI validation is pending.


## Unchanged-value edge extension

The bounded F64 merge compiler now permits an empty then or else body. The empty predecessor supplies the pre-conditional SSA value to the join parameter, while the assigning predecessor supplies its newly computed value. Both runtime paths are covered by native execution tests. PR #84 merged as b2a9f3403f67285970212e1f2597348b2db46809; GitHub Actions run 50835882180 passed. Multiple bindings, BOOL joins, nested/sequential control flow, branch-local declarations and ordinary statement-compiler integration remain unsupported.


## Atomic publication for the bounded F64 merge API

The public `forever_ir_v2_compile_if_else_merge_f64` entry point now compiles into private
caller-capacity-sized scratch arrays. It publishes instructions, blocks, the join parameter,
and incoming-edge records only after parsing, lowering, and `forever_ir_v2_verify` succeed.
On failure, the output program and block array are cleared (preserving the API's established
failure behavior), while instruction, parameter, and incoming-edge buffers are left untouched.
Capacity multiplication is checked before clearing or allocating caller-sized arrays.

This is an output-safety improvement to the existing one-F64 feature, not the multi-binding
implementation planned in ADR-0049.


## Initial multiple-binding conditional implementation (CI pending)

The additive `forever_ir_v2_compile_if_else_merge_bindings` API has been added on a feature branch. Its deliberately bounded source subset accepts one or more initialized mutable `var` declarations with inferred F64/BOOL types, one top-level Boolean `if/else`, same-type assignments to declared bindings in each branch, including repeated assignments that read the latest value produced earlier in that branch, and exactly one final print per declared binding.

- Each branch maintains its own SSA environment. An assignment updates that environment, so later expressions can depend on earlier assignments in the same branch; repeated assignments to one variable are supported.
- An unassigned branch carries the original SSA value into that binding's join parameter.
- Each binding receives a typed block parameter with one incoming value from each branch predecessor.
- The compiler verifies the complete four-block IR v2 program before publishing caller-owned output. Scratch buffers preserve atomic failure behavior.
- Nested/sequential conditionals, branch-local declarations, and integration with the general statement compiler remain out of scope.

Native execution tests cover mixed F64/BOOL joins, true and false paths, unchanged values, type mismatch rejection, and insufficient incoming-edge capacity. GitHub Actions run 51108184621 passed the complete workflow for head commit 58fd97d4c05cafbccfe88b65ef0f93d2ad7f043e. The dedicated multi-binding test executable reported success, along with Python tests, CLI checks, native runtime build/smoke tests, native IR v1/v2 tests, and shared-language conformance. This validates only the bounded subset described here.


### Follow-up test hardening

The final print instructions now preserve the order written in the source, including mixed BOOL/F64 print order. Atomic failure tests also cover insufficient instruction, block, join-parameter, and incoming-edge capacities. GitHub Actions run 51108612989 passed for commit 96cbbf7422c9eeb783667ce745704207d849774c.
