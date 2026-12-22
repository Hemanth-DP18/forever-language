# Architecture decision records

This file records durable language and implementation decisions. New records are appended; accepted decisions are changed only by a later record that explicitly supersedes them.

## ADR-0001 — One language contract, multiple implementations

- **Status:** Accepted
- **Date:** 2026-12-20
- **Decision:** Forever has one implementation-neutral language contract. The Python interpreter is the reference implementation for existing 1.x behavior; the C11 runtime is a separate implementation that must pass shared conformance fixtures for every feature it claims to support.
- **Reason:** This preserves existing programs while allowing the native implementation to mature without pretending that its current subset is feature-equivalent.
- **Consequences:** Shared behavior belongs in `tests/conformance/core.json`. Implementation-specific tests may exist, but must be clearly labelled and cannot redefine language semantics.

## ADR-0002 — Preserve source compatibility within 1.x

- **Status:** Accepted
- **Date:** 2026-12-20
- **Decision:** Existing valid 1.x programs retain their meaning. New syntax and types are additive. A breaking semantic change requires a major language-version boundary and a migration note.
- **Reason:** Existing Forever examples, AI helpers, agents, modules, classes and interfaces must continue working while core completeness grows.
- **Consequences:** New features require regression tests for existing behavior and explicit compatibility notes.

## ADR-0003 — Core language remains independent of optional capabilities

- **Status:** Accepted
- **Date:** 2026-12-20
- **Decision:** AI/ML, agent integrations, networking and hardware are libraries or runtime capabilities built on the same core types, functions, errors and permission model. Hardware is optional and is not a language dialect or a dependency of the core.
- **Reason:** A single general-purpose language should not fork its syntax or semantics for a particular application domain.
- **Consequences:** Hardware is exposed through an ordinary optional module (planned import name: `hw`). AI and agent APIs must use ordinary language values and the common capability/permission boundary.

## ADR-0004 — Capability access is deny-by-default

- **Status:** Accepted
- **Date:** 2026-12-20
- **Decision:** File, network, process, host-tool, model-service and hardware effects require explicit host/runtime permission. A language program cannot grant itself additional authority.
- **Reason:** Reproducibility and safe embedding require the host to remain in control of external effects.
- **Consequences:** New standard-library functions that perform external effects must declare their capability requirement and have denial tests.

## ADR-0005 — Conformance fixtures define portable semantics

- **Status:** Accepted
- **Date:** 2026-12-20
- **Decision:** The shared JSON conformance suite is the portable executable contract. Each implementation must report which cases it supports and must not silently skip a claimed feature.
- **Reason:** The Python and C11 runtimes currently differ in coverage. One shared suite makes those differences visible and prevents accidental dialects.
- **Consequences:** Every core feature change adds positive and negative conformance cases. Native-only tests remain supplemental until equivalent support exists.

## ADR-0006 — Bootstrap only after a stable compiler contract

- **Status:** Accepted
- **Date:** 2026-12-20
- **Decision:** Self-hosting begins only after the grammar, type rules, module rules, diagnostics and conformance suite are stable enough to serve as a compiler contract. The first Forever compiler is built with the existing trusted implementation, then rebuilt and compared using itself.
- **Reason:** Attempting self-hosting before semantics and compiler interfaces stabilize would multiply compatibility and debugging risks.
- **Consequences:** Python remains a supported reference/bootstrap implementation until reproducible native and self-hosted bootstrap checks pass. Self-upgrade must remain reviewable, tested and rollback-capable.

## ADR-0007 — Foreach iteration and loop-control semantics

- **Status:** Accepted
- **Date:** 2026-12-20
- **Decision:** The portable foreach form is `for (item in iterable)`. It iterates lists in element order, strings by Unicode code point, and dictionaries by key insertion order. `break` exits the nearest enclosing loop; `continue` advances that loop. Both are runtime errors outside a loop.
- **Reason:** This is compatible with the Python reference interpreter's existing foreach behavior and gives native implementations deterministic iteration semantics.
- **Consequences:** Shared conformance fixtures cover list, Unicode string and dictionary iteration, plus break/continue and out-of-loop errors. The C11 runtime supports this foreach form; its separate three-part C-style for syntax remains Python-only until native parity is added.

## ADR-0008 — Literal match statement

- **Status:** Accepted
- **Date:** 2026-12-20
- **Decision:** Add a statement form `match selector { case literal { ... } default { ... } }`. Case labels are primitive literals (number, string, Boolean or null), optionally signed numeric literals. The selector is evaluated once; the first equal case executes; an optional unique default executes only when no case matches; there is no fallthrough. Numeric integer and floating values compare numerically, while Booleans remain distinct from numbers.
- **Reason:** This provides a predictable switch-like selection construct without introducing a premature general pattern-matching engine.
- **Compatibility:** The words `match`, `case` and `default` are contextual, not reserved identifiers. Existing variables and functions with these names remain valid.
- **Consequences:** Shared fixtures cover matching, default selection, negative numbers, duplicate defaults, non-literal case rejection and identifier compatibility. Future destructuring/type patterns require a separate design decision.

## ADR-0009 — C-style for-loop parity

- **Status:** Accepted
- **Date:** 2026-12-20
- **Decision:** The native runtime supports the existing three-part loop form `for (let i = initial; condition; i = next)`, including the existing `var` alias and initializer without a declaration keyword. The initializer runs once, the condition is checked before each iteration, and the increment runs after each normally completed or continued body; break skips the increment.
- **Reason:** This preserves the Python reference interpreter's established loop form and makes the requested for/foreach control flow portable.
- **Consequences:** Shared fixtures cover normal iteration, break and continue. The native runtime uses the same nearest-loop control mechanism as foreach and while.

## ADR-0010 — Read-only native heap introspection

- **Status:** Accepted
- **Date:** 2026-12-20
- **Decision:** The native runtime exposes `heap_stats()` as a read-only snapshot containing total managed objects, counts of strings/lists/dictionaries, and the automatic collection threshold. It does not trigger collection.
- **Reason:** Runtime memory behavior should be testable and observable before adding more complex memory-management controls.
- **Compatibility:** The function is additive and takes no arguments. The snapshot includes unreachable objects that have not yet been reclaimed at a safe point; the object count is captured before allocating the returned dictionary.
- **Consequences:** Native tests must cover object-kind counts and argument validation. Manual collection remains unavailable until all expression temporaries have a complete rooting discipline.

