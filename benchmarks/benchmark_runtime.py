"""Reproducible CLI microbenchmarks for the Python and C11 runtimes.

Usage: python benchmarks/benchmark_runtime.py ./build/forever-native
"""
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NATIVE = Path(sys.argv[1] if len(sys.argv) > 1 else "build/forever-native")
if not NATIVE.is_absolute():
    NATIVE = (ROOT / NATIVE).resolve()

WORKLOADS = {
    "integer-loop-5000": """let i = 0
let total = 0
while i < 5000 {
    total = total + i
    i = i + 1
}
print total
""",
    "typed-list-loop-2000": """list<int> values = [3, 5, 7, 11, 13, 17, 19, 23]
let i = 0
let total = 0
while i < 2000 {
    total = total + values[i % 8]
    i = i + 1
}
print total
""",
    "recursive-fibonacci-12": """fn fib(n) {
    if n <= 1 {
        return n
    }
    return fib(n - 1) + fib(n - 2)
}
print fib(12)
""",
}


def invoke(command, source):
    return subprocess.run(
        command, cwd=ROOT, input=None, text=True, capture_output=True,
        check=False,
    )


def measure(command, source, repeats):
    samples = []
    for _ in range(repeats):
        start = time.perf_counter()
        result = invoke(command + [str(source)], source)
        elapsed = (time.perf_counter() - start) * 1000.0
        if result.returncode != 0:
            raise SystemExit(
                f"benchmark command failed ({command[0]}): "
                f"{result.stderr.strip()}"
            )
        samples.append(elapsed)
    return statistics.median(samples)


def main():
    if not NATIVE.is_file():
        raise SystemExit(f"native executable not found: {NATIVE}")
    repeats = 7
    with tempfile.TemporaryDirectory(prefix=".forever-benchmark-", dir=ROOT) as temp:
        directory = Path(temp)
        for name, program in WORKLOADS.items():
            source = directory / (name + ".fr")
            source.write_text(program, encoding="utf-8")
            native_check = invoke([str(NATIVE), str(source)], source)
            python_check = invoke([sys.executable, "-m", "forever.cli", str(source)], source)
            if native_check.returncode != 0 or python_check.returncode != 0:
                raise SystemExit(
                    f"{name}: correctness precheck failed; "
                    f"native={native_check.stderr!r}, python={python_check.stderr!r}"
                )
            if native_check.stdout != python_check.stdout:
                raise SystemExit(
                    f"{name}: runtime output mismatch; "
                    f"native={native_check.stdout!r}, python={python_check.stdout!r}"
                )

            native_ms = measure([str(NATIVE)], source, repeats)
            python_ms = measure([sys.executable, "-m", "forever.cli"], source, repeats)
            ratio = python_ms / native_ms if native_ms else float("inf")
            print(
                f"BENCHMARK {name} repeats={repeats} "
                f"native_median_ms={native_ms:.3f} "
                f"python_median_ms={python_ms:.3f} "
                f"python_over_native={ratio:.2f}x"
            )


if __name__ == "__main__":
    main()
