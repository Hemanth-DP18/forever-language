"""Comment-preserving canonical source formatter."""

from .lexer import Lexer
from .parser import Parser


_BLOCK_HEADS = {
    "if", "elif", "while", "for", "fn", "class", "interface",
    "try", "catch", "else", "match", "case", "default",
}
_DICT_PREDECESSORS = {
    "=", "return", "yield", "print", "(", "[", ",", ":",
    "+", "-", "*", "/", "%", "==", "!=", "<", ">", "<=", ">=",
}


def _string_literal(value):
    escaped = (
        value.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\n", "\\n")
        .replace("\t", "\\t")
        .replace("\r", "\\r")
    )
    return '"' + escaped + '"'


def _token_text(token):
    if token.kind == "STRING":
        return _string_literal(token.value)
    if token.kind in ("NUMBER", "IDENT", "OP", "PUNCT", "COMMENT"):
        return str(token.value)
    return str(token.value)


def format_source(source):
    """Validate and format Forever source while preserving line comments."""
    Parser(Lexer(source).tokenize()).parse()
    tokens = Lexer(source, preserve_comments=True).tokenize()
    lines = []
    current = ""
    indent = 0
    previous = None
    brace_stack = []
    line_has_block_head = False
    paren_depth = 0
    unary_pending = False

    def flush():
        nonlocal current
        value = current.rstrip()
        if value:
            lines.append(("    " * indent) + value)
        current = ""

    def append_word(value):
        nonlocal current, unary_pending
        if unary_pending:
            current += value
            unary_pending = False
            return
        if current and not current.endswith((" ", "(", "[", ".", "{")):
            current += " "
        current += value

    skip_next = False
    for index, token in enumerate(tokens):
        if skip_next:
            skip_next = False
            continue
        if token.kind == "EOF":
            break
        value = _token_text(token)
        if token.kind == "NEWLINE":
            flush()
            previous = token
            if paren_depth == 0:
                line_has_block_head = False
            continue
        if token.kind == "COMMENT":
            if current:
                current += "  "
            current += value
            flush()
            previous = token
            continue
        if token.kind == "PUNCT" and value == "{":
            previous_value = previous.value if previous is not None else None
            is_dict = previous_value in _DICT_PREDECESSORS
            is_block = not is_dict and (
                line_has_block_head or previous_value in {"else", "try", "catch", "finally", "case", "default"}
            )
            if is_block:
                if current:
                    current += " {"
                    flush()
                else:
                    current = "{"
                    flush()
                indent += 1
                line_has_block_head = False
                brace_stack.append(True)
            else:
                if current and not current.endswith((" ", "(", "[", ":", ",")):
                    current += " "
                current += "{"
                brace_stack.append(False)
            previous = token
            continue
        if token.kind == "PUNCT" and value == "}":
            is_block = brace_stack.pop() if brace_stack else False
            if is_block:
                flush()
                indent = max(0, indent - 1)
                current = "}"
            else:
                current = current.rstrip() + "}"
            previous = token
            continue
        if token.kind == "PUNCT":
            if value == "(":
                if previous is not None and previous.value in {"if", "while", "for", "match", "catch"}:
                    current = current.rstrip() + " ("
                else:
                    current += "("
                paren_depth += 1
            elif value == ")":
                current = current.rstrip() + ")"
                paren_depth = max(0, paren_depth - 1)
            elif value == "[":
                if current and current[-1].isalnum():
                    current += "["
                else:
                    current += "["
            elif value == "]":
                current = current.rstrip() + "]"
            elif value == ",":
                current = current.rstrip() + ", "
            elif value == ":":
                current = current.rstrip() + ": "
            elif value == ".":
                current = current.rstrip() + "."
            else:
                append_word(value)
        elif token.kind == "OP":
            if value == "-" and index + 1 < len(tokens) and tokens[index + 1].value == ">":
                current = current.rstrip() + " -> "
                previous = tokens[index + 1]
                skip_next = True
                continue
            if value in ("+", "-") and (
                previous is None
                or previous.kind in ("OP", "NEWLINE")
                or previous.value in ("(", "[", "{", ",", ":", "=", "return", "yield", "print", "not", "if", "while", "for")
            ):
                if previous is not None and previous.value in ("=", "+", "-", "*", "/", "%", "==", "!=", "<", ">", "<=", ">=", "return", "yield", "print", "not", "if", "while", "for"):
                    current = current.rstrip() + " " + value
                else:
                    current = current.rstrip() + value
                unary_pending = True
            else:
                current = current.rstrip() + " " + value + " "
        else:
            if value in _BLOCK_HEADS:
                line_has_block_head = True
            append_word(value)
        previous = token

    flush()
    return "\n".join(lines).rstrip() + ("\n" if lines else "")
