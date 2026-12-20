# Forever bytecode optimizer (v1.39)

The optimizer is an optional, deterministic pass pipeline over the v1 bytecode contract, with a narrowly scoped AST inlining pass before code generation. It does not change default execution.

## Pass order

1. **Safe constant folding:** fold literal unary and binary operations only when evaluation succeeds and produces a supported immutable primitive. Potentially failing expressions (for example division by zero or incompatible operand types) remain unchanged so runtime error timing and messages are preserved.
2. **Dead-code removal:** build instruction-level reachability from entry point 0. Unreachable instructions are removed after unconditional jumps and returns; all jump and iterator-exhaustion targets are remapped.
3. **Simple inlining:** before bytecode generation, inline only functions with exactly one return statement, a pure expression body using only parameters/literals, and literal-only call arguments. Functions with side effects, nonliteral arguments, multiple statements, or unsupported constructs are not inlined.

## API

- `fold_constants(code)`
- `remove_unreachable(code)`
- `optimize_code(code)`
- `optimize_ast(statements)`
- `compile_optimized(statements, name="<main>")`

The optimizer returns new immutable code objects and AST structures; it does not mutate caller inputs.

## Benchmark gate

`benchmarks/optimizer_bench.py` compares the unoptimized and optimized VM on a deterministic loop workload. CI requires the optimized instruction stream to be smaller and the median runtime to remain within the documented 1.5x regression ceiling. This is a coarse regression guard, not a published performance claim. Benchmarks report measurements rather than promising a speedup on every program.
