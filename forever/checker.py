"""Optional gradual static checker for Forever's annotated declarations."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Diagnostic:
    message: str
    statement_index: int

    def __str__(self):
        return f"statement {self.statement_index + 1}: {self.message}"


_NUMERIC = {"int", "float"}


def _split_generic(type_name):
    if "<" not in type_name or not type_name.endswith(">"):
        return None
    outer, inner = type_name.split("<", 1)
    inner = inner[:-1]
    depth = 0
    parts = []
    start = 0
    for index, char in enumerate(inner):
        if char == "<":
            depth += 1
        elif char == ">":
            depth -= 1
        elif char == "," and depth == 0:
            parts.append(inner[start:index].strip())
            start = index + 1
    parts.append(inner[start:].strip())
    return outer, parts


def _compatible(expected, actual):
    if expected in ("any", "dynamic") or actual in ("any", "dynamic"):
        return True
    if expected == actual:
        return True
    expected_generic = _split_generic(expected)
    actual_generic = _split_generic(actual)
    if actual_generic and actual_generic[0] == "union":
        return all(_compatible(expected, member) for member in actual_generic[1])
    if expected_generic and expected_generic[0] == "union":
        return any(_compatible(member, actual) for member in expected_generic[1])
    if not expected_generic or not actual_generic:
        return False
    if expected_generic[0] != actual_generic[0]:
        return False
    if len(expected_generic[1]) != len(actual_generic[1]):
        return False
    return all(
        _compatible(want, got)
        for want, got in zip(expected_generic[1], actual_generic[1])
    )


def _join_types(types):
    known = [item for item in types if item not in ("any", "dynamic")]
    if not known:
        return "any"
    unique = sorted(set(known))
    if len(unique) == 1:
        return unique[0]
    return "union<" + ",".join(unique) + ">"


def _pattern_environment(pattern, expected_type):
    if not isinstance(pattern, tuple):
        return {}
    kind = pattern[0]
    if kind == "bind":
        return {pattern[1]: expected_type}
    if kind == "list_pattern":
        generic = _split_generic(expected_type)
        item_type = generic[1][0] if generic and generic[0] == "list" else "any"
        result = {}
        for child in pattern[1]:
            result.update(_pattern_environment(child, item_type))
        return result
    return {}


class TypeChecker:
    """Check known types while treating unannotated values as dynamic."""

    def __init__(self):
        self.diagnostics = []
        self.statement_index = 0
        self.functions = {}
        self.expected_return = None

    def check(self, statements):
        # Register signatures first so forward calls and recursion are checkable.
        for statement in statements:
            if statement[0] == "function":
                name = statement[1]
                type_parameters = statement[4] if len(statement) > 4 else []
                parameter_types = statement[5] if len(statement) > 5 else [None] * len(statement[2])
                return_type = statement[6] if len(statement) > 6 else None
                self.functions[name] = (type_parameters, parameter_types, return_type)
        environment = {}
        self._statements(statements, environment)
        return list(self.diagnostics)

    def _error(self, message):
        self.diagnostics.append(Diagnostic(message, self.statement_index))

    def _statements(self, statements, environment):
        for statement in statements:
            self.statement_index += 1
            self._statement(statement, environment)

    def _statement(self, node, environment):
        kind = node[0]
        if kind == "typed_let":
            expected, name, expression = node[1], node[2], node[3]
            actual = self._expression(expression, environment)
            if not _compatible(expected, actual):
                self._error(
                    f"variable {name!r} expects {expected}, but expression has type {actual}"
                )
            environment[name] = expected
        elif kind == "destructure_let":
            actual = self._expression(node[2], environment)
            generic = _split_generic(actual)
            if generic and generic[0] == "list":
                item_type = generic[1][0]
            else:
                item_type = "any"
                if actual not in ("any", "dynamic"):
                    self._error(f"list destructuring requires a list, got {actual}")
            for name in node[1]:
                environment[name] = item_type
        elif kind == "let":
            environment[node[1]] = self._expression(node[2], environment)
        elif kind == "assign":
            actual = self._expression(node[2], environment)
            expected = environment.get(node[1], "any")
            if node[1] in environment and not _compatible(expected, actual):
                self._error(
                    f"assignment to {node[1]!r} expects {expected}, but expression has type {actual}"
                )
            environment[node[1]] = expected if node[1] in environment else actual
        elif kind == "if":
            self._expression(node[1], environment)
            then_env = dict(environment)
            self._statements(node[2], then_env)
            if node[3] is not None:
                else_env = dict(environment)
                self._statements(node[3], else_env)
                for name in set(then_env) | set(else_env):
                    if name in then_env and name in else_env:
                        environment[name] = _join_types([then_env[name], else_env[name]])
            else:
                for name in set(then_env) & set(environment):
                    environment[name] = _join_types([environment[name], then_env[name]])
        elif kind == "while":
            self._expression(node[1], environment)
            loop_env = dict(environment)
            self._statements(node[2], loop_env)
            for name in set(environment) & set(loop_env):
                environment[name] = _join_types([environment[name], loop_env[name]])
        elif kind == "for":
            iterable_type = self._expression(node[2], environment)
            if iterable_type.startswith("list<"):
                item_type = _split_generic(iterable_type)[1][0]
            elif iterable_type == "string":
                item_type = "string"
            elif iterable_type.startswith("dict<"):
                item_type = _split_generic(iterable_type)[1][0]
            else:
                item_type = "any"
                if iterable_type not in ("any", "dynamic"):
                    self._error(f"cannot iterate over value of type {iterable_type}")
            loop_env = dict(environment)
            loop_env[node[1]] = item_type
            self._statements(node[3], loop_env)
        elif kind == "for_c":
            loop_env = dict(environment)
            self._statement(node[1], loop_env)
            self._expression(node[2], loop_env)
            self._statement(node[3], loop_env)
            self._statements(node[4], loop_env)
            for name in set(environment) & set(loop_env):
                environment[name] = _join_types([environment[name], loop_env[name]])
        elif kind == "match":
            selector_type = self._expression(node[1], environment)
            for pattern, body in node[2]:
                branch = dict(environment)
                branch.update(_pattern_environment(pattern, selector_type))
                self._statements(body, branch)
            if node[3] is not None:
                branch = dict(environment)
                self._statements(node[3], branch)
        elif kind == "function":
            local = dict(environment)
            parameter_types = node[5] if len(node) > 5 else [None] * len(node[2])
            for parameter, declared in zip(node[2], parameter_types):
                local[parameter] = declared or "any"
            previous_return = self.expected_return
            self.expected_return = node[6] if len(node) > 6 else None
            try:
                self._statements(node[3], local)
            finally:
                self.expected_return = previous_return
        elif kind in ("print", "expr"):
            self._expression(node[1], environment)
        elif kind == "return":
            actual = self._expression(node[1], environment)
            if self.expected_return and not _compatible(self.expected_return, actual):
                self._error(
                    f"function return expects {self.expected_return}, but expression has type {actual}"
                )
        elif kind in ("break", "continue"):
            return
        else:
            # Constructs without a checker rule remain gradual/dynamic.
            return

    def _unify(self, expected, actual, variables, substitutions):
        if expected in variables:
            previous = substitutions.get(expected)
            if previous is None:
                if actual not in ("any", "dynamic"):
                    substitutions[expected] = actual
            elif actual not in ("any", "dynamic") and not _compatible(previous, actual):
                self._error(
                    f"generic type {expected} inferred inconsistently as {previous} and {actual}"
                )
            return
        expected_generic = _split_generic(expected)
        actual_generic = _split_generic(actual)
        if expected_generic and actual_generic and expected_generic[0] == actual_generic[0] and len(expected_generic[1]) == len(actual_generic[1]):
            for want, got in zip(expected_generic[1], actual_generic[1]):
                self._unify(want, got, variables, substitutions)
        elif actual not in ("any", "dynamic") and not _compatible(expected, actual):
            self._error(f"generic argument expects {expected}, got {actual}")

    def _substitute(self, type_name, substitutions, variables=()):
        if type_name in variables:
            return substitutions.get(type_name, "any")
        if type_name in substitutions:
            return substitutions[type_name]
        generic = _split_generic(type_name)
        if not generic:
            return type_name
        return generic[0] + "<" + ",".join(
            self._substitute(part, substitutions, variables) for part in generic[1]
        ) + ">"

    def _expression(self, node, environment):
        kind = node[0]
        if kind == "literal":
            value = node[1]
            if value is None:
                return "null"
            if isinstance(value, bool):
                return "bool"
            if isinstance(value, int):
                return "int"
            if isinstance(value, float):
                return "float"
            if isinstance(value, str):
                return "string"
            return "any"
        if kind == "variable":
            return environment.get(node[1], "any")
        if kind == "list":
            item_types = [self._expression(item, environment) for item in node[1]]
            return f"list<{_join_types(item_types)}>"
        if kind == "dict":
            key_types = []
            value_types = []
            for key, value in node[1]:
                key_types.append(self._expression(key, environment))
                value_types.append(self._expression(value, environment))
            key_type = _join_types(key_types)
            value_type = _join_types(value_types)
            return f"dict<{key_type},{value_type}>"
        if kind == "unary":
            value_type = self._expression(node[2], environment)
            if node[1] == "not":
                return "bool"
            if value_type not in _NUMERIC and value_type not in ("any", "dynamic"):
                self._error(f"unary {node[1]} requires a number, got {value_type}")
                return "any"
            return value_type
        if kind == "binary":
            operator = node[1]
            left = self._expression(node[2], environment)
            right = self._expression(node[3], environment)
            if operator in ("==", "!=", "<", "<=", ">", ">="):
                return "bool"
            if operator in ("and", "or"):
                return "bool"
            if operator == "+" and left == right == "string":
                return "string"
            if left in ("any", "dynamic") or right in ("any", "dynamic"):
                return "any"
            if left in _NUMERIC and right in _NUMERIC:
                if operator == "/" or "float" in (left, right):
                    return "float"
                return "int"
            self._error(
                f"operator {operator!r} cannot combine {left} and {right}"
            )
            return "any"
        if kind == "index":
            target = self._expression(node[1], environment)
            self._expression(node[2], environment)
            if target == "string":
                return "string"
            generic = _split_generic(target)
            if generic and generic[0] == "list":
                return generic[1][0]
            if generic and generic[0] == "dict":
                return generic[1][1]
            return "any"
        if kind == "call":
            actual_types = [self._expression(argument, environment) for argument in node[2]]
            if node[1] in ("length", "len"):
                return "int"
            if node[1] in ("sum", "mean", "abs", "sqrt"):
                return "float" if node[1] in ("mean", "sqrt") else "any"
            signature = self.functions.get(node[1])
            if signature is None:
                return "any"
            type_parameters, parameter_types, return_type = signature
            if len(actual_types) != len(parameter_types):
                self._error(
                    f"function {node[1]!r} expects {len(parameter_types)} argument(s), got {len(actual_types)}"
                )
                return return_type or "any"
            substitutions = {}
            for index, (expected, actual) in enumerate(zip(parameter_types, actual_types)):
                if expected is None:
                    continue
                if type_parameters:
                    self._unify(expected, actual, set(type_parameters), substitutions)
                elif not _compatible(expected, actual):
                    self._error(
                        f"argument {index + 1} to {node[1]!r} expects {expected}, got {actual}"
                    )
            return self._substitute(return_type, substitutions, set(type_parameters)) if return_type else "any"
        if kind == "new":
            for argument in node[2]:
                self._expression(argument, environment)
            return node[1]
        if kind in ("member", "method_call"):
            return "any"
        return "any"


def check_ast(statements):
    return TypeChecker().check(statements)


def check_source(source):
    from .lexer import Lexer
    from .parser import Parser

    statements = Parser(Lexer(source).tokenize()).parse()
    return check_ast(statements)