## ADR-0011 — Versioned register-based native IR

- **Status:** Accepted
- **Date:** 2026-12-20
- **Decision:** Introduce a versioned, linear, register-based native IR. Registers are single-assignment; the initial instruction set supports numeric constants, addition, print and return.
- **Reason:** A small explicit representation creates a stable boundary between parsing/type checking and future native backends without requiring a risky rewrite of the working interpreter.
- **Validation:** The verifier rejects unsupported versions/opcodes, invalid register indexes, use-before-definition, duplicate assignments, instructions after return and missing returns.
- **Compatibility:** The existing interpreter and `.fr` syntax are unchanged. IR v1 is an internal native compiler interface and is version-tagged.
- **Limitations:** No source compiler, control-flow graph, type system, serialization format or IR executor is claimed yet. Those require separate designs and tests.


## ADR-0012 — Execute verified native IR through a host callback

- **Status:** Accepted
- **Date:** 2026-12-20
- **Decision:** IR v1 gains a small interpreter that first verifies the complete program, then executes constants, floating-point addition, print and return in instruction order. Printing is delegated to a caller-provided callback; the executor does not own standard output or other host capabilities.
- **Reason:** Executable IR creates a testable semantic boundary before source lowering or machine-code generation. A callback keeps effects explicit and makes the executor embeddable.
- **Validation:** Tests cover arithmetic and return values, callback output, missing callbacks, callback failure, null result pointers and all verifier rejection cases.
- **Compatibility:** The .fr grammar and existing runtimes are unchanged. The IR version remains 1 because this adds execution semantics for already-defined opcodes without changing their representation.
- **Limitations:** No source-to-IR compiler, type checker, branches, calls, serialization or machine-code backend is provided.


## ADR-0013 — Lower a safe numeric source-expression subset into IR v1

- **Status:** Accepted
- **Date:** 2026-12-20
- **Decision:** Add a small source-expression compiler for finite numeric literals, unary plus/minus, parentheses and addition. Lowering emits constants, addition, subtraction (used for unary negation), and a terminal return. Caller-owned bounded storage prevents hidden allocation ownership.
- **Reason:** This creates a first real source-to-IR path while keeping the accepted grammar narrow enough to test and document precisely.
- **Validation:** Tests compile and execute nested arithmetic, verify generated IR, reject trailing unsupported tokens and reject insufficient output capacity.
- **Compatibility:** Existing .fr execution and grammar are unchanged; this API compiles a documented subset of valid Forever expressions only.
- **Limitations:** No variables, identifiers, multiplication, division, comparisons, statements, source spans, type checking or full-file compilation.


## ADR-0014 — Precedence-aware native numeric expressions

- **Status:** Accepted
- **Date:** 2026-12-20
- **Decision:** Extend native IR v1 with multiplication and division opcodes and expand the bounded source compiler to support `+`, `-`, `*`, `/`, unary signs and parentheses. Multiplication and division bind more tightly than addition and subtraction; operators at the same precedence level associate left-to-right.
- **Reason:** A useful numeric compiler must preserve ordinary arithmetic precedence rather than evaluate a flat sequence of operations.
- **Validation:** Compiler tests cover precedence, parentheses, left associativity, division by zero, and non-finite arithmetic results. The verifier continues to enforce register bounds, single assignment, definition-before-use and terminal return.
- **Compatibility:** Existing IR v1 opcodes and the `forever_ir_compile_additive_expression` C API remain valid. That API is retained as a backward-compatible wrapper around the expanded compiler; the new preferred API is `forever_ir_compile_numeric_expression`.
- **Limitations:** Identifiers, variables, function calls, comparisons, statements, type checking and full-file compilation remain unsupported by this compiler API.


## ADR-0015 — Finite constants are an IR invariant

- **Status:** Accepted
- **Date:** 2026-12-20
- **Decision:** The IR verifier rejects `CONST_F64` instructions whose immediate is NaN or positive/negative infinity. This applies to manually constructed IR as well as compiler output.
- **Reason:** The executor already rejects non-finite arithmetic results; allowing a non-finite constant to bypass that rule creates inconsistent numeric semantics.
- **Compatibility:** Valid finite IR v1 programs are unchanged. Invalid non-finite constants now fail verification before execution.
- **Validation:** Regression tests cover both infinity and NaN constants.


## ADR-0016 — Bound native IR expression parser nesting

- **Status:** Accepted
- **Date:** 2026-12-20
- **Decision:** The bounded numeric-expression compiler accepts at most 256 simultaneously nested parenthesized expressions. Deeper input is rejected with a specific diagnostic.
- **Reason:** Recursive-descent parsing must not allow untrusted source text to exhaust the C call stack.
- **Compatibility:** Ordinary expressions are unchanged. Only inputs exceeding the documented nesting limit are rejected.
- **Validation:** A regression test builds a 257-level expression and checks for the nesting-limit diagnostic.


## ADR-0017 — Compile numeric print expressions through explicit effects

- **Status:** Accepted
- **Date:** 2026-12-20
- **Decision:** Add a separate `forever_ir_compile_print_expression` API that lowers a numeric expression and appends `PRINT_F64` before the terminal return. The existing pure expression compiler remains unchanged.
- **Reason:** Source lowering should represent output as an explicit IR effect, while keeping host I/O under the executor's callback boundary.
- **Compatibility:** Existing compiler APIs and generated expression IR are unchanged. The new API requires a print callback at execution time.
- **Validation:** Tests cover compile, verify, execute, callback output, missing callback and insufficient output capacity.
- **Limitations:** This API compiles one numeric print expression, not a complete multi-statement source file.


## ADR-0018 — Bound IR register allocation by instruction count

- **Status:** Accepted
- **Date:** 2026-12-20
- **Decision:** The IR verifier rejects a program whose declared register count exceeds its instruction count before allocating verifier state or executor registers.
- **Reason:** Every valid register is single-assignment and therefore requires a defining instruction. A larger register declaration cannot describe a valid program and must not trigger an unnecessarily large allocation.
- **Compatibility:** All structurally valid IR v1 programs remain valid. Only impossible or malformed register declarations are rejected earlier.
- **Validation:** A regression test uses `UINT32_MAX` as the declared register count with a two-instruction stream and verifies deterministic rejection.


