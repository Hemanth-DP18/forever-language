# Implementation feature-parity matrix

**Baseline:** Forever 1.31.0 documentation audit; shared fixture set contains 90 cases
**Rule:** Implemented means present in the implementation, not necessarily shared or portable. Not implemented means it must not be assumed to work there. Native gaps are tracked as explicit fixture-level deferrals and enforced by tests/native_conformance.py.

| Capability | Python reference runtime | C11 native runtime | Shared portable status |
|---|---|---|---|
| Source lexer/parser | Implemented | Implemented subset | Partial |
| Variables and assignment | Implemented | Implemented | Shared |
| Numeric/string/Boolean/null values | Implemented | Implemented | Shared subset |
| Lists and dictionaries | Implemented | Implemented | Shared subset |
| Typed primitive/nested collections | Implemented | Implemented subset; native dictionary keys are string-only | Partial |
| Arithmetic and comparisons | Implemented | Implemented subset | Partial |
| Logical `not`, `and`, `or` | Implemented | Implemented with precedence, operand-preserving truthiness, and short-circuit RHS evaluation | Shared subset; required and skipped RHS behavior covered by shared fixtures |
| if / elif / else | Implemented | Implemented, including `else if` spelling | Shared |
| while | Implemented | Implemented | Shared |
| foreach over lists, strings and dictionaries | Implemented | Implemented | Shared; native iteration order follows list/string/dictionary insertion order |
| C-style three-part for | Implemented | Implemented | Shared; initializer, condition and increment are evaluated in order |
| break / continue | Implemented | Implemented for nearest active loop | Shared |
| Literal match statement | Implemented for primitive literal cases | Implemented for primitive literal cases | Shared; first match wins, one optional default, no fallthrough |
| Named functions and recursion | Implemented | Implemented | Shared subset |
| Function values, lambdas, closures | Not implemented | Not implemented | Missing |
| Classes, inheritance, super, interfaces | Implemented | Not listed as supported | Python-only |
| Object construction/member/method access | Implemented | Not listed as supported | Python-only |
| try/catch | Implemented | Implemented subset | Partial |
| Imports | Implemented with project-root containment and cycle checks | Local project-contained .fr modules | Partial |
| UTF-8 string indexing | Implemented | Implemented with strict UTF-8 validation | Shared |
| String slicing/interpolation | Not implemented | Not implemented | Missing |
| JSON parse/stringify | Implemented | Implemented | Shared subset |
| CSV loading | Implemented | Implemented | Shared subset |
| Regression and numeric helpers | Implemented | Implemented | Shared subset |
| Neural network training | Deep networks, classifiers, mini-batches, Adam and early stopping | One-hidden-layer full-batch regression training; inference/evaluation for supported models | Partial |
| Agent/task/allowlisted host tools | Implemented in Python host runtime | Not implemented | Python-only |
| Reviewable update workflow | Python host API | Not implemented | Python-only |
| Native managed-heap statistics | Not applicable | Implemented with `heap_stats()` snapshot | Native-only |
| Native IR v1 compiler, verifier and executor | Not applicable | Compiles finite numeric expressions and a typed Boolean subset; verifies forward CFG edges and definite register initialization across branch joins; lowers nested `if/else` blocks with branch-local print effects, lexical block scopes, local `let`/`var`, local mutable assignments, nested shadowing and subsequent top-level statements/sequential conditionals; branch-produced values are not merged; a separate IR v2 structural/type verifier and typed block executor are available; IR v2 source lowering includes typed expressions, a bounded straight-line `let`/`var`/reassignment/`print` subset, an initial print-only `if/else` CFG compiler; and a separate bounded F64-only `if/else` source compiler that merges one outer mutable variable through a typed block parameter (including an unchanged-value edge when one branch is empty); general conditional source lowering remains unsupported | Native compiler foundation; bounded source-to-IR subset, not full `.fr` compilation |
| Native standalone execution | Not applicable | Implemented for supported subset | Native-only |
| Async tasks/channels | Not implemented | Not implemented | Missing |
| Package manager | Not implemented | Not implemented | Missing |
| Hardware module | Not implemented | Not implemented | Missing |

