"""CLI and package version consistency tests."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from forever import __version__


class CLITests(unittest.TestCase):
    def test_module_cli_reports_package_version(self):
        result = subprocess.run(
            [sys.executable, "-m", "forever.cli", "--version"],
            check=True,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.stdout.strip(), f"Forever {__version__}")

    def test_check_command_accepts_valid_annotations(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "valid.fr"
            source.write_text("int count = 3\nlist<int> values = [1, 2]", encoding="utf-8")
            result = subprocess.run(
                [sys.executable, "-m", "forever.cli", "check", str(source)],
                capture_output=True, text=True, check=False,
            )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("no known type errors", result.stdout)

    def test_check_command_reports_static_type_error(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "invalid.fr"
            source.write_text('int count = "wrong"', encoding="utf-8")
            result = subprocess.run(
                [sys.executable, "-m", "forever.cli", "check", str(source)],
                capture_output=True, text=True, check=False,
            )
        self.assertEqual(result.returncode, 1)
        self.assertIn("expects int", result.stderr)

    def test_package_version_is_current_release(self):
        self.assertEqual(__version__, "1.40.0")


    def test_package_commands_lock_install_and_verify_empty_project(self):
        import json
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "forever.json").write_text(json.dumps({
                "format": 1, "name": "empty_app", "version": "1.0.0", "dependencies": {}
            }), encoding="utf-8")
            for command, expected in (("lock", "locked"), ("install", "installed"), ("verify", "verified")):
                result = subprocess.run(
                    [sys.executable, "-m", "forever.cli", "package", command, "--project-root", directory],
                    capture_output=True, text=True, check=False,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn(expected, result.stdout)
            self.assertTrue((root / "forever.lock.json").is_file())

    def test_package_install_rejects_stale_lockfile(self):
        import json
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            manifest = {"format": 1, "name": "empty_app", "version": "1.0.0", "dependencies": {}}
            path = root / "forever.json"
            path.write_text(json.dumps(manifest), encoding="utf-8")
            subprocess.run([sys.executable, "-m", "forever.cli", "package", "lock", "--project-root", directory], check=True, capture_output=True, text=True)
            manifest["version"] = "1.0.1"
            path.write_text(json.dumps(manifest), encoding="utf-8")
            result = subprocess.run(
                [sys.executable, "-m", "forever.cli", "package", "install", "--project-root", directory],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(result.returncode, 1)
            self.assertIn("Lockfile is stale", result.stderr)

    def test_compile_wasm_cli_writes_wat_file(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "main.fr"
            output = root / "main.wat"
            source.write_text("let answer = 40 + 2\nprint answer", encoding="utf-8")
            result = subprocess.run(
                [sys.executable, "-m", "forever.cli", "compile", "--target", "wasm", str(source), "-o", str(output)],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("i64.add", output.read_text(encoding="utf-8"))

    def test_compile_wasm_cli_reports_unsupported_program(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "main.fr"
            source.write_text('print "not supported"', encoding="utf-8")
            result = subprocess.run(
                [sys.executable, "-m", "forever.cli", "compile", "--target", "wasm", str(source)],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(result.returncode, 1)
            self.assertIn("WASM target", result.stderr)

    def test_lsp_cli_serves_json_rpc_over_stdio(self):
        import json
        def encode(message):
            body = json.dumps(message).encode("utf-8")
            return f"Content-Length: {len(body)}\r\n\r\n".encode("ascii") + body
        payload = encode({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
        payload += encode({"jsonrpc": "2.0", "method": "exit"})
        result = subprocess.run(
            [sys.executable, "-m", "forever.cli", "lsp"],
            input=payload, capture_output=True, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr.decode("utf-8"))
        header, body = result.stdout.split(b"\r\n\r\n", 1)
        response = json.loads(body[:int(header.split(b":", 1)[1].strip())].decode("utf-8"))
        self.assertEqual(response["id"], 1)
        self.assertEqual(response["result"]["serverInfo"]["name"], "Forever Language Server")

    def test_fmt_cli_check_and_write_modes(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "main.fr"
            source.write_text("let answer=40+2\nprint answer", encoding="utf-8")
            check = subprocess.run([sys.executable, "-m", "forever.cli", "fmt", "--check", str(source)], capture_output=True, text=True)
            self.assertEqual(check.returncode, 1)
            write = subprocess.run([sys.executable, "-m", "forever.cli", "fmt", "--write", str(source)], capture_output=True, text=True)
            self.assertEqual(write.returncode, 0, write.stderr)
            self.assertIn("answer = 40 + 2", source.read_text(encoding="utf-8"))
            check_again = subprocess.run([sys.executable, "-m", "forever.cli", "fmt", "--check", str(source)], capture_output=True, text=True)
            self.assertEqual(check_again.returncode, 0, check_again.stderr)

    def test_lint_cli_reports_warnings_and_strict_mode(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "main.fr"
            source.write_text("42\n", encoding="utf-8")
            normal = subprocess.run([sys.executable, "-m", "forever.cli", "lint", str(source)], capture_output=True, text=True)
            strict = subprocess.run([sys.executable, "-m", "forever.cli", "lint", "--strict", str(source)], capture_output=True, text=True)
            self.assertEqual(normal.returncode, 0)
            self.assertEqual(strict.returncode, 1)
            self.assertIn("no-effect", normal.stdout)

    def test_debug_cli_starts_and_accepts_quit(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "main.fr"
            source.write_text("print 99\n", encoding="utf-8")
            result = subprocess.run(
                [sys.executable, "-m", "forever.cli", "debug", str(source)],
                input="q\n", capture_output=True, text=True, check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("> 1:1", result.stdout)

    def test_docs_cli_generates_and_checks_site(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "site"
            generated = subprocess.run(
                [sys.executable, "-m", "forever.cli", "docs", "--output", str(output)],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(generated.returncode, 0, generated.stderr)
            self.assertTrue((output / "index.md").is_file())
            checked = subprocess.run(
                [sys.executable, "-m", "forever.cli", "docs", "--output", str(output), "--check"],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(checked.returncode, 0, checked.stderr)

if __name__ == "__main__":
    unittest.main()