## ADR-0019 — Immutable locals in the first native source compiler

- **Status:** Accepted
- **Date:** 2026-12-20
- **Decision:** The first multi-statement IR v1 compiler supports `let name = expression;` and `print expression;`. A declared name resolves to the SSA register produced by its initializer and is visible only after its declaration. Reassignment is deliberately excluded from this first step.
- **Reason:** Immutable bindings map directly onto the existing single-assignment register model without changing IR v1 layout or opcode meanings. This provides real identifier resolution and multi-statement lowering while preserving the verifier contract.
- **Limits:** ASCII identifiers, 64 declarations, numeric expressions only, semicolon-terminated statements, no scopes or shadowing. This API is a documented subset, not a claim of full `.fr` compilation.
- **Validation:** Tests cover declarations, expression references, print effects, forward-reference rejection, duplicate names, missing terminators, empty programs and bounded output storage.


## ADR-0020 — Lower mutable locals through SSA register versions

- **Status:** Accepted
- **Date:** 2026-12-20
- **Decision:** Extend the bounded native source compiler with `var name = expression;` and `name = expression;`. Each reassignment updates the compiler's symbol-table mapping to a newly emitted single-assignment register. `let` remains immutable.
- **Reason:** This supports ordinary mutable source variables while preserving IR v1's single-assignment invariant and avoiding a mutable-slot opcode or IR ABI change.
- **Limits:** Numeric values only, function-wide flat symbol table, no shadowing or block scopes, and at most 64 declared names. Assignment to undeclared or immutable names is a compile error.
- **Validation:** Tests cover initialization, reassignment, reading the new value, immutable assignment rejection and unknown assignment rejection.


## ADR-0021 — Newline statement separators in the native source compiler

- **Status:** Accepted
- **Date:** 2026-12-20
- **Decision:** The bounded native numeric source compiler accepts semicolons, newlines, and end-of-file as statement terminators. It skips blank lines and `#` / `//` line comments between statements and after statements. Expressions remain single-line in this compiler subset.
- **Reason:** The language specification defines newline and semicolon statement separators. Requiring semicolons in the first native multi-statement compiler unnecessarily diverged from ordinary `.fr` source while providing no IR benefit.
- **Compatibility:** Existing semicolon-terminated programs and all existing compiler APIs retain their behavior. The compiler still accepts only numeric `let`, `var`, reassignment, and `print` statements; it does not claim full `.fr` compilation.
- **Validation:** Native IR tests cover newline-separated declarations, reassignment, printing, omitted final semicolon, blank lines, comments, and missing-separator rejection.


## ADR-0022 — Add a typed verification layer without changing IR v1

- **Status:** Accepted
- **Date:** 2026-12-20
- **Decision:** Introduce a separate typed-program wrapper containing the existing IR v1 program and a per-register type table. Add F64 and BOOL type identifiers and a verifier that first runs structural verification, then checks type-table completeness and opcode operand/result constraints.
- **Reason:** Future comparisons, conditions and typed values need a type-checking boundary. Replacing the existing IR instruction layout now would break the stable v1 API and provide no immediate execution benefit.
- **Compatibility:** Existing program structures, opcode values, verifier, compiler and executor behavior are unchanged. Current v1 operations remain F64-only; BOOL is reserved and cannot yet be produced or consumed by an opcode.
- **Validation:** Native IR tests cover valid numeric annotations, type mismatch, missing and incomplete type tables, unknown types, and unchanged legacy verification.


## ADR-0023 — Typed Boolean operations use a separate value executor

- **Status:** Accepted
- **Date:** 2026-12-20
- **Decision:** Extend IR v1 additively with Boolean constants, six F64 comparison operations, and Boolean print/return operations. Execute these operations only through a new typed executor using a tagged ForeverIRValue union. The original numeric executor and its public signature remain unchanged.
- **Reason:** Encoding Boolean results as numeric zero/one in the legacy double register array would erase type distinctions and make invalid mixed arithmetic possible. A tagged value array preserves real Boolean identity while allowing the stable numeric API to remain available.
- **Compatibility:** Existing numeric IR v1 opcode values, instruction layout, program layout, compiler APIs and executor behavior are unchanged. The structural verifier recognizes the additive typed opcodes; callers must use forever_ir_verify_typed and forever_ir_execute_typed for type checking and execution. The legacy executor intentionally rejects typed-only operations at execution.
- **Semantics:** Boolean immediates must be exactly 0 or 1. Comparisons consume two F64 registers and produce BOOL. Arithmetic consumes and produces F64. Print and return operations require the corresponding register type. Comparisons use C double comparison semantics; NaN cannot enter through valid finite constants or arithmetic because non-finite arithmetic results are rejected.
- **Validation:** Native tests cover all six comparisons, Boolean constants and returns, typed Boolean printing, incorrect result annotations, Boolean/numeric mixing, malformed Boolean constants, and unchanged numeric execution.


## ADR-0024 — Boolean logic remains typed in native IR

- **Status:** Accepted
- **Date:** 2026-12-20
- **Decision:** Add NOT_BOOL, AND_BOOL and OR_BOOL as additive IR v1 operations. All operands and results are BOOL registers, verified through the typed metadata table and executed using the tagged Boolean representation.
- **Reason:** Logical operations must preserve Boolean identity and reject accidental numeric truthiness. Keeping the operations in the typed executor avoids weakening the legacy numeric API.
- **Semantics:** NOT is unary; AND and OR are binary. The current linear IR evaluates both operands before AND/OR, so these operations do not promise short-circuit evaluation. Short-circuit behavior will be implemented with control-flow IR before it is exposed by source syntax.
- **Validation:** Native tests exercise all input combinations for AND/OR and both inputs for NOT, plus rejection of a numeric NOT operand.


## ADR-0025 — Start Boolean source lowering with a strict literal grammar