## Phase 2 built-in fixture increment

The shared fixture set has grown from 46 to 80 cases with 21 additional reference-runtime checks covering core type inspection, collection operations, numeric/matrix helpers, regression/classification metrics, and JSON serialization. Seventeen of these fixtures are now exercised by the native shared-conformance runner because the C11 runtime contains corresponding implementations. Native `length`, `append`, and `pop` now execute through the C11 runtime and are covered by four shared positive fixtures. Typed-list append checks the declared element type before mutation.

## Existing automated compatibility coverage

- tests/test_conformance.py executes every case in tests/conformance/core.json against the Python reference interpreter.
- tests/native_conformance.py runs 68 shared fixtures for the C11 runtime and names all 22 remaining shared fixtures in DEFERRED_CASES. CI fails if a fixture is missing from both sets, appears in both sets, or is added without an explicit disposition. The runner prints the remaining burn-down list.
- .github/workflows/tests.yml runs Python unit tests, CLI version checks, the native build, native smoke tests and the native shared-conformance runner.

The native runner's supported set is intentional, but every non-native fixture must be listed in DEFERRED_CASES with a reason below. Adding a fixture to the supported set is permitted only after the native implementation passes it. Removing a fixture from the deferred set without adding it to the supported set fails CI.

### Native shared-fixture burn-down (current: 22 deferred)

| Fixture | Deferred reason |
|---|---|
| unknown-escape-error | Native lexer escape diagnostics do not yet match the reference error contract. |
| typed-nested-dictionary | Native typed dictionaries currently constrain keys to strings and have a narrower typed declaration parser. |
| escaped-backslash-and-quotes | Native string escape handling is not yet fully aligned with the reference fixture. |
| dictionary-identifier-keys-are-literal | Native dictionary-key token interpretation is not yet proven equivalent to the reference parser. |
| try-catches-runtime-error | Native try/catch supports a subset; runtime error-catching parity is not yet validated. |
| parse-error-inside-try-is-not-caught | Native parser/try boundary diagnostics and error propagation are not yet aligned. |
| reject-call-on-literal | Native call-expression validation does not yet match the reference diagnostic contract. |
| reject-indexed-assignment | Native indexed assignment rejection is not yet validated against the reference error contract. |
| reject-duplicate-function-parameters | Native function parameter validation does not yet match the reference parser contract. |
| reject-trailing-function-argument-comma | Native call-argument grammar does not yet match the reference parser contract. |
| recursive-factorial-zero | New Python-reference fixture; native behavior has not yet been validated. |
| recursive-sum-range | New Python-reference fixture; native behavior has not yet been validated. |
| nested-function-calls | New Python-reference fixture; native behavior has not yet been validated. |
| class-instance-fields-and-method | New Python-reference fixture; native behavior has not yet been validated. |
| class-method-mutates-instance-field | New Python-reference fixture; native behavior has not yet been validated. |
| class-inherits-parent-method | New Python-reference fixture; native behavior has not yet been validated. |
| class-override-calls-super | New Python-reference fixture; native behavior has not yet been validated. |
| interface-implemented-method | New Python-reference fixture; native behavior has not yet been validated. |
| try-catch-preserves-following-execution | New Python-reference fixture; native behavior has not yet been validated. |
| nested-loop-break-is-local | New Python-reference fixture; native behavior has not yet been validated. |
| nested-loop-continue-is-local | New Python-reference fixture; native behavior has not yet been validated. |
| typed-list-rejects-invalid-append | New Python-reference fixture; native behavior has not yet been validated. |

These reasons describe parity gaps, not claims that no related native behavior exists. Native-only tests may cover a behavior without establishing exact shared semantics and diagnostics.

## Fuzzing and property-test baseline

