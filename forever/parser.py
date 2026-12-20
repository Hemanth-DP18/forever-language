"""Parser for Forever v0.6."""
from .errors import ParseError

PRECEDENCE = {"or": 0, "and": 1, "==": 2, "!=": 2, "<": 2, "<=": 2, ">": 2, ">=": 2,
              "+": 3, "-": 3, "*": 4, "/": 4, "%": 4}

class Parser:
    def __init__(self, tokens):
        self.tokens = tokens
        self.pos = 0
        self.locations = {}

    def current(self):
        return self.tokens[self.pos]

    def advance(self):
        token = self.current()
        if token.kind != "EOF":
            self.pos += 1
        return token

    def match(self, kind, value=None):
        token = self.current()
        if token.kind == kind and (value is None or token.value == value):
            self.advance()
            return True
        return False

    def expect(self, kind, value=None):
        token = self.current()
        if not self.match(kind, value):
            wanted = value if value is not None else kind
            if token.kind == "EOF":
                found = "end of input"
            elif token.value is None:
                found = token.kind
            else:
                found = repr(token.value)
            raise ParseError(
                f"Expected {wanted!r} at line {token.line}, column {token.column}; "
                f"found {found}."
            )
        return token

    def parse(self):
        statements = []
        while self.current().kind != "EOF":
            if self.match("NEWLINE"):
                continue
            statements.append(self.statement())
            if self.current().kind not in ("NEWLINE", "EOF"):
                t = self.current()
                raise ParseError(f"Expected end of line at line {t.line}, column {t.column}.")
            while self.match("NEWLINE"):
                pass
        return statements

    def statement(self):
        start = self.current()
        node = self._statement_impl()
        if isinstance(node, tuple):
            self.locations[id(node)] = (start.line, start.column)
        return node

    def _statement_impl(self):
        if self.current().kind == "IDENT" and self.current().value == "match":
            saved_position = self.pos
            self.advance()
            try:
                selector = self.expression()
            except ParseError:
                self.pos = saved_position
            else:
                if self.current().kind == "PUNCT" and self.current().value == "{":
                    self.advance()
                    cases = []
                    default_body = None
                    while self.current().kind != "EOF" and not (
                        self.current().kind == "PUNCT" and self.current().value == "}"
                    ):
                        if self.match("NEWLINE"):
                            continue
                        if self.current().kind == "IDENT" and self.current().value == "case":
                            self.advance()
                            expression = self.expression()
                            pattern = self._pattern_from_expression(expression)
                            names = self._pattern_binding_names(pattern)
                            if len(names) != len(set(names)):
                                raise ParseError("A match pattern contains duplicate binding names.")
                            cases.append((pattern, self.block()))
                        elif self.current().kind == "IDENT" and self.current().value == "default":
                            self.advance()
                            if default_body is not None:
                                raise ParseError("A match statement may contain only one default clause.")
                            default_body = self.block()
                        else:
                            token = self.current()
                            raise ParseError(f"Expected case or default in match statement at line {token.line}, column {token.column}.")
                        while self.match("NEWLINE"):
                            pass
                    self.expect("PUNCT", "}")
                    return ("match", selector, cases, default_body)
                self.pos = saved_position
        if self.match("IMPORT"):
            module_path = self.expect("STRING").value
            alias = self.expect("IDENT").value if self.match("AS") else None
            return ("import", module_path, alias)
        if self.match("EXPORT"):
            declaration = self.statement()
            if declaration[0] not in ("function", "let", "typed_let"):
                raise ParseError("Only declarations can be exported.")
            return ("export", declaration)
        if self.match("TRY"):
            try_body = self.block()
            while self.match("NEWLINE"):
                pass
            self.expect("CATCH")
            error_name = self.expect("IDENT").value
            return ("try", try_body, error_name, self.block())
        if self.match("INTERFACE"):
            name = self.expect("IDENT").value
            self.expect("PUNCT", "{")
            signatures = []
            while self.current().kind != "EOF" and not (
                self.current().kind == "PUNCT" and self.current().value == "}"
            ):
                if self.match("NEWLINE"):
                    continue
                self.expect("FN")
                method_name = self.expect("IDENT").value
                parameters = self._parse_parameters(method_name)
                signatures.append((method_name, parameters))
                if self.current().kind not in ("NEWLINE", "PUNCT", "EOF"):
                    token = self.current()
                    raise ParseError(f"Expected end of interface method signature at line {token.line}, column {token.column}.")
                while self.match("NEWLINE"):
                    pass
            self.expect("PUNCT", "}")
            method_names = [item[0] for item in signatures]
            if len(method_names) != len(set(method_names)):
                raise ParseError(f"Interface {name!r} has duplicate methods.")
            return ("interface", name, signatures)
        if self.match("CLASS"):
            name = self.expect("IDENT").value
            parent_name = self.expect("IDENT").value if self.match("EXTENDS") else None
            if parent_name == name:
                raise ParseError(f"Class {name!r} cannot extend itself.")
            implemented = []
            if self.match("IMPLEMENTS"):
                implemented.append(self.expect("IDENT").value)
                while self.match("PUNCT", ","):
                    implemented.append(self.expect("IDENT").value)
                if len(implemented) != len(set(implemented)):
                    raise ParseError(f"Class {name!r} lists an interface more than once.")
            self.expect("PUNCT", "{")
            methods = []
            while self.current().kind != "EOF" and not (
                self.current().kind == "PUNCT" and self.current().value == "}"
            ):
                if self.match("NEWLINE"):
                    continue
                if not self.match("FN"):
                    token = self.current()
                    raise ParseError(
                        f"Class bodies may contain methods only at line {token.line}, column {token.column}."
                    )
                method_name = self.expect("IDENT").value
                parameters = self._parse_parameters(method_name)
                methods.append((method_name, parameters, self.block()))
                while self.match("NEWLINE"):
                    pass
            self.expect("PUNCT", "}")
            names = [method[0] for method in methods]
            if len(names) != len(set(names)):
                raise ParseError(f"Class {name!r} has duplicate methods.")
            return ("class", name, parent_name, methods, implemented)
        if self.match("FN"):
            name = self.expect("IDENT").value
            type_parameters = []
            if self.match("OP", "<"):
                type_parameters.append(self.expect("IDENT").value)
                while self.match("PUNCT", ","):
                    type_parameters.append(self.expect("IDENT").value)
                self.expect("OP", ">")
                if len(type_parameters) != len(set(type_parameters)):
                    raise ParseError(f"Function {name!r} has duplicate type parameters.")
            self.expect("PUNCT", "(")
            parameters = []
            parameter_types = []
            if not self.match("PUNCT", ")"):
                while True:
                    parameter_name = self.expect("IDENT").value
                    parameters.append(parameter_name)
                    parameter_type = None
                    if self.match("PUNCT", ":"):
                        parameter_type = self._parse_type()
                    parameter_types.append(parameter_type)
                    if not self.match("PUNCT", ","):
                        break
                self.expect("PUNCT", ")")
            if len(parameters) != len(set(parameters)):
                raise ParseError(f"Function {name!r} has duplicate parameter names.")
            return_type = None
            if self.match("OP", "-"):
                self.expect("OP", ">")
                return_type = self._parse_type()
            undeclared = {part for part in self._type_names(parameter_types + [return_type]) if part not in type_parameters and part not in {"int", "float", "string", "bool", "list", "dict"}}
            if undeclared:
                raise ParseError(f"Function {name!r} uses undeclared type parameter(s): {', '.join(sorted(undeclared))}.")
            return ("function", name, parameters, self.block(), type_parameters, parameter_types, return_type)
        if self.match("BREAK"):
            return ("break",)
        if self.match("CONTINUE"):
            return ("continue",)
        if self.match("FOR"):
            self.expect("PUNCT", "(")
            if self.current().kind == "LET":
                self.advance()
                name = self.expect("IDENT").value
                self.expect("OP", "=")
                initial = ("let", name, self.expression())
                self.expect("NEWLINE")
                condition = self.expression()
                self.expect("NEWLINE")
                increment = self._for_increment()
                self.expect("PUNCT", ")")
                return ("for_c", initial, condition, increment, self.block())
            name = self.expect("IDENT").value
            if self.match("IN"):
                iterable = self.expression()
                self.expect("PUNCT", ")")
                return ("for", name, iterable, self.block())
            self.expect("OP", "=")
            initial = ("let", name, self.expression())
            self.expect("NEWLINE")
            condition = self.expression()
            self.expect("NEWLINE")
            increment = self._for_increment()
            self.expect("PUNCT", ")")
            return ("for_c", initial, condition, increment, self.block())
        if self.match("YIELD"):
            if self.current().kind in ("NEWLINE", "EOF") or (
                self.current().kind == "PUNCT" and self.current().value == "}"
            ):
                raise ParseError("'yield' requires a value.")
            return ("yield", self.expression())
        if self.match("RETURN"):
            if self.current().kind in ("NEWLINE", "EOF") or (
                self.current().kind == "PUNCT" and self.current().value == "}"
            ):
                return ("return", ("literal", None))
            return ("return", self.expression())
        type_tokens = {"TYPE_INT": "int", "TYPE_FLOAT": "float", "TYPE_STRING": "string", "TYPE_BOOL": "bool"}
        if self.current().kind in (*type_tokens, "TYPE_LIST", "TYPE_DICT"):
            declared_type = self._parse_type()
            name = self.expect("IDENT").value
            self.expect("OP", "=")
            return ("typed_let", declared_type, name, self.expression())
        if self.match("LET"):
            if self.match("PUNCT", "["):
                names = [self.expect("IDENT").value]
                while self.match("PUNCT", ","):
                    names.append(self.expect("IDENT").value)
                self.expect("PUNCT", "]")
                if len(names) != len(set(names)):
                    raise ParseError("Destructuring declaration contains duplicate names.")
                self.expect("OP", "=")
                return ("destructure_let", names, self.expression())
            name = self.expect("IDENT").value
            self.expect("OP", "=")
            return ("let", name, self.expression())
        if (self.current().kind == "IDENT"
                and self.tokens[self.pos + 1].kind == "OP"
                and self.tokens[self.pos + 1].value == "="):
            name = self.advance().value
            self.expect("OP", "=")
            return ("assign", name, self.expression())
        if self.current().kind == "IDENT":
            saved_position = self.pos
            target = self.expression()
            if self.match("OP", "="):
                if target[0] != "member":
                    raise ParseError("Only object fields can be assigned through member access.")
                return ("member_assign", target[1], target[2], self.expression())
            self.pos = saved_position
        if self.current().kind == "PRINT":
            print_token = self.advance()
            # Treat print(...) as call-style syntax only when the opening
            # parenthesis is adjacent; preserve print (expression) * value.
            if (self.current().kind == "PUNCT" and self.current().value == "("
                    and self.current().column == print_token.column + len("print")):
                self.advance()
                value = self.expression()
                self.expect("PUNCT", ")")
                return ("print", value)
            return ("print", self.expression())
        if self.match("WHILE"):
            return ("while", self.expression(), self.block())
        if self.match("IF"):
            condition = self.expression()
            then_body = self.block()
            after_block = self.pos
            while self.match("NEWLINE"):
                pass
            else_body = None
            if self.match("ELIF"):
                elif_condition = self.expression()
                elif_body = self.block()
                else_body = [("if", elif_condition, elif_body, self._parse_optional_else())]
            elif self.match("ELSE"):
                while self.match("NEWLINE"):
                    pass
                if self.current().kind in ("IF", "ELIF"):
                    else_body = [self.statement()]
                else:
                    else_body = self.block()
            else:
                self.pos = after_block
            return ("if", condition, then_body, else_body)
        return ("expr", self.expression())


    def _pattern_from_expression(self, expression, allow_binding=False):
        kind = expression[0]
        if kind == "literal":
            # Preserve the original literal AST payload for bytecode compatibility.
            return expression[1]
        if kind == "unary" and expression[1] in ("+", "-") and expression[2][0] == "literal":
            value = expression[2][1]
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                return value if expression[1] == "+" else -value
        if kind == "variable":
            if expression[1] == "_":
                return ("wildcard",)
            if allow_binding:
                return ("bind", expression[1])
        if kind == "list":
            return ("list_pattern", [
                self._pattern_from_expression(item, allow_binding=True)
                for item in expression[1]
            ])
        token = self.current()
        raise ParseError(
            f"Match cases must use literal values or supported structural patterns at line {token.line}, column {token.column}."
        )

    @staticmethod
    def _pattern_binding_names(pattern):
        if not isinstance(pattern, tuple):
            return []
        if pattern[0] == "bind":
            return [pattern[1]]
        if pattern[0] == "list_pattern":
            return [
                name
                for child in pattern[1]
                for name in Parser._pattern_binding_names(child)
            ]
        return []

    def _parse_optional_else(self):
        after_block = self.pos
        while self.match("NEWLINE"):
            pass
        if self.match("ELIF"):
            condition = self.expression()
            body = self.block()
            return [("if", condition, body, self._parse_optional_else())]
        if self.match("ELSE"):
            while self.match("NEWLINE"):
                pass
            if self.current().kind in ("IF", "ELIF"):
                return [self.statement()]
            return self.block()
        self.pos = after_block
        return None

    def _parse_parameters(self, method_name):
        self.expect("PUNCT", "(")
        parameters = []
        if not self.match("PUNCT", ")"):
            parameters.append(self.expect("IDENT").value)
            while self.match("PUNCT", ","):
                parameters.append(self.expect("IDENT").value)
            self.expect("PUNCT", ")")
        if len(parameters) != len(set(parameters)) or "this" in parameters:
            raise ParseError(f"Invalid or duplicate parameter in method {method_name!r}.")
        return parameters

    @staticmethod
    def _type_names(types):
        names = set()
        for type_name in types:
            if not type_name:
                continue
            generic = type_name.split("<", 1)
            if len(generic) == 1:
                names.add(type_name)
            else:
                inner = generic[1][:-1]
                depth = 0
                start = 0
                for index, char in enumerate(inner):
                    if char == "<":
                        depth += 1
                    elif char == ">":
                        depth -= 1
                    elif char == "," and depth == 0:
                        names.update(Parser._type_names([inner[start:index].strip()]))
                        start = index + 1
                names.update(Parser._type_names([inner[start:].strip()]))
        return names

    def _parse_type(self):
        """Parse primitive, generic collection, or function-local type variable."""
        primitive = {"TYPE_INT": "int", "TYPE_FLOAT": "float",
                     "TYPE_STRING": "string", "TYPE_BOOL": "bool"}
        token = self.advance()
        if token.kind in primitive:
            return primitive[token.kind]
        if token.kind == "IDENT":
            return token.value
        if token.kind == "TYPE_LIST":
            self.expect("OP", "<")
            item_type = self._parse_type()
            self.expect("OP", ">")
            return f"list<{item_type}>"
        if token.kind == "TYPE_DICT":
            self.expect("OP", "<")
            key_token = self.current()
            if key_token.kind not in primitive:
                raise ParseError(
                    f"Dictionary keys must use a primitive type at line {key_token.line}, column {key_token.column}."
                )
            key_type = self._parse_type()
            self.expect("PUNCT", ",")
            value_type = self._parse_type()
            self.expect("OP", ">")
            return f"dict<{key_type},{value_type}>"
        raise ParseError(
            f"Expected a type name at line {token.line}, column {token.column}."
        )

    def _for_increment(self):
        name = self.expect("IDENT").value
        self.expect("OP", "=")
        return ("assign", name, self.expression())

    def block(self):
        self.expect("PUNCT", "{")
        statements = []
        while self.current().kind != "EOF" and not (
            self.current().kind == "PUNCT" and self.current().value == "}"
        ):
            if self.match("NEWLINE"):
                continue
            statements.append(self.statement())
            if self.current().kind not in ("NEWLINE", "PUNCT", "EOF"):
                token = self.current()
                raise ParseError(f"Expected end of line in block at line {token.line}, column {token.column}.")
            while self.match("NEWLINE"):
                pass
        self.expect("PUNCT", "}")
        return statements

    def expression(self, min_prec=0):
        token = self.current()
        if token.kind == "NUMBER":
            self.advance()
            left = ("literal", token.value)
        elif token.kind == "STRING":
            self.advance()
            left = ("literal", token.value)
        elif token.kind in ("TRUE", "FALSE"):
            self.advance()
            left = ("literal", token.kind == "TRUE")
        elif token.kind == "NULL":
            self.advance()
            left = ("literal", None)
        elif token.kind == "IDENT":
            self.advance()
            left = ("variable", token.value)
        elif self.match("NEW"):
            class_name = self.expect("IDENT").value
            self.expect("PUNCT", "(")
            arguments = []
            if not self.match("PUNCT", ")"):
                arguments.append(self.expression())
                while self.match("PUNCT", ","):
                    arguments.append(self.expression())
                self.expect("PUNCT", ")")
            left = ("new", class_name, arguments)
        elif token.kind == "OP" and token.value in ("-", "+"):
            self.advance()
            left = ("unary", token.value, self.expression(5))
        elif self.match("NOT"):
            left = ("unary", "not", self.expression(5))
        elif self.match("PUNCT", "["):
            items = []
            if not self.match("PUNCT", "]"):
                items.append(self.expression())
                while self.match("PUNCT", ","):
                    if self.current().kind == "PUNCT" and self.current().value == "]":
                        break
                    items.append(self.expression())
                self.expect("PUNCT", "]")
            left = ("list", items)
        elif self.match("PUNCT", "{"):
            entries = []
            if not self.match("PUNCT", "}"):
                while True:
                    key_token = self.current()
                    if key_token.kind == "STRING":
                        self.advance()
                        key = ("literal", key_token.value)
                    elif key_token.kind == "NUMBER":
                        self.advance()
                        key = ("literal", key_token.value)
                    elif key_token.kind == "IDENT":
                        self.advance()
                        key = ("literal", key_token.value)
                    else:
                        raise ParseError(f"Expected a dictionary key at line {key_token.line}, column {key_token.column}.")
                    self.expect("PUNCT", ":")
                    entries.append((key, self.expression()))
                    if not self.match("PUNCT", ","):
                        break
                    if self.current().kind == "PUNCT" and self.current().value == "}":
                        break
                self.expect("PUNCT", "}")
            left = ("dict", entries)
        elif self.match("PUNCT", "("):
            left = self.expression()
            self.expect("PUNCT", ")")
        else:
            raise ParseError(f"Expected an expression at line {token.line}, column {token.column}.")

        while True:
            if self.match("PUNCT", "."):
                member_name = self.expect("IDENT").value
                if self.match("PUNCT", "("):
                    arguments = []
                    if not self.match("PUNCT", ")"):
                        arguments.append(self.expression())
                        while self.match("PUNCT", ","):
                            arguments.append(self.expression())
                        self.expect("PUNCT", ")")
                    left = ("method_call", left, member_name, arguments)
                else:
                    left = ("member", left, member_name)
                continue
            if self.match("PUNCT", "("):
                if left[0] != "variable":
                    raise ParseError("Only named functions can be called.")
                arguments = []
                if not self.match("PUNCT", ")"):
                    arguments.append(self.expression())
                    while self.match("PUNCT", ","):
                        arguments.append(self.expression())
                    self.expect("PUNCT", ")")
                left = ("call", left[1], arguments)
                continue
            if self.match("PUNCT", "["):
                index = self.expression()
                self.expect("PUNCT", "]")
                left = ("index", left, index)
                continue
            token = self.current()
            op = token.value if token.kind == "OP" else ("and" if token.kind == "AND" else "or" if token.kind == "OR" else None)
            if op not in PRECEDENCE:
                break
            prec = PRECEDENCE[op]
            if prec < min_prec:
                break
            self.advance()
            right = self.expression(prec + 1)
            left = ("binary", op, left, right)
        return left
