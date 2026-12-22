# IR v2 recursive source CFG lowering plan

## Status

Design and implementation contract for Issue #106. This document does not claim that nested or sequential conditional source lowering is implemented.

The current multi-binding merge API is a bounded four-block compiler for one top-level `if/else`. It is intentionally separate from the straight-line statement compiler. The next increment must generalize the lowering architecture rather than add another special-case public API.

## Compatibility boundary

- Keep IR v1 structures, opcode values, compiler behavior, and public signatures unchanged.
- Keep existing IR v2 structures and opcode values stable. Add fields or opcodes only through an explicitly versioned design.
- Preserve the existing straight-line, print-only conditional, single-binding merge, and multi-binding merge APIs as compatibility entry points.
- Do not remove the existing source compiler's restrictions until the new compiler has equivalent positive, negative, execution, and failure-atomicity coverage.
- Do not claim full FLS 1.0 native parity or Python independence from this work.

## Proposed compiler architecture

Implement one internal source compiler with four layers:

1. **Lexer/cursor** — byte offsets, keyword boundaries, identifiers, comments, balanced parentheses/braces, and precise source spans. It must never treat braces inside strings as syntax once string expressions are supported.
2. **Statement parser** — produce a small internal statement representation for declarations, assignments, prints, and conditionals. Parsing and lowering errors remain distinct.
3. **Typed environment** — lexical scopes map names to stable symbol IDs; symbol records carry type, mutability, declaration span, and current SSA value. Branches receive independent environment snapshots.
4. **CFG builder** — append blocks, instructions, terminators, block parameters, and predecessor-specific incoming values into private growable/bounded scratch storage. Public caller buffers are populated only after complete verification.

Avoid implementing recursive control flow by repeatedly invoking the existing four-block merge APIs. That approach cannot correctly represent nested joins or preserve symbol identity across nested lexical scopes.

## Internal representation

The initial implementation may use private C structs; these are not public ABI:

- `SourceSpan { start, end }`
- `Symbol { id, name, type, mutable, scope_id, declaration_span }`
- `BindingState { symbol_id, current_value_id, initialized }`
- `Scope { parent_scope_id, symbol range }`
- `BasicBlockBuilder { id, instruction range, terminator, predecessor list }`
- `JoinInput { predecessor_block_id, value_id }`
- `CompileContext { scopes, symbols, current_environment, blocks, values, diagnostics }`

Use symbol IDs rather than array positions or names as the identity carried across scopes. Name lookup walks the current scope and then its parents. A declaration in the same scope that already contains that name is an error; a nested scope may shadow an outer name. Leaving a scope removes its symbols from the visible environment but does not invalidate SSA values already emitted in the CFG.

All allocations and capacity arithmetic must be checked. The builder must have deterministic limits and return a source diagnostic rather than wrap an integer or partially publish output.

## Lowering algorithm

### Straight-line statements

- Parse each statement and lower expressions against the current typed environment.
- A `let` creates an immutable symbol; a `var` creates a mutable symbol.
- Assignment resolves the nearest visible symbol, rejects immutable or type-changing assignments, and creates a fresh SSA value.
- A print emits a typed print instruction and does not change the environment.

### Conditional with an else branch

1. Lower the condition in the current block and require BOOL.
2. Terminate the current block with a conditional branch to then and else entry blocks.
3. Snapshot the pre-branch environment twice.
4. Recursively lower each branch in its own scope and environment. Each branch ends at its actual exit block; nested conditionals may create multiple exit blocks only if the builder tracks them explicitly.
5. For each symbol visible before the conditional:
   - If both paths carry the same SSA value, retain it without a join parameter.
   - If outgoing values differ, create one typed join parameter and one incoming value for every actual predecessor edge reaching the join.
   - If a path did not assign the symbol, use its pre-branch value on that path.
   - Reject a read if the symbol is not definitely initialized on every incoming path.
6. Make the join block current and replace each merged symbol's current SSA value with its join parameter ID.
7. Continue lowering following statements in the parent scope.

Do not assume there are exactly two incoming edges: nested conditionals may produce multiple predecessor blocks that converge at the enclosing join.

### Conditional without else

Treat the false path as an explicit fall-through predecessor carrying the pre-conditional environment. The true path is lowered recursively. Merge values using the same predecessor-based algorithm as an if/else.

### Sequential conditionals

After a join, the resulting environment is the input to the next statement. A later conditional must use the prior join parameter IDs, not stale pre-conditional IDs.

### Branch-local declarations

Create a child scope for each branch. A branch-local symbol is visible to statements later in that same branch, including nested blocks, but not to its sibling or after the conditional. Shadowing changes name lookup only; it does not mutate the shadowed outer symbol.

## Verifier and publication requirements

- Build all blocks and edge metadata in private storage.
- Validate every generated program with the existing full `forever_ir_v2_verify` before copying into caller-owned buffers.
- Check every block-parameter input against the exact predecessor set; nested CFG joins must not omit or invent predecessors.
- Keep output program empty on failure and leave caller instruction, block-parameter, and incoming-edge buffers unchanged.
- If the public API clears block descriptors on failure for safety, document that behavior and test it separately from data-buffer atomicity.
- Rebase internal pointers when copying scratch blocks/parameters into caller storage; never publish pointers into freed scratch allocations.

## Delivery slices and tests

1. **Compiler context and parser hardening:** source spans, scopes, symbol IDs, statement AST, diagnostics, overflow checks. No new syntax is advertised until execution tests exist.
2. **Recursive CFG builder:** lower a single conditional with ordinary statement bodies and correct joins; test both paths and multiple values.
3. **Sequential conditionals:** test a second conditional reading values produced by the first join.
4. **Nested conditionals:** test inner joins in then and else branches, including multiple predecessor edges and values used after the outer join.
5. **Scopes and shadowing:** test branch-local declarations, nested shadowing, sibling isolation, and out-of-scope errors.
6. **No-else form:** test true assignment and false unchanged-value paths.
7. **Integration:** expose one documented bounded-storage API, update feature parity and shared conformance, and run the complete CI workflow.

Every slice must include:
- Positive verifier and executor tests for all control-flow outcomes.
- Negative tests for malformed syntax, unknown/out-of-scope names, immutable assignment, type mismatch, and definite initialization.
- Capacity exhaustion and allocation/overflow handling tests.
- Failure-atomicity checks for all caller-owned data arrays.
- Existing IR v1/v2, native smoke, Python, CLI, and shared-conformance regression gates.

## Acceptance criteria

Issue #106 is complete only when the general compiler supports nested and sequential conditionals, lexical branch scopes, and if-without-else; generated CFGs pass the full verifier; execution tests cover every branch outcome; the public API is documented; feature-parity and shared conformance are updated; and CI passes on the final commit.

This plan is not evidence of implementation, native parity, self-hosting, or Python independence.
