"""Small static linter built on Forever's parser and gradual checker."""

from dataclasses import dataclass

from .checker import check_ast
from .lexer import Lexer
from .parser import Parser


@dataclass(frozen=True)
class LintDiagnostic:
    line: int
    severity: str
    code: str
    message: str


def _top_level_start_lines(tokens):
    lines = []
    depth = 0
    at_start = True
    for token in tokens:
        if token.kind == "EOF":
            break
        if token.kind == "NEWLINE":
            if depth == 0:
                at_start = True
            continue
        if at_start:
            lines.append(max(0, token.line - 1))
            at_start = False
        if token.kind == "PUNCT" and token.value in ("{", "[", "("):
            depth += 1
        elif token.kind == "PUNCT" and token.value in ("}", "]", ")"):
            depth = max(0, depth - 1)
    return lines


def lint_source(source):
    tokens = Lexer(source).tokenize()
    statements = Parser(tokens).parse()
    starts = _top_level_start_lines(tokens)
    diagnostics = []

    def report(top_index, severity, code, message):
        line = starts[top_index] if top_index < len(starts) else 0
        diagnostics.append(LintDiagnostic(line, severity, code, message))

    def visit_block(block, top_index, loop_depth=0, function_depth=0, owner="block", top_level=False):
        if not block:
            report(top_index, "warning", "empty-block", f"Empty {owner}.")
            return
        terminated = False
        for local_index, statement in enumerate(block):
            current_top = local_index if top_level else top_index
            kind = statement[0]
            if terminated:
                report(current_top, "warning", "unreachable", "Statement is unreachable after a terminating statement.")
            if kind == "expr" and statement[1][0] in ("literal", "variable"):
                report(current_top, "warning", "no-effect", "Expression statement has no observable effect.")
            if kind == "return":
                if function_depth == 0:
                    report(current_top, "warning", "return-outside-function", "Return appears outside a function.")
                terminated = True
            elif kind in ("break", "continue"):
                if loop_depth == 0:
                    report(current_top, "warning", "loop-control-outside-loop", f"{kind} appears outside a loop.")
                terminated = True
            elif kind == "if":
                visit_block(statement[2], current_top, loop_depth, function_depth, "if branch")
                if statement[3] is not None:
                    visit_block(statement[3], current_top, loop_depth, function_depth, "else branch")
            elif kind == "while":
                visit_block(statement[2], current_top, loop_depth + 1, function_depth, "while body")
            elif kind == "for":
                visit_block(statement[3], current_top, loop_depth + 1, function_depth, "for body")
            elif kind == "for_c":
                visit_block(statement[4], current_top, loop_depth + 1, function_depth, "for body")
            elif kind == "function":
                visit_block(statement[3], current_top, loop_depth, function_depth + 1, "function body")
            elif kind == "try":
                visit_block(statement[1], current_top, loop_depth, function_depth, "try body")
                visit_block(statement[3], current_top, loop_depth, function_depth, "catch body")
            elif kind == "match":
                for _pattern, body in statement[2]:
                    visit_block(body, current_top, loop_depth, function_depth, "match case")
                if statement[3] is not None:
                    visit_block(statement[3], current_top, loop_depth, function_depth, "match default")
            elif kind == "class":
                for method in statement[3]:
                    if len(method) > 2 and isinstance(method[-1], list):
                        visit_block(method[-1], current_top, loop_depth, function_depth + 1, "method body")
            elif kind == "export":
                visit_block([statement[1]], current_top, loop_depth, function_depth, owner)
            if kind in ("return", "break", "continue"):
                terminated = True

    visit_block(statements, 0, top_level=True)

    for diagnostic in check_ast(statements):
        line = starts[diagnostic.statement_index] if diagnostic.statement_index < len(starts) else 0
        diagnostics.append(LintDiagnostic(line, "warning", "type", str(diagnostic)))
    return diagnostics
