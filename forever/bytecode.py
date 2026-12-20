"""AST-to-bytecode compiler for the initial Forever v1.35 instruction contract.

This module is deliberately separate from the reference interpreter. It has no
runtime side effects and rejects AST forms that are not yet in the bytecode spec.
"""
from dataclasses import dataclass
from .errors import ForeverError


class BytecodeCompileError(ForeverError):
    """Raised when an AST node is outside the supported bytecode subset."""


@dataclass(frozen=True)
class Instruction:
    opcode: str
    operand: object = None


@dataclass(frozen=True)
class CodeObject:
    format_version: int
    name: str
    constants: tuple
    instructions: tuple


class BytecodeCompiler:
    def __init__(self, name="<main>"):
        self.name = name
        self.constants = []
        self.instructions = []
        self.loop_stack = []

    def constant(self, value):
        # Preserve insertion order and avoid Python's bool/int equality alias.
        for index, existing in enumerate(self.constants):
            if type(existing) is type(value) and existing == value:
                return index
        self.constants.append(value)
        return len(self.constants) - 1

    def emit(self, opcode, operand=None):
        self.instructions.append(Instruction(opcode, operand))
        return len(self.instructions) - 1

    def patch(self, index, operand):
        old = self.instructions[index]
        self.instructions[index] = Instruction(old.opcode, operand)

    def compile(self, statements):
        for statement in statements:
            self.statement(statement)
        return CodeObject(1, self.name, tuple(self.constants), tuple(self.instructions))

    def statement(self, node):
        kind = node[0]
        if kind == "let":
            self.expression(node[2])
            self.emit("DECLARE", node[1])
        elif kind == "assign":
            self.expression(node[2])
            self.emit("STORE", node[1])
        elif kind == "print":
            self.expression(node[1])
            self.emit("PRINT")
        elif kind == "expr":
            self.expression(node[1])
            self.emit("POP")
        elif kind == "if":
            self.expression(node[1])
            false_jump = self.emit("JUMP_IF_FALSE", None)
            for item in node[2]:
                self.statement(item)
            if node[3] is not None:
                end_jump = self.emit("JUMP", None)
                self.patch(false_jump, len(self.instructions))
                for item in node[3]:
                    self.statement(item)
                self.patch(end_jump, len(self.instructions))
            else:
                self.patch(false_jump, len(self.instructions))
        elif kind == "while":
            start = len(self.instructions)
            self.expression(node[1])
            exit_jump = self.emit("JUMP_IF_FALSE", None)
            loop = {"continue": start, "breaks": []}
            self.loop_stack.append(loop)
            for item in node[2]:
                self.statement(item)
            self.emit("JUMP", start)
            end = len(self.instructions)
            self.patch(exit_jump, end)
            for jump in loop["breaks"]:
                self.patch(jump, end)
            self.loop_stack.pop()
        elif kind == "for":
            self.expression(node[2])
            self.emit("ITER_INIT")
            start = len(self.instructions)
            next_item = self.emit("ITER_NEXT", (node[1], None))
            loop = {"continue": start, "breaks": []}
            self.loop_stack.append(loop)
            for item in node[3]:
                self.statement(item)
            self.emit("JUMP", start)
            cleanup = len(self.instructions)
            self.emit("ITER_END")
            end = len(self.instructions)
            self.patch(next_item, (node[1], cleanup))
            for jump in loop["breaks"]:
                self.patch(jump, cleanup)
            self.loop_stack.pop()
        elif kind == "break":
            self._require_loop("break")
            self.loop_stack[-1]["breaks"].append(self.emit("JUMP", None))
        elif kind == "continue":
            self._require_loop("continue")
            self.emit("JUMP", self.loop_stack[-1]["continue"])
        elif kind == "match":
            self.expression(node[1])
            self.emit("DUP")
            end_jumps = []
            for expected, body in node[2]:
                if isinstance(expected, tuple):
                    raise BytecodeCompileError(
                        "Structural match patterns are not yet supported by the bytecode compiler."
                    )
                constant = self.constant(expected)
                self.emit("MATCH_EQ", constant)
                skip = self.emit("JUMP_IF_FALSE", None)
                self.emit("POP")
                for item in body:
                    self.statement(item)
                end_jumps.append(self.emit("JUMP", None))
                self.patch(skip, len(self.instructions))
                # Restore the selector for the next comparison.
                self.emit("DUP")
            self.emit("POP")
            if node[3] is not None:
                for item in node[3]:
                    self.statement(item)
            end = len(self.instructions)
            for jump in end_jumps:
                self.patch(jump, end)
        elif kind == "return":
            self.expression(node[1])
            self.emit("RETURN")
        else:
            raise BytecodeCompileError(
                f"Bytecode compiler does not support statement node {kind!r}"
            )

    def _require_loop(self, keyword):
        if not self.loop_stack:
            raise BytecodeCompileError(
                f"'{keyword}' can only be compiled inside a loop"
            )

    def expression(self, node):
        kind = node[0]
        if kind == "literal":
            self.emit("CONST", self.constant(node[1]))
        elif kind == "variable":
            self.emit("LOAD", node[1])
        elif kind == "unary":
            self.expression(node[2])
            self.emit("UNARY", node[1])
        elif kind == "binary":
            operator = node[1]
            if operator in ("and", "or"):
                self.expression(node[2])
                self.emit("DUP")
                jump = self.emit(
                    "JUMP_IF_FALSE" if operator == "and" else "JUMP_IF_TRUE",
                    None,
                )
                self.emit("POP")
                self.expression(node[3])
                self.patch(jump, len(self.instructions))
            else:
                self.expression(node[2])
                self.expression(node[3])
                self.emit("BINARY", operator)
        elif kind == "call":
            for argument in node[2]:
                self.expression(argument)
            self.emit("CALL", (node[1], len(node[2])))
        elif kind == "list":
            for item in node[1]:
                self.expression(item)
            self.emit("MAKE_LIST", len(node[1]))
        elif kind == "dict":
            for key, value in node[1]:
                self.expression(key)
                self.expression(value)
            self.emit("MAKE_DICT", len(node[1]))
        elif kind == "index":
            self.expression(node[1])
            self.expression(node[2])
            self.emit("INDEX")
        elif kind == "new":
            for argument in node[2]:
                self.expression(argument)
            self.emit("NEW_OBJECT", (node[1], len(node[2])))
        elif kind == "member":
            self.expression(node[1])
            self.emit("GET_FIELD", node[2])
        elif kind == "method_call":
            self.expression(node[1])
            for argument in node[3]:
                self.expression(argument)
            self.emit("CALL_METHOD", (node[2], len(node[3])))
        else:
            raise BytecodeCompileError(
                f"Bytecode compiler does not support expression node {kind!r}"
            )


def compile_ast(statements, name="<main>"):
    """Compile parser AST statements into an immutable v1 code object."""
    return BytecodeCompiler(name=name).compile(statements)
