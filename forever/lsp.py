"""Dependency-free JSON-RPC Language Server Protocol implementation."""

import json
import re
import sys

from .errors import LexerError, ParseError
from .lexer import Lexer
from .parser import Parser


MAX_MESSAGE_BYTES = 8 * 1024 * 1024
_KEYWORDS = (
    "let", "var", "fn", "function", "return", "yield", "if", "elif", "else",
    "while", "for", "in", "break", "continue", "match", "case", "default",
    "try", "catch", "class", "new", "extends", "implements", "interface",
    "import", "as", "export", "true", "false", "null", "and", "or", "not",
)
_BUILTINS = {
    "print": "Write a value to the configured output stream.",
    "length": "Return the number of items in a list, string or dictionary.",
    "iter": "Create or return an iterator for a list, string, dictionary or generator.",
    "next": "Advance an iterator and return a {done, value} result.",
    "type_of": "Return the runtime type name of a value.",
    "ffi_call": "Call a host-registered FFI symbol; disabled unless the host opts in.",
}
_TYPES = {
    "int": "Signed integer type annotation.",
    "float": "Floating-point type annotation.",
    "string": "Text type annotation.",
    "bool": "Boolean type annotation.",
    "list": "List collection type; supports recursive type arguments.",
    "dict": "Dictionary type; supports key and value type arguments.",
}


class LspProtocolError(ValueError):
    pass