- **Status:** Accepted
- **Date:** 2026-12-20
- **Decision:** Add a separate Boolean-expression compiler API for true, false, grouping, unary !, && and ||. It returns a typed IR program and a caller-owned BOOL register table; it does not change the numeric compiler API or the existing multi-statement grammar.
- **Reason:** This creates a small end-to-end source-to-typed-IR path without treating numbers as Booleans or ambiguously mixing numeric and Boolean parentheses before a typed expression parser exists.
- **Semantics:** Precedence is ! > && > ||; binary operators are left-associative. Parentheses group Boolean expressions and nesting is capped at 256. Both logical operands are evaluated in the current linear IR; short-circuit behavior is not guaranteed.
- **Limitations:** This first source grammar has no identifiers, numeric comparisons or statement-level Boolean bindings. Those will be added only with explicit type checking and conformance coverage.
- **Validation:** Native IR tests cover literals, negation, precedence, grouping, associativity, malformed expressions, trailing tokens and rejection of numeric truthiness.


## ADR-0026 — Numeric comparisons compose with Boolean source expressions

- **Status:** Accepted
- **Date:** 2026-12-20
- **Decision:** Extend the dedicated Boolean expression compiler to accept numeric arithmetic expressions followed by one of the six typed numeric comparisons. Comparison results are BOOL registers; arithmetic temporaries remain F64 in the type table.
- **Reason:** This makes the existing numeric comparison opcodes reachable from source text without conflating numeric and Boolean values or changing the legacy numeric compiler API.
- **Grammar and precedence:** Numeric arithmetic uses the existing F64 expression grammar. Comparisons bind more tightly than && and ||; ! applies to a Boolean comparison or grouped Boolean expression. Boolean grouping uses parentheses. A numeric left operand starts with a digit, decimal point or unary sign; a parenthesized numeric expression wrapping the whole left operand is not yet accepted as a comparison primary.
- **Limitations:** Chained comparisons, Boolean identifiers, mixed typed variables and conditional statements remain unsupported. Logical operations are eager in linear IR and do not short-circuit.
- **Validation:** Native tests cover all six comparison operators, arithmetic precedence within comparisons, negated comparisons, comparison/logical composition, and rejection of numeric truthiness and missing comparisons.


## ADR-0027 — Disambiguate parenthesized numeric comparisons with bounded lookahead

- **Status:** Accepted
- **Date:** 2026-12-20
- **Decision:** When a Boolean primary begins with `(`, scan the balanced group and inspect the following token. If a comparison operator follows, parse the group as the left-hand numeric expression; otherwise parse it as a grouped Boolean expression.
- **Reason:** Numeric parentheses are part of ordinary arithmetic syntax and should work around the complete left operand, while Boolean grouping must remain unambiguous. Bounded lookahead avoids changing the IR or introducing numeric truthiness.
- **Compatibility:** Existing Boolean grouping, comparison precedence and public compiler APIs are unchanged. The scan is linear in the length of the current balanced group and does not recurse.
- **Validation:** Native tests cover a parenthesized arithmetic left operand, nested numeric parentheses, a false comparison, and nested Boolean grouping combined with a numeric comparison.


## ADR-0028 — Add a Boolean-only typed IR program compiler before branch IR

- **Status:** Accepted
- **Date:** 2026-12-20
- **Decision:** Add a separate typed Boolean statement compiler API supporting `let`, `var`, reassignment of mutable bindings, expression references, `print`, and a Boolean result. Keep the existing numeric program compiler and standalone Boolean expression API unchanged.
- **Reason:** This establishes typed local binding and statement semantics without pretending linear IR can execute conditional branches. It avoids introducing control-flow instructions before the verifier and executor can validate them correctly.
- **Compatibility:** Additive API only; existing IR v1 instructions and compiler entry points retain their behavior. Boolean variables resolve to immutable SSA register values; reassignment updates the source name's current register mapping.
- **Limitations:** This increment is Boolean-only. Numeric/Boolean mixed local variables and source-level `if/else` remain unsupported by this API. Conditional control flow requires a later CFG-aware IR design.


## ADR-0029 — Forward-only typed control flow with pre-branch register definitions

- **Status:** Accepted
- **Date:** 2026-12-20
- **Decision:** Add `BRANCH_FALSE_BOOL` and `JUMP` as additive typed IR v1 operations. Their target instruction index is stored as an exactly integral finite value in the existing immediate field. Targets must be strictly forward and within the instruction stream.
- **Reason:** Forward-only control flow supports conditional execution without introducing loops, block arguments or a new IR layout. Requiring all register definitions before the first control-flow instruction means every register use in either path is definitely initialized under the existing linear verifier model.
- **Semantics:** A false condition jumps to the target; a true condition continues. An unconditional jump transfers directly to its target. The typed executor interprets the instruction pointer accordingly.
- **Limitations:** Register definitions after the first branch/jump, backward edges, loops, phi nodes and source-level conditional compilation are not supported by this increment.
- **Validation:** Native tests exercise both branch paths, jump behavior, invalid targets and undefined conditions; existing numeric and typed IR tests remain in the same suite.



## ADR-0030 — First source-level Boolean if/else lowering

- **Status:** Accepted
- **Date:** 2026-12-20
- **Decision:** Extend the typed Boolean statement compiler with one final `if (condition) { print expression } else { print expression }` statement. Parse and emit pure expression calculations before the branch, then emit a conditional branch, true print, jump, false print and the existing Boolean return.
- **Reason:** This provides real source-level conditional effects while respecting the current forward-only IR v1 invariant that register definitions precede control flow. It avoids weakening definite-definition verification or introducing incomplete phi-node semantics.
- **Limitations:** Exactly one final conditional is supported; each block contains one print statement. Nested blocks, branch-local declarations/assignments, merged values and following statements are not supported. Both pure expressions are evaluated before branching; only the print is conditional.
- **Validation:** Source compiler tests cover both condition outcomes, missing else and rejected block declarations.


## ADR-0031 — Establish FLS 1.0 as the authoritative 1.x language contract

- **Status:** Accepted
- **Date:** 2026-12-20
- **Decision:** Publish `docs/FLS-1.0.md` as the authoritative implementation-neutral specification for the Forever 1.x language, audited against the repository's 1.31.0 baseline. The older `docs/language-spec-v1.md` is retained as a historical redirect. The FLS distinguishes reference-runtime behavior, native-subset behavior, host APIs, and deferred goals.
- **Reason:** The prior specification contained stale version claims and explicitly incomplete grammar notes. A single current contract is required before expanding compiler semantics or claiming portability.
- **Compatibility:** This documentation decision changes no source syntax, runtime behavior, serialized data, or compiler ABI. Existing 1.x programs and the Python/native implementation split remain unchanged.
- **Consequences:** Source-language changes must update FLS, relevant shared conformance fixtures, the feature-parity matrix, and an ADR when a durable design decision changes. The grammar still requires systematic parser/fixture validation before the conformance process can be considered complete.

