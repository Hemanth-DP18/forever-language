# Forever Language Specification (FLS) 1.0

**Specification identifier:** FLS-1.0  
**Language compatibility line:** Forever 1.x  
**Implementation baseline audited:** Forever 1.31.0  
**Status:** Initial normative specification for the documented 1.x reference-language behavior; implementation-specific profiles and known gaps are explicitly identified below.  
**Source extension:** `.fr`  
**Canonical encoding:** UTF-8

This document defines the source language independently of the implementation language. It describes behavior implemented by the Python reference runtime at the stated baseline. It does not imply that the C11 native runtime supports every feature. The feature-parity matrix and executable conformance fixtures define which subsets each implementation currently supports.

The words **MUST**, **MUST NOT**, **REQUIRED**, **SHOULD**, **SHOULD NOT**, and **MAY** are normative.

## 1. Scope and conformance

### 1.1 Scope

FLS 1.0 specifies:
- source encoding, lexical tokens, grammar and precedence;
- values, declarations, assignment and collection behavior;
- statement execution, functions, classes, interfaces, modules and errors;
- standard built-ins and their documented contracts;
- host integration and security boundaries;
- compatibility and conformance requirements.

It does not specify future features merely because they are part of the Forever vision. In particular, this edition does not define a native package manager, a general effects type system, ownership/borrowing, async/await, GPU execution, a hardware-description language, formal proofs, or a self-hosted compiler.

### 1.2 Implementation profiles

**Reference profile.** The Python implementation is the executable reference for the documented 1.x language behavior. A claim of full FLS-1.0 reference conformance requires the complete repository test suite, all applicable examples, and the complete implementation-neutral conformance fixture set to pass.

**Native subset profile.** The C11 runtime is a separate implementation with a declared supported subset. It MUST NOT claim full FLS-1.0 conformance until it implements and passes the complete required language behavior. It MUST pass every shared fixture it claims to support. Unsupported fixtures MUST be reported as unsupported, not silently counted as passing.

**Host API profile.** Embedding APIs and trusted host callbacks are implementation interfaces, not syntax or semantics available to every Forever runtime. Their availability MUST be documented separately.

### 1.3 Source of truth

For portable behavior, this specification and `tests/conformance/core.json` are the contract. Tests may pin down edge cases where prose is abbreviated. A discrepancy MUST be resolved by a documented specification/implementation correction and a regression fixture; an implementation-specific behavior MUST NOT silently redefine portable language semantics.

## 2. Source text and lexical rules

### 2.1 Character encoding and line endings

A source file MUST be valid UTF-8. The reference lexer treats space, tab and carriage return as insignificant whitespace. A line-feed ends a statement. A semicolon also ends a statement and is represented as the same separator token. Empty statements and repeated separators are ignored between statements.

A string literal MUST NOT contain a literal line-feed. Source locations are one-based line and column positions in the reference lexer.

### 2.2 Comments

A `#` or `//` outside a string starts a comment extending to, but not including, the next line-feed or end of input.

### 2.3 Identifiers

An identifier starts with a Unicode character accepted by the reference runtime's `isalpha` test or with underscore. Subsequent characters are Unicode characters accepted by `isalnum` or underscore. Identifier comparison is case-sensitive. Implementations targeting the reference profile MUST preserve the reference lexer's identifier acceptance behavior.

### 2.4 Keywords

The reference lexer recognizes these keywords:

`let`, `var`, `print`, `true`, `false`, `null`, `if`, `else`, `elif`, `while`, `class`, `new`, `extends`, `implements`, `interface`, `fn`, `function`, `return`, `import`, `try`, `catch`, `for`, `in`, `break`, `continue`, `and`, `or`, `not`, `int`, `float`, `string`, `bool`, `list`, and `dict`.

`var` is an alias for `let`; `function` is an alias for `fn`. The words `match`, `case`, and `default` are contextual identifiers used by the match-statement parser and are not reserved by the lexer. `this` and `super` are ordinary identifiers with special meaning in class-method evaluation.

### 2.5 Literals and escapes

Numeric literals are decimal integers or decimal fractions containing digits on both sides of the decimal point. Exponent notation, hexadecimal notation and binary notation are not part of this edition's source grammar. A leading sign is a unary operator, not part of the numeric token.

