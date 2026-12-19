"""Tree-walking interpreter for Forever v0.5."""
from pathlib import Path
from .errors import RuntimeError as ForeverRuntimeError

class _ReturnSignal(Exception):
    def __init__(self, value):
        self.value = value

class Interpreter:
    def __init__(self, output=print, project_root=None):
        self.variables = {}
        self.scopes = []
        self.functions = {}
        self.output = output
        self.project_root = Path(project_root or Path.cwd()).resolve()
        self.module_stack = []
        self.imported_modules = set()
        self.loading_modules = set()

    def run(self, statements):
        for statement in statements:
            self.execute(statement)

    def _import_module(self, relative_path):
        base = self.module_stack[-1].parent if self.module_stack else self.project_root
        requested = (base / relative_path).resolve()
        if requested.suffix != ".fr":
            raise ForeverRuntimeError("Imported modules must use the .fr extension")
        if not requested.is_relative_to(self.project_root):
            raise ForeverRuntimeError("Module imports must stay inside the project directory")
        if requested in self.imported_modules:
            return
        if requested in self.loading_modules:
            raise ForeverRuntimeError(f"Circular module import: {requested.name}")
        if not requested.is_file():
            raise ForeverRuntimeError(f"Module not found: {relative_path}")
        try:
            source = requested.read_text(encoding="utf-8")
        except OSError as exc:
            raise ForeverRuntimeError(f"Cannot read module {relative_path!r}: {exc}") from exc

        from .lexer import Lexer
        from .parser import Parser
        self.loading_modules.add(requested)
        self.module_stack.append(requested)
        caller_scopes = self.scopes
        self.scopes = []
        try:
            statements = Parser(Lexer(source).tokenize()).parse()
            self.run(statements)
            self.imported_modules.add(requested)
        finally:
            self.scopes = caller_scopes
            self.module_stack.pop()
            self.loading_modules.remove(requested)

    def _get_variable(self, name):
        for scope in reversed(self.scopes):
            if name in scope:
                return scope[name]
        if name in self.variables:
            return self.variables[name]
        raise ForeverRuntimeError(f"Undefined variable: {name}")

    def _set_variable(self, name, value, declare=False):
        if declare and self.scopes:
            self.scopes[-1][name] = value
            return
        if not declare:
            for scope in reversed(self.scopes):
                if name in scope:
                    scope[name] = value
                    return
            if name not in self.variables:
                raise ForeverRuntimeError(f"Cannot assign to undefined variable: {name}")
        self.variables[name] = value

    def execute(self, statement):
        kind = statement[0]
        if kind == "import":
            self._import_module(statement[1])
        elif kind == "function":
            self.functions[statement[1]] = (statement[2], statement[3])
        elif kind == "return":
            if not self.scopes:
                raise ForeverRuntimeError("'return' can only be used inside a function")
            raise _ReturnSignal(self.evaluate(statement[1]))
        elif kind == "let":
            self._set_variable(statement[1], self.evaluate(statement[2]), declare=True)
        elif kind == "assign":
            self._set_variable(statement[1], self.evaluate(statement[2]))
        elif kind == "print":
            self.output(self.evaluate(statement[1]))
        elif kind == "expr":
            self.evaluate(statement[1])
        elif kind == "if":
            condition = self.evaluate(statement[1])
            body = statement[2] if condition else statement[3]
            if body is not None:
                self.run(body)
        elif kind == "while":
            while self.evaluate(statement[1]):
                self.run(statement[2])

    def _call_function(self, name, arguments):
        if name not in self.functions:
            raise ForeverRuntimeError(f"Undefined function: {name}")
        parameters, body = self.functions[name]
        if len(arguments) != len(parameters):
            raise ForeverRuntimeError(
                f"Function {name!r} expects {len(parameters)} argument(s), got {len(arguments)}"
            )
        self.scopes.append(dict(zip(parameters, arguments)))
        try:
            try:
                self.run(body)
            except _ReturnSignal as signal:
                return signal.value
            return None
        finally:
            self.scopes.pop()

    def evaluate(self, node):
        kind = node[0]
        if kind == "literal":
            return node[1]
        if kind == "variable":
            return self._get_variable(node[1])
        if kind == "call":
            arguments = [self.evaluate(argument) for argument in node[2]]
            return self._call_function(node[1], arguments)
        if kind == "list":
            return [self.evaluate(item) for item in node[1]]
        if kind == "dict":
            result = {}
            for key_node, value_node in node[1]:
                key = self.evaluate(key_node)
                try:
                    result[key] = self.evaluate(value_node)
                except TypeError as exc:
                    raise ForeverRuntimeError(f"Invalid dictionary value for key {key!r}: {exc}") from exc
            return result
        if kind == "index":
            value = self.evaluate(node[1])
            index = self.evaluate(node[2])
            try:
                if isinstance(value, list):
                    if not isinstance(index, int):
                        raise TypeError("list index must be an integer")
                    return value[index]
                if isinstance(value, dict):
                    return value[index]
                raise TypeError("only lists and dictionaries can be indexed")
            except (TypeError, IndexError, KeyError) as exc:
                raise ForeverRuntimeError(f"Cannot access item: {exc}") from exc
        if kind == "unary":
            value = self.evaluate(node[2])
            return -value if node[1] == "-" else +value
        if kind == "binary":
            op = node[1]
            left = self.evaluate(node[2])
            right = self.evaluate(node[3])
            try:
                operations = {
                    "+": lambda: left + right, "-": lambda: left - right,
                    "*": lambda: left * right, "/": lambda: left / right,
                    "%": lambda: left % right, "==": lambda: left == right,
                    "!=": lambda: left != right, "<": lambda: left < right,
                    "<=": lambda: left <= right, ">": lambda: left > right,
                    ">=": lambda: left >= right,
                }
                return operations[op]()
            except (TypeError, ZeroDivisionError) as exc:
                raise ForeverRuntimeError(f"Cannot evaluate operation {op!r}: {exc}") from exc
        raise ForeverRuntimeError(f"Unknown expression type: {kind}")

def run_source(source, output=print, base_dir=None):
    from .lexer import Lexer
    from .parser import Parser
    root = Path(base_dir or Path.cwd()).resolve()
    statements = Parser(Lexer(source).tokenize()).parse()
    Interpreter(output=output, project_root=root).run(statements)
