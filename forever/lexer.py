"""Tokenizer for Forever v0.6."""
from dataclasses import dataclass
from .errors import LexerError

@dataclass(frozen=True)
class Token:
    kind: str
    value: object
    line: int
    column: int

KEYWORDS = {"let": "LET", "var": "LET", "print": "PRINT", "true": "TRUE", "false": "FALSE", "null": "NULL",
            "if": "IF", "else": "ELSE", "elif": "ELIF", "while": "WHILE", "class": "CLASS", "new": "NEW", "extends": "EXTENDS", "implements": "IMPLEMENTS", "interface": "INTERFACE",
            "fn": "FN", "function": "FN", "return": "RETURN", "yield": "YIELD", "import": "IMPORT", "as": "AS", "export": "EXPORT",
            "try": "TRY", "catch": "CATCH", "for": "FOR", "in": "IN", "break": "BREAK", "continue": "CONTINUE", "and": "AND", "or": "OR", "not": "NOT", "int": "TYPE_INT", "float": "TYPE_FLOAT", "string": "TYPE_STRING", "bool": "TYPE_BOOL", "list": "TYPE_LIST", "dict": "TYPE_DICT"}

class Lexer:
    def __init__(self, source: str, preserve_comments: bool = False):
        self.source = source
        self.preserve_comments = preserve_comments
        self.index = 0
        self.line = 1
        self.column = 1

    def _peek(self, offset=0):
        pos = self.index + offset
        return self.source[pos] if pos < len(self.source) else "\0"

    def _advance(self):
        ch = self._peek()
        if ch == "\0":
            return ch
        self.index += 1
        if ch == "\n":
            self.line += 1
            self.column = 1
        else:
            self.column += 1
        return ch

    def tokenize(self):
        tokens = []
        while self._peek() != "\0":
            ch = self._peek()
            if ch in " \t\r":
                self._advance()
                continue
            if ch == "\n" or ch == ";":
                line, col = self.line, self.column
                self._advance()
                tokens.append(Token("NEWLINE", "\n", line, col))
                continue
            if ch == "#" or (ch == "/" and self._peek(1) == "/"):
                line, col = self.line, self.column
                comment = []
                while self._peek() not in ("\n", "\0"):
                    comment.append(self._advance())
                if self.preserve_comments:
                    tokens.append(Token("COMMENT", "".join(comment), line, col))
                continue
            if ch.isdigit():
                tokens.append(self._number())
                continue
            if ch.isalpha() or ch == "_":
                tokens.append(self._identifier())
                continue
            if ch in ('"', "'"):
                tokens.append(self._string())
                continue
            line, col = self.line, self.column
            two = ch + self._peek(1)
            if two in ("==", "!=", "<=", ">="):
                self._advance()
                self._advance()
                tokens.append(Token("OP", two, line, col))
                continue
            if ch in "+-*/%<>=":
                self._advance()
                tokens.append(Token("OP", ch, line, col))
                continue
            if ch in "(){}[],:.":
                self._advance()
                tokens.append(Token("PUNCT", ch, line, col))
                continue
            raise LexerError(f"Unexpected character {ch!r} at line {line}, column {col}.")
        tokens.append(Token("EOF", None, self.line, self.column))
        return tokens

    def _number(self):
        line, col = self.line, self.column
        chars = []
        while self._peek().isdigit():
            chars.append(self._advance())
        if self._peek() == "." and self._peek(1).isdigit():
            chars.append(self._advance())
            while self._peek().isdigit():
                chars.append(self._advance())
        value = "".join(chars)
        return Token("NUMBER", float(value) if "." in value else int(value), line, col)

    def _identifier(self):
        line, col = self.line, self.column
        chars = []
        while self._peek().isalnum() or self._peek() == "_":
            chars.append(self._advance())
        value = "".join(chars)
        return Token(KEYWORDS.get(value, "IDENT"), value, line, col)

    def _string(self):
        line, col = self.line, self.column
        quote = self._advance()
        chars = []
        while self._peek() not in (quote, "\0", "\n"):
            ch = self._advance()
            if ch == "\\":
                escaped = self._advance()
                mapping = {"n": "\n", "t": "\t", "r": "\r", "\\": "\\", quote: quote}
                if escaped not in mapping:
                    raise LexerError(f"Unknown escape sequence at line {self.line}, column {self.column}.")
                chars.append(mapping[escaped])
            else:
                chars.append(ch)
        if self._peek() != quote:
            raise LexerError(f"Unterminated string at line {line}, column {col}.")
        self._advance()
        return Token("STRING", "".join(chars), line, col)
