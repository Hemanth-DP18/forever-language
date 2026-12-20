# Forever bytecode format (v1.35 design)

**Status:** Initial compiler contract; not yet a serialized/stable on-disk format.  
**Compatibility:** Additive to Forever 1.22.0. The tree-walking interpreter remains the semantic reference.

## Goals

- Compile the parser's AST into a deterministic, inspectable instruction stream.
- Keep values dynamically typed and preserve existing Forever evaluation semantics.
- Make control flow explicit through relative-to-code-object instruction indexes (absolute instruction indexes within one code object).
- Keep constants separate from instructions.
- Preserve source locations when the AST exposes them; the current tuple AST does not, so v1.35 emits instruction indexes only.
- Define an implementation-neutral contract suitable for the Python VM in 1.36 and C VM in 1.37.

## Code object

A code object contains:
- `format_version`: integer, initially 1.
- `name`: descriptive code-object name.
- `constants`: ordered immutable constant pool.
- `instructions`: ordered instructions.

Each instruction is `(opcode, operand)`. An absent operand is represented as null. Jump operands are zero-based instruction indexes in the same code object. Constant operands index the constant pool. The compiler must produce deterministic pools and instruction order for identical AST input.

The Python API uses immutable `Instruction` and `CodeObject` records. This in-memory representation is not yet a persistence guarantee.

## Stack contract

Instructions operate on one operand stack per call frame. Unless specified otherwise, an operation consumes its operands and pushes its result. A completed statement leaves no temporary values on the stack.

| Opcode | Operand | Stack effect / meaning |
|---|---|---|
| `CONST` | constant index | push constant |
| `LOAD` | variable name | push current variable |
| `DECLARE` | variable name | pop value and declare |
| `STORE` | variable name | pop value and assign |
| `POP` | — | discard top |
| `DUP` | — | duplicate top |
| `UNARY` | operator | replace top with unary result |
| `BINARY` | operator | pop right and left; push result |
| `CALL` | `(name, argc)` | pop arguments; push return value |
| `MAKE_LIST` | item count | pop items in source order; push list |
| `MAKE_DICT` | pair count | pop key/value pairs in source order; push dictionary |
| `INDEX` | — | pop index and target; push item |
| `GET_FIELD` | field name | pop object; push field |
| `NEW_OBJECT` | `(class_name, argc)` | pop arguments; push instance |
| `CALL_METHOD` | `(name, argc)` | pop receiver and arguments; push result |
| `PRINT` | — | pop and emit value |
| `JUMP` | target index | set instruction pointer |
| `JUMP_IF_FALSE` | target index | pop condition; jump if false |\n| `JUMP_IF_TRUE` | target index | pop condition; jump if true |
| `ITER_INIT` | — | consume iterable and open an iterator context |
| `ITER_NEXT` | `(name, end_target)` | bind next item to name; jump to cleanup on exhaustion; leaves stack unchanged |\n| `ITER_END` | — | close the innermost iterator context |
| `RETURN` | — | return top value, or null if stack empty |
| `MATCH_EQ` | constant index | pop candidate value; push whether it equals the constant |

Boolean short-circuiting must not evaluate the right operand unless required. The compiler uses conditional jumps and stack-preserving `DUP`/ `POP` sequences.

## Initial compiler coverage

The v1.35 compiler increment supports literals, variable reads, named calls, list/dictionary construction, indexing, unary/binary expressions, declarations, assignment, print, expression statements, if/else, while, foreach, break/continue, literal match, and return nodes.

AST forms requiring runtime-specific environments or additional semantic contracts (imports, typed declarations, functions/closures, classes/interfaces, try/catch, C-style for loops, member assignment, and method dispatch) are deliberately rejected with a compile error in this increment. They continue to run in the existing interpreter. Later compiler milestones extend coverage without weakening this explicit boundary.

## Semantic requirements

- Preserve left-to-right evaluation order for operands, collection elements, keys, values, and call arguments.
- Preserve short-circuit behavior for `and` and `or`.
- Preserve existing dynamic value types and arithmetic/error semantics; bytecode does not introduce implicit conversions.
- Loop control targets the nearest enclosing loop.
- A `continue` in a foreach loop advances the iterator; `break` exits without requesting another item. The iterator context is closed by `ITER_END` on both normal exhaustion and break.
- A match selector is evaluated once; first matching primitive literal wins; default runs only when no case matches; no fallthrough.
- Compilation is side-effect free. Host tools, file APIs, agents, and hardware are not invoked during compilation.
- Unsupported nodes fail closed; no partial code object is returned.

## Future evolution

The Python VM (1.36) and native VM (1.37) must implement this contract and run the same shared fixtures. Any opcode or operand-format change requires a format-version increment and compatibility tests. Serialized bytecode, verification, stack maps, debug source spans, function call frames, and exception tables are future work; this document does not claim they exist yet.
