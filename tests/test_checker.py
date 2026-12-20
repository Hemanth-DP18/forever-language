import unittest

from forever.checker import check_source
from forever.interpreter import run_source


class TypeCheckerTests(unittest.TestCase):
    def test_valid_primitive_annotations(self):
        self.assertEqual(check_source("int count = 3\nstring name = \"Forever\""), [])

    def test_rejects_primitive_mismatch(self):
        diagnostics = check_source('int count = "three"')
        self.assertEqual(len(diagnostics), 1)
        self.assertIn("expects int", str(diagnostics[0]))

    def test_checks_nested_generic_list(self):
        diagnostics = check_source('list<list<int>> matrix = [[1, 2], [3, 4]]')
        self.assertEqual(diagnostics, [])
        bad = check_source('list<list<int>> matrix = [[1], ["bad"]]')
        self.assertTrue(any("expects list<list<int>>" in str(item) for item in bad))

    def test_checks_generic_dictionary_key_and_value_types(self):
        self.assertEqual(
            check_source('dict<string,int> scores = {"math": 90}'), []
        )
        diagnostics = check_source('dict<string,int> scores = {1: "bad"}')
        self.assertTrue(diagnostics)

    def test_gradual_unannotated_values_remain_dynamic(self):
        self.assertEqual(check_source('let value = unknown(1)\nint count = value'), [])

    def test_checks_typed_reassignment(self):
        diagnostics = check_source('int count = 1\ncount = "wrong"')
        self.assertTrue(any("assignment to 'count'" in str(item) for item in diagnostics))

    def test_reports_incompatible_arithmetic(self):
        diagnostics = check_source('let value = "text" - 2')
        self.assertTrue(any("cannot combine string and int" in str(item) for item in diagnostics))

    def test_checker_does_not_change_runtime(self):
        source = 'int count = "wrong"'
        # The static checker is optional; normal execution keeps its existing behavior.
        with self.assertRaises(Exception):
            run_source(source, output=lambda _value: None)


if __name__ == "__main__":
    unittest.main()