Strings may use single or double quotes. The active quote delimiter, backslash, and the escapes `\\n`, `\\t`, and `\\r` are supported. Only the active quote delimiter may be escaped. Unknown escapes and unterminated strings are lexical errors.

Boolean literals are `true` and `false`; the null literal is `null`.

## 3. Grammar

The grammar below describes the reference parser's supported source forms. `SEP` denotes either a line-feed or semicolon. Whitespace and comments are handled lexically. The grammar is intentionally explicit about unsupported forms: arbitrary function-valued calls, lambdas, closures, indexed assignment and trailing commas in argument/parameter lists are not part of FLS 1.0.

```ebnf
program             = { SEP | statement, { SEP } } ;
block               = "{", { SEP | statement, { SEP } }, "}" ;

statement           = import_stmt
                    | try_stmt
                    | interface_decl
                    | class_decl
                    | function_decl
                    | break_stmt
                    | continue_stmt
                    | for_stmt
                    | return_stmt
                    | typed_decl
                    | let_decl
                    | assignment
                    | print_stmt
                    | while_stmt
                    | if_stmt
                    | match_stmt
                    | expression_stmt ;

import_stmt         = "import", string ;
try_stmt            = "try", block, { SEP }, "catch", identifier, block ;

interface_decl      = "interface", identifier, "{",
                      { SEP | method_signature, { SEP } }, "}" ;
method_signature    = "fn", identifier, parameter_list ;

class_decl          = "class", identifier,
                      [ "extends", identifier ],
                      [ "implements", identifier, { ",", identifier } ],
                      "{", { SEP | method_decl, { SEP } }, "}" ;
method_decl         = "fn", identifier, parameter_list, block ;

function_decl       = ( "fn" | "function" ), identifier,
                      parameter_list, block ;
parameter_list      = "(", [ identifier, { ",", identifier } ], ")" ;

break_stmt          = "break" ;
continue_stmt       = "continue" ;
return_stmt         = "return", [ expression ] ;

let_decl            = ( "let" | "var" ), identifier, "=", expression ;
typed_decl          = type_name, identifier, "=", expression ;
type_name           = primitive_type
                    | "list", "<", type_name, ">"
                    | "dict", "<", primitive_type, ",", type_name, ">" ;
primitive_type      = "int" | "float" | "string" | "bool" ;

assignment          = identifier, "=", expression
                    | member_expression, "=", expression ;
print_stmt          = "print", expression
                    | "print", "(", expression, ")" ;
while_stmt          = "while", expression, block ;
for_stmt            = "for", "(", identifier, "in", expression, ")", block
                    | "for", "(", [ ( "let" | "var" ), identifier, "=", expression
                                     | identifier, "=", expression ],
                      SEP, expression, SEP, identifier, "=", expression,
                      ")", block ;

if_stmt             = "if", expression, block,
                      { { SEP }, "elif", expression, block },
                      [ { SEP }, "else", { SEP }, ( block | if_stmt ) ] ;

match_stmt          = "match", expression, "{",
                      { SEP | case_clause | default_clause }, "}" ;
case_clause         = "case", match_literal, block ;
default_clause      = "default", block ;
match_literal       = number | string | "true" | "false" | "null"
                    | ( ( "+" | "-" ), number ) ;

expression_stmt     = expression ;
expression          = logical_or ;
logical_or          = logical_and, { "or", logical_and } ;
logical_and         = comparison, { "and", comparison } ;
comparison          = additive, { ( "==" | "!=" | "<" | "<=" | ">" | ">=" ), additive } ;
additive            = multiplicative, { ( "+" | "-" ), multiplicative } ;
multiplicative      = unary, { ( "*" | "/" | "%" ), unary } ;
unary               = ( "+" | "-" | "not" ), unary | postfix ;
postfix             = primary, { member_suffix | call_suffix | index_suffix } ;
member_suffix       = ".", identifier, [ argument_list ] ;
call_suffix         = argument_list ;
argument_list       = "(", [ expression, { ",", expression } ], ")" ;
index_suffix        = "[", expression, "]" ;
member_expression   = primary, { ".", identifier } ;

primary             = number | string | "true" | "false" | "null"
                    | identifier | object_creation | list_literal
                    | dictionary_literal | "(", expression, ")" ;
object_creation     = "new", identifier, argument_list ;
list_literal        = "[", [ expression, { ",", expression }, [ "," ] ], "]" ;
dictionary_literal  = "{", [ dictionary_entry, { ",", dictionary_entry }, [ "," ] ], "}" ;
dictionary_entry    = ( string | number | identifier ), ":", expression ;

identifier          = unicode_letter_or_underscore,
                      { unicode_letter_digit_or_underscore } ;
number              = digit, { digit }, [ ".", digit, { digit } ] ;
string              = double_quoted_string | single_quoted_string ;
SEP                 = line_feed | ";" ;
```