- tests/test_parser_fuzz.py feeds 400 deterministic, bounded token streams to the Python reference parser and asserts malformed programs surface as Forever errors rather than leaking host exceptions.
- tests/native_conformance.py generates 100 deterministic typed collection programs (primitive lists, nested lists and string-keyed typed dictionaries), checks their results with the Python reference interpreter, then executes the same programs in the native runtime.
- This is a reproducible regression/fuzz smoke baseline, not exhaustive coverage or a substitute for longer-running coverage-guided fuzzing (Hypothesis/Atheris/libFuzzer) and broader collection mutation/edge-case properties.

## Parity policy

1. A feature is not portable until it is specified and tested in shared fixtures.
2. A Python-only or native-only feature must be labelled as such in documentation.
3. Do not weaken or skip an existing fixture to make an implementation appear conformant.
4. Add positive, negative, boundary and diagnostic cases for each new core feature.
5. Keep AI/agent host APIs behind explicit capabilities; native parity must not silently grant host access.

## FLS 1.0 conformance status

- `docs/FLS-1.0.md` is the normative source-language contract for the 1.x reference profile.
- `tests/conformance/core.json` is the executable shared fixture set (67 cases at this baseline).
- `tests/test_conformance.py` runs every shared fixture against the Python reference interpreter.
- `tests/native_conformance.py` deliberately selects only the shared cases currently supported by the C11 runtime and adds native-specific boundary tests.
- Passing the Python fixture suite does not establish native parity; passing the native allowlist does not establish full FLS 1.0 conformance.
- The grammar is parser-aligned documentation, not yet mechanically generated or formally proven equivalent to the parser. Parser/grammar differential validation remains an open engineering task.


## Native string indexing and unary-not parity — 2026-12-22

- Promoted four existing shared fixtures to native-supported after matching behavior was already exercised by native-specific checks: string indexing, negative string indexing, out-of-range string indexing, and unary `not` precedence/truth behavior.
- Shared inventory remains 79; native-supported increases from 53 to 57; explicit deferrals decrease from 26 to 22.
- CI on this branch is the acceptance gate; no additional native behavior is claimed beyond these exact fixtures.


- CI confirmed the unary-not shared fixture still fails in the native parser despite related native-specific boolean checks passing. It has been returned to the explicit deferred inventory; three string-indexing fixtures remain promoted.


## Native logical operators

- Added native `and` and `or` expression parsing with `or` below `and`, both below comparisons, and arithmetic at higher precedence.
- Logical operators preserve the selected operand value, matching the reference runtime's operand-returning behavior. The native parser currently evaluates the right operand before selecting the result; short-circuit side-effect/error behavior remains a known parity gap and is not claimed as complete.
- Added a shared precedence fixture covering mixed logical/comparison expressions and unary `not`.


## Native logical short-circuit parity — 2026-12-22

- Native `and` and `or` now skip evaluation of the right-hand expression when the left operand determines the result.
- Added shared fixtures for false-left `and`, true-left `or`, and required RHS evaluation (division-by-zero error); promoted the logical precedence fixture.
- This change validates skipped runtime errors. Side-effect behavior is covered by the same parser-level skip path, but additional dedicated mutation/call side-effect fixtures remain a useful follow-up.


## Logical short-circuit side-effect validation — 2026-12-22

- The native runner now includes the logical precedence fixture and three dedicated function-call fixtures: skipped `and`, skipped `or`, and a required call that must execute.
- Shared fixture inventory: 90 total; 68 native-supported; 22 explicitly deferred. The four new native-supported cases validate class declaration registration and rejection of duplicate classes, unknown parents, and duplicate methods.


## Native class descriptor registration — 2026-12-22

- Added parser-owned class descriptors that retain the source token storage, optional parent name, method names, parameter names, and method-body token spans.
- Native class declarations now validate duplicate class names, require a parent class to be declared first, reject duplicate methods, and check basic method syntax and parameter uniqueness.
- Added four shared fixtures and promoted them to native-supported after the reference and native runners agree: basic class declaration, duplicate class rejection, unknown parent rejection, and duplicate method rejection.
- Native object construction, field/member syntax, method invocation, inheritance dispatch, and interfaces remain incomplete.
