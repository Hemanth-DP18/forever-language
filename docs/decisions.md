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


## ADR-0010 — Initial bytecode contract and additive compiler

- **Status:** Accepted
- **Date:** 2026-12-20
- **Decision:** Introduce an in-memory version-1 stack bytecode code object with an ordered constant pool, explicit instructions and instruction-index jump targets. The v1.35 compiler is additive and rejects AST forms outside its documented coverage. Existing tree-walking execution remains the compatibility reference and default path.
- **Reason:** A small explicit contract can be tested before either VM exists, while avoiding premature serialization, ABI, GC, or native representation commitments.
- **Compatibility:** No existing source behavior or runtime path changes. Unsupported constructs continue to work in the interpreter and fail explicitly only when a caller requests bytecode compilation.
- **Consequences:** The Python VM in 1.36 and native VM in 1.37 must implement the documented stack effects and semantic requirements. Source spans, function frames, serialized bytecode and exception tables remain future work.


## ADR-0011 — Python bytecode VM reuses the reference runtime services

- **Status:** Accepted
- **Date:** 2026-12-20
- **Decision:** The Python bytecode VM executes the v1 bytecode instruction stream while delegating built-ins, variables, object model, host tools and permission checks to the existing `Interpreter` runtime object. The VM does not duplicate these service implementations.
- **Reason:** This keeps observable language and capability behavior aligned while the execution engine changes. It also avoids a second standard-library implementation.
- **Consequences:** The VM is an alternate engine for the compiler-supported subset, not a replacement for the tree-walking interpreter. Unsupported AST forms fail during compilation before execution. A configurable instruction limit bounds runaway VM loops.


## ADR-0012 — Function annotations and inferred generic functions

- **Status:** Accepted for the v1.40 checker extension
- **Date:** 2026-12-20
- **Decision:** Add opt-in function signatures using `fn identity<T>(value: T) -> T { ... }`. Parameter annotations use `name: Type`; return annotations use `-> Type`. Type expressions reuse the existing primitive names and recursive `list<T>` / `dict<K,V>` forms. A generic parameter name is declared in the function's `<...>` list and may occur recursively in parameter and return types.
- **Inference:** At a call site, infer each declared type parameter from corresponding argument positions and recursively unify collection shapes. Repeated occurrences of one type parameter must infer compatible types. An uninferable or dynamic argument remains dynamic rather than being guessed. This milestone does not add explicit type arguments at call sites, overloads, bounds, variance, or runtime monomorphization.
- **Checking:** Build function signatures before checking bodies so forward calls and recursion work. Check known argument/return incompatibilities and annotated returns; missing return paths remain compatible with the existing nullable runtime semantics and are not treated as proof of a non-null result. Function annotations are static-only and must not alter ordinary execution.
- **Compatibility:** Existing `fn name(parameters) { ... }` syntax remains valid. The interpreter must accept annotated declarations while ignoring static metadata at runtime. Methods and interface signatures remain unchanged in this extension unless separately specified.
- **Reason:** A small, inferable generic function system provides useful static guarantees without committing Forever to a full nominal or higher-kinded type system.
- **Consequences:** Tests must cover primitive and nested generic inference, repeated type variables, wrong arity, argument and return mismatches, recursion/forward references, dynamic escape hatches, and unchanged runtime behavior. Unsupported generic cases must be documented, not silently described as checked.



## ADR-0013 — Structural patterns, destructuring and lazy iteration

