# Phase 2 status report — 1.35 to 1.39

**Date:** 2026-12-20  
**Baseline entering this range:** 1.22.0  
**Current implementation branch:** `v1.39-bytecode-optimizer`

## Completed

- **1.35 — Bytecode design/compiler foundation:** in-memory v1 instruction contract, deterministic AST compiler for a documented subset, compiler unit tests and preview example. PR #48; CI passed 250 Python tests and all existing native checks.
- **1.36 — Python bytecode VM:** optional stack VM reusing reference runtime services, instruction limit and equivalence tests. PR #49; CI passed 262 Python tests and all native checks.
- **1.38 — Native memory verification:** expanded 2,048-iteration allocation/GC stress and ASan/UBSan/leak-detection CI target. PR #51; CI passed 262 Python tests and all native checks under normal and sanitizer builds.
- **1.39 — Bytecode optimizer:** safe constant folding, reachability-based dead-code removal, constrained pure-function inlining, benchmark and CI regression gate. PR #52; CI passed 271 Python tests and all native/sanitizer checks. Benchmark on the CI runner reduced bytecode from 23 to 19 instructions and measured 0.689 optimized/baseline median runtime ratio.

## Blocked

- **1.37 — Native C bytecode VM:** PR #50 documents the blocker. The native runtime directly tokenizes and evaluates source; it has no C AST/lowering interface. The Python bytecode contract is in-memory only and has no portable interchange encoding. A C VM without resolving that boundary would create a divergent implementation.

## Failing

- No failing tests remain on the latest verified 1.39 commit.
- Earlier failures during development were corrected: compiler fixture syntax/version assertions, iterator/match stack contract details, memory stress variable reuse and expected output, optimizer jump remapping, and benchmark import path. No tests were deleted or weakened.

## Risks

- The v1.35 compiler and v1.36 VM cover a deliberately limited AST subset. The tree-walking interpreter remains the compatibility reference/default.
- Native non-managed allocations remain process-lifetime arena allocations; sanitizers validate exercised paths but do not prove universal leak freedom.
- Optimizer inlining is intentionally restricted to pure one-return functions with literal arguments. Full function/closure bytecode support remains future work.
- PRs are stacked; merge order/dependency is important.

## Next steps

1. Resolve the v1.37 interchange/C-AST blocker before claiming native VM parity.
2. Continue with 1.40 gradual generics/type annotations and `forever check`.
3. Keep Python/native/sanitizer/benchmark CI green; do not promote experimental paths to defaults until parity is demonstrated.