## ADR-0032 — Native conditional branch chains

- **Status:** Accepted
- **Date:** 2026-12-20
- **Decision:** The native runtime supports ordered `elif` branches and the equivalent `else if` spelling in addition to `if/else`.
- **Reason:** Conditional chains are part of the existing Forever reference syntax and should not create an avoidable Python/native portability gap.
- **Semantics:** The initial condition and each reached `elif` condition are evaluated in order. The first truthy branch executes; later branches are skipped. The optional final `else` executes only when no earlier branch matched. Both spellings share the same block and error behavior.
- **Validation:** The native conformance runner executes the shared `multiple-elif-branches` fixture and native-specific tests for `else if` and first-match behavior.
- **Compatibility:** Additive native support; existing `.fr` programs and Python runtime behavior are unchanged.


## ADR-0033 — Nested Boolean conditional source lowering

- **Status:** Accepted
- **Date:** 2026-12-21
- **Decision:** Extend the typed Boolean IR source compiler to lower one final top-level `if/else` statement with recursively nested `if/else` blocks. Each block may contain multiple `print` statements and nested conditionals. Branch and jump targets are patched after each branch body is emitted.
- **Reason:** The forward-CFG verifier now supports branch-local register definitions and checks that every use is definitely initialized along every incoming path. This permits branch-local expression computation without evaluating expressions from untaken branches.
- **Limits:** Both branches are required. The top-level conditional must remain the final statement in this compiler subset. Conditional blocks are limited to 128 nested levels and support only `print` and nested `if/else`; block-local declarations/assignments, `elif`, and values merged out of branches are not supported. The general native runtime and Python reference runtime are unchanged by this IR compiler API increment.
- **Validation:** Native IR tests cover nested true/false paths, outer-branch skipping, missing else blocks, empty blocks, and rejection of unsupported declarations. GitHub Actions run **1640** passed the full configured workflow for PR #66.
- **Compatibility:** Additive source-to-IR compiler behavior; existing IR v1 opcodes and public compiler APIs remain unchanged.


## ADR-0034 — Lexical scope for Boolean conditional blocks

- **Status:** Accepted
- **Date:** 2026-12-21
- **Decision:** Track lexical scope depth for Boolean source bindings. Resolve identifiers from the most recently declared visible binding. Conditional blocks may declare `let` and `var` bindings and may reassign mutable bindings declared in that same block. A block restores the visible binding count when it exits, so its locals do not escape. Nested blocks may shadow outer names.
- **Reason:** Branch-local declarations and updates can be emitted safely into their branch without requiring a value merge at the control-flow join. Updating an outer variable from only one branch would require a merge/phi-like representation and is therefore rejected for now.
- **Limits:** Assignment to an outer-scope binding inside a conditional block is rejected. Block locals are unavailable in sibling branches and after the block. The bounded Boolean compiler still accepts one final top-level conditional and does not implement general branch result expressions.
- **Validation:** Native IR tests cover block-local immutable declarations, mutable local reassignment, shadowing, rejected outer-scope mutation, and rejected cross-branch local leakage. GitHub Actions run **1652** passed the configured full workflow for PR #67.
- **Compatibility:** Existing IR v1 opcodes and compiler function signatures are unchanged; the Python reference interpreter and standalone native source parser are untouched.


## ADR-0035 — Continue Boolean source programs after conditional joins

- **Status:** Accepted
- **Date:** 2026-12-21
- **Decision:** Remove the requirement that a top-level conditional be the final statement in the typed Boolean IR source compiler. Ordinary top-level declarations, assignments, print statements, and further conditionals may follow a completed `if/else` join.
- **Reason:** Both branches of the bounded conditional lowering converge at a forward join instruction. Subsequent instructions execute after either branch and can safely define new SSA registers. Existing outer bindings are unchanged by branch-local statements; conditional mutation of outer bindings remains rejected until a merge representation is designed.
- **Limits:** Block-local names do not escape their block. Branch-produced values are not merged, and outer-scope mutation inside branches remains unsupported.
- **Validation:** Tests cover print after a conditional, declarations and reassignment after a conditional, sequential top-level conditionals, and rejection of block-local leakage. GitHub Actions run **1663** passed the configured full workflow for PR #68.
- **Compatibility:** No IR v1 opcode values or public compiler signatures changed.


## ADR-0036 — Model branch value merging in a new native IR revision

- **Status:** Accepted
- **Date:** 2026-12-21
- **Decision:** Do not overload IR v1's linear instruction layout to represent branch-produced values. Introduce a separately versioned IR v2 control-flow model with explicit basic blocks, predecessor identities, typed block parameters (phi values), and validated terminator edges. Keep the existing IR v1 structures, opcode numbers, compiler APIs, verifier and executor behavior stable.
- **Reason:** IR v1 deliberately uses single-assignment registers and forward-only instruction indices. Its verifier currently computes definite initialization by intersecting register states at joins. That correctly rejects a register defined on only one incoming path, but it cannot safely express a value selected from distinct predecessor paths. Treating a branch condition as an ordinary select, or merely weakening the intersection check, would permit invalid cross-path reads and break nested-branch correctness.
- **Semantics:** A merged value is defined at a join block and has exactly one incoming value for each reachable predecessor. All incoming values must have the same static type. A mutable source binding remains immutable at the IR level: each branch assignment creates a new SSA value, and the join creates a new version for the source binding. `let` remains non-assignable. A conditional without an `else` cannot establish a new value unless the prior binding value is also supplied on the fall-through edge.
- **Required verifier rules:** Every block has a unique identity; every terminator has valid successors; each block parameter names exactly one value per predecessor; incoming values must be defined on that predecessor's path and have the declared type; unreachable blocks and malformed predecessor lists are rejected; every read must be definitely initialized; return terminators are final for their block. Nested joins must be validated compositionally.
- **Compatibility:** IR v1 remains supported without opcode or struct changes. IR v2 is additive and receives separate public structures and verification/execution entry points. No existing `.fr` program changes meaning.
- **Implementation gate:** First add v2 data structures and structural verifier tests; then edge-sensitive definite-definition and type verification; then executor semantics; then source lowering for outer-scope `var` updates. Do not enable the source syntax before all gates pass.
- **Validation:** Required cases include both branches assigning a value, one branch retaining the previous value, one-path-only initialization rejection, immutable assignment rejection, type mismatch rejection, nested joins, shadowing, and multiple independently merged variables.


