"""Conservative WebAssembly Text backend for Forever's numeric subset."""

from .lexer import Lexer
from .parser import Parser


class WasmCompileError(ValueError):
    """Raised when a source program uses features outside the WAT backend subset."""


class WasmCompiler:
    def __init__(self):
        self.lines = []
        self.locals = {}
        self.initialized = set()
        self.loop_stack = []
        self.next_loop_id = 0
        self.next_temp_id = 0

    @staticmethod
    def _count_arithmetic_nodes(node):
        if isinstance(node, tuple):
            count = 1 if node[0] == "binary" and node[1] in ("+", "-", "*") else 0
            return count + sum(WasmCompiler._count_arithmetic_nodes(child) for child in node[1:])
        if isinstance(node, list):
            return sum(WasmCompiler._count_arithmetic_nodes(child) for child in node)
        return 0

    def compile(self, source):
        statements = Parser(Lexer(source).tokenize()).parse()
        self.locals = {}
        self._collect_locals(statements)
        self.temp_slots = self._count_arithmetic_nodes(statements)
        self.next_temp_id = 0
        self.lines = [
            '(module',
            '  (import "env" "print_i64" (func $print_i64 (param i64)))',
            '  (func (export "_start")',
        ]
        for name, index in self.locals.items():
            self.lines.append(f"    (local $v{index} i64)")
        for slot in range(self.temp_slots):
            self.lines.append(f"    (local $tmpL{slot} i64)")
            self.lines.append(f"    (local $tmpR{slot} i64)")
            self.lines.append(f"    (local $tmpV{slot} i64)")
        self.initialized = set()
        self.loop_stack = []
        self.next_loop_id = 0
        for statement in statements:
            self._statement(statement, 2)
        self.lines.extend(["  )", ")"])
        return "\n".join(self.lines) + "\n"

    def _collect_locals(self, statements):
        for node in statements:
            kind = node[0]
            if kind == "let":
                self._add_local(node[1])
            elif kind == "typed_let":
                self._add_local(node[2])
            elif kind == "assign":
                if node[1] not in self.locals:
                    self._add_local(node[1])
            elif kind == "if":
                self._collect_locals(node[2])
                if node[3] is not None:
                    self._collect_locals(node[3])
            elif kind == "while":
                self._collect_locals(node[2])
            elif kind == "for_c":
                self._collect_locals([node[1]])
                self._collect_locals(node[4])
            elif kind == "for":
                self._add_local(node[1])
                self._collect_locals(node[3])

    def _add_local(self, name):
        if name not in self.locals:
            self.locals[name] = len(self.locals)

    def _emit(self, instruction, indent):
        self.lines.append("  " * indent + instruction)

    def _expression(self, node, indent):
        kind = node[0]
        if kind == "literal":
            value = node[1]
            if isinstance(value, bool):
                self._emit(f"i64.const {1 if value else 0}", indent)
            elif isinstance(value, int) and -(2 ** 63) <= value < 2 ** 63:
                self._emit(f"i64.const {value}", indent)
            else:
                raise WasmCompileError("WASM target currently supports only signed 64-bit integer and Boolean literals")
        elif kind == "variable":
            name = node[1]
            if name not in self.initialized:
                raise WasmCompileError(f"Variable {name!r} may be uninitialized or is not declared before use")
            self._emit(f"local.get $v{self.locals[name]}", indent)
        elif kind == "unary":
            operator = node[1]
            if operator == "-":
                self._emit("i64.const 0", indent)
                self._expression(node[2], indent)
                self._emit("i64.sub", indent)
            elif operator == "+":
                self._expression(node[2], indent)
            elif operator == "not":
                self._expression(node[2], indent)
                self._emit("i64.eqz", indent)
                self._emit("i64.extend_i32_s", indent)
            else:
                raise WasmCompileError(f"Unsupported unary operator: {operator}")
        elif kind == "binary":
            operator = node[1]
            operations = {
                "+": "i64.add",
                "-": "i64.sub",
                "*": "i64.mul",
                "==": "i64.eq",
                "!=": "i64.ne",
                "<": "i64.lt_s",
                "<=": "i64.le_s",
                ">": "i64.gt_s",
                ">=": "i64.ge_s",
            }
            if operator not in operations:
                raise WasmCompileError(f"Unsupported binary operator for WASM: {operator}")
            if operator in ("+", "-", "*"):
                slot = self.next_temp_id
                self.next_temp_id += 1
                left, right, result = f"$tmpL{slot}", f"$tmpR{slot}", f"$tmpV{slot}"
                self._expression(node[2], indent)
                self._emit(f"local.set {left}", indent)
                self._expression(node[3], indent)
                self._emit(f"local.set {right}", indent)
                self._emit(f"local.get {left}", indent)
                self._emit(f"local.get {right}", indent)
                self._emit(operations[operator], indent)
                self._emit(f"local.set {result}", indent)
                if operator == "+":
                    self._emit(f"local.get {left}", indent)
                    self._emit(f"local.get {result}", indent)
                    self._emit("i64.xor", indent)
                    self._emit(f"local.get {right}", indent)
                    self._emit(f"local.get {result}", indent)
                    self._emit("i64.xor", indent)
                elif operator == "-":
                    self._emit(f"local.get {left}", indent)
                    self._emit(f"local.get {right}", indent)
                    self._emit("i64.xor", indent)
                    self._emit(f"local.get {left}", indent)
                    self._emit(f"local.get {result}", indent)
                    self._emit("i64.xor", indent)
                else:
                    self._emit(f"local.get {right}", indent)
                    self._emit("i64.eqz", indent)
                    self._emit("if", indent)
                    self._emit("else", indent)
                    self._emit(f"local.get {result}", indent + 1)
                    self._emit(f"local.get {right}", indent + 1)
                    self._emit("i64.div_s", indent + 1)
                    self._emit(f"local.get {left}", indent + 1)
                    self._emit("i64.ne", indent + 1)
                    self._emit("if", indent + 1)
                    self._emit("unreachable", indent + 2)
                    self._emit("end", indent + 1)
                    self._emit("end", indent)
                    self._emit(f"local.get {result}", indent)
                    return
                self._emit("i64.and", indent)
                self._emit("i64.const 0", indent)
                self._emit("i64.lt_s", indent)
                self._emit("if", indent)
                self._emit("unreachable", indent + 1)
                self._emit("end", indent)
                self._emit(f"local.get {result}", indent)
            else:
                self._expression(node[2], indent)
                self._expression(node[3], indent)
                self._emit(operations[operator], indent)
                self._emit("i64.extend_i32_s", indent)
        else:
            raise WasmCompileError(f"Unsupported expression for WASM: {kind}")

    def _condition(self, node, indent):
        self._expression(node, indent)
        self._emit("i64.eqz", indent)
        self._emit("i32.eqz", indent)

    def _statement(self, node, indent):
        kind = node[0]
        if kind == "let":
            name = node[1]
            self._expression(node[2], indent)
            self._emit(f"local.set $v{self.locals[name]}", indent)
            self.initialized.add(name)
        elif kind == "typed_let":
            declared_type, name, expression = node[1], node[2], node[3]
            if declared_type not in ("int", "bool"):
                raise WasmCompileError(f"Unsupported annotated WASM local type: {declared_type}")
            self._expression(expression, indent)
            self._emit(f"local.set $v{self.locals[name]}", indent)
            self.initialized.add(name)
        elif kind == "assign":
            name = node[1]
            if name not in self.initialized:
                raise WasmCompileError(f"Cannot assign to uninitialized variable {name!r}")
            self._expression(node[2], indent)
            self._emit(f"local.set $v{self.locals[name]}", indent)
        elif kind == "print":
            self._expression(node[1], indent)
            self._emit("call $print_i64", indent)
        elif kind == "expr":
            self._expression(node[1], indent)
            self._emit("drop", indent)
        elif kind == "if":
            before = set(self.initialized)
            self._condition(node[1], indent)
            self._emit("if", indent)
            self.initialized = set(before)
            self._statements(node[2], indent + 1)
            then_state = set(self.initialized)
            if node[3] is not None:
                self._emit("else", indent)
                self.initialized = set(before)
                self._statements(node[3], indent + 1)
                else_state = set(self.initialized)
                self.initialized = then_state & else_state
            else:
                self.initialized = before
            self._emit("end", indent)
        elif kind == "while":
            loop_id = self.next_loop_id
            self.next_loop_id += 1
            break_label, loop_label = f"$break{loop_id}", f"$loop{loop_id}"
            before = set(self.initialized)
            self._emit(f"block {break_label}", indent)
            self._emit(f"loop {loop_label}", indent + 1)
            self._condition(node[1], indent + 2)
            self._emit(f"br_if {break_label}", indent + 2)
            self.loop_stack.append((break_label, loop_label))
            self.initialized = set(before)
            self._statements(node[2], indent + 2)
            self.loop_stack.pop()
            self._emit(f"br {loop_label}", indent + 2)
            self._emit("end", indent + 1)
            self._emit("end", indent)
            self.initialized = before
        elif kind == "for_c":
            self._statement(node[1], indent)
            loop_id = self.next_loop_id
            self.next_loop_id += 1
            break_label, loop_label = f"$break{loop_id}", f"$loop{loop_id}"
            continue_label = f"$continue{loop_id}"
            before = set(self.initialized)
            self._emit(f"block {break_label}", indent)
            self._emit(f"loop {loop_label}", indent + 1)
            self._condition(node[2], indent + 2)
            self._emit(f"br_if {break_label}", indent + 2)
            self._emit(f"block {continue_label}", indent + 2)
            self.loop_stack.append((break_label, continue_label))
            self.initialized = set(before)
            self._statements(node[4], indent + 3)
            self.loop_stack.pop()
            self._emit("end", indent + 2)
            self.initialized = before
            self._statement(node[3], indent + 2)
            self._emit(f"br {loop_label}", indent + 2)
            self._emit("end", indent + 1)
            self._emit("end", indent)
        elif kind == "break":
            if not self.loop_stack:
                raise WasmCompileError("break used outside a loop")
            self._emit(f"br {self.loop_stack[-1][0]}", indent)
        elif kind == "continue":
            if not self.loop_stack:
                raise WasmCompileError("continue used outside a loop")
            self._emit(f"br {self.loop_stack[-1][1]}", indent)
        else:
            raise WasmCompileError(f"Unsupported statement for WASM: {kind}")

    def _statements(self, statements, indent):
        for statement in statements:
            self._statement(statement, indent)


def compile_wat(source):
    return WasmCompiler().compile(source)