- **Status:** Accepted for v1.41 design; implementation in progress
- **Date:** 2026-12-20
- **Decision:** Extend the existing contextual `match` statement with structural list patterns, wildcard patterns and binding patterns. Add fixed-length list destructuring declarations. Preserve the existing literal `case` syntax and its first-match/no-fallthrough behavior.
- **Pattern semantics:** Within a list pattern, a bare identifier binds a value; `_` is a wildcard (including as a top-level case pattern); primitive literals compare using the existing match equality rules; list patterns match only lists of the same length and recursively match each element. Top-level bare-identifier patterns remain rejected to preserve the existing shared literal-match conformance contract. A pattern's bindings are local to its case body. Duplicate binding names in one pattern are parse errors. Alternative/or patterns, rest patterns, dictionary/object patterns and guards are deferred.
- **Destructuring:** `let [first, second] = values` binds exactly two values. The right side is evaluated once. A non-list or length mismatch raises a runtime error before any binding is made. Existing `let name = expression` remains unchanged.
- **Generators:** A function containing `yield expression` is a generator function. Calling it creates a lazy iterator; it does not execute the body immediately. Each `next(iterator)` resumes until the next yield. Exhaustion is represented by a stable explicit iterator result rather than conflating exhaustion with a yielded `null`. `for (item in iterable)` consumes the iterator and closes it on loop exit where supported.
- **Compatibility:** Existing list/string/dictionary foreach behavior and literal match behavior must remain unchanged. Generator functions are additive. The interpreter must reject `yield` outside a function and prevent a generator from being resumed after completion.
- **Reason:** Structural patterns and lazy iteration add expressive control flow without requiring a new object/type system or eager collection expansion.
- **Consequences:** Add parser diagnostics, runtime tests for atomic destructuring, nested patterns, scope isolation, lazy/resumed execution, early loop exit and exhaustion. Native C11 parity is not claimed until shared fixtures execute in the native runtime.

## ADR-0014 — Reproducible local packages and explicit module exports

- **Status:** Accepted for v1.42 design; implementation in progress
- **Date:** 2026-12-20
- **Decision:** Add a JSON project manifest `forever.json`, deterministic exact-version lockfile `forever.lock.json`, and a host-provided local registry index at `.forever/registry.json`. The first package workflow is offline by default: it resolves only packages already present in the local registry and installs verified source trees into `vendor/<name>/<version>/`.
- **Manifest:** Contains a format version, project name/version, entry file, and dependency constraints. Dependency names are normalized; versions use a documented SemVer subset. The resolver selects the highest locally available version satisfying the declared range and records the exact version and SHA-256 tree digest.
- **Lockfile:** Records the manifest digest, exact package versions, package entry files and content digests. Lock generation is deterministic. Install/verify must reject a stale manifest, missing package, path traversal, symlink escape or digest mismatch.
- **Imports:** Keep `import "relative/path.fr"` unchanged. Add package imports by stable package identity and optional namespace alias. Package modules expose only declarations explicitly marked `export`; internal module names do not leak into the caller. Repeated imports reuse a cached module namespace; cycles are reported with the dependency chain.
- **Registry and security:** The local registry is data supplied by the project/host, not an automatic network service. No HTTP access, shell commands, arbitrary install scripts, native build hooks or implicit code execution occur during resolution/install. A remote registry transport requires a separate permission and signature decision.
- **Reason:** Deterministic package identity and content verification are prerequisites for safe modules, portable builds and later remote distribution.
- **Consequences:** Preserve legacy imports and global behavior. Add tests for version selection, deterministic locks, stale manifests, tampered package trees, path/symlink escapes, export isolation, namespace calls, duplicate/circular dependencies and offline operation. Native package import parity is not claimed until shared fixtures are supported by the C11 runtime.
## ADR-0015 — Host-registered, permission-gated C FFI

