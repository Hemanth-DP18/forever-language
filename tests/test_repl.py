"""Tests for the interactive Forever terminal."""
import unittest

from forever.cli import run_repl


class REPLTests(unittest.TestCase):
    def run_inputs(self, lines):
        prompts = []
        output = []
        errors = []
        iterator = iter(lines)

        def read(prompt):
            prompts.append(prompt)
            try:
                return next(iterator)
            except StopIteration:
                raise EOFError

        code = run_repl(input_fn=read, output=output.append, error=errors.append)
        return code, prompts, output, errors

    def test_repl_keeps_variables_between_commands(self):
        code, _, output, errors = self.run_inputs([
            "let x = 10",
            "x = x + 5",
            "print x",
            ":context",
            ":complete x",
            ":quit",
        ])
        self.assertEqual(code, 0)
        self.assertIn(15, output)
        self.assertTrue(any("variables" in str(item) for item in output))
        self.assertTrue(any("x" in str(item) for item in output))
        self.assertEqual(errors, [])

    def test_repl_accepts_multiline_functions(self):
        code, prompts, output, errors = self.run_inputs([
            "fn double(value) {",
            "return value * 2",
            "}",
            "print double(9)",
            ":quit",
        ])
        self.assertEqual(code, 0)
        self.assertIn("... ", prompts)
        self.assertIn(18, output)
        self.assertEqual(errors, [])

    def test_repl_reset_clears_variables(self):
        code, _, output, errors = self.run_inputs([
            "let secret = 7",
            ":reset",
            "print secret",
            ":quit",
        ])
        self.assertEqual(code, 0)
        self.assertTrue(any("Session reset." in str(item) for item in output))
        self.assertTrue(any("secret" in item for item in errors))

    def test_repl_help_and_exit_commands(self):
        code, _, output, errors = self.run_inputs([":help", ":exit"])
        self.assertEqual(code, 0)
        self.assertTrue(any(":help" in item for item in output))
        self.assertEqual(errors, [])


if __name__ == "__main__":
    unittest.main()
