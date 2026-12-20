import io
import json
import unittest

from forever.lsp import LanguageServer


def frame(message):
    body = json.dumps(message, ensure_ascii=False).encode("utf-8")
    return f"Content-Length: {len(body)}\r\n\r\n".encode("ascii") + body


def decode_frames(data):
    messages = []
    offset = 0
    while offset < len(data):
        header_end = data.index(b"\r\n\r\n", offset)
        header = data[offset:header_end].decode("ascii")
        length = int(header.split(":", 1)[1].strip())
        start = header_end + 4
        body = data[start:start + length]
        messages.append(json.loads(body.decode("utf-8")))
        offset = start + length
    return messages


class LanguageServerTests(unittest.TestCase):
    def run_messages(self, *messages):
        reader = io.BytesIO(b"".join(frame(message) for message in messages))
        writer = io.BytesIO()
        server = LanguageServer(reader=reader, writer=writer)
        result = server.run()
        return result, decode_frames(writer.getvalue()), server

    def test_initialize_and_shutdown_protocol(self):
        result, messages, server = self.run_messages(
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
            {"jsonrpc": "2.0", "id": 2, "method": "shutdown"},
            {"jsonrpc": "2.0", "method": "exit"},
        )
        self.assertEqual(result, 0)
        self.assertEqual(messages[0]["id"], 1)
        self.assertTrue(messages[0]["result"]["capabilities"]["hoverProvider"])
        self.assertEqual(messages[1], {"jsonrpc": "2.0", "id": 2, "result": None})
        self.assertTrue(server.shutdown_requested)

    def test_did_open_publishes_syntax_diagnostics(self):
        result, messages, _server = self.run_messages(
            {"jsonrpc": "2.0", "method": "textDocument/didOpen", "params": {
                "textDocument": {"uri": "file:///sample.fr", "version": 1, "text": "let value =\n"}
            }},
            {"jsonrpc": "2.0", "method": "exit"},
        )
        self.assertEqual(result, 0)
        notification = messages[0]
        self.assertEqual(notification["method"], "textDocument/publishDiagnostics")
        self.assertEqual(notification["params"]["uri"], "file:///sample.fr")
        self.assertEqual(notification["params"]["diagnostics"][0]["severity"], 1)

    def test_did_open_publishes_static_checker_warnings(self):
        _result, messages, _server = self.run_messages(
            {"jsonrpc": "2.0", "method": "textDocument/didOpen", "params": {
                "textDocument": {"uri": "file:///typed.fr", "version": 1, "text": 'int count = "wrong"\n'}
            }},
            {"jsonrpc": "2.0", "method": "exit"},
        )
        diagnostics = messages[0]["params"]["diagnostics"]
        self.assertTrue(diagnostics)
        self.assertEqual(diagnostics[0]["severity"], 2)
        self.assertEqual(diagnostics[0]["code"], "type")

    def test_full_document_changes_ignore_stale_versions(self):
        _result, messages, server = self.run_messages(
            {"jsonrpc": "2.0", "method": "textDocument/didOpen", "params": {
                "textDocument": {"uri": "file:///change.fr", "version": 1, "text": "let value =\n"}
            }},
            {"jsonrpc": "2.0", "method": "textDocument/didChange", "params": {
                "textDocument": {"uri": "file:///change.fr", "version": 2},
                "contentChanges": [{"text": "let value = 42\n"}],
            }},
            {"jsonrpc": "2.0", "method": "textDocument/didChange", "params": {
                "textDocument": {"uri": "file:///change.fr", "version": 1},
                "contentChanges": [{"text": "let value =\n"}],
            }},
            {"jsonrpc": "2.0", "method": "exit"},
        )
        self.assertEqual(len(messages), 2)
        self.assertEqual(messages[1]["params"]["diagnostics"], [])
        self.assertEqual(server.documents["file:///change.fr"]["version"], 2)

    def test_completion_includes_keywords_builtins_and_types(self):
        _result, messages, _server = self.run_messages(
            {"jsonrpc": "2.0", "id": 3, "method": "textDocument/completion", "params": {}},
            {"jsonrpc": "2.0", "method": "exit"},
        )
        labels = {item["label"] for item in messages[0]["result"]["items"]}
        self.assertTrue({"fn", "if", "ffi_call", "length", "list", "dict"} <= labels)

    def test_hover_returns_builtin_documentation(self):
        _result, messages, _server = self.run_messages(
            {"jsonrpc": "2.0", "method": "textDocument/didOpen", "params": {
                "textDocument": {"uri": "file:///hover.fr", "version": 1, "text": "let n = length([1])"}
            }},
            {"jsonrpc": "2.0", "id": 4, "method": "textDocument/hover", "params": {
                "textDocument": {"uri": "file:///hover.fr"},
                "position": {"line": 0, "character": 12},
            }},
            {"jsonrpc": "2.0", "method": "exit"},
        )
        hover = messages[1]["result"]
        self.assertIn("length", hover["contents"]["value"])

    def test_unknown_request_method_returns_method_not_found(self):
        _result, messages, _server = self.run_messages(
            {"jsonrpc": "2.0", "id": 9, "method": "textDocument/rename", "params": {}},
            {"jsonrpc": "2.0", "method": "exit"},
        )
        self.assertEqual(messages[0]["error"]["code"], -32601)

    def test_malformed_header_returns_protocol_error(self):
        reader = io.BytesIO(b"Content-Length: invalid\r\n\r\n")
        writer = io.BytesIO()
        server = LanguageServer(reader=reader, writer=writer)
        self.assertEqual(server.run(), 1)
        message = decode_frames(writer.getvalue())[0]
        self.assertEqual(message["error"]["code"], -32700)


    def test_invalid_request_params_return_invalid_params(self):
        _result, messages, _server = self.run_messages(
            {"jsonrpc": "2.0", "id": 10, "method": "textDocument/completion", "params": []},
            {"jsonrpc": "2.0", "method": "exit"},
        )
        self.assertEqual(messages[0]["error"]["code"], -32602)

    def test_malformed_change_payload_is_ignored(self):
        _result, messages, server = self.run_messages(
            {"jsonrpc": "2.0", "method": "textDocument/didOpen", "params": {
                "textDocument": {"uri": "file:///safe.fr", "version": 1, "text": "let x = 1"}
            }},
            {"jsonrpc": "2.0", "method": "textDocument/didChange", "params": {
                "textDocument": {"uri": "file:///safe.fr", "version": "two"},
                "contentChanges": "not-an-array",
            }},
            {"jsonrpc": "2.0", "method": "exit"},
        )
        self.assertEqual(len(messages), 1)
        self.assertEqual(server.documents["file:///safe.fr"]["version"], 1)

    def test_hover_positions_follow_utf16_code_units(self):
        line = 'print "😀" + length("x")'
        position = len(line[:line.index("length")].encode("utf-16-le")) // 2
        self.assertEqual(LanguageServer._word_at(line, {"line": 0, "character": position}), "length")
        self.assertEqual(LanguageServer._python_column_to_utf16(line, line.index("length")), position)

if __name__ == "__main__":
    unittest.main()
