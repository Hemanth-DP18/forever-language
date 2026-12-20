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


    def test_annotated_function_parameters_and_returns(self):
        self.assertEqual(check_source('fn add(left: int, right: int) -> int { return left + right }\nlet total = add(2, 3)'), [])
        diagnostics = check_source('fn add(left: int, right: int) -> int { return left + right }\nlet total = add("2", 3)')
        self.assertTrue(any("expects int" in str(item) for item in diagnostics))

    def test_generic_function_infers_primitive_type(self):
        source = 'fn identity<T>(value: T) -> T { return value }\nint answer = identity(42)'
        self.assertEqual(check_source(source), [])

    def test_generic_function_infers_nested_collection_type(self):
        source = 'fn first<T>(values: list<T>) -> T { return values[0] }\nint answer = first([1, 2, 3])'
        self.assertEqual(check_source(source), [])

    def test_generic_repeated_type_parameter_must_agree(self):
        source = 'fn same<T>(left: T, right: T) -> T { return left }\nlet value = same(1, "text")'
        diagnostics = check_source(source)
        self.assertTrue(any("inferred inconsistently" in str(item) for item in diagnostics))

    def test_annotated_function_return_is_checked(self):
        diagnostics = check_source('fn wrong() -> int { return "not an int" }')
        self.assertTrue(any("function return expects int" in str(item) for item in diagnostics))

    def test_forward_and_recursive_function_signatures(self):
        source = 'fn first(value: int) -> int {\n return second(value)\n}\nfn second(value: int) -> int {\n if value == 0 {\n  return 0\n }\n return first(value - 1)\n}'
        self.assertEqual(check_source(source), [])

    def test_annotated_function_syntax_keeps_runtime_behavior(self):
        output = []
        source = 'fn identity<T>(value: T) -> T { return value }\nprint identity(42)'
        run_source(source, output=output.append)
        self.assertEqual(output, [42])

    def test_uninferred_generic_type_remains_dynamic(self):
        source = 'fn echo<T>(value: T) -> T { return value }\nint result = echo(unknown_value)'
        self.assertEqual(check_source(source), [])
    def test_checker_infers_destructured_list_items(self):
        self.assertEqual(check_source("let [first, second] = [1, 2]\nint total = first + second"), [])
        diagnostics = check_source('let [first, second] = "no" ')
        self.assertTrue(any("requires a list" in str(item) for item in diagnostics))

    def test_checker_infers_match_pattern_binding_types(self):
        source = """list<int> values = [1, 2]
 match values {
  case [first, second] {
   int total = first + second
  }
 }"""
        self.assertEqual(check_source(source), [])

if __name__ == "__main__":
    unittest.main()