The grammar is supplemented by these parser constraints:
- An `if` statement may contain multiple `elif` branches followed by at most one final `else` branch. The separator before `elif` or `else` may be omitted when the closing brace and following keyword are adjacent on the same line.
- A named function call is written `name(arguments)`. A call suffix cannot be applied to an arbitrary expression or returned function value.
- A member suffix is either field access `value.field` or method call `value.method(arguments)`. Chained member access, method calls and indexing are supported.
- Assignment to a member field is supported; indexed assignment is not.
- Dictionary literal identifier keys are string keys, not variable references.
- Match case labels MUST be primitive literals; a match statement has at most one `default`; the first equal case executes and there is no fallthrough.
- Class bodies contain methods only. Interface bodies contain method signatures only.
- Function and method parameter lists reject duplicate names. The special method parameter name `this` is rejected.
- Typed dictionary key types MUST be primitive types. Collection types may nest recursively.
- The parser's `print(...)` call-style form is recognized when the opening parenthesis is adjacent to the `print` keyword. The ordinary `print expression` form is preferred.

## 4. Values and types

### 4.1 Runtime values

The reference runtime supports:
- numbers (integer and floating-point numeric values);
- strings;
- Booleans;
- null;
- lists;
- dictionaries;
- class instances;
- functions and built-in callable values as runtime-managed entities.

Boolean values are distinct from numeric values for typed declarations and collection validation. A bare `return` and reaching the end of a function return null.

### 4.2 Dynamic and declared types

An untyped `let`/`var` declaration stores the evaluated value without a declared type constraint. Reassignment updates an existing binding and fails if the name is undefined.

Typed declarations are runtime-checked:
- `int` accepts integer values and rejects Booleans;
- `float` accepts integer or floating-point numeric values and rejects Booleans;
- `string` accepts strings;
- `bool` accepts Booleans;
- `list<T>` checks every element against T;
- `dict<K,V>` checks every key against primitive K and every value against V.

Typed collection checks apply at declaration, whole-value reassignment, and supported mutating built-ins such as `append`. Nested collection types are checked recursively. The reference runtime preserves a declared binding's type constraint across reassignment.

### 4.3 Scope and declarations

Function declarations, classes and interfaces are registered in the program environment. Function-local variables belong to the function call. The current language does not define lexical closures or block-local scopes for `if`, `while`, `try`, or match blocks. Functions do not capture local variables as closures. A function may read or update global bindings according to the reference runtime's environment rules.

## 5. Expressions and evaluation

### 5.1 Precedence

From lowest to highest:
1. `or`
2. `and`
3. `==`, `!=`, `<`, `<=`, `>`, `>=`
4. `+`, `-`
5. `*`, `/`, `%`
6. unary `+`, unary `-`, `not`
7. member access, calls and indexing

Binary operators at the same precedence level associate left-to-right. Parentheses override precedence.

### 5.2 Operators

- `+` performs numeric addition and supported string/list concatenation.
- `-`, `*`, `/`, and `%` perform supported numeric operations.
- Equality and inequality compare values using the reference runtime's value rules.
- Ordering comparisons require compatible orderable operands.
- Unary plus and minus require numeric operands.
- `not` returns a Boolean.
- `and` and `or` short-circuit and return one of their operand values, rather than always returning a Boolean.

Unsupported operand combinations, invalid indexes, missing keys, and division/remainder by zero raise a Forever runtime error.

### 5.3 Conditions and truth values

