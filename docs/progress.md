# Development progress

**Current development baseline:** 1.46.0 (feature branch; not yet merged to `main`)  
**Active branch:** `v1.46-formatter-linter` (stacked on `v1.45-language-server`)  
**Latest verified implementation commit:** [680144e9](https://github.com/Hemanth-DP18/forever-language/commit/680144e9c0781921b6a17c493e2135b3d1882c72)  
**Latest verified CI:** [Run 50591323074](https://github.com/Hemanth-DP18/forever-language/actions/runs/50591323074) — passed: 383 Python tests, CLI, optimizer benchmark, native build/smoke, 31 shared + 23 native-specific + 4 malformed UTF-8 cases, and ASan/UBSan/leak checks.  
**Main branch remains:** 1.22.0 at [11c8e332](https://github.com/Hemanth-DP18/forever-language/commit/11c8e332cb6c0c9425f63ba924c77f47a3729991); PRs #48–#55 remain open and must merge in dependency order.

## Release inventory

- **1.22.0:** verified current release.
- **1.23–1.34:** unverified. No release tags or commits for these versions were established by the resume inspection; they are not marked complete.
- **1.35–2.0:** planned below; no future milestone is complete until its implementation and CI evidence are recorded here.

## Phase 2 milestone tracking

| Version | Status | Tests / evidence | PR | Blockers / remaining |
|---|---|---|---|---|
| 1.35 | Implementation complete; PR open | Run [50582479793](https://github.com/Hemanth-DP18/forever-language/actions/runs/50582479793): 250 Python tests; CLI; native build/smoke; 31 shared + 23 native-specific + 4 malformed UTF-8 cases — all passed | [PR #48](https://github.com/Hemanth-DP18/forever-language/pull/48) | Review/merge pending; compiler intentionally covers documented subset only |
| 1.36 | Implementation complete; PR open | Run [50582653259](https://github.com/Hemanth-DP18/forever-language/actions/runs/50582653259): 262 Python tests; CLI; native build/smoke; 31 shared + 23 native-specific + 4 malformed UTF-8 cases — all passed | [PR #49](https://github.com/Hemanth-DP18/forever-language/pull/49) | Review/merge pending; VM covers compiler-supported subset only |
| 1.37 | Blocked; blocker documented | Run [50582749325](https://github.com/Hemanth-DP18/forever-language/actions/runs/50582749325) passed docs/contract CI; native VM implementation remains blocked by missing C AST and bytecode interchange | [PR #50](https://github.com/Hemanth-DP18/forever-language/pull/50) | Requires stable bytecode interchange or a C AST/lowering pipeline |
| 1.38 | Implementation complete; PR open | Run [50583005317](https://github.com/Hemanth-DP18/forever-language/actions/runs/50583005317): 262 Python tests; CLI; native build/smoke; 31 shared + 23 native-specific + 4 malformed UTF-8 cases; ASan/UBSan + leak detection — all passed | [PR #51](https://github.com/Hemanth-DP18/forever-language/pull/51) | Review/merge pending; sanitizer coverage is not proof of universal leak freedom |
| 1.39 | Implementation complete; PR open | Run [50583294788](https://github.com/Hemanth-DP18/forever-language/actions/runs/50583294788): 271 Python tests; CLI; optimizer benchmark; native build/smoke; 31 shared + 23 native-specific + 4 malformed UTF-8 cases; ASan/UBSan/leak checks — all passed | [PR #52](https://github.com/Hemanth-DP18/forever-language/pull/52) | Review/merge pending; inlining intentionally limited to pure single-return/literal-argument functions |
| 1.40 | Implementation extended; PR open | Head [a054ecdb](https://github.com/Hemanth-DP18/forever-language/commit/a054ecdb0ec99312fff1c10e4d0ac7448d07de0d), run [50586457164](https://github.com/Hemanth-DP18/forever-language/actions/runs/50586457164): 288 Python tests; CLI; optimizer benchmark; native build/smoke; 31 shared + 23 native-specific + 4 malformed UTF-8 cases; ASan/UBSan/leak checks — all passed | [PR #53](https://github.com/Hemanth-DP18/forever-language/pull/53) | Python checker supports annotated functions and inferred generics; explicit type arguments, bounds, overloads, class/interface method annotations and native checker parity remain out of scope; not merged to main |
| 1.41 | In progress; PR open | Run [50587776711](https://github.com/Hemanth-DP18/forever-language/actions/runs/50587776711): 313 Python tests; CLI; optimizer benchmark; native build/smoke; 31 shared + 23 native-specific + 4 malformed UTF-8 cases; ASan/UBSan/leak checks — all passed | [PR #54](https://github.com/Hemanth-DP18/forever-language/pull/54) | Fixed-length list destructuring, structural list/wildcard/binding match patterns, collection `iter`/`next`, and lazy top-level `yield` generators implemented in Python; bytecode compiler rejects structural patterns explicitly; generator creation is not bytecode-compiler supported; no native parity claimed |
| 1.42 | In progress; feature branch | Run [50588794635](https://github.com/Hemanth-DP18/forever-language/actions/runs/50588794635): 336 Python tests; CLI; optimizer benchmark; native build/smoke; 31 shared + 23 native-specific + 4 malformed UTF-8 cases; ASan/UBSan/leak checks — all passed | PR pending | Offline local registry, deterministic manifest/lockfile, SHA-256 verification, package install/verify commands and explicit namespaced function/variable exports implemented in Python; transitive solving, remote registry, class exports and native parity remain outstanding |
| 1.43 | In progress; feature branch | Run [50589473425](https://github.com/Hemanth-DP18/forever-language/actions/runs/50589473425): 349 Python tests; CLI; optimizer benchmark; native build/smoke; 31 shared + 23 native-specific + 4 malformed UTF-8 cases; ASan/UBSan/leak checks — all passed | PR pending | Host-registered FFI is implemented in Python with default denial, fixed signatures, type validation, shared module call budget and audit metadata; native C11 FFI and bytecode support remain outstanding |
| 1.44 | Not started | — | — | Native or WASM target |
| 1.45 | Not started | — | — | LSP |
| 1.46 | In progress; feature branch | Run [50591323074](https://github.com/Hemanth-DP18/forever-language/actions/runs/50591323074): 383 Python tests; CLI; optimizer benchmark; native build/smoke; 31 shared + 23 native-specific + 4 malformed UTF-8 cases; ASan/UBSan/leak checks — all passed | PR pending | Comment-preserving idempotent formatter, fmt check/write CLI, conservative linter with type/control-flow/no-effect diagnostics and strict mode; nested source spans, unused-variable analysis, autofixes and configurable rules remain outstanding |
| 1.47 | Not started | — | — | CLI debugger |
| 1.48 | Not started | — | — | Generated docs site, tour, stdlib reference |
| 1.49 | Not started | — | — | VS Code and syntax grammar |
| 1.50 | Not started | — | — | Tensor/autograd/model I/O |
| 1.51 | Not started | — | — | Sandboxed auditable agent runtime |
| 1.52 | Not started | — | — | Optional hardware backends; simulator CI |
| 1.53 | Not started | — | — | Forever lexer and equivalence tests |
| 1.54 | Not started | — | — | Forever parser and equivalence tests |
| 1.55 | Not started | — | — | Forever bytecode compiler |
| 1.56 | Not started | — | — | Reproducible self-hosting bootstrap |
| 1.57 | Not started | — | — | Fuzzing and security review |
| 1.58 | Not started | — | — | Spec freeze and migration policy |
| 2.0 | Not started | — | — | Release candidate artifacts and packaging |

## Current milestone notes

The v1.40 gradual checker work is on `v1.40-gradual-types-checker`, stacked on the v1.39 branch. PR #53 is open. The latest feature/documentation head c2434c3 passed CI run 50584503822: all 281 Python tests, CLI, optimizer benchmark, native build/smoke, 31 shared core cases, 23 native-specific cases, 4 malformed UTF-8 cases, and ASan/UBSan/leak checks. The benchmark measured 23 to 19 instructions and a 0.663 optimized/baseline median runtime ratio on this runner; this is workload-specific, not a general performance claim. The checker supports primitive and recursive list/dictionary annotations, assignments, common operators and indexing. It is deliberately partial: function parameter/return annotations and user-defined generic functions are not yet parsed or checked.

The v1.39 optimizer work is on `v1.39-bytecode-optimizer`, based on the v1.38 memory-verification branch, with PR #52 open. CI run 50583294788 passed all 271 Python tests, CLI, optimizer benchmark, native build/smoke, 31 shared core fixtures, 23 native-specific cases, 4 malformed UTF-8 cases, and ASan/UBSan/leak checks. The deterministic benchmark reduced the tested bytecode from 23 to 19 instructions and recorded an optimized/baseline median runtime ratio of 0.689 on that runner; this is a workload-specific measurement, not a general performance claim.

The v1.36 Python VM work is on `v1.36-python-bytecode-vm`, stacked on the v1.35 compiler branch. PR #49 is open against that branch. CI run 50582653259 passed all 262 Python tests, CLI check, native build/smoke, 31 shared core fixtures, 23 native-specific cases and 4 malformed UTF-8 cases. The VM remains opt-in and delegates built-ins, object operations, host tools and capability checks to the existing reference runtime.

The v1.37 native VM investigation is on `v1.37-native-bytecode-vm`. The native C runtime currently tokenizes and executes source directly in a mutable parser/evaluator; it does not expose an AST or consume the Python `CodeObject`. The v1.35 contract is explicitly in-memory and has no serialized interchange format. Implementing a C VM without first defining that boundary would create an untested second bytecode dialect, so v1.37 is recorded as blocked in `docs/blockers.md` and work proceeds to the next milestone as requested.

The v1.38 memory verification work is on `v1.38-native-memory-stress`, with PR #51 open against the v1.37 branch. CI run 50583005317 passed 262 Python tests, CLI, native build/smoke, 31 shared fixtures, 23 native-specific cases, 4 malformed UTF-8 cases, and the same native smoke/conformance suites under AddressSanitizer and UndefinedBehaviorSanitizer with leak detection enabled.

The v1.35 work is on `v1.35-bytecode-design`, based on `main`, with PR #48 open. CI run 50582479793 passed all 250 Python tests, CLI check, native build and smoke tests, 31 shared core fixtures, 23 native-specific cases, and 4 malformed UTF-8 cases. The bytecode compiler is additive: the existing tree-walking interpreter remains the compatibility reference and normal execution path. The compiler explicitly rejects AST constructs not yet represented in the bytecode contract; it does not silently change their execution path.

## Update policy

After every milestone, record the exact branch, PR, commit, CI run, test counts/results, and open issues. Every five completed milestones, add a short report to `docs/status.md`. A missing record is not evidence of completion.
