import unittest
from forever.errors import RuntimeError as ForeverRuntimeError
from forever.interpreter import run_source

class ForeverTests(unittest.TestCase):
    def run_program(self, source):
        output = []
        run_source(source, output=output.append)
        return output

    def test_print_string(self):
        self.assertEqual(self.run_program('print "Hello"'), ["Hello"])

    def test_variables_and_math(self):
        self.assertEqual(self.run_program("let x = 6 * 7\nprint x"), [42])

    def test_variable_reassignment(self):
        source = "let score = 10\nscore = 25\nprint score"
        self.assertEqual(self.run_program(source), [25])

    def test_variable_reassignment_uses_previous_value(self):
        source = "let count = 4\ncount = count + 1\nprint count"
        self.assertEqual(self.run_program(source), [5])

    def test_assignment_to_undefined_variable(self):
        with self.assertRaisesRegex(ForeverRuntimeError, "undefined variable: total"):
            self.run_program("total = 10")

    def test_list_literal(self):
        self.assertEqual(self.run_program("let items = [10, 20, 30]\nprint items"), [[10, 20, 30]])

    def test_empty_list(self):
        self.assertEqual(self.run_program("let items = []\nprint items"), [[]])

    def test_list_index(self):
        self.assertEqual(self.run_program("let items = [10, 20, 30]\nprint items[1]"), [20])

    def test_nested_list_index(self):
        self.assertEqual(self.run_program("let items = [[1, 2], [3, 4]]\nprint items[1][0]"), [3])

    def test_list_index_out_of_range(self):
        with self.assertRaisesRegex(ForeverRuntimeError, "Cannot access list item"):
            self.run_program("let items = [1]\nprint items[2]")

    def test_dictionary_literal(self):
        source = 'let person = {"name": "Ada", "age": 20}\nprint person'
        self.assertEqual(self.run_program(source), [{"name": "Ada", "age": 20}])

    def test_empty_dictionary(self):
        self.assertEqual(self.run_program("let data = {}\nprint data"), [{}])

    def test_dictionary_lookup(self):
        source = 'let person = {"name": "Ada", "age": 20}\nprint person["name"]'
        self.assertEqual(self.run_program(source), ["Ada"])

    def test_dictionary_identifier_key(self):
        self.assertEqual(self.run_program('let data = {name: "Forever"}\nprint data["name"]'), ["Forever"])

    def test_missing_dictionary_key(self):
        with self.assertRaisesRegex(ForeverRuntimeError, "Cannot access item"):
            self.run_program('let data = {"name": "Ada"}\nprint data["age"]')

    def test_precedence(self):
        self.assertEqual(self.run_program("print 2 + 3 * 4"), [14])

    def test_comparison(self):
        self.assertEqual(self.run_program("print 5 >= 5"), [True])

    def test_if_true(self):
        self.assertEqual(self.run_program('if true {\n print "yes"\n}'), ["yes"])

    def test_if_false_without_else(self):
        self.assertEqual(self.run_program('if false {\n print "wrong"\n}\nprint "done"'), ["done"])

    def test_if_else(self):
        source = 'let score = 75\nif score >= 50 {\n print "pass"\n} else {\n print "fail"\n}'
        self.assertEqual(self.run_program(source), ["pass"])

    def test_nested_if(self):
        source = 'if true {\n if false {\n print "wrong"\n } else {\n print "nested"\n }\n}'
        self.assertEqual(self.run_program(source), ["nested"])

    def test_while_loop_counts_up(self):
        source = "let count = 0\nwhile count < 3 {\n print count\n count = count + 1\n}"
        self.assertEqual(self.run_program(source), [0, 1, 2])

    def test_while_loop_does_not_run_when_condition_is_false(self):
        self.assertEqual(self.run_program('while false {\n print "wrong"\n}'), [])

if __name__ == "__main__":
    unittest.main()
