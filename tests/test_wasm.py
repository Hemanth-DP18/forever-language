import unittest

from forever.wasm import WasmCompileError, compile_wat


class WasmBackendTests(unittest.TestCase):
    def test_compiles_integer_variables_and_arithmetic(self):
        wat = compile_wat("let total = 20 + 22\nprint total")
        self.assertIn('(import "env" "print_i64" (func $print_i64 (param i64)))', wat)
        self.assertIn("(local $v0 i64)", wat)
        self.assertIn("i64.add", wat)
        self.assertIn("local.set $v0", wat)
        self.assertIn("call $print_i64", wat)

    def test_compiles_comparisons_and_if_else(self):
        wat = compile_wat("""let value = 5
if value > 3 {
    print value
} else {
    print 0
}""")
        self.assertIn("i64.gt_s", wat)
        self.assertIn("i64.extend_i32_s", wat)
        self.assertIn("\n    if\n", wat)
        self.assertIn("\n    else\n", wat)

    def test_compiles_while_with_break_and_continue(self):
        wat = compile_wat("""let index = 0
while index < 5 {
    index = index + 1
    if index == 2 { continue }
    if index == 4 { break }
    print index
}""")
        self.assertIn("block $break0", wat)
        self.assertIn("loop $loop0", wat)
        self.assertIn("br $loop0", wat)
        self.assertIn("br $break0", wat)

    def test_c_style_continue_runs_increment_before_next_iteration(self):
        wat = compile_wat("""for (let index = 0
    index < 4
    index = index + 1) {
    if index == 1 { continue }
    print index
}""")
        continue_block = wat.index("block $continue0")
        body_end = wat.index("end", continue_block)
        increment = wat.index("i64.add", body_end)
        loop_branch = wat.index("br $loop0", increment)
        self.assertLess(continue_block, body_end)
        self.assertLess(body_end, increment)
        self.assertLess(increment, loop_branch)

    def test_rejects_strings_floats_and_collection_literals(self):
        for source in ('print "hello"', "print 1.5", "let values = [1, 2]"):
            with self.subTest(source=source):
                with self.assertRaises(WasmCompileError):
                    compile_wat(source)

    def test_rejects_functions_and_generator_syntax(self):
        for source in ("fn add(a, b) { return a + b }", "fn values() { yield 1 }"):
            with self.subTest(source=source):
                with self.assertRaises(WasmCompileError):
                    compile_wat(source)

    def test_rejects_uninitialized_variable_reads(self):
        with self.assertRaisesRegex(WasmCompileError, "uninitialized"):
            compile_wat("let flag = true\nif flag { let result = 7 }\nprint result")

    def test_rejects_unsupported_arithmetic_without_silent_lowering(self):
        with self.assertRaisesRegex(WasmCompileError, "Unsupported binary operator"):
            compile_wat("print 10 / 2")


    def test_checked_i64_arithmetic_emits_overflow_traps(self):
        wat = compile_wat("let answer = (1 + 2) * (3 + 4)\\nprint answer")
        self.assertIn("unreachable", wat)
        self.assertIn("i64.xor", wat)
        self.assertIn("i64.div_s", wat)
        self.assertGreaterEqual(wat.count("(local $tmpL"), 3)

if __name__ == "__main__":
    unittest.main()
