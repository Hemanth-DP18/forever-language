# Native Forever runtime prototype

This directory contains a standalone C11 runtime prototype. It is intentionally a tested subset of Forever 1.x and does not yet claim full language conformance.

Current supported subset:
- UTF-8 source files with comments, newlines and semicolon separators;
- numeric, string, Boolean, null, list and dictionary values;
- recursive typed collection declarations such as `list<list<int>>` and `dict<string,list<int>>`; native typed dictionaries currently require string keys;
- variables, declaration and reassignment;
- arithmetic, numeric comparisons, unary logical `not` (with reference unary precedence), string concatenation and equality;
- `print`, `if/elif/else` (including `else if`), `while`, and `for (item in iterable)` over lists, UTF-8 strings (Unicode characters), and dictionaries (keys in insertion order); `break` and `continue` target the nearest active loop. C-style three-part `for (let i = 0; condition; i = i + 1)` loops with `let` or `var` initializers;
- `match value { case literal { ... } default { ... } }` with primitive literal cases, first-match selection, one optional default, and no fallthrough;
- named functions, positional parameters, return values, local variables and recursion;
- list literals, nested list values, printing and integer indexing;
- UTF-8 string indexing by Unicode character position, including negative indexes, with rejection of overlong encodings, surrogate code points, truncated sequences and values above U+10FFFF;
- dictionary literals with string keys, nested dictionaries, keyed indexing, and `dict()`, `dict_set`, `dict_get`, `dict_has` and `dict_keys`;
- project-contained `read_text`, `write_text` and `file_exists` operations;
- `try/catch` runtime and parser error handling;
- `load_csv(path, has_header=true)` with quoted fields, escaped quotes, optional headers, and row-width validation;
- `mse`, `accuracy`, `precision`, `recall` and `f1_score` evaluation metrics, including custom positive labels;
- `json_parse(text)` and `json_stringify(value)` for strict JSON parsing and encoding of nested native values, including escaped strings, UTF-8 validation, duplicate-key rejection, and a 64-level nesting limit;
- `save_model(path, value)` and `load_model(path)` for project-contained JSON model persistence;
- `nn_predict(model, input)` and `nn_predict_many(model, rows)` for native inference with persisted `dense_nn` models, including tanh, ReLU and sigmoid hidden activations and linear or softmax outputs; `nn_classify` and `nn_classify_many` for softmax class-index predictions; `nn_evaluate(model, features, targets)` for regression sample/output counts and MSE, MAE and RMSE; `nn_classification_evaluate(model, features, targets)` for softmax classification accuracy, cross-entropy, confusion matrix, per-class precision/recall/F1 and macro averages; `nn_train(model, features, targets, epochs, learning_rate)` for deterministic full-batch gradient descent on one-hidden-layer dense networks with tanh, ReLU or sigmoid hidden activation and linear outputs; it returns a copied model with updated weights, biases and loss history, leaving the input model unchanged; smoke tests cover probability output, normalized softmax results, batch class predictions, regression and classification evaluation metrics, invalid target dimensions, and legacy version-0 model loading;
- `heap_stats()` reports the current managed-heap object count, counts by strings/lists/dictionaries, and the collection threshold. It is a snapshot of currently allocated objects, including unreachable objects awaiting the next safe-point collection; the object count is captured before allocating the returned statistics dictionary;
- `type_of`, `sum`, `mean`, `dot`, `zeros`, `shape`, `transpose`, `matmul`, `linear_fit` and `predict` numeric/model built-ins;
- a native command-line executable that runs supported `.fr` files without Python; a tracing object heap for strings, lists and dictionaries, with threshold-triggered mark-and-sweep collection after complete outermost statements and between top-level loop iterations. The collector traces variables, the active return value, and explicitly rooted active control-flow conditions, recursively follows nested collection values, and conservatively skips a collection cycle if its graph exceeds the marking-depth guard. Collection is deferred while a function call is active or when the temporary-root stack is full. Non-object runtime allocations remain in a tracked process-lifetime arena and are released at shutdown.

