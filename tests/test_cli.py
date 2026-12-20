"""CLI and package version consistency tests."""
import subprocess
import sys
import unittest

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

    def test_package_version_is_current_release(self):
        self.assertEqual(__version__, "1.31.0")


if __name__ == "__main__":
    unittest.main()