The reference runtime evaluates conditions using its defined host-compatible truth-value behavior. False, null, numeric zero, and empty strings/lists/dictionaries are false-like; other ordinary values are true-like. Portable programs SHOULD use Boolean comparisons and Boolean expressions for conditions rather than relying on container or numeric truthiness.

### 5.4 Evaluation order

The selector of a `match` statement is evaluated once. Cases are examined in source order. The first equal case executes; otherwise the optional default executes. Logical `and` and `or` evaluate the left operand first and evaluate the right operand only when required by short-circuit semantics. Other expression evaluation follows the reference interpreter's left-to-right operand and argument evaluation order.

## 6. Statements and control flow

### 6.1 Variables and assignment

`let name = expression` and `var name = expression` declare a mutable binding. `name = expression` reassigns an existing binding. Typed declarations use the type forms in Section 3 and require an initializer. Assignment to an object field uses `object.field = expression`. Indexed assignment is not supported.

### 6.2 Conditional statements

`if condition { ... }` executes its body when the condition is true-like. An optional `elif condition { ... }` adds a branch. A final `else { ... }` handles the remaining case. The equivalent nested `else if` form remains supported.

### 6.3 Loops

`while condition { ... }` repeats while the condition is true-like.

`for (item in iterable) { ... }` iterates over:
- list elements in list order;
- string Unicode code points in string order;
- dictionary keys in insertion order.

The three-part form is `for (let i = initial; condition; i = next) { ... }`; the declaration keyword may be omitted, and `var` is accepted as an alias. The initializer executes once, the condition is checked before each iteration, and the increment executes after a normally completed or continued body. A `break` exits the nearest loop and skips its increment. `continue` advances to the next iteration. `break` and `continue` outside a loop are runtime errors.

### 6.4 Functions

A function is declared using `fn name(parameters) { ... }` or the `function` alias. Arguments are positional. Recursive calls are supported. A `return expression` returns the expression value; bare `return` and falling off the end return null. Functions are not first-class closure values in this edition.

### 6.5 Classes and objects

A class body contains method declarations. A class may define `init` as its constructor. Instances are created with `new ClassName(arguments)`. Methods access the current instance through `this`; field assignment creates or updates an instance field. Each instance has independent fields. A class without `init` accepts no constructor arguments.

A class may extend one previously declared parent class. Multiple inheritance is not supported. Child methods override inherited methods. If a child does not define `init`, it inherits the parent constructor. Within a method, `super.method(arguments)` invokes the nearest inherited implementation, starting at the parent of the class that declared the currently executing method.

Static members, access modifiers, property deletion and general metaclass behavior are outside this edition.

### 6.6 Interfaces

An interface declares method names and parameter lists without method bodies or return-type annotations. A class may implement one or more previously declared interfaces. Required methods may be supplied by the class or inherited from its parent. A matching method must have the same parameter count; parameter names need not match. Interfaces cannot be instantiated and do not provide default implementations.

### 6.7 Exceptions

`try { ... } catch name { ... }` catches a `ForeverError` raised while executing the protected body. The catch binding receives the error message as a string. Lexing and parsing happen before execution, so lexical and parse errors in the source cannot be caught by a source-level `try`. Arbitrary host-process exceptions that are not represented as `ForeverError` are not caught.

### 6.8 Modules

`import "relative/path.fr"` imports a UTF-8 Forever source module. Paths MUST use the `.fr` extension and resolve within the configured project root. A module is loaded at most once per interpreter run. Circular imports are rejected. Import resolution is relative to the importing module, with the entry program's project root as the initial base.

### 6.9 Match

`match expression { case literal { ... } default { ... } }` compares the selector with primitive literal labels (number, string, Boolean or null; numeric labels may have a unary sign). Only one default is allowed. Cases are tested in source order; the first match executes; there is no fallthrough.

## 7. Standard built-ins

Built-ins are part of the reference runtime. Implementations MUST publish any subset they do not provide.

### 7.1 Core values and collections

| Built-in | Contract |
|---|---|
| `type_of(value)` | Returns a language type label such as number, string, boolean, list, dictionary or null. |
| `length(value)` | Returns list/string length or dictionary entry count. |
| `append(list, value)` | Appends and returns the list; typed lists validate the new item. |
| `pop(list)` | Removes and returns the final item; an empty list is an error. |