Not yet supported: multi-hidden-layer native training, softmax classifier training, mini-batch/Adam optimizers, agent APIs, and the host embedding API. Native imports are currently limited to local `.fr` modules under the project root. Unsupported syntax returns an error instead of being silently ignored.

For dictionaries marked with `kind: "dense_nn"`, native `save_model` writes `model_format_version: 1`. `load_model` treats a missing version as legacy version 0 and rejects invalid or newer unsupported versions. The native runtime supports `nn_predict(model, input)` for validated dense-network inference. It checks model version, architecture, activation names, parameter shapes, finite numeric values and input dimensions. Native `nn_train` currently supports one hidden layer, full-batch gradient descent, and linear outputs. Multi-hidden-layer training, softmax classifier training, mini-batch/Adam optimizers and early stopping are not yet implemented natively.


The native tracing heap is deliberately conservative: collection runs only at safe statement boundaries, never in the middle of expression evaluation or a function call. Use `heap_stats()` to inspect object counts before and after allocation-heavy workloads; it does not force collection and should not be interpreted as a count of only reachable objects. This avoids reclaiming values temporarily held in C locals. Long-running loop bodies and a single large expression can therefore retain temporary objects until the enclosing outermost statement completes. The collector is an initial runtime foundation, not a compacting collector or a substitute for a future explicit rooting API for embedders.

Build and run:

```sh
cc -std=c11 -Wall -Wextra -Werror -O2 native/forever.c -lm -o forever-native
./forever-native examples/native_smoke.fr
```

The Python interpreter remains the complete reference implementation for now. Selected shared core cases are checked by `python tests/native_conformance.py ./build/forever-native` in CI. The selection is explicit: unsupported fixtures are not silently treated as passing. Native support will expand in small tested increments against `tests/conformance/core.json`. Do not use this prototype as a replacement for the full runtime yet.


## Native intermediate representation (IR) v1

The first compiler-foundation component is a small, versioned, register-based IR in `ir.h` / `ir.c`. Registers are single-assignment and instructions execute in order. The v1 numeric instruction set is:

- `CONST_F64`: define a register from a floating-point immediate.
- `ADD_F64`: define a register as the sum of two previously defined registers.
- `SUB_F64`: define a register as the difference of two previously defined registers.
- `MUL_F64`: define a register as the product of two previously defined registers.
- `DIV_F64`: define a register as the quotient of two previously defined registers; division by zero is a runtime error.
- `PRINT_F64`: emit a previously defined register through the executor's host callback.
- `RETURN_F64`: return a previously defined register and terminate the program.

`forever_ir_compile_numeric_expression` lowers finite numeric literals, unary signs, parentheses, addition, subtraction, multiplication and division into caller-owned IR storage. `forever_ir_compile_print_expression` emits the same expression followed by `PRINT_F64`, so the computed value is sent through the executor's explicit host callback before return. It applies conventional precedence (`*` and `/` before `+` and `-`) and left associativity, and rejects parenthesis nesting deeper than 256 levels to bound parser stack use. Division by zero and non-finite arithmetic results are runtime errors. The earlier `forever_ir_compile_additive_expression` API remains as a compatibility wrapper. `forever_ir_verify` checks version compatibility, finite constant immediates, register bounds, register-count allocation bounds, definition-before-use, single assignment, known opcodes and terminal return placement. `forever_ir_execute` executes verified programs using a caller-supplied print callback and returns the final numeric value. The executor owns a temporary register array, does not mutate IR, and reports missing or failing callbacks. This remains a deliberately narrow IR: the source compiler intentionally accepts only the documented numeric statement subset. Branches, functions and full source type checking remain future work. Run its independent C tests with `make native-ir-test`.


### Bounded multi-statement source compiler

