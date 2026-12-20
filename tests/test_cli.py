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
            source.write_text("int count = 3\\nlist<int> values = [1, 2]", encoding="utf-8")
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
        self.assertEqual(__version__, "1.39.0")


if __name__ == "__main__":
    unittest.main()
