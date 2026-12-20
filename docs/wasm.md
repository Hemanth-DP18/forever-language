# WebAssembly target (v1.44)

## Usage

```bash
forever compile --target wasm program.fr -o program.wat
```

The initial backend emits WebAssembly Text (WAT), not a `.wasm` binary. It does not execute the output. A host or external WAT assembler must provide the imported output function:

```wat
(import "env" "print_i64" (func $print_i64 (param i64)))
```

## Supported subset

- signed 64-bit integer and Boolean literals;
- local `let`, `int`/`bool` declarations and assignment;
- `+`, `-`, `*`, equality and signed integer comparisons;
- unary `+`, `-` and `not`;
- `print` of numeric/Boolean values;
- `if`/`else`, `while`, C-style `for`, `break` and `continue`.

Conditions use zero/non-zero truthiness. Boolean values are represented as i64 0 or 1. Comparison results are widened from WebAssembly i32 to i64 so all Forever expression values use one local representation. Addition, subtraction and multiplication emit signed-overflow checks and trap rather than silently wrapping.

## Explicit limitations

Strings, floats, null, lists, dictionaries, functions, generators, classes, modules, FFI, foreach loops, dynamic values, division/modulo and logical short-circuit operators are not supported by this initial target. The compiler raises `WasmCompileError` for unsupported syntax or expressions. It also rejects reads from variables that may not have been initialized on every path.

The output is WAT text only. No WASM binary encoder, validator, runtime, WASI integration or host I/O beyond `env.print_i64` is included yet. This is a partial v1.44 backend, not full language parity.