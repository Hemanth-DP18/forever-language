import unittest

from forever.bytecode import BytecodeCompileError, compile_ast
from forever.lexer import Lexer
from forever.parser import Parser


def compile_source(source):
    return compile_ast(Parser(Lexer(source).tokenize()).parse())


class BytecodeCompilerTests(unittest.TestCase):
    def test_arithmetic_and_constant_pool(self):
        code = compile_source("let answer = 2 + 3 * 4\nprint answer")
        self.assertEqual(code.format_version, 1)
        self.assertEqual(code.constants, (2, 3, 4))
        self.assertEqual(
            [item.opcode for item in code.instructions],
            ["CONST", "CONST", "CONST", "BINARY", "BINARY", "DECLARE",
             "LOAD", "PRINT"],
        )

    def test_boolean_short_circuit_has_control_flow(self):
        code = compile_source("print false and missing()")
        opcodes = [item.opcode for item in code.instructions]
        self.assertIn("JUMP_IF_FALSE", opcodes)
        self.assertIn("CALL", opcodes)
        self.assertLess(opcodes.index("JUMP_IF_FALSE"), opcodes.index("CALL"))

    def test_or_uses_true_branch_jump(self):
        code = compile_source("print true or missing()")
        self.assertIn("JUMP_IF_TRUE", [item.opcode for item in code.instructions])

    def test_if_else_jump_targets_are_patched(self):
        code = compile_source("if true { print 1 } else { print 2 }")
        for index, item in enumerate(code.instructions):
            if item.opcode.startswith("JUMP"):
                self.assertIsInstance(item.operand, int)
                self.assertGreaterEqual(item.operand, 0)
                self.assertLessEqual(item.operand, len(code.instructions))

    def test_while_break_and_continue_targets(self):
        code = compile_source("while true {\n if false {\n  break\n }\n continue\n}")
        for item in code.instructions:
            if item.opcode == "JUMP":
                self.assertIsInstance(item.operand, int)

    def test_foreach_emits_iterator_protocol(self):
        code = compile_source("for (item in [1, 2]) { print item }")
        self.assertIn("ITER_INIT", [item.opcode for item in code.instructions])
        self.assertIn("ITER_NEXT", [item.opcode for item in code.instructions])
        self.assertEqual([item.opcode for item in code.instructions].count("ITER_END"), 1)

    def test_match_compiles_literal_comparisons(self):
        code = compile_source('match 2 { case 1 { print "one" } case 2 { print "two" } }')
        self.assertIn("MATCH_EQ", [item.opcode for item in code.instructions])

    def test_unsupported_nodes_fail_closed(self):
        with self.assertRaisesRegex(BytecodeCompileError, "does not support statement"):
            compile_source("fn greet() { print \"hi\" }")

    def test_deterministic_output(self):
        source = "let x = [1, 2]\nprint x[0]"
        self.assertEqual(compile_source(source), compile_source(source))


    def test_structural_match_patterns_fail_explicitly_in_bytecode_compiler(self):
        source = "match [1] { case [value] { print value } }"
        with self.assertRaisesRegex(BytecodeCompileError, "Structural match patterns"):
            compile_source(source)

if __name__ == "__main__":
    unittest.main()