## ADR-0037 — Add the IR v2 structural verifier as an isolated API

- **Status:** Implemented
- **Date:** 2026-12-21
- **Decision:** Add `native/ir_v2.h` and `native/ir_v2.c` as an additive, separate version-2 control-flow API. Keep IR v1's header, structures, opcodes, verifier and executor unchanged.
- **Scope:** Define blocks, block-local instructions, explicit terminators, globally unique SSA value IDs, typed block parameters and predecessor/value input pairs. The first verifier pass validates structure, unique block identities, target existence, entry constraints, reachability, definition uniqueness, reference existence and exactly one distinct incoming predecessor record per block parameter.
- **Non-goals:** This pass does not prove edge-sensitive dominance or value availability, does not check operand/type compatibility, does not execute v2 programs, and does not lower `.fr` source. These are separate gates and must not be implied by structural validity.
- **Validation:** Dedicated native tests cover a valid two-predecessor merge and malformed IDs, targets, predecessor inputs, reachability and terminators. The GitHub Actions run is the authoritative result.


## ADR-0038 — Verify IR v2 SSA availability at control-flow edges

- **Status:** Implemented
- **Date:** 2026-12-21
- **Decision:** Keep structural validation as a distinct first pass and add `forever_ir_v2_verify` for edge-sensitive availability and static type checks. A value is usable within its defining block only after its definition; across blocks, its definition must dominate the use block. A block parameter's incoming value is checked at the end of the exact predecessor named by that input.
- **Type rules:** F64 arithmetic consumes and produces F64; F64 equality consumes F64 and produces BOOL; Boolean NOT consumes and produces BOOL; print operations consume their declared type; branch conditions are BOOL; return terminator type must match its return kind; each block parameter input must match the parameter's declared type.
- **Reason:** Global definition existence alone is insufficient: it would allow a value produced on one branch to leak into a sibling branch. Dominance plus predecessor-edge checks prevent that error while retaining phi-style joins.
- **Compatibility:** IR v1 is unchanged. IR v2 remains additive; execution and source lowering are still gated separately.
- **Validation:** Regression cases cover a valid merge, input type mismatch, sibling-edge value leakage and same-block use-before-definition. GitHub Actions is the authoritative test result.


## ADR-0039 — Execute IR v2 with predecessor-selected block parameters

- **Status:** Implemented
- **Date:** 2026-12-21
- **Decision:** Add `forever_ir_v2_execute` as a separate interpreter for verified IR v2. On block entry, each block parameter is assigned from the incoming value associated with the predecessor block actually taken at runtime.
- **Operations:** F64 and BOOL constants, F64 arithmetic, F64 equality, Boolean NOT, typed print callback, jump, Boolean conditional branch, and typed return.
- **Safety:** Execution invokes the full verifier before running. Division by zero and non-finite arithmetic are rejected. A required nonzero `max_steps` budget counts instructions and terminators to bound loops. Host output remains callback-controlled.
- **Compatibility:** IR v1 APIs and behavior remain unchanged. This executor does not imply source compiler integration or full language parity.
- **Validation:** Tests exercise both branch outcomes through a merge, callback success and failure, division by zero and loop step exhaustion. GitHub Actions is the authoritative result.


## ADR-0040 — Reuse the reference expression parser for the first IR v2 lowering stage

- **Status:** Implemented
- **Date:** 2026-12-21
- **Decision:** Add a separate `forever_ir_v2_compile_expression` entry point that compiles numeric and Boolean expressions using the existing bounded IR v1 expression parsers, then translates the resulting typed expression instructions into IR v2 and emits a typed return terminator.
- **Scope:** Numeric arithmetic; Boolean literals; numeric comparisons; Boolean NOT, AND and OR; single-block output. Caller-owned instruction storage and block lifetime are explicit in the API.
- **Reason:** Reusing the established expression parser avoids introducing a second grammar or changing existing IR v1 compiler behavior while creating a tested source-to-IR-v2 boundary.
- **Non-goals:** This stage does not compile declarations, variable references, assignments, print statements, branches or block parameters. It does not enable outer-scope mutation in the existing .fr source compiler. Control-flow lowering remains a separate milestone.
- **Compatibility:** IR v1 APIs and behavior are unchanged. The new API is additive.
- **Validation:** Numeric precedence, Boolean comparison/logical expressions, verifier acceptance, execution results and invalid/capacity-limited input are covered by the native IR v2 test target.


## ADR-0041 — Lower numeric source expressions against an explicit SSA binding environment

- **Status:** Implemented
- **Date:** 2026-12-21
- **Decision:** Add a separate bounded IR v2 expression-fragment API that resolves F64 identifiers through an explicit caller-provided binding list. It emits fresh SSA instructions beginning at a caller-provided value ID and returns the resulting value ID and next unused ID.
- **Reason:** Statement lowering needs expression parsing to resolve source names without textual substitution or dependence on hidden mutable compiler state. An explicit environment makes symbol lookup, type checks, and SSA identity visible to the future statement builder.
- **Scope:** F64 literals, F64 bindings, unary plus/minus, parentheses, and +, -, *, /. Existing arithmetic precedence is retained. Only F64 bindings are accepted in this first slice.
- **Safety and ownership:** Caller owns all input and output storage. The API validates binding names, duplicate names, types, and prior value-ID bounds; it checks output capacity and value-ID exhaustion. It emits no terminator and does not claim to verify CFG availability by itself.
- **Compatibility:** Existing IR v1 APIs and the original IR v2 expression API are unchanged. The new API is additive.
- **Limitations:** Boolean binding expressions, declarations, assignment statements, printing statements, and source-level branches remain unsupported by this API.
- **Validation:** The native IR v2 test target executes the generated fragment and tests unknown names, wrong binding types, and insufficient capacity. Full GitHub Actions validation is tracked by the implementation PR.


## ADR-0042 — Add a BOOL binding-aware IR v2 expression fragment

