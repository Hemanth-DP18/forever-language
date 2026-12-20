"""Version and language-specification smoke tests."""
import unittest

from forever import __version__
from forever.errors import LexerError, ParseError
from forever.interpreter import run_source


class LanguageSpecTests(unittest.TestCase):
    def test_version_is_current_release(self):
        self.assertEqual(__version__, "1.24.0")

    def test_semicolon_and_comment(self):
        output = []
        run_source('let x = 2; # comment\nprint x + 3', output=output.append)
        self.assertEqual(output, [5])

    def test_conventional_call_style_print_and_function_keyword(self):
        output = []
        source = """// JavaScript-style comments and familiar function syntax
function main() {
    var message = "Hello Forever"
    print(message)
}
main()"""
        run_source(source, output=output.append)
        self.assertEqual(output, ["Hello Forever"])

    def test_print_call_accepts_expressions(self):
        output = []
        run_source("print(2 + 3 * 4)", output=output.append)
        self.assertEqual(output, [14])

    def test_typed_variable_declarations_and_reassignment(self):
        output = []
        source = """int age = 20
float score = 98
string name = "Forever"
bool active = true
age = age + 1
score = 99.5
print(age)
print(score)
print(name)
print(active)"""
        run_source(source, output=output.append)
        self.assertEqual(output, [21, 99.5, "Forever", True])

    def test_typed_variable_rejects_wrong_initial_value(self):
        with self.assertRaisesRegex(Exception, "must be int"):
            run_source('int age = "twenty"')

    def test_typed_variable_rejects_wrong_assignment(self):
        with self.assertRaisesRegex(Exception, "must be int"):
            run_source('int age = 20\nage = "old"')

    def test_typed_bool_does_not_accept_integer(self):
        with self.assertRaisesRegex(Exception, "must be bool"):
            run_source("bool active = 1")

    def test_typed_local_variable_is_checked(self):
        source = """fn update() {
    string label = "ready"
    label = 3
}
update()"""
        with self.assertRaisesRegex(Exception, "must be string"):
            run_source(source)

    def test_typed_dictionary_accepts_valid_entries(self):
        output = []
        source = """dict<string,int> scores = {"math": 90, "science": 85}
print(scores["math"])
print(length(scores))"""
        run_source(source, output=output.append)
        self.assertEqual(output, [90, 2])

    def test_typed_dictionary_rejects_wrong_key_type(self):
        with self.assertRaisesRegex(Exception, "must be string"):
            run_source('dict<string,int> scores = {1: 90}')

    def test_typed_dictionary_rejects_wrong_value_type(self):
        with self.assertRaisesRegex(Exception, "must be int"):
            run_source('dict<string,int> scores = {"math": "high"}')

    def test_typed_dictionary_rejects_wrong_reassignment(self):
        with self.assertRaisesRegex(Exception, "must be int"):
            run_source('dict<string,int> scores = {"math": 90}\nscores = {"math": "high"}')

    def test_nested_typed_lists(self):
        output = []
        source = """list<list<int>> matrix = [[1, 2], [3, 4]]
print(matrix[1][0])"""
        run_source(source, output=output.append)
        self.assertEqual(output, [3])

    def test_nested_typed_list_rejects_wrong_inner_item(self):
        with self.assertRaisesRegex(Exception, "must be int"):
            run_source('list<list<int>> matrix = [[1, "bad"]]')

    def test_typed_dictionary_with_list_values(self):
        output = []
        source = """dict<string,list<int>> groups = {"a": [1, 2], "b": [3]}
print(groups["a"][1])"""
        run_source(source, output=output.append)
        self.assertEqual(output, [2])

    def test_nested_typed_collection_rejects_wrong_value(self):
        with self.assertRaisesRegex(Exception, "must be int"):
            run_source('dict<string,list<int>> groups = {"a": [1, "bad"]}')

    def test_typed_list_append_checks_nested_collection(self):
        with self.assertRaisesRegex(Exception, "must be int"):
            run_source('list<list<int>> matrix = [[1, 2]]\nappend(matrix, ["bad"])')

    def test_typed_dictionary_rejects_collection_key_type(self):
        with self.assertRaisesRegex(ParseError, "primitive type"):
            run_source('dict<list<int>,string> invalid = {}')

    def test_typed_lists_and_collection_helpers(self):
        output = []
        source = """list<int> scores = [85, 90, 95]
append(scores, 100)
print(length(scores))
print(pop(scores))
print(scores)"""
        run_source(source, output=output.append)
        self.assertEqual(output, [4, 100, [85, 90, 95]])

    def test_typed_list_rejects_wrong_initial_item(self):
        with self.assertRaisesRegex(Exception, "must be int"):
            run_source('list<int> scores = [85, "bad"]')

    def test_typed_list_rejects_wrong_assignment(self):
        with self.assertRaisesRegex(Exception, "must be int"):
            run_source('list<int> scores = [1, 2]\nscores = ["bad"]')

    def test_typed_list_append_checks_item_type(self):
        with self.assertRaisesRegex(Exception, "must be int"):
            run_source('list<int> scores = [1, 2]\nappend(scores, "bad")')

    def test_typed_list_append_checks_alias(self):
        source = """list<int> scores = [1, 2]
let alias = scores
append(alias, "bad")"""
        with self.assertRaisesRegex(Exception, "must be int"):
            run_source(source)

    def test_typed_list_reassignment_keeps_item_checks(self):
        source = """list<int> scores = [1, 2]
scores = [3, 4]
append(scores, "bad")"""
        with self.assertRaisesRegex(Exception, "must be int"):
            run_source(source)

    def test_c_style_for_loop(self):
        output = []
        source = """for (var i = 0; i < 5; i = i + 1) {
    if (i == 2) { continue }
    print(i)
}"""
        run_source(source, output=output.append)
        self.assertEqual(output, [0, 1, 3, 4])

    def test_c_style_for_loop_break(self):
        output = []
        source = """let total = 0
for (let i = 1; i <= 5; i = i + 1) {
    if (i == 4) { break }
    total = total + i
}
print(total)"""
        run_source(source, output=output.append)
        self.assertEqual(output, [6])

    def test_for_loop_with_break_and_continue(self):
        output = []
        source = """let total = 0
for (item in [1, 2, 3, 4, 5]) {
    if (item == 2) { continue }
    if (item == 5) { break }
    total = total + item
}
print(total)"""
        run_source(source, output=output.append)
        self.assertEqual(output, [8])

    def test_else_if_chain(self):
        output = []
        source = """let value = 2
if (value == 1) {
    print("one")
} else if (value == 2) {
    print("two")
} else if (value == 3) {
    print("three")
} else {
    print("other")
}"""
        run_source(source, output=output.append)
        self.assertEqual(output, ["two"])

    def test_else_if_with_newline_after_else(self):
        output = []
        source = """let value = 3
if (value == 1) {
    print("one")
} else
if (value == 3) {
    print("three")
} else {
    print("other")
}"""
        run_source(source, output=output.append)
        self.assertEqual(output, ["three"])

    def test_elif_keyword_chain(self):
        output = []
        source = """let value = 3
if (value == 1) {
    print("one")
} elif (value == 2) {
    print("two")
} elif (value == 3) {
    print("three")
} else {
    print("other")
}"""
        run_source(source, output=output.append)
        self.assertEqual(output, ["three"])

    def test_elif_keyword_with_newline_before_branch(self):
        output = []
        source = """let value = 2
if (value == 1) {
    print("one")
}
elif (value == 2) {
    print("two")
}"""
        run_source(source, output=output.append)
        self.assertEqual(output, ["two"])

    def test_logical_operators_short_circuit(self):
        output = []
        source = """print(false and missing_name)
print(true or missing_name)
print(not false)
print((2 < 3) and (4 > 1))"""
        run_source(source, output=output.append)
        self.assertEqual(output, [False, True, True, True])

    def test_break_outside_loop_is_rejected(self):
        with self.assertRaisesRegex(Exception, "inside a loop"):
            run_source("break")

    def test_list_and_dictionary_trailing_commas(self):
        output = []
        run_source('print [1, 2,]\nprint {name: "Forever",}', output=output.append)
        self.assertEqual(output, [[1, 2], {"name": "Forever"}])

    def test_operator_precedence_and_left_associativity(self):
        output = []
        run_source('print 2 + 3 * 4\nprint 20 / 5 / 2', output=output.append)
        self.assertEqual(output, [14, 2])

    def test_supported_string_escapes(self):
        output = []
        run_source(r'print "a\nb"', output=output.append)
        self.assertEqual(output, ["a\nb"])

    def test_unknown_string_escape_is_rejected(self):
        with self.assertRaises(LexerError):
            run_source(r'print "bad\q"')

    def test_only_named_function_calls_are_supported(self):
        with self.assertRaisesRegex(ParseError, "Only named functions"):
            run_source('(1)(2)')

    def test_function_returns_null_without_return(self):
        output = []
        run_source('fn empty() { print "ran" }\nprint type_of(empty())', output=output.append)
        self.assertEqual(output, ["ran", "null"])


if __name__ == "__main__":
    unittest.main()