`forever_ir_compile_program` currently accepts a deliberately small numeric program grammar: `let name = expression`, `var name = expression`, `name = expression` reassignment of a previously declared `var`, and `print expression`. Statements may end with a semicolon or newline; the final statement may end at end of file. Blank lines and `#` / `//` line comments are accepted between statements and after a statement. Expressions are single-line. See [`examples/native_ir_multiline.fr`](../examples/native_ir_multiline.fr) for a runnable newline-separated example, also exercised by the native smoke test. A declared name can be referenced by later expressions. Names are ASCII identifiers, declaration order is enforced, duplicate declarations are rejected, and at most 64 variables are accepted. Mutable assignments create new single-assignment IR register versions; assigning to a `let` binding is rejected. The program returns the last evaluated expression value. This is an initial native source-to-IR milestone, not full `.fr` file compilation; blocks, branches, functions, strings and other types remain outside this API.


## Typed IR verification boundary

IR v1 keeps its existing instruction and program layouts. An optional
`ForeverIRTypedProgram` pairs an ordinary program with one type annotation
per register, and `forever_ir_verify_typed` checks the annotations after
ordinary structural verification. The type vocabulary is `F64` and `BOOL`. Additive opcodes include
`CONST_BOOL`, numeric comparisons (`EQ_F64`, `NE_F64`, `LT_F64`, `LE_F64`,
`GT_F64`, `GE_F64`), Boolean logic (`NOT_BOOL`, `AND_BOOL`, `OR_BOOL`), and Boolean print/return operations. Comparisons consume
F64 operands and produce an actual BOOL register. `forever_ir_verify_typed`
checks these relationships; `forever_ir_execute_typed` stores values in a
 tagged `ForeverIRValue` union and returns a typed result. Boolean constants
must be exactly 0 or 1. The original `forever_ir_verify` and
`forever_ir_execute` interfaces remain available for the original numeric
instruction subset; the legacy executor does not execute typed opcodes.

Example typed instruction stream:

```c
const ForeverIRInstruction code[] = {
    {FOREVER_IR_CONST_F64, 0, 0, 0, 7.0},
    {FOREVER_IR_CONST_F64, 1, 0, 0, 3.0},
    {FOREVER_IR_GT_F64, 2, 0, 1, 0.0},
    {FOREVER_IR_RETURN_BOOL, 0, 2, 0, 0.0}
};
const ForeverIRType types[] = {
    FOREVER_IR_TYPE_F64, FOREVER_IR_TYPE_F64, FOREVER_IR_TYPE_BOOL
};
ForeverIRTypedProgram program = {
    {FOREVER_IR_VERSION, 3, code, 4}, types, 3
};
ForeverIRValue result;
ForeverIRError error;
if (forever_ir_execute_typed(&program, NULL, NULL, &result, &error)) {
    /* result.type is BOOL and result.as.boolean is true. */
}
```

The typed IR executor implements Boolean negation and conjunction/disjunction with real BOOL values. forever_ir_compile_boolean_expression now lowers Boolean literals (true, false), numeric comparisons, grouping, !, && and || into a caller-owned typed IR program. Arithmetic within a comparison follows the numeric compiler's precedence; comparison operators are ==, !=, <, <=, > and >=. Logical precedence is ! then comparisons then && then ||. Parentheses group Boolean expressions; numeric subexpressions may use arithmetic parentheses, including around the entire comparison's left operand. Numeric truthiness and variable references are rejected. The linear IR evaluates both sides of && and ||; short-circuit semantics are not promised. Boolean variables in the multi-statement compiler and if/else remain future work.


### Typed Boolean IR source programs

The native IR compiler also exposes `forever_ir_compile_boolean_program` for a Boolean-only statement subset. It supports `let` and `var` declarations, Boolean reassignment of `var`, Boolean expressions using previously declared Boolean names, `print`, and a final Boolean result. This is a typed IR compiler API, not the full native source parser. It does not yet implement source-level `if/else` in this IR subset; control-flow opcodes and CFG verification remain a separate milestone.


### Forward-only typed control-flow IR

Typed IR v1 now includes `BRANCH_FALSE_BOOL` and `JUMP`. Their `immediate` field is a forward instruction index; the conditional branch reads a BOOL register and jumps when it is false. The typed executor follows these edges instead of always executing the next instruction. The verifier checks target bounds, forward-only edges, and BOOL branch conditions. The verifier now validates forward control-flow graphs and performs definite-initialization analysis across incoming paths. Register definitions may occur inside branch regions, but every register read must be initialized on every path reaching that instruction. Backward edges and loops remain unsupported; the IR has no phi instruction for merging different branch-produced values.