- **Status:** Implemented
- **Date:** 2026-12-21
- **Decision:** Add `forever_ir_v2_compile_bool_expression_with_bindings` as an additive bounded fragment API. It resolves BOOL identifiers from a caller-provided typed SSA environment and emits fresh SSA instructions without a terminator.
- **Scope:** Boolean literals, BOOL identifiers, parentheses, logical NOT, AND and OR. AND binds more tightly than OR; unary NOT binds most tightly. The environment may contain F64 entries, but using one as a Boolean operand is a type error.
- **Reason:** Statement lowering needs both numeric and Boolean source names to resolve through explicit typed environments. A separate typed entry point keeps the existing F64 parser and API stable while providing a clear next increment.
- **Safety and compatibility:** Caller owns storage and remains responsible for assembling and verifying the full IR program. Existing IR v1 and IR v2 APIs are unchanged.
- **Limitations:** This API does not yet parse numeric comparisons with F64 identifiers inside Boolean expressions, compile declarations/assignments/print statements, or lower CFG source statements.
- **Validation:** Native tests assemble, verify and execute a generated Boolean fragment and reject unknown names, F64-as-BOOL operands, duplicate bindings and insufficient capacity.


## ADR-0043 — Compose numeric comparisons with bound Boolean expressions

- **Status:** Implemented and CI-validated
- **Date:** 2026-12-21
- **Decision:** Extend `forever_ir_v2_compile_bool_expression_with_bindings` so Boolean primaries may be typed numeric comparisons over F64 bindings and arithmetic expressions. The comparison emits a BOOL SSA value and composes with the existing BOOL logical grammar.
- **Operators:** `==`, `!=`, `<`, `<=`, `>`, `>=`; logical precedence remains NOT, comparison, AND, OR.
- **Compatibility:** The change is additive to the IR v2 source-fragment API. IR v1, existing IR v2 opcode values and the standalone numeric/Boolean expression APIs remain unchanged. Numeric expression environments may contain BOOL entries, but a BOOL identifier is rejected when used as an F64 operand.
- **Limits:** This is still expression-fragment lowering, not a declaration/assignment/print or statement-level CFG compiler. The caller must assemble and run the complete IR v2 verifier.
- **Validation:** Added a mixed-expression execute/verify test and negative tests for bare F64 truthiness and incomplete comparisons. GitHub Actions run 1803 passed on the final PR head.


## ADR-0044 — Provide one typed IR v2 expression-fragment entry point

- **Status:** Implemented and CI-validated
- **Date:** 2026-12-21
- **Decision:** Add `forever_ir_v2_compile_typed_expression_with_bindings` as a single dispatch API over the existing F64 and BOOL binding-aware parsers.
- **Reason:** A future statement compiler should resolve all visible names through one typed environment instead of having to guess expression type or duplicate parser selection logic.
- **Behavior:** The dispatcher accepts mixed F64/BOOL bindings, reports the expression result type, and copies generated instructions from private scratch storage only after one parser succeeds. A failed parser attempt cannot leak partial instructions into caller storage.
- **Compatibility:** Existing F64 and BOOL fragment APIs and IR v1/IR v2 layouts remain unchanged. The new API is additive.
- **Limits:** It compiles expressions only. It does not add declarations, assignments, print statements, source-level branches or block-parameter construction.
- **Validation:** Tests verify and execute numeric and mixed Boolean expressions and confirm that a failed compilation leaves caller storage unchanged. GitHub Actions runs 50820765503 and 50820785481 passed on the PR head, including the native IR v2 test target and shared-language conformance.


## ADR-0045 — Introduce a transactional straight-line IR v2 statement compiler

- **Status:** Implemented and CI-validated
- **Date:** 2026-12-21
- **Decision:** Add `forever_ir_v2_compile_statements` as an additive source compiler for a deliberately bounded one-block subset: F64/BOOL `let` and `var`, same-type mutable reassignment, and typed `print`.
- **Reason:** The typed expression-fragment API now provides mixed F64/BOOL parsing against SSA bindings. A straight-line statement layer is the smallest useful step toward source-to-IR v2 migration without prematurely exposing incomplete CFG lowering.
- **Semantics:** `let` is immutable; `var` may be reassigned only with its original static type. Declarations share one top-level scope; duplicate declarations and unknown assignments are errors. Each reassignment emits a new SSA value and updates the binding's current value ID.
- **Safety/compatibility:** The compiler emits into private scratch storage and publishes the block/program only after all statements succeed. Existing IR v1 APIs, source compiler behavior and opcode values are unchanged.
- **Limits:** No conditionals, loops, nested scopes, functions, strings or collections. The output is one block terminated by a typed return of the last statement expression. This API does not claim general source compilation.
- **Validation:** Native tests exercise numeric and Boolean declarations, reassignment, print callbacks, syntax/type errors, and failed-compilation output atomicity. GitHub Actions run 50829487049 passed on the final implementation head, including the native IR v2 statement tests and shared-language conformance.


## ADR-0046 — Add a bounded print-only IR v2 conditional CFG compiler

- **Status:** Implemented in a feature branch; CI pending
- **Date:** 2026-12-21
- **Decision:** Add `forever_ir_v2_compile_if_else_print` as a separate caller-owned-storage API for one `if (condition) { ... } else { ... }` source statement.
- **Lowering:** Emit four blocks (condition entry, then, else, join). The entry evaluates a BOOL condition and branches to the two effect blocks; each branch executes its print statements and jumps to the join. The join returns the condition value, which dominates both branch paths.
- **Scope:** Branch bodies currently accept print statements only. The compiler uses the typed expression dispatcher, assigns disjoint SSA IDs across branches, and runs the full IR v2 verifier before publishing the program.
- **Reason:** This establishes an executable source-to-CFG path without changing the existing straight-line statement API or pretending that mutable binding merges are solved.
- **Compatibility:** Additive API and source file; existing IR v1 and IR v2 APIs and opcode layouts are unchanged.
- **Limitations:** No declarations, assignments, outer-variable mutation, block parameters, nested/sequential conditionals, or missing-else form. Branch-value merging remains the next major compiler task.
- **Validation:** Added true/false execution and negative syntax/capacity tests. Final CI status is pending.



## ADR-0047 — Merge one outer F64 binding across an IR v2 conditional

