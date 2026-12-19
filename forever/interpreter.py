"""Tree-walking interpreter for Forever v0.4."""
from .errors import RuntimeError as ForeverRuntimeError

class _ReturnSignal(Exception):
    def __init__(self, value):
        self.value = value

class Interpreter:
    def __init__(self, output=print):
        self.variables = {}
        self.scopes = []
        self.functions = {}
        self.output = output

    def run(self, statements):
        for statement in statements:
            self.execute(statement)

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
        if kind == "function":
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
        local_scope = dict(zip(parameters, arguments))
        self.scopes.append(local_scope)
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

def run_source(source, output=print):
    from .lexer import Lexer
    from .parser import Parser
    tokens = Lexer(source).tokenize()
    statements = Parser(tokens).parse()
    Interpreter(output=output).run(statements)