### 7.2 Project-contained files and serialization

| Built-in | Contract |
|---|---|
| `read_text(path)` | Reads UTF-8 text within the configured project root. |
| `write_text(path, content)` | Writes UTF-8 text within the configured project root. |
| `file_exists(path)` | Tests whether a project-contained path exists. |
| `json_parse(text)` | Parses strict JSON; rejects malformed input, duplicate keys, non-standard constants, invalid UTF-8, unpaired surrogates and nesting deeper than 64 levels. |
| `json_stringify(value)` | Produces compact JSON for JSON-compatible values; rejects non-finite numbers and unsupported host values. |
| `save_model(path, value)` | Persists JSON-compatible model/data values within the project. |
| `load_model(path)` | Loads persisted JSON-compatible model/data values within the project. |

### 7.3 Numerical and data helpers

| Built-in | Contract |
|---|---|
| `sum(values)`, `mean(values)` | Numeric list aggregation. |
| `dot(left, right)` | Dot product of equal-length numeric lists. |
| `zeros(size)` | Creates a numeric zero list; maximum size is 100000. |
| `shape(value)` | Returns dimensions of a numeric vector or matrix. |
| `transpose(matrix)` | Transposes a rectangular numeric matrix. |
| `matmul(left, right)` | Multiplies compatible rectangular numeric matrices. |
| `linear_fit(xs, ys)` | Fits a simple least-squares line. |
| `predict(model, x)` | Predicts from a linear-fit model. |
| `load_csv(path, has_header=true)` | Loads project-contained UTF-8 CSV. Cells remain strings; with headers, rows are dictionaries, otherwise row lists. |
| `train_test_split(data, test_ratio=0.2, seed=42)` | Reproducibly shuffles a list and returns train/test partitions. Requires at least two rows and a ratio strictly between zero and one. |
| `mse(actual, predicted)` | Mean squared error for equal-length, non-empty numeric lists. |
| `accuracy(actual, predicted)` | Fraction of equal labels for equal-length, non-empty lists. |
| `precision(actual, predicted, positive_label=1)` | Binary precision; zero denominator returns 0.0. |
| `recall(actual, predicted, positive_label=1)` | Binary recall; zero denominator returns 0.0. |
| `f1_score(actual, predicted, positive_label=1)` | Harmonic mean of precision and recall. |

### 7.4 Neural-network helpers

The reference runtime provides `nn_create`, `nn_create_deep`, `nn_create_classifier`, `nn_predict`, `nn_predict_many`, `nn_classify`, `nn_classify_many`, `nn_evaluate`, `nn_classification_evaluate`, `nn_train`, `nn_train_batches`, `nn_train_adam`, and `nn_train_early_stop`.

These helpers implement small educational dense regression/classification networks. Supported activations, optimizer defaults, input validation, architecture limits, training limits and saved-model compatibility are defined by the reference implementation and its tests. They are not a general GPU framework, automatic-differentiation system or production-scale training platform.

Dense model files use `model_format_version: 1`; unversioned legacy dense models are treated as version 0. Unknown future model-format versions MUST be rejected rather than silently interpreted.

### 7.5 Agent and task helpers

The Python reference runtime exposes `agent`, `task_create`, `task_update`, `agent_call`, `agent_remember`, `agent_recall`, `agent_memory`, `task_run`, and `task_run_steps`.

These APIs create agent/task values and route calls through host-registered callbacks. They do not provide an AI model, network access, shell access or arbitrary host access by themselves. A tool MUST be both registered by the host and allowlisted by the agent. Per-run tool-call limits apply. These are host-integrated reference features and are not currently part of the C11 native subset.

## 8. Errors and diagnostics

The reference error hierarchy includes:
- `ForeverError`: base error;
- `LexerError`: invalid source character or string escape;
- `ParseError`: invalid syntax;
- `RuntimeError`: evaluation, type, lookup, file, module or host-tool failure.

Lexer/parser errors include line and column information where available. Expected-token diagnostics identify the expected token and the actual token or end of input. A CLI invocation that encounters a language error reports the error and exits unsuccessfully. Exact wording is not a stable cross-implementation API unless pinned by a conformance fixture; error category and source location are the portable contract where specified.