- **Status:** Accepted for v1.43 design; implementation in progress
- **Date:** 2026-12-20
- **Decision:** Foreign calls are available only through a host-provided registry of named library/symbol entries with fixed signatures. Forever source cannot load arbitrary shared libraries, resolve arbitrary symbols, pass raw pointers or grant itself FFI permission.
- **Capability:** FFI is disabled by default. The embedding host must explicitly enable it and provide an allowlist registry. Each entry declares argument types, return type and a capability label. Module interpreters share the same registry, call budget and audit log.
- **Initial ABI types:** signed 64-bit integer, finite 64-bit float, Boolean, UTF-8 string and void. Values are checked before crossing the boundary and results are validated on return. No implicit coercions, pointers, structs, unions, callbacks, variadic calls or function pointers.
- **Safety:** No language-level `dlopen`, filesystem library search, arbitrary symbol lookup, raw memory access or native build hooks. Host call failures become structured Forever runtime errors. Calls are counted and audit records contain library/symbol/capability metadata, not argument values.
- **Native boundary:** The C11 host API will accept an explicitly constructed function table and per-entry signatures. It must not load libraries or expose pointers unless a later ADR defines a memory-safe ownership model.
- **Reason:** FFI is inherently powerful; host-controlled registration provides interoperability without allowing an untrusted program to expand its own authority.
- **Consequences:** Add denial-by-default, allowlist, signature, range, UTF-8, result-validation, budget, audit and module-isolation tests. Python FFI support does not imply native C11 parity.
## ADR-0016 — Conservative WebAssembly Text backend

- **Status:** Accepted for v1.44 initial backend
- **Date:** 2026-12-20
- **Decision:** Start with deterministic WebAssembly Text (WAT) output for a deliberately small numeric subset instead of pretending the entire dynamic language can be compiled. The first backend emits an exported `_start` function and imports `env.print_i64` for output.
- **Supported subset:** signed 64-bit integer and Boolean values; local declarations/assignments; addition, subtraction, multiplication, comparisons and unary operators; if/else, while, C-style for, break/continue and numeric print.
- **Unsupported constructs:** strings, floats, null, lists/dictionaries, functions/generators, classes, modules, FFI, dynamic values, foreach and operations whose semantics cannot yet be preserved. The compiler must fail with a named diagnostic, never silently approximate.
- **Execution model:** WAT is an intermediate artifact. This milestone does not bundle a WASM engine, validator, binary encoder or WASI runtime. The host must provide the `env.print_i64` import.
- **Reason:** A small, explicit and testable target creates a stable path to a real portable backend while preserving language semantics.
- **Consequences:** Tests validate generated WAT structure, control-flow labels, unsupported-feature diagnostics and CLI output. Binary emission, runtime imports and broader type support require later milestones.
## ADR-0017 — Dependency-free Language Server Protocol

- **Status:** Accepted for v1.45 design; implementation in progress
- **Date:** 2026-12-20
- **Decision:** Provide a standard JSON-RPC 2.0 LSP server over stdio using only the Python standard library. The first server supports initialize/shutdown/exit, full-document open/change/close synchronization, syntax and optional static-check diagnostics, completion and hover.
- **Diagnostics:** Lexer/parser errors are errors with source positions. Static checker diagnostics are warnings until the checker has stable source spans. Document versions are tracked; stale changes are ignored.
- **Completion and hover:** Use a static language keyword, builtin and type catalog. Do not execute the current document or invoke tools to provide editor assistance.
- **Security:** The server reads only document text sent by the editor. It does not run workspace code, access the network, install packages, or invoke FFI/agent tools. Workspace filesystem features require a later explicit capability design.
- **Reason:** A small dependency-free LSP gives editor integration without adding runtime dependencies or granting an editor process extra authority.
- **Consequences:** Test framing, message dispatch, malformed messages, document versioning, diagnostics, completion, hover and shutdown behavior. Semantic tokens, rename, go-to-definition, formatting and workspace indexing are deferred.
## ADR-0018 — Comment-preserving formatter and conservative linter

