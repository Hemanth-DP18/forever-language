"""Python stack VM for Forever's version-1 bytecode contract."""
from .errors import RuntimeError as ForeverRuntimeError
from .interpreter import (
    Interpreter,
    ForeverObject,
    SuperProxy,
    ForeverIterator,
    ForeverGenerator,
    _match_values_equal,
)


class BytecodeVM:
    """Execute a CodeObject using the same runtime services as the interpreter."""

    def __init__(self, runtime=None, output=print, project_root=None, tools=None,
                 max_tool_calls=100, max_steps=1_000_000):
        self.runtime = runtime or Interpreter(
            output=output,
            project_root=project_root,
            tools=tools,
            max_tool_calls=max_tool_calls,
        )
        if not isinstance(max_steps, int) or isinstance(max_steps, bool) or max_steps <= 0:
            raise ValueError("max_steps must be a positive integer")
        self.max_steps = max_steps
        self.stack = []
        self.iterators = []

    def run(self, code):
        if code.format_version != 1:
            raise ForeverRuntimeError(
                f"Unsupported bytecode format version: {code.format_version}"
            )
        instructions = code.instructions
        ip = 0
        steps = 0
        while ip < len(instructions):
            steps += 1
            if steps > self.max_steps:
                raise ForeverRuntimeError(
                    f"Bytecode instruction limit exceeded ({self.max_steps})"
                )
            instruction = instructions[ip]
            opcode, operand = instruction.opcode, instruction.operand
            next_ip = ip + 1

            if opcode == "CONST":
                self.stack.append(code.constants[operand])
            elif opcode == "LOAD":
                self.stack.append(self.runtime._get_variable(operand))
            elif opcode == "DECLARE":
                self.runtime._set_variable(operand, self._pop(), declare=True)
            elif opcode == "STORE":
                self.runtime._set_variable(operand, self._pop())
            elif opcode == "POP":
                self._pop()
            elif opcode == "DUP":
                self.stack.append(self._peek())
            elif opcode == "UNARY":
                value = self._pop()
                if operand == "not":
                    self.stack.append(not value)
                else:
                    try:
                        self.stack.append(-value if operand == "-" else +value)
                    except TypeError as exc:
                        raise ForeverRuntimeError(
                            f"Cannot apply unary {operand!r}: {exc}"
                        ) from exc
            elif opcode == "BINARY":
                right, left = self._pop(), self._pop()
                try:
                    operations = {
                        "+": lambda: left + right,
                        "-": lambda: left - right,
                        "*": lambda: left * right,
                        "/": lambda: left / right,
                        "%": lambda: left % right,
                        "==": lambda: left == right,
                        "!=": lambda: left != right,
                        "<": lambda: left < right,
                        "<=": lambda: left <= right,
                        ">": lambda: left > right,
                        ">=": lambda: left >= right,
                    }
                    self.stack.append(operations[operand]())
                except (TypeError, ZeroDivisionError) as exc:
                    raise ForeverRuntimeError(
                        f"Cannot evaluate operation {operand!r}: {exc}"
                    ) from exc
            elif opcode == "CALL":
                name, argc = operand
                arguments = self._take_arguments(argc)
                self.stack.append(self.runtime._call_function(name, arguments))
            elif opcode == "MAKE_LIST":
                self.stack.append(self._take_arguments(operand))
            elif opcode == "MAKE_DICT":
                values = self._take_arguments(operand * 2)
                result = {}
                for index in range(0, len(values), 2):
                    try:
                        result[values[index]] = values[index + 1]
                    except TypeError as exc:
                        raise ForeverRuntimeError(
                            f"Invalid dictionary key {values[index]!r}: {exc}"
                        ) from exc
                self.stack.append(result)
            elif opcode == "INDEX":
                index, target = self._pop(), self._pop()
                try:
                    if isinstance(target, (list, str)):
                        if not isinstance(index, int) or isinstance(index, bool):
                            raise TypeError("sequence index must be an integer")
                        self.stack.append(target[index])
                    elif isinstance(target, dict):
                        self.stack.append(target[index])
                    else:
                        raise TypeError(
                            "only lists, strings, and dictionaries can be indexed"
                        )
                except (TypeError, IndexError, KeyError) as exc:
                    raise ForeverRuntimeError(f"Cannot access item: {exc}") from exc
            elif opcode == "GET_FIELD":
                target = self._pop()
                if not isinstance(target, ForeverObject):
                    raise ForeverRuntimeError("Only Forever objects have fields")
                if operand not in target.fields:
                    raise ForeverRuntimeError(
                        f"Object of class {target.class_name!r} has no field {operand!r}"
                    )
                self.stack.append(target.fields[operand])
            elif opcode == "NEW_OBJECT":
                class_name, argc = operand
                self.stack.append(
                    self.runtime._instantiate(class_name, self._take_arguments(argc))
                )
            elif opcode == "CALL_METHOD":
                name, argc = operand
                arguments = self._take_arguments(argc)
                target = self._pop()
                if isinstance(target, SuperProxy):
                    result = self.runtime._invoke_method(
                        target.instance, name, arguments,
                        start_class=target.start_class,
                    )
                elif isinstance(target, ForeverObject):
                    result = self.runtime._invoke_method(target, name, arguments)
                else:
                    raise ForeverRuntimeError(
                        "Methods can only be called on Forever objects"
                    )
                self.stack.append(result)
            elif opcode == "PRINT":
                self.runtime.output(self._pop())
            elif opcode == "JUMP":
                next_ip = operand
            elif opcode == "JUMP_IF_FALSE":
                if not self._pop():
                    next_ip = operand
            elif opcode == "JUMP_IF_TRUE":
                if self._pop():
                    next_ip = operand
            elif opcode == "ITER_INIT":
                iterable = self._pop()
                if not isinstance(iterable, (list, tuple, str, dict, ForeverIterator, ForeverGenerator)):
                    raise ForeverRuntimeError(
                        "'for' loop requires a list, string, dictionary, or iterator"
                    )
                self.iterators.append(iter(iterable))
            elif opcode == "ITER_NEXT":
                name, end_target = operand
                if not self.iterators:
                    raise ForeverRuntimeError("Bytecode iterator stack is empty")
                try:
                    item = next(self.iterators[-1])
                except StopIteration:
                    next_ip = end_target
                else:
                    self.runtime._set_variable(name, item, declare=True)
            elif opcode == "ITER_END":
                if not self.iterators:
                    raise ForeverRuntimeError("Bytecode iterator stack is empty")
                iterator = self.iterators.pop()
                close = getattr(iterator, "close", None)
                if close is not None:
                    close()
            elif opcode == "RETURN":
                return self.stack.pop() if self.stack else None
            elif opcode == "MATCH_EQ":
                candidate = self._pop()
                self.stack.append(
                    _match_values_equal(candidate, code.constants[operand])
                )
            else:
                raise ForeverRuntimeError(f"Unknown bytecode opcode: {opcode!r}")
            ip = next_ip

        if self.stack:
            raise ForeverRuntimeError(
                f"Bytecode stack is not empty at program end ({len(self.stack)} value(s))"
            )
        if self.iterators:
            raise ForeverRuntimeError("Bytecode iterator context was not closed")
        return None

    def _pop(self):
        if not self.stack:
            raise ForeverRuntimeError("Bytecode stack underflow")
        return self.stack.pop()

    def _peek(self):
        if not self.stack:
            raise ForeverRuntimeError("Bytecode stack underflow")
        return self.stack[-1]

    def _take_arguments(self, count):
        if not isinstance(count, int) or count < 0 or count > len(self.stack):
            raise ForeverRuntimeError("Invalid bytecode argument count")
        if count == 0:
            return []
        values = self.stack[-count:]
        del self.stack[-count:]
        return values


def run_bytecode_source(source, output=print, base_dir=None, tools=None,
                        max_tool_calls=100, max_steps=1_000_000):
    """Parse, compile and execute a source string through the Python bytecode VM."""
    from pathlib import Path
    from .lexer import Lexer
    from .parser import Parser
    from .bytecode import compile_ast

    statements = Parser(Lexer(source).tokenize()).parse()
    code = compile_ast(statements)
    runtime = Interpreter(
        output=output,
        project_root=Path(base_dir or Path.cwd()).resolve(),
        tools=tools,
        max_tool_calls=max_tool_calls,
    )
    return BytecodeVM(runtime=runtime, max_steps=max_steps).run(code)
