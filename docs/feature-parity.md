# Implementation feature-parity matrix

**Baseline:** Python development branch v1.42; main remains at 1.22.0
**Rule:** Implemented means present in the implementation, not necessarily shared or portable. Not implemented means it must not be assumed to work there.

| Capability | Python reference runtime | C11 native runtime | Shared portable status |
|---|---|---|---|
| Source lexer/parser | Implemented | Implemented subset | Partial |
| Variables and assignment | Implemented | Implemented | Shared |
| Numeric/string/Boolean/null values | Implemented | Implemented | Shared subset |
| Lists and dictionaries | Implemented | Implemented | Shared subset |
| Typed primitive/nested collections | Implemented | Implemented subset; native dictionary keys are string-only | Partial |
| Arithmetic and comparisons | Implemented | Implemented subset | Partial |
| if/else | Implemented | Implemented | Shared |
| while | Implemented | Implemented | Shared |
| foreach over lists, strings and dictionaries | Implemented | Implemented | Shared; native iteration order follows list/string/dictionary insertion order |
| C-style three-part for | Implemented | Implemented | Shared; initializer, condition and increment are evaluated in order |
| break / continue | Implemented | Implemented for nearest active loop | Shared |
| Literal match statement | Implemented for primitive literal cases | Implemented for primitive literal cases | Shared; first match wins, one optional default, no fallthrough |
| Structural list/wildcard/binding match patterns | Implemented | Not implemented | Python-only |
| Fixed-length list destructuring | Implemented | Not implemented | Python-only |
| Collection iterators and lazy generators | Implemented in Python reference runtime | Not implemented | Python-only; generator creation is not bytecode-compiler supported |
| Function annotations and inferred generics | Implemented by optional static checker | Not implemented | Python-only
| Named functions and recursion | Implemented | Implemented | Shared subset |
| Function values, lambdas, closures | Not implemented | Not implemented | Missing |
| Classes, inheritance, super, interfaces | Implemented | Not listed as supported | Python-only |
| Object construction/member/method access | Implemented | Not listed as supported | Python-only |
| try/catch | Implemented | Implemented subset | Partial |
| Legacy path imports | Implemented with project-root containment and cycle checks | Local project-contained .fr modules | Shared subset |
| Namespaced modules and explicit exports | Implemented for functions and variables | Not implemented | Python-only |
| Offline package manager and lockfile | Implemented with local registry, SemVer subset and SHA-256 verification | Not implemented | Python-only |
| UTF-8 string indexing | Implemented | Implemented with strict UTF-8 validation | Shared |
| String slicing/interpolation | Not implemented | Not implemented | Missing |
| JSON parse/stringify | Implemented | Implemented | Shared subset |
| CSV loading | Implemented | Implemented | Shared subset |
| Regression and numeric helpers | Implemented | Implemented | Shared subset |
| Neural network training | Deep networks, classifiers, mini-batches, Adam and early stopping | One-hidden-layer full-batch regression training; inference/evaluation for supported models | Partial |
| Agent/task/allowlisted host tools | Implemented in Python host runtime | Not implemented | Python-only |
| Host-registered permission-gated FFI | Implemented for i64/f64/bool/string/void in Python reference runtime | Not implemented | Python-only |
| WebAssembly Text target | Implemented for restricted i64/bool subset | Not applicable | WAT text only; no binary/runtime validation |
| Language Server Protocol | Implemented for diagnostics/completion/hover in Python | Not implemented | Python-only stdio server |
| Source formatter and linter | Implemented in Python CLI | Not implemented | Python-only tooling |
| Interactive source debugger | Implemented for Python reference interpreter | Not implemented | Imported modules and native/bytecode/WASM runtimes not integrated |
| Generated documentation | Implemented as deterministic Markdown generator in Python | Not applicable | No HTML theme or publishing pipeline |
| VS Code extension | Extension manifest, TextMate grammar and LSP client | Not applicable | Locally packageable; not Marketplace-published |
| Reviewable update workflow | Python host API | Not implemented | Python-only |
| Native standalone execution | Not applicable | Implemented for supported subset | Native-only |
| Async tasks/channels | Not implemented | Not implemented | Missing |
| Remote package registry and publishing | Not implemented | Not implemented | Missing |
| Hardware module | Not implemented | Not implemented | Missing |

## Existing automated compatibility coverage

- tests/test_conformance.py executes every case in tests/conformance/core.json against the Python reference interpreter.
- tests/native_conformance.py explicitly selects 31 shared fixtures for the C11 runtime and adds native-specific tests for UTF-8, typed collections, diagnostics, allocation growth and garbage collection.
- .github/workflows/tests.yml runs Python unit tests, CLI version checks, the native build, native smoke tests and the native shared-conformance runner.

The native runner's explicit allowlist is intentional: unsupported shared fixtures are not silently treated as passing. As native support expands, add a fixture to its allowlist only after the native implementation passes it.

## Parity policy

1. A feature is not portable until it is specified and tested in shared fixtures.
2. A Python-only or native-only feature must be labelled as such in documentation.
3. Do not weaken or skip an existing fixture to make an implementation appear conformant.
4. Add positive, negative, boundary and diagnostic cases for each new core feature.
5. Keep AI/agent host APIs behind explicit capabilities; native parity must not silently grant host access.