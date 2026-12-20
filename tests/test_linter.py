import unittest

from forever.linter import lint_source


class LinterTests(unittest.TestCase):
    def test_reports_empty_blocks_and_no_effect_expressions(self):
        diagnostics = lint_source("""if true {
}
42
""")
        codes = {item.code for item in diagnostics}
        self.assertIn("empty-block", codes)
        self.assertIn("no-effect", codes)

    def test_reports_unreachable_statements(self):
        diagnostics = lint_source("""return 1
print 2
""")
        codes = [item.code for item in diagnostics]
        self.assertIn("return-outside-function", codes)
        self.assertIn("unreachable", codes)

    def test_reports_unreachable_code_inside_function(self):
        diagnostics = lint_source("""fn work() {
    return 1
    print 2
}
""")
        self.assertIn("unreachable", [item.code for item in diagnostics])
        self.assertNotIn("return-outside-function", [item.code for item in diagnostics])

    def test_includes_gradual_type_checker_warnings(self):
        diagnostics = lint_source('int count = "not an integer"\n')
        self.assertIn("type", [item.code for item in diagnostics])

    def test_loop_control_outside_loop_is_reported(self):
        diagnostics = lint_source("break\ncontinue\n")
        self.assertGreaterEqual(
            sum(item.code == "loop-control-outside-loop" for item in diagnostics), 2
        )


if __name__ == "__main__":
    unittest.main()