- **Status:** Accepted for v1.46 initial tooling
- **Date:** 2026-12-20
- **Decision:** Add a deterministic source formatter that validates with the parser and formats the token stream while preserving line comments. The lexer gains an opt-in comment-preservation mode; normal parser tokenization remains unchanged.
- **Formatting:** Normalize indentation to four spaces, spacing around operators/separators, braces and line endings. Preserve string values and comments. Blank-line layout may be compacted. The formatter must produce parseable, idempotent output.
- **Linting:** Combine the gradual type checker's diagnostics with conservative warnings for empty blocks, no-effect literal/variable expression statements, unreachable statements after return/break/continue, and loop control outside loops. Warnings do not alter execution.
- **CLI:** `forever fmt file.fr` prints; `--write` rewrites; `--check` checks without writing. `forever lint file.fr` reports warnings; `--strict` returns failure when warnings exist.
- **Reason:** Reliable formatting and actionable static warnings improve language usability without adding dependencies or changing runtime semantics.
- **Consequences:** Add idempotence, comment preservation, AST round-trip, CLI and lint behavior tests. Exact nested source spans, unused-variable analysis, autofixes and formatter configuration are deferred.
## ADR-0019 — Source-level interactive debugger

- **Status:** Accepted for v1.47 initial debugger
- **Date:** 2026-12-20
- **Decision:** Add parser-recorded one-based statement source locations and a debugger hook at interpreter statement boundaries. The interactive debugger supports step, next, continue, line breakpoints, variable inspection, locals, source location, help and quit.
- **Stepping:** Step enters executed nested statements. Next uses interpreter function-call depth to step over ordinary function calls. Continue runs until a breakpoint. Breakpoints use one-based source line numbers.
- **Inspection:** The debugger may display visible variable values and scopes but does not evaluate arbitrary expressions or execute user-provided debugger code.
- **Scope:** Initial CLI debugger runs the Python reference interpreter. Imported module internals, generators, native C11 runtime, bytecode VM and WASM output are not fully debugged in this milestone.
- **Reason:** Source-level stepping and safe variable inspection provide a usable debugging foundation without exposing an eval-like command surface.
- **Consequences:** Add tests for nested source locations, step/next behavior, breakpoints, inspection and quit. Call stacks, conditional breakpoints, watches, exception breakpoints and persistent debug sessions are deferred.
## ADR-0020 — Deterministic Markdown documentation generator

- **Status:** Accepted for v1.48 initial documentation site
- **Date:** 2026-12-20
- **Decision:** Generate a small Markdown documentation site using only the Python standard library. The generator produces an index, language tour, standard-library reference, tooling reference and navigation summary.
- **Determinism:** Generated output contains no timestamps, network-fetched content or environment-dependent paths. A check mode compares exact generated bytes without writing.
- **Reference content:** The standard-library catalog is a curated description of implemented built-ins and host-dependent capabilities. It must not imply that host permissions or optional providers are automatically available.
- **Reason:** A deterministic Markdown source site can be reviewed, versioned and published without adding a documentation framework dependency.
- **Consequences:** Add tests for deterministic output, required pages, file writing, drift detection and CLI behavior. HTML theme, API extraction, versioned deployment and interactive examples are deferred.
## ADR-0021 — Visual Studio Code extension integration

- **Status:** Accepted for v1.49 initial editor integration
- **Date:** 2026-12-20
- **Decision:** Provide a VS Code extension manifest, .fr language registration, TextMate grammar, editor bracket/indentation rules, starter snippets and a client for the existing stdio LSP server.
- **Client:** Use the VS Code language client package as an extension-only dependency. It is not a dependency of the Forever interpreter or core runtime.
- **Process launch:** Launch the configured executable with a separate argument array; default to the Forever CLI with the LSP argument. Do not construct shell commands from workspace content.
- **Scope:** Syntax highlighting and existing LSP diagnostics/completion/hover are supported. Marketplace publishing, debugging adapter integration, semantic tokens, formatting and code actions are deferred.
- **Reason:** A small editor extension makes the language approachable without changing runtime architecture or adding core dependencies.
- **Consequences:** Validate extension JSON, grammar JSON, snippets, manifest settings and JavaScript syntax in CI. The extension is locally packageable but is not considered Marketplace-published.