class LanguageServer:
    def __init__(self, reader=None, writer=None):
        self.reader = reader or sys.stdin.buffer
        self.writer = writer or sys.stdout.buffer
        self.documents = {}
        self.running = True
        self.shutdown_requested = False

    def _read_message(self):
        headers = {}
        saw_header = False
        while True:
            line = self.reader.readline()
            if not line:
                if not saw_header:
                    return None
                raise LspProtocolError("Unexpected end of input in LSP headers")
            saw_header = True
            if line in (b"\r\n", b"\n"):
                break
            try:
                name, value = line.decode("ascii").split(":", 1)
            except (UnicodeDecodeError, ValueError) as exc:
                raise LspProtocolError("Malformed LSP header") from exc
            headers[name.strip().lower()] = value.strip()
        try:
            length = int(headers["content-length"])
        except (KeyError, ValueError) as exc:
            raise LspProtocolError("Missing or invalid Content-Length header") from exc
        if length < 0 or length > MAX_MESSAGE_BYTES:
            raise LspProtocolError("LSP message exceeds the configured size limit")
        chunks = []
        remaining = length
        while remaining:
            chunk = self.reader.read(remaining)
            if not chunk:
                raise LspProtocolError("Truncated LSP message body")
            chunks.append(chunk)
            remaining -= len(chunk)
        try:
            message = json.loads(b"".join(chunks).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise LspProtocolError(f"Invalid JSON-RPC body: {exc}") from exc
        if not isinstance(message, dict):
            raise LspProtocolError("JSON-RPC message must be an object")
        return message

    def _write_message(self, message):
        body = json.dumps(message, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        header = f"Content-Length: {len(body)}\r\n\r\n".encode("ascii")
        self.writer.write(header + body)
        self.writer.flush()

    def _response(self, request_id, result):
        self._write_message({"jsonrpc": "2.0", "id": request_id, "result": result})

    def _error(self, request_id, code, message):
        self._write_message({
            "jsonrpc": "2.0",
            "id": request_id,
            "error": {"code": code, "message": message},
        })

    def _notify(self, method, params):
        self._write_message({"jsonrpc": "2.0", "method": method, "params": params})

    @staticmethod
    def _python_column_to_utf16(line, character):
        return len(line[:character].encode("utf-16-le")) // 2

    @staticmethod
    def _utf16_column_to_python(line, character):
        units = 0
        for index, value in enumerate(line):
            width = 2 if ord(value) > 0xFFFF else 1
            if units + width > character:
                return index
            units += width
        return len(line)

    @staticmethod
    def _position_from_error(message):
        match = re.search(r"line (\d+), column (\d+)", str(message))
        if not match:
            return 0, 0
        return max(0, int(match.group(1)) - 1), max(0, int(match.group(2)) - 1)

    @staticmethod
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

    def _diagnostics(self, source):
        try:
            tokens = Lexer(source).tokenize()
            statements = Parser(tokens).parse()
        except (LexerError, ParseError) as exc:
            line, column = self._position_from_error(exc)
            source_lines = source.splitlines()
            line_text = source_lines[line] if line < len(source_lines) else ""
            start_column = self._python_column_to_utf16(line_text, column)
            end_column = start_column + (
                2 if column < len(line_text) and ord(line_text[column]) > 0xFFFF else 1
            )
            return [{
                "range": {
                    "start": {"line": line, "character": start_column},
                    "end": {"line": line, "character": end_column},
                },
                "severity": 1,
                "source": "Forever",
                "code": "syntax",
                "message": str(exc),
            }]
        from .checker import check_ast
        starts = self._top_level_start_lines(tokens)
        diagnostics = []
        for diagnostic in check_ast(statements):
            line = starts[diagnostic.statement_index] if diagnostic.statement_index < len(starts) else 0
            diagnostics.append({
                "range": {
                    "start": {"line": line, "character": 0},
                    "end": {"line": line, "character": 1},
                },
                "severity": 2,
                "source": "Forever",
                "code": "type",
                "message": str(diagnostic),
            })
        return diagnostics

    def _publish_diagnostics(self, uri, source):
        self._notify("textDocument/publishDiagnostics", {
            "uri": uri,
            "diagnostics": self._diagnostics(source),
        })

    @staticmethod
    def _completion_items():
        items = [
            {"label": item, "kind": 14, "detail": "Forever keyword"}
            for item in _KEYWORDS
        ]
        items.extend(
            {"label": name, "kind": 3, "detail": description}
            for name, description in _BUILTINS.items()
        )
        items.extend(
            {"label": name, "kind": 7, "detail": description}
            for name, description in _TYPES.items()
        )
        return items

    @staticmethod
    def _word_at(source, position):
        lines = source.splitlines()
        line_number = position.get("line", 0)
        character = position.get("character", 0)
        if line_number < 0 or line_number >= len(lines):
            return ""
        line = lines[line_number]
        if character < 0:
            return ""
        character = LanguageServer._utf16_column_to_python(line, character)
        start = character
        end = character
        while start > 0 and (line[start - 1].isalnum() or line[start - 1] == "_"):
            start -= 1
        while end < len(line) and (line[end].isalnum() or line[end] == "_"):
            end += 1
        return line[start:end]

    def _hover(self, uri, position):
        document = self.documents.get(uri)
        if document is None:
            return None
        word = self._word_at(document["text"], position)
        if word in _BUILTINS:
            value = f"**Forever builtin: {word}**\n\n{_BUILTINS[word]}"
        elif word in _TYPES:
            value = f"**Forever type: {word}**\n\n{_TYPES[word]}"
        elif word in _KEYWORDS:
            value = f"**Forever keyword: {word}**"
        else:
            return None
        return {"contents": {"kind": "markdown", "value": value}}

    def _did_open(self, params):
        document = params.get("textDocument", {})
        uri = document.get("uri")
        text = document.get("text")
        if not isinstance(uri, str) or not isinstance(text, str):
            return
        self.documents[uri] = {"text": text, "version": document.get("version")}
        self._publish_diagnostics(uri, text)

    def _did_change(self, params):
        document = params.get("textDocument", {})
        uri = document.get("uri")
        current = self.documents.get(uri)
        changes = params.get("contentChanges", [])
        if current is None or not isinstance(changes, list) or not changes:
            return
        version = document.get("version")
        if version is not None and (
            not isinstance(version, int) or isinstance(version, bool)
        ):
            return
        if version is not None and current["version"] is not None and version <= current["version"]:
            return
        if not isinstance(changes[-1], dict):
            return
        text = changes[-1].get("text")
        if not isinstance(text, str):
            return
        current["text"] = text
        current["version"] = version
        self._publish_diagnostics(uri, text)

    def _dispatch(self, message):
        request_id = message.get("id")
        method = message.get("method")
        params = message.get("params")
        if params is None:
            params = {}
        if not isinstance(params, dict):
            if "id" in message:
                self._error(request_id, -32602, "Request params must be an object")
            return
        if message.get("jsonrpc") != "2.0" or not isinstance(method, str):
            if "id" in message:
                self._error(request_id, -32600, "Invalid JSON-RPC request")
            return
        if method == "initialize":
            self._response(request_id, {
                "capabilities": {
                    "positionEncoding": "utf-16",
                    "textDocumentSync": 1,
                    "completionProvider": {"resolveProvider": False},
                    "hoverProvider": True,
                },
                "serverInfo": {"name": "Forever Language Server", "version": "1.45"},
            })
        elif method == "initialized":
            return
        elif method == "shutdown":
            self.shutdown_requested = True
            self._response(request_id, None)
        elif method == "exit":
            self.running = False
        elif method == "textDocument/didOpen":
            self._did_open(params)
        elif method == "textDocument/didChange":
            self._did_change(params)
        elif method == "textDocument/didClose":
            document = params.get("textDocument", {})
            uri = document.get("uri")
            if isinstance(uri, str):
                self.documents.pop(uri, None)
                self._notify("textDocument/publishDiagnostics", {"uri": uri, "diagnostics": []})
        elif method == "textDocument/completion":
            self._response(request_id, {"isIncomplete": False, "items": self._completion_items()})
        elif method == "textDocument/hover":
            document = params.get("textDocument", {})
            self._response(request_id, self._hover(document.get("uri"), params.get("position", {})))
        elif method == "$/cancelRequest":
            return
        elif "id" in message:
            self._error(request_id, -32601, f"Method not found: {method}")

    def run(self):
        while self.running:
            try:
                message = self._read_message()
            except LspProtocolError as exc:
                self._error(None, -32700, str(exc))
                return 1
            if message is None:
                break
            self._dispatch(message)
        return 0


def serve_lsp(reader=None, writer=None):
    return LanguageServer(reader=reader, writer=writer).run()