- **Status:** Implemented in feature branch; CI pending
- **Date:** 2026-12-21
- **Decision:** Add the separate API `forever_ir_v2_compile_if_else_merge_f64` for one bounded source form: one initialized mutable F64 binding, one Boolean `if/else`, one assignment to that binding in each branch, and a final print of the merged binding.
- **Lowering:** The condition block branches to two assignment blocks. Each assignment emits a distinct SSA value. The join block defines one F64 block parameter with predecessor-specific incoming values, then prints and returns that merged value.
- **Ownership:** The caller supplies instruction, block, block-parameter and incoming-edge storage. The generated program is passed through the full IR v2 verifier before success is reported.
- **Reason:** This is the smallest executable source-level demonstration of phi-style mutable-value merging using the existing IR v2 verifier and executor.
- **Compatibility:** Additive API and source file; existing IR v1 and IR v2 APIs and existing source compiler behavior remain unchanged.
- **Limitations:** Only one outer F64 variable is supported; both branches must assign it; no BOOL variable merge, unchanged-value edge, multiple variables, branch-local declarations, nested/sequential conditionals, missing else, or general statement integration is claimed.
- **Validation:** Added true/false execution cases, predecessor-coverage assertions and negative tests. GitHub Actions is authoritative; branch validation is pending.


## ADR-0048 — Preserve an outer F64 value on an unchanged conditional edge

- **Status:** Implemented and CI-validated
- **Date:** 2026-12-21
- **Decision:** In the bounded forever_ir_v2_compile_if_else_merge_f64 source form, allow either branch body to be empty. For an empty branch, use the pre-conditional SSA value as that predecessor's incoming value for the existing typed F64 join parameter.
- **Reason:** A source conditional must preserve a mutable binding on a path that does not assign it. This is the smallest backward-compatible extension of the first branch-merge slice.
- **Compatibility:** The public function signature and IR layouts are unchanged. Existing source forms where both branches assign remain valid. The change is limited to the separate IR v2 merge compiler.
- **Limits:** Exactly one outer F64 variable, one if/else and a final print remain required. This does not add multiple variables, BOOL merging, nested/sequential control flow, branch-local declarations or integration with the ordinary statement compiler.
- **Validation:** Added execution tests for both choices of unchanged branch. PR #84 merged as b2a9f3403f67285970212e1f2597348b2db46809; GitHub Actions run 50835882180 passed the full workflow.


## ADR-0049 — Adopt Apache License 2.0

- **Status:** Accepted for the project
- **Date:** 2026-12-21
- **Decision:** License the Forever repository under the Apache License, Version 2.0. Add the complete license text as the root `LICENSE` file, declare the license file in package metadata, and link it from the README.
- **Reason:** Apache-2.0 is a permissive open-source license with an express contributor patent grant and clear redistribution conditions. It is a suitable default for a project intended for public use and contribution.
- **Scope note:** This decision applies to project material whose rights are controlled by the project owner. Third-party files and dependencies remain subject to their own licenses; contributors should not submit material they are not authorized to license.
- **Consequences:** The repository and built package metadata identify Apache-2.0. This is a licensing choice, not a claim that the software is production-ready or feature-complete.


## ADR-0050 — Define the native object model before class support

- **Status:** Partially implemented; native heap-storage foundation landed on `feat/native-object-heap-foundation`
- **Date:** 2026-12-22
- **Decision:** Native class support will use managed heap objects and parser-owned class metadata. It will preserve the FLS 1.0 reference semantics rather than introducing a native-only class dialect.
- **Reference semantics to preserve:**
  - A class declaration registers its name, optional parent, implemented interfaces, and method bodies.
  - Instances carry their concrete class identity and mutable named fields.
  - `new Class(arguments)` creates an instance and invokes the nearest inherited `init` method when present; arguments are rejected when no constructor exists.
  - Method lookup walks from the concrete class toward its parent. Overrides replace inherited lookup results.
  - Methods execute with `this` bound to the instance; `super.method(...)` begins lookup at the parent of the class that owns the currently executing method.
  - Interface conformance is checked when the class is declared, including method existence and parameter-count compatibility.
  - Invalid member targets, missing fields/methods, invalid constructor arity, duplicate type names, and unknown parent/interface names must produce language errors rather than host crashes.
- **Native representation:**
  - Add an object heap kind and a `V_OBJECT` value carrying an object pointer. The first implementation slice now provides a managed class-name string and dictionary-backed field store; class-descriptor references remain pending.
  - The GC traces the object’s class-name string and field dictionary, then traces every field value through the existing dictionary traversal. The initial C storage API supports allocation and named field reads/writes; language-level class descriptors and member syntax remain pending.
  - Parser-owned class descriptors store parent links and method token spans. Method bodies remain in the source token storage, matching the current named-function strategy; no per-call source copying is required.
  - Member access and method invocation are postfix operations. Parsing must support chained member access/calls and indexing according to FLS grammar.
  - Method calls use a bounded call frame that saves/restores token stream, variable scope, return state, and current method owner. A frame-local `this` and `super` binding must not leak after return or error.
- **Implementation sequence:**
  1. Add object heap tracing and object field storage with focused native-only memory/GC tests.
  2. Add class descriptor registration and duplicate/unknown-parent validation.
  3. Add `new`, constructor invocation, instance field reads/writes, and basic methods with `this`.
  4. Add inherited method lookup, overrides, and `super` dispatch.
  5. Add interface declaration and conformance checks.
  6. Promote behavior into shared fixtures only when the Python reference and native runtime pass the same fixture.
- **Safety and compatibility constraints:** Preserve existing `.fr` behavior and all existing Value layouts' meaning. Do not serialize live object instances as JSON unless the reference runtime explicitly defines that behavior. Do not use raw untracked allocations for object fields. Collection must retain objects reachable through variables, return values, temporary roots, lists, dictionaries, and other objects.
- **Why this sequence:** The C runtime now has a managed object value and field-storage foundation, but still lacks class metadata, member-expression parsing, and method call frames. Implementing inheritance before validating object tracing and basic dispatch would create avoidable GC and scope hazards.
- **Acceptance gates:** Each phase requires positive, negative, boundary, and GC-lifetime tests; Python/native shared fixtures where semantics overlap; an exact supported/deferred inventory; and a passing full CI run. This ADR is a design plan, not a claim that native classes or objects are implemented.
