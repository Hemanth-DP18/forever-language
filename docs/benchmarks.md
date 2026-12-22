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

The benchmark harness is run in GitHub Actions and prints raw medians in the workflow log. Record the runner date, OS, Python version, compiler and exact values below after a successful run.

| Workload | Native median (ms) | Python median (ms) | Python/native |
|---|---:|---:|---:|
| integer-loop-5000 | Pending CI measurement | Pending CI measurement | Pending |
| typed-list-loop-2000 | Pending CI measurement | Pending CI measurement | Pending |
| recursive-fibonacci-12 | Pending CI measurement | Pending CI measurement | Pending |

No performance claim should be made from this baseline alone.
