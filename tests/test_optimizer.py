import unittest

from forever.bytecode import compile_ast
from forever.bytecode_vm import BytecodeVM, run_bytecode_source
from forever.interpreter import run_source
from forever.lexer import Lexer
from forever.optimizer import (
    compile_optimized,
    fold_constants,
    optimize_ast,
    optimize_code,
    remove_unreachable,
)
from forever.parser import Parser


def parse(source):
    return Parser(Lexer(source).tokenize()).parse()


class BytecodeOptimizerTests(unittest.TestCase):
    def test_constant_folding_reduces_arithmetic(self):
        code = compile_ast(parse("print (3 * 7) + 1"))
        optimized = fold_constants(code)
        self.assertLess(len(optimized.instructions), len(code.instructions))
        self.assertEqual(optimized.constants, (22,))

    def test_constant_folding_preserves_division_by_zero(self):
        code = compile_ast(parse("print 1 / 0"))
        optimized = fold_constants(code)
        self.assertIn("BINARY", [item.opcode for item in optimized.instructions])

    def test_dead_code_after_return_is_removed(self):
        code = compile_ast(parse("return 1\nprint 99"))
        optimized = remove_unreachable(code)
        self.assertEqual([item.opcode for item in optimized.instructions],
                         ["CONST", "RETURN"])

    def test_jump_targets_are_remapped(self):
        code = compile_ast(parse("if false {\n print 1\n} else {\n print 2\n}"))
        optimized = optimize_code(code)
        for item in optimized.instructions:
            if item.opcode in ("JUMP", "JUMP_IF_FALSE", "JUMP_IF_TRUE"):
                self.assertGreaterEqual(item.operand, 0)
                self.assertLessEqual(item.operand, len(optimized.instructions))

    def test_simple_pure_function_is_inlined(self):
        source = "fn add(a, b) {\n return a + b\n}\nprint add(2, 3)"
        tree = optimize_ast(parse(source))
        self.assertEqual(len(tree), 1)
        self.assertEqual(tree[0][0], "print")
        output = []
        BytecodeVM(output=output.append).run(compile_optimized(parse(source)))
        self.assertEqual(output, [5])

    def test_inlining_matches_tree_walker(self):
        source = "fn add(a, b) {\n return a + b\n}\nprint add(10, 20)"
        expected = []
        actual = []
        run_source(source, output=expected.append)
        BytecodeVM(output=actual.append).run(compile_optimized(parse(source)))
        self.assertEqual(actual, expected)

    def test_function_with_side_effect_is_not_inlined(self):
        source = "fn show(value) {\n print value\n return value\n}\nshow(2)"
        tree = optimize_ast(parse(source))
        self.assertEqual(tree[0][0], "function")

    def test_nonliteral_arguments_are_not_inlined(self):
        source = "fn double(value) {\n return value * 2\n}\nlet x = 3\nprint double(x)"
        tree = optimize_ast(parse(source))
        self.assertEqual(tree[0][0], "function")

    def test_optimized_source_matches_tree_walker(self):
        source = "let total = 0\nlet i = 0\nwhile i < 100 {\n total = total + (3 * 7 + 1)\n i = i + 1\n}\nprint total"
        expected = []
        actual = []
        run_source(source, output=expected.append)
        BytecodeVM(output=actual.append).run(compile_optimized(parse(source)))
        self.assertEqual(actual, expected)


if __name__ == "__main__":
    unittest.main()
