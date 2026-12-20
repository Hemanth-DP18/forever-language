# Forever Python bytecode VM (v1.36)

The Python bytecode VM implements the version-1 in-memory instruction contract in [bytecode.md](bytecode.md). It is an alternate execution engine, not yet the default runtime. The tree-walking interpreter remains the reference.

## Runtime API

- `BytecodeVM(runtime=...)` executes a compiled `CodeObject`.
- `run_bytecode_source(source, ...)` parses, compiles and executes a source string.
- The VM uses the existing interpreter runtime object for variables, built-ins, class instances, host tools and capability checks. It does not create a second, inconsistent implementation of built-in behavior.
- A configurable instruction limit prevents an accidental infinite bytecode loop from running forever.

## Implemented opcodes

The Python VM implements every opcode emitted by the v1.35 compiler: constants, variable access, stack operations, unary/binary operations, named calls, list/dictionary construction, indexing, object construction/member/method operations, output, jumps, iterator lifecycle, return, and strict literal match comparison.

The VM checks bytecode format versions, stack underflow, invalid argument counts, iterator misuse, unknown opcodes, instruction limits, and end-of-program stack/iterator balance.

## Compatibility boundary

The VM supports exactly the compiler's documented AST subset. Unsupported AST forms fail during compilation before any program side effect. Existing programs continue to use the tree-walking interpreter by default. The VM does not claim equivalence for uncompiled constructs such as imports, typed declarations, function/closure declarations, classes/interfaces, try/catch, C-style for loops, or member assignment.

## Validation

Unit tests compare bytecode VM output and error behavior with the tree-walking interpreter for arithmetic, variables, collections, indexing, branches, loops, foreach, match, built-ins and short-circuit expressions. Native VM parity is a separate v1.37 milestone.
