import tempfile
import unittest
from pathlib import Path

from forever.docsgen import generate_docs, write_docs


class DocumentationGeneratorTests(unittest.TestCase):
    def test_generated_pages_are_deterministic_and_cover_reference_sections(self):
        first = generate_docs()
        second = generate_docs()
        self.assertEqual(first, second)
        self.assertEqual(
            set(first),
            {"index.md", "tour.md", "standard-library.md", "tooling.md", "SUMMARY.md"},
        )
        self.assertIn("nn_train_adam", first["standard-library.md"])
        self.assertIn("task_run_steps", first["standard-library.md"])
        self.assertIn("Language tour", first["index.md"])

    def test_write_and_check_detects_documentation_drift(self):
        with tempfile.TemporaryDirectory() as directory:
            self.assertTrue(write_docs(directory))
            self.assertTrue(write_docs(directory, check=True))
            page = Path(directory) / "tour.md"
            page.write_text("stale", encoding="utf-8")
            self.assertFalse(write_docs(directory, check=True))
            self.assertTrue(write_docs(directory))
            self.assertTrue(write_docs(directory, check=True))


if __name__ == "__main__":
    unittest.main()
