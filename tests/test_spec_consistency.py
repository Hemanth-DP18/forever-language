"""Keep the normative language specification aligned with the release metadata."""
import re
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]


class SpecificationConsistencyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.readme = (ROOT / "README.md").read_text(encoding="utf-8")
        cls.spec = (ROOT / "docs" / "FLS-1.0.md").read_text(encoding="utf-8")
        cls.legacy = (ROOT / "docs" / "language-spec-v1.md").read_text(encoding="utf-8")
        cls.parity = (ROOT / "docs" / "feature-parity.md").read_text(encoding="utf-8")
        cls.roadmap = (ROOT / "docs" / "roadmap.md").read_text(encoding="utf-8")
        cls.project = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        cls.package = (ROOT / "forever" / "__init__.py").read_text(encoding="utf-8")

    def test_specification_is_the_readme_authority(self):
        self.assertIn("docs/FLS-1.0.md", self.readme)
        self.assertIn("authoritative", self.readme.lower())
        self.assertIn("superseded", self.legacy.lower())
        self.assertIn("FLS-1.0.md", self.legacy)

    def test_specification_baseline_matches_release_metadata(self):
        project_version = re.search(r'^version = "([^"]+)"$', self.project, re.MULTILINE)
        package_version = re.search(r'^__version__ = "([^"]+)"$', self.package, re.MULTILINE)
        self.assertIsNotNone(project_version)
        self.assertIsNotNone(package_version)
        self.assertEqual(project_version.group(1), package_version.group(1))
        self.assertIn(
            f"Implementation baseline audited:** Forever {project_version.group(1)}",
            self.spec,
        )
        self.assertIn(f"Forever {project_version.group(1)} documentation audit", self.parity)
        self.assertIn(f"contract for the {project_version.group(1)} baseline", self.roadmap)

    def test_specification_documents_parser_sensitive_constructs(self):
        self.assertIn("multiple `elif` branches", self.spec)
        self.assertIn("Dictionary literal identifier keys are string keys", self.spec)
        self.assertIn("Lexing and parsing happen before execution", self.spec)
        self.assertIn("A call suffix cannot be applied to an arbitrary expression", self.spec)

    def test_specification_separates_implemented_and_deferred_features(self):
        self.assertIn("## 1. Scope and conformance", self.spec)
        self.assertIn("## 13. Explicitly deferred features", self.spec)
        self.assertIn("Native subset profile", self.spec)
        self.assertIn("Python reference", self.spec)


if __name__ == "__main__":
    unittest.main()
