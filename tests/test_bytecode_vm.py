import unittest

from forever.bytecode import BytecodeCompileError, compile_ast
from forever.bytecode_vm import BytecodeVM, run_bytecode_source
from forever.errors import RuntimeError as ForeverRuntimeError
from forever.interpreter import run_source
from forever.lexer import Lexer
from forever.parser import Parser


def compile_source(source):
    return compile_ast(Parser(Lexer(source).tokenize()).parse())


class BytecodeVMTests(unittest.TestCase):
    def run_both(self, source):
        tree_output = []
        vm_output = []
        run_source(source, output=tree_output.append)
        run_bytecode_source(source, output=vm_output.append)
        self.assertEqual(vm_output, tree_output)

    def test_arithmetic_variables_and_precedence(self):
        self.run_both("let total = 2 + 3 * 4\nprint total\ntotal = total / 2\nprint total")

    def test_collections_and_indexing(self):
        self.run_both('let values = [3, 5, 8]\nlet data = {"name": "Forever"}\nprint values[1]\nprint data["name"]')

    def test_if_else(self):
        self.run_both('let score = 82\nif score > 90 {\n print "high"\n} else {\n print "pass"\n}')

    def test_while_and_loop_control(self):
        self.run_both("let count = 0\nwhile count < 6 {\n count = count + 1\n if count == 2 {\n  continue\n }\n if count == 5 {\n  break\n }\n print count\n}")

    def test_foreach_list_string_dictionary(self):
        self.run_both('for (item in [1, 2, 3]) {\n print item\n}\nfor (letter in "éx") {\n print letter\n}\nfor (key in {"a": 1, "b": 2}) {\n print key\n}')

    def test_match_uses_strict_literal_equality(self):
        self.run_both('match true {\n case 1 {\n  print "wrong"\n }\n case true {\n  print "right"\n }\n default {\n  print "fallback"\n }\n}')

    def test_builtin_calls_share_runtime(self):
        self.run_both("print length([1, 2, 3])\nprint sum([1, 2, 3])")

    def test_short_circuit_does_not_call_missing_function(self):
        self.run_both("print false and missing()\nprint true or missing()")

    def test_division_error_matches_tree_walker(self):
        source = "let value = 4 / 0"
        with self.assertRaisesRegex(ForeverRuntimeError, "Cannot evaluate operation '/'"):
            run_bytecode_source(source, output=lambda value: None)
        with self.assertRaisesRegex(Exception, "Cannot evaluate operation '/'"):
            run_source(source, output=lambda value: None)

    def test_instruction_limit_stops_infinite_loop(self):
        source = "while true {\n print 1\n}"
        code = compile_source(source)
        with self.assertRaisesRegex(ForeverRuntimeError, "instruction limit exceeded"):
            BytecodeVM(output=lambda value: None, max_steps=20).run(code)

    def test_unsupported_source_is_rejected_before_execution(self):
        with self.assertRaises(BytecodeCompileError):
            run_bytecode_source('fn greet() {\n print "hi"\n}')

    def test_stack_is_empty_after_each_complete_program(self):
        code = compile_source("let x = [1, 2]\nprint x[0]")
        vm = BytecodeVM(output=lambda value: None)
        vm.run(code)
        self.assertEqual(vm.stack, [])
        self.assertEqual(vm.iterators, [])


    def test_explicit_collection_iterators_match_tree_walker(self):
        source = """let cursor = iter([null, 2])
for (value in cursor) { print value }
print next(cursor)["done"]"""
        self.run_both(source)

if __name__ == "__main__":
    unittest.main()
