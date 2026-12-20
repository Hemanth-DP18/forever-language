# Changelog

## 1.49.0 — Visual Studio Code extension (in development)

- Add .fr language registration, TextMate grammar, editor bracket/indentation settings and snippets.
- Add an LSP client that launches the configured Forever CLI with an argument array.
- Pin the extension-only language client dependency; no new core runtime dependency.
- Marketplace publishing, debugger adapter, semantic tokens, formatting and code actions remain outstanding.


## 1.48.0 — Generated documentation site (in development)

- Add a deterministic Markdown documentation generator using the Python standard library.
- Generate project index, language tour, standard-library reference, tooling reference and navigation.
- Add forever docs --output and exact-content --check mode.
- HTML theme, search, docstring extraction, versioned publishing and interactive playground remain outstanding.


## 1.47.0 — Source-level debugger (in development)

- Add parser-recorded statement locations and interpreter debugger hooks.
- Add `forever debug` with step, next, continue, line breakpoints, variable inspection, locals, where and quit.
- Keep debugger inspection read-only; arbitrary expression evaluation is not supported.
- Imported module internals, generators, native/bytecode/WASM debugging, call stacks and watch expressions remain outstanding.


## 1.46.0 — Formatter and linter (in development)

- Add deterministic, comment-preserving source formatting with check/write modes.
- Add a linter combining gradual type diagnostics with conservative control-flow and no-effect warnings.
- Add `forever fmt` and `forever lint` commands.
- Exact nested source spans, unused-variable analysis, autofixes and configurable rules remain outstanding.


## 1.45.0 — Language Server Protocol (in development)

- Add a dependency-free stdio JSON-RPC LSP server with initialize/shutdown/exit.
- Add full-document open/change/close synchronization and syntax/static-check diagnostics.
- Add keyword, builtin and type completion and hover documentation.
- Honor UTF-16 editor positions and ignore stale document versions.
- Workspace indexing, semantic tokens, rename, definition, formatting and debugger support remain outstanding.


## 1.44.0 — Native/WASM compilation targets (in development)

- Add a conservative WebAssembly Text backend for signed 64-bit integer and Boolean programs.
- Support local variables, basic arithmetic/comparisons, if/else, while, C-style for, break/continue and numeric output.
- Add `forever compile --target wasm` to emit `.wat`.
- Reject unsupported constructs explicitly; binary WASM emission, validation, WASI, strings, floats, functions, modules and native parity remain outstanding.


## 1.43.0 — Permission-gated C FFI (in development)

- Add host-registered `ffi_call(library, symbol, arguments)` to the Python reference runtime.
- Keep FFI disabled by default; the host must explicitly enable it and supply an exact-signature allowlist.
- Validate signed 64-bit integers, finite 64-bit floats, Booleans, UTF-8 strings and void returns.
- Share FFI call budgets and metadata-only audit logs across module namespaces.
- Arbitrary dynamic loading, raw pointers, callbacks and native C11 FFI parity are not implemented.


## 1.42.0 — Module system v2 and packages (in development)

- Add `forever.json` project manifests, deterministic `forever.lock.json` lockfiles, and an offline local registry index.
- Add `forever package lock`, `install`, and `verify` commands with SemVer range selection and SHA-256 package-tree integrity checks.
- Add namespaced relative/package imports and explicit exported function/variable declarations.
- Isolate namespace modules, cache repeated imports, report circular dependencies, and share host-tool call limits across module interpreters.
- Remote registry access, transitive dependency solving, class exports, signatures and native C11 parity remain out of scope.


## 1.41.0 — Pattern matching, destructuring and generators (in development)

- Added fixed-length list destructuring declarations with right-hand evaluation exactly once and validation before binding.
- Extended the Python reference interpreter's existing literal `match` statement with wildcard, nested fixed-length list and local binding patterns.
- Preserved the existing literal-match AST payload for bytecode compatibility; the bytecode compiler explicitly rejects structural match patterns until its instruction contract is extended.
- Added checker inference for destructured list items and match-bound list elements.
- Lazy generators and iterator exhaustion semantics remain unimplemented.


## 1.35.0 — Bytecode compiler foundation

- Added an implementation-neutral initial bytecode contract in `docs/bytecode.md`.
- Added a deterministic AST-to-bytecode compiler for the documented initial subset.
- Added explicit compile errors for AST constructs not yet represented by the bytecode contract.
- Kept the tree-walking interpreter as the default execution path and compatibility reference.
- No bytecode VM or serialized bytecode format is included yet; those are planned for 1.36 and later.

## 1.36.0 — Python bytecode VM

- Added a Python stack VM for the v1 bytecode contract.
- Reused the reference runtime for built-ins, variables, object operations, host tools and capability checks.
- Added output-equivalence tests against the tree-walking interpreter for the compiler-supported subset.
- Added an instruction limit and VM stack/iterator integrity checks.
- The VM remains opt-in; the tree-walking interpreter remains the default.

## 1.38.0 — Native memory stress and sanitizer verification

- Expanded repeated allocation and tracing-GC stress workloads.
- Added AddressSanitizer and UndefinedBehaviorSanitizer builds to CI.
- Enabled leak detection and ran native smoke plus shared/native-specific conformance under sanitizers.
- Documented the limits of the tracing heap and process-lifetime allocation arena; no claim of universal leak freedom is made.

## 1.39.0 — Bytecode optimizer

- Added safe literal constant folding and instruction-level unreachable-code removal.
- Added constrained inlining for pure single-return functions called with literal arguments.
- Added optimizer unit tests and a deterministic benchmark with a 1.5x runtime regression ceiling in CI.
- The optimizer is opt-in; potentially failing expressions and effectful functions are not folded or inlined.

## 1.40.0 — Gradual static checker

- Added an optional `forever check program.fr` command.
- Added static diagnostics for annotated primitive and recursive list/dictionary types, assignments, common operators and indexing.
- Preserved dynamic behavior for unannotated or unknown types; runtime checking and normal execution remain unchanged.
- Added optional function parameter and return annotations, plus inferred function-local generic parameters.
- Added static checking for known argument types, arity, annotated return expressions, forward calls and recursive signatures.
- Preserved unannotated dynamic functions and runtime behavior; generic bounds, explicit type arguments and class/interface method annotations remain out of scope.