### Source-level Boolean if/else subset

The Boolean multi-statement compiler accepts one final top-level `if/else` statement and recursively nested `if/else` blocks. Each conditional requires both branches. A block may contain multiple `print` statements and nested conditionals; print expressions are lowered inside their executed branch, so branch-local computations are skipped when that branch is not taken. Conditions and print expressions may use previously declared Boolean variables and numeric comparisons. Conditional block nesting is capped at 128. Blocks support Boolean `let`/`var` declarations, assignments to mutable variables declared in that same block, `print`, and nested conditionals. Block-local names are visible only within their declaring block; inner blocks may shadow outer names. Mutating an outer-scope variable from a conditional is rejected until branch value merging is implemented. Values merged out of branches, statements after the top-level conditional, and `elif` in this IR compiler subset remain unsupported. This is a bounded source-to-IR subset, not full `.fr` compilation.


### Branch value merging: design boundary

The current IR v1 verifier intersects definite-initialization state from every incoming control-flow edge. This is intentionally strict: a register created only in one branch cannot be read after the join. Do not weaken this rule or encode a branch merge as an ordinary Boolean select. Such shortcuts do not prove that each incoming value belongs to the correct predecessor and become unsafe for nested branches.

ADR-0036 specifies a separately versioned IR v2 with explicit basic blocks, predecessor identities and typed block parameters. A mutable source binding will continue to lower to new single-assignment values; a join block parameter will define the new version. The v1 ABI and behavior remain stable. Implementation proceeds in stages: structural block verification, edge-sensitive definite-definition/type checking, typed execution, then source lowering. Until those stages pass, assignments to outer-scope variables inside conditional blocks remain rejected.


### Native IR v2 structural foundation

The additive `native/ir_v2.h` API defines block-based IR v2 without changing the IR v1 public structures or opcode values. Each block has an explicit terminator; branch targets are block IDs; block parameters carry predecessor/value pairs for future phi-style merging. `forever_ir_v2_verify_structure` currently validates unique block IDs, valid terminator targets, entry-block constraints, block reachability, SSA value-definition uniqueness, referenced-value existence, and exact unique predecessor coverage for every block parameter. The dedicated `make native-ir-v2-test` target exercises valid branch joins and malformed graphs. This is deliberately only the structural gate: edge-sensitive availability/dominance, type compatibility, execution, and source lowering are not implemented yet.


### Native IR v2 edge-sensitive verification

`forever_ir_v2_verify` builds on the structural pass and checks that every SSA operand is available at its exact use: earlier in the same block or in a block that dominates the use block. For each block parameter, each incoming value must be available at the end of the named predecessor, and its type must match the parameter type. Instruction operands, branch conditions, print operands and return values receive static F64/BOOL checks. The verifier uses iterative predecessor-intersection dominator sets, so a value defined on one branch cannot be used as if it existed on a sibling branch. This still does not execute IR v2 or lower `.fr` source.


### Native IR v2 execution

`forever_ir_v2_execute` first runs the full structural, dominance and type verifier, then interprets the selected block path. It materializes each block parameter from the input associated with the actual predecessor block, so only the chosen branch's value reaches a join. It supports F64 constants/arithmetic, F64 equality, Boolean constants/NOT, typed print callbacks, conditional branches, jumps and typed returns. Division by zero and non-finite arithmetic results are runtime errors. A caller-supplied `max_steps` budget counts instructions and terminators and prevents an accidental infinite loop from running without bound. This remains a low-level IR API; the `.fr` source compiler does not yet lower branch assignments into it.


### IR v2 comparison and Boolean operators

IR v2 now includes the six numeric comparisons (`==`, `!=`, `<`, `<=`, `>`, `>=`) and Boolean conjunction/disjunction (`&&`, `||`) in addition to Boolean NOT. The verifier checks numeric operands and Boolean operands separately, requires comparison results and logical-operation results to be BOOL, and applies the same edge-sensitive SSA availability rules to both operands. The executor evaluates these operations with real typed values. These are IR capabilities only; the `.fr` source compiler has not yet been migrated to emit IR v2.


