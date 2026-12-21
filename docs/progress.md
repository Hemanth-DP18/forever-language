# Forever engineering progress

**Audit date:** 2026-12-21  
**Audited baseline:** `main` at `e4eff8c3cdb9a72c93c84f288ad8fa3eaf1fd997`  
**Document purpose:** Record verified repository state and the next engineering gate. This file is an audit log, not a claim that unfinished implementation work is complete.

## Verified baseline

- README identifies the project as Forever 1.31.0.
- FLS 1.0 defines the Python reference-language profile; it does not claim full C11 parity.
- The Python interpreter remains the complete reference implementation.
- The C11 runtime executes a deliberately supported subset of `.fr`.
- The native IR v1 has numeric and typed Boolean operations, forward-only conditional branch/jump operations, a verifier, and a typed executor.
- The native source-to-IR compiler supports a bounded numeric/Boolean multi-statement subset and a first source-level `if/else` form. It is not a full compiler for FLS 1.0.
- The feature-parity matrix explicitly distinguishes shared, Python-only, native-only, partial, and missing capabilities.
- The shared fixture file contains 46 cases at this audit baseline. The Python runner executes the full fixture set; the native runner uses an explicit supported-case allowlist.
- The workflow runs Python unit tests, CLI version checks, native build/smoke tests, native IR tests, and native shared-conformance checks.

## CI evidence

The latest observed GitHub Actions run at audit time was run **1619**, for commit `e4eff8c3cdb9a72c93c84f288ad8fa3eaf1fd997`. Its conclusion was **success**.

A passing workflow proves only that the checks configured in that workflow passed. It does not prove complete FLS 1.0 conformance, full native parity, self-hosting, or Python independence.

## Current engineering risks

1. **Control-flow verification is intentionally restrictive.** The IR verifier rejects register definitions after the first control-flow instruction. This supports the current simple branch shape but blocks general nested control flow and branch-local value production.
2. **No general control-flow graph (CFG) validation exists yet.** The next compiler milestone needs explicit basic-block boundaries, successor validation, reachability checks, and definite-definition analysis before nested branches and value merging are safe.
3. **Native feature parity is incomplete.** The parity matrix lists Python-only classes/object features and agent/task APIs, as well as missing function values, closures, string slicing/interpolation, concurrency, package management, and hardware APIs.
4. **Native AI/ML training is narrower than the reference implementation.** Multi-hidden-layer training, softmax classifier training, mini-batch/Adam optimizers, and early stopping are not yet available natively.
5. **Self-hosting has not started as a verified bootstrap.** No compiler-in-Forever bootstrap or deterministic rebuild gate is established.

## Next implementation milestone

**Native compiler: general CFG verification and nested conditional support.**

Required order:

1. Define and document the IR control-flow invariants without changing existing IR v1 opcode values or existing valid program behavior.
2. Add verifier tests for invalid branch targets, malformed control-flow layouts, unreachable blocks, and registers used before definition on any incoming path.
3. Implement CFG construction and forward data-flow analysis for definite register initialization.
4. Extend execution tests to nested conditionals and both branch outcomes.
5. Extend source lowering only after verifier/executor invariants are proven.
6. Add shared `.fr` fixtures only for syntax whose behavior is supported by both runtimes; keep native-only tests clearly labelled.
7. Run the complete CI workflow and update the feature-parity matrix and roadmap only for verified behavior.

## Completion policy

Do not mark a feature complete because it parses or because one happy-path example runs. Require positive, negative, boundary, and diagnostic tests; compatibility with existing fixtures; documentation; and passing CI. Do not claim self-hosting or Python independence until a reproducible bootstrap passes in CI.
