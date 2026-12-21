from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[1]


class ProjectMetadataTests(unittest.TestCase):
    def test_apache_license_file_is_present(self):
        license_text = (ROOT / "LICENSE").read_text(encoding="utf-8")
        self.assertIn("Apache License", license_text)
        self.assertIn("Version 2.0, January 2004", license_text)
        self.assertIn("Grant of Patent License", license_text)
        self.assertIn("END OF TERMS AND CONDITIONS", license_text)

    def test_package_metadata_references_license_file(self):
        metadata = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        self.assertRegex(metadata, r'(?m)^license\s*=\s*\{file\s*=\s*"LICENSE"\}\s*$')
        self.assertNotIn("UNLICENSED", metadata)

    def test_readme_discloses_experimental_status_and_license(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertTrue(readme.startswith("> **Status: experimental, not production-ready.**"))
        self.assertIn("[Apache License, Version 2.0](LICENSE)", readme)
        self.assertIn("not yet self-hosting", readme)
        self.assertIn("not yet independent of Python", readme)


if __name__ == "__main__":
    unittest.main()
