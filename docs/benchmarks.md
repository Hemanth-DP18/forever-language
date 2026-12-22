# Python/native runtime benchmarks

## Method

Run from the repository root after building the native runtime:

```sh
make native
python benchmarks/benchmark_runtime.py ./build/forever-native
```

The harness runs each program on both runtimes, verifies identical standard output before timing, then reports the median of seven process-level runs. It uses the same source files and host machine for each comparison. The reported ratio is Python median time divided by native median time; values above 1 mean the native runtime was faster for that workload.

## Workloads

- **integer-loop-5000:** 5,000 loop iterations with integer addition and mutable bindings.
- **typed-list-loop-2000:** 2,000 iterations combining typed-list indexing, modulo and integer accumulation.
- **recursive-fibonacci-12:** recursive named-function calls and conditional returns.

These are small CLI microbenchmarks, not a broad performance characterization. Process startup is included. Results are sensitive to runner CPU, compiler, Python version, load and build flags. They do not justify general performance claims.

## CI baseline

The benchmark harness is run in GitHub Actions and prints raw medians in the workflow log. First measured CI run: 2026-12-22 UTC on GitHub-hosted ubuntu-latest, Python 3.12, using the repository's default C compiler and optimized C11 flags (-O2). Exact compiler patch version is not captured by this workflow.

| Workload | Native median (ms) | Python median (ms) | Python/native |
|---|---:|---:|---:|
| integer-loop-5000 | 2.016 | 63.044 | 31.28x |
| typed-list-loop-2000 | 1.436 | 48.357 | 33.67x |
| recursive-fibonacci-12 | 0.766 | 36.997 | 48.28x |

These values are one hosted-runner snapshot, not stable guarantees. The native executable was faster on all three selected workloads in this run, but process startup is included and the workload set is intentionally small. Do not generalize these ratios to other programs or hardware; rerun the harness on the target system before making performance decisions.
