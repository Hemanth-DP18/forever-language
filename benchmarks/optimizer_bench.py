"""Deterministic bytecode optimizer benchmark and coarse CI regression gate."""
import argparse
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from forever.bytecode import compile_ast
from forever.bytecode_vm import BytecodeVM
from forever.lexer import Lexer
from forever.optimizer import optimize_code
from forever.parser import Parser


SOURCE = """let total = 0
let index = 0
while index < 3000 {
    total = total + (3 * 7 + 1)
    index = index + 1
}
print total
"""


def median_runtime(code, repeats=7):
    samples = []
    for _ in range(repeats):
        vm = BytecodeVM(output=lambda _value: None)
        started = time.perf_counter()
        vm.run(code)
        samples.append(time.perf_counter() - started)
    return statistics.median(samples)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true",
                        help="enforce the instruction-size and 1.5x runtime regression gates")
    args = parser.parse_args()

    tree = Parser(Lexer(SOURCE).tokenize()).parse()
    baseline = compile_ast(tree, name="optimizer-benchmark")
    optimized = optimize_code(baseline)

    # Warm both paths before collecting the measured samples.
    BytecodeVM(output=lambda _value: None).run(baseline)
    BytecodeVM(output=lambda _value: None).run(optimized)
    baseline_seconds = median_runtime(baseline)
    optimized_seconds = median_runtime(optimized)
    ratio = optimized_seconds / baseline_seconds if baseline_seconds else 1.0

    print(f"baseline instructions: {len(baseline.instructions)}")
    print(f"optimized instructions: {len(optimized.instructions)}")
    print(f"baseline median seconds: {baseline_seconds:.6f}")
    print(f"optimized median seconds: {optimized_seconds:.6f}")
    print(f"optimized/baseline ratio: {ratio:.3f}")

    if args.check:
        if len(optimized.instructions) >= len(baseline.instructions):
            raise SystemExit("optimizer regression: instruction stream did not shrink")
        if ratio > 1.5:
            raise SystemExit(
                f"optimizer regression: optimized runtime is {ratio:.3f}x baseline (limit 1.5x)"
            )


if __name__ == "__main__":
    main()
