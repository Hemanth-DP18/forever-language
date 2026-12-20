# Development progress

**Current baseline:** 1.22.0  
**Active branch:** `v1.35-bytecode-design`  
**Last verified baseline commit:** [11c8e332](https://github.com/Hemanth-DP18/forever-language/commit/11c8e332cb6c0c9425f63ba924c77f47a3729991)  
**Baseline CI:** [Run 50581998000](https://github.com/Hemanth-DP18/forever-language/actions/runs/50581998000) — passed (Python tests, CLI, native build/smoke, shared native conformance).

## Release inventory

- **1.22.0:** verified current release.
- **1.23–1.34:** unverified. No release tags or commits for these versions were established by the resume inspection; they are not marked complete.
- **1.35–2.0:** planned below; no future milestone is complete until its implementation and CI evidence are recorded here.

## Phase 2 milestone tracking

| Version | Status | Tests / evidence | PR | Blockers / remaining |
|---|---|---|---|---|
| 1.35 | In progress | Baseline CI passed; milestone CI pending | — | Bytecode compiler scope and verification |
| 1.36 | Not started | — | — | Python bytecode VM; tree-walker equivalence |
| 1.37 | Not started | — | — | Native C bytecode VM; shared fixtures |
| 1.38 | Not started | — | — | Native memory/leak/stress tests |
| 1.39 | Not started | — | — | Optimizer and reproducible benchmarks |
| 1.40 | Not started | — | — | Generics, annotations, optional checker |
| 1.41 | Not started | — | — | Pattern matching, destructuring, generators |
| 1.42 | Not started | — | — | Packages, versions, lockfile, registry |
| 1.43 | Not started | — | — | Permission-gated C FFI |
| 1.44 | Not started | — | — | Native or WASM target |
| 1.45 | Not started | — | — | LSP |
| 1.46 | Not started | — | — | Formatter and linter |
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

The v1.35 work is on `v1.35-bytecode-design`, based on `main`. The bytecode compiler is additive: the existing tree-walking interpreter remains the compatibility reference and normal execution path. The first compiler increment will explicitly reject AST constructs not yet represented in the bytecode contract; it will not silently change their execution path.

## Update policy

After every milestone, record the exact branch, PR, commit, CI run, test counts/results, and open issues. Every five completed milestones, add a short report to `docs/status.md`. A missing record is not evidence of completion.
