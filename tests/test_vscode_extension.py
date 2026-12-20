import json
import shutil
import subprocess
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
EXTENSION = ROOT / "editors" / "vscode"


class VsCodeExtensionTests(unittest.TestCase):
    def test_extension_manifest_registers_fr_and_lsp_client(self):
        manifest = json.loads((EXTENSION / "package.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["main"], "./extension.js")
        language = manifest["contributes"]["languages"][0]
        self.assertEqual(language["id"], "forever")
        self.assertIn(".fr", language["extensions"])
        self.assertIn("vscode-languageclient", manifest["dependencies"])
        self.assertEqual(
            manifest["contributes"]["configuration"]["properties"]["forever.languageServer.args"]["default"],
            ["lsp"],
        )

    def test_grammar_configuration_and_snippets_are_valid_json(self):
        grammar = json.loads((EXTENSION / "syntaxes" / "forever.tmLanguage.json").read_text(encoding="utf-8"))
        configuration = json.loads((EXTENSION / "language-configuration.json").read_text(encoding="utf-8"))
        snippets = json.loads((EXTENSION / "snippets" / "forever.json").read_text(encoding="utf-8"))
        self.assertEqual(grammar["scopeName"], "source.forever")
        self.assertIn("comments", grammar["repository"])
        self.assertIn("brackets", configuration)
        self.assertIn("Function", snippets)
        self.assertIn("Match", snippets)

    @unittest.skipUnless(shutil.which("node"), "Node.js is not installed")
    def test_extension_javascript_passes_node_syntax_check(self):
        result = subprocess.run(
            ["node", "--check", str(EXTENSION / "extension.js")],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
