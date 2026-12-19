"""Tree-walking interpreter for Forever v0.3."""
from .errors import RuntimeError as ForeverRuntimeError

class Interpreter:
    def __init__(self, output=print):
        self.variables = {}
        self.output = output

    def run(self, statements):
        for statement in statements:
            self.execute(statement)

    def execute(self, statement):
        kind = statement[0]
        if kind == "let":
            self.variables[statement[1]] = self.evaluate(statement[2])
        elif kind == "assign":
            name = statement[1]
            if name not in self.variables:
                raise ForeverRuntimeError(f"Cannot assign to undefined variable: {name}")
            self.variables[name] = self.evaluate(statement[2])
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

    def evaluate(self, node):
        kind = node[0]
        if kind == "literal":
            return node[1]
        if kind == "variable":
            if node[1] not in self.variables:
                raise ForeverRuntimeError(f"Undefined variable: {node[1]}")
            return self.variables[node[1]]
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