### Native source-expression lowering into IR v2

`forever_ir_v2_compile_expression` is the first source-facing IR v2 lowering entry point. It reuses the existing, tested IR v1 expression parsers and translates their typed expression instructions into the corresponding IR v2 opcodes. It accepts numeric expressions and Boolean expressions containing numeric comparisons, Boolean literals, `!`, `&&` and `||`. The result is a verified single-block IR v2 program with a typed return terminator. The caller owns the output instruction array and block object.

This API deliberately compiles expressions only. It does not yet compile variable declarations, assignments, print statements, `if/else` statements or branch joins. The existing multi-statement Boolean source compiler remains on IR v1, and outer-scope assignments inside its conditional blocks remain rejected. The expression-lowering tests are run by `make native-ir-v2-test`.


### Binding-aware numeric expression fragments

The additive `forever_ir_v2_compile_f64_expression_with_bindings` API lowers a numeric expression against an explicit list of named F64 SSA bindings. It supports numeric literals, identifiers, unary signs, parentheses, and `+`, `-`, `*`, `/` with normal arithmetic precedence. New SSA IDs start at the caller-provided `first_value_id`; the API returns the instruction count, expression result ID, and next unused ID.

The emitted instructions are a fragment, not a complete program or block terminator. The caller must append them to a suitable block and run `forever_ir_v2_verify` on the assembled program. This API does not yet implement declarations, assignments, print statements, Boolean variable expressions, or conditional CFG lowering.


### Typed expression fragments with a shared SSA environment

`forever_ir_v2_compile_typed_expression_with_bindings` is an additive dispatcher over the F64 and BOOL binding-aware expression lowerers. It accepts one mixed typed SSA environment and reports whether the resulting expression is F64 or BOOL. Numeric comparisons can reference F64 bindings and compose with BOOL bindings and logical operators. The dispatcher compiles into scratch storage and copies instructions to caller storage only after a successful parse, so failed attempts do not publish partial output.

This remains expression-fragment lowering: declarations, assignments, print statements and source-level CFG construction are still separate work. The caller must assemble and verify the complete IR v2 program.

### Binding-aware mixed Boolean comparisons

The bound Boolean expression fragment now accepts numeric comparisons over named F64 SSA bindings, including arithmetic on either side of `==`, `!=`, `<`, `<=`, `>` and `>=`. These comparisons compose with BOOL identifiers, `!`, `&&` and `||`. A bare F64 identifier remains a type error in Boolean position. The fragment emits typed IR instructions only; callers must assemble and verify the complete program. This does not yet compile source declarations, assignments, print statements or control-flow statements.


### Straight-line source statement lowering into IR v2

`forever_ir_v2_compile_statements` lowers a bounded straight-line source program into one verified IR v2 block. Supported statements are numeric and Boolean `let`/`var` declarations, reassignment of mutable `var` bindings without changing their declared type, and typed `print`. Newlines and semicolons separate statements; `//` starts a line comment. Names are resolved through a single top-level environment, duplicate declarations are rejected, and immutable `let` bindings cannot be reassigned. Compilation is transactional: caller instruction storage and output program structures are published only after the complete source succeeds.

The API intentionally does not compile `if/else`, loops, functions, nested scopes, strings or collection values. It returns the last statement expression's typed value. Branch-aware source lowering and block-parameter construction remain the next major stage; the existing IR v1 source compiler remains unchanged.


### IR v2 post-merge expression lowering

The bounded `forever_ir_v2_compile_if_else_merge_f64` source subset now permits a numeric expression after the conditional, for example `print total * 2 + 1`. The expression is lowered in the join block against the merged F64 block parameter, so it reads the value selected by the actual predecessor edge. The compiler still supports exactly one outer mutable F64 binding, one `if/else`, one assignment-or-empty body per branch, and one final numeric print expression. This is not yet general statement integration, multiple-variable merging, Boolean-variable merging, or nested/sequential conditional lowering.