## 9. Security and host boundaries

- File APIs and imports are restricted to the configured project root by the reference runtime. This is path containment, not an operating-system sandbox for hostile programs.
- Host callbacks are trusted host code. They may perform side effects beyond Forever's own file restrictions.
- Host tools require explicit registration and agent allowlisting. A Forever program cannot register new host callbacks or grant itself host permissions.
- The reviewable update manager is a separate host-side API. Applying a proposed update requires explicit host approval; Forever source cannot approve its own update.
- No built-in shell, general network, camera, audio, hardware or unrestricted process capability is implied by this specification.

Embedding applications are responsible for isolating untrusted programs, restricting filesystem roots, validating callback inputs, enforcing resource limits and managing secrets.

## 10. Native runtime and compiler status

The C11 runtime is a separately implemented subset. Its supported syntax, built-ins, module constraints, and known gaps are documented in `native/README.md` and `docs/feature-parity.md`. A native-only capability MUST NOT be assumed to exist in the reference language unless separately specified.

The versioned register-based native IR v1 is an implementation/compiler interface, not a source-language construct. Its current verifier and executor support a bounded set of numeric and Boolean operations and a limited source-lowering path. This does not constitute a complete Forever source compiler, a general control-flow IR, or a self-hosting compiler.

## 11. Compatibility and versioning

The language compatibility line is Forever 1.x. Existing valid 1.x programs MUST retain their documented meaning. Additive features MAY be introduced in compatible releases. A change that intentionally alters the meaning or validity of previously conforming source requires a documented major language-version boundary and migration guidance.

Implementation/package releases use `MAJOR.MINOR.PATCH` semantics:
- patch: backward-compatible fixes;
- minor: backward-compatible additions;
- major: intentional compatibility break.

The language version, implementation release, native IR version and serialized model format version are separate version domains and MUST NOT be conflated. Unknown future serialized model versions MUST fail clearly. Internal IR changes MUST preserve the documented IR compatibility policy and verifier checks.

## 12. Conformance procedure

A release claiming reference conformance MUST:
1. run the complete Python unit test suite;
2. run every fixture in `tests/conformance/core.json`;
3. execute documented examples;
4. run CLI/version checks;
5. publish the implementation version and any known deviations.

A native implementation MUST additionally publish its supported subset and pass every fixture it claims. Shared fixtures MUST include positive, negative, boundary and error cases for each portable feature. Tests for Python-only or native-only behavior MUST be labelled as such.

A feature is not considered complete merely because its syntax parses. It must have defined semantics, implementation coverage, tests, documentation and compatibility review.

## 13. Explicitly deferred features

The following are goals or candidates for later specifications, not FLS-1.0 guarantees:
- static function signatures, compile-time generics and a complete static type system;
- ownership, borrowing, lifetimes and memory-safety guarantees;
- effect/capability types in source declarations;
- async/await, structured concurrency, channels and actor semantics;
- lambdas, closures, function values and general destructuring patterns;
- tuples, sets, enums, optionals and user-defined generic types;
- package manager, signed packages and reproducible build protocol;
- web/mobile/desktop UI language;
- GPU/tensor execution beyond the documented educational neural-network helpers;
- hardware description and embedded peripheral modules;
- quantum computing and smart-contract execution;
- formal proof obligations and proof-carrying packages;
- self-hosting and independently reproducible bootstrap.

These features require separate design decisions and conformance tests before they can become normative.

## 14. References within the repository

- `README.md`: project overview, examples and current release.
- `docs/decisions.md`: accepted architecture decisions.
- `docs/roadmap.md`: prioritized engineering milestones and exit gates.
- `docs/feature-parity.md`: Python/native implementation comparison.
- `docs/grammar-v1.22.ebnf`: historical parser-aligned grammar draft; superseded as a current-version reference by the grammar in this document.
- `tests/conformance/core.json`: implementation-neutral executable fixtures.
- `native/README.md`: native runtime build instructions and supported subset.

---

**Specification maintenance rule:** Any change to accepted source syntax or observable semantics MUST update this specification, the relevant conformance fixtures, the feature-parity matrix, and an architecture decision record when it changes a durable design choice.
