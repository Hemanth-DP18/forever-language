"""Implementation-neutral Forever language conformance fixtures."""
import json
from pathlib import Path
import unittest

from forever.errors import ForeverError
from forever.interpreter import run_source


FIXTURE = Path(__file__).parent / "conformance" / "core.json"


class ConformanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(FIXTURE.read_text(encoding="utf-8"))

    def test_fixture_format(self):
        self.assertEqual(self.data["format"], "forever-conformance-v1")
        self.assertGreaterEqual(len(self.data["cases"]), 10)

    def test_fixture_names_are_unique_and_cases_are_well_formed(self):
        names = [case.get("name") for case in self.data["cases"]]
        self.assertTrue(all(isinstance(name, str) and name for name in names))
        self.assertEqual(len(names), len(set(names)), "conformance case names must be unique")
        for case in self.data["cases"]:
            with self.subTest(case=case.get("name")):
                self.assertIsInstance(case.get("source"), str)
                has_output = "output" in case
                has_error = "error_contains" in case
                self.assertNotEqual(has_output, has_error,
                                    "each case must define exactly one of output or error_contains")
                if has_output:
                    self.assertIsInstance(case["output"], list)
                else:
                    self.assertIsInstance(case["error_contains"], str)
                    self.assertTrue(case["error_contains"])

    def test_language_conformance_cases(self):
        for case in self.data["cases"]:
            with self.subTest(case=case["name"]):
                output = []
                if "error_contains" in case:
                    with self.assertRaises(ForeverError) as caught:
                        run_source(case["source"], output=output.append)
                    self.assertIn(case["error_contains"], str(caught.exception))
                else:
                    run_source(case["source"], output=output.append)
                    self.assertEqual(output, case["output"])


if __name__ == "__main__":
    unittest.main()
