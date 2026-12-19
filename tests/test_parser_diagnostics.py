"""Regression tests for actionable parser diagnostics."""

import unittest

from forever.errors import ParseError
from forever.interpreter import run_source


class ParserDiagnosticTests(unittest.TestCase):
    def test_unexpected_closing_bracket_reports_expected_and_found_tokens(self):
        with self.assertRaises(ParseError) as caught:
            run_source("print(1 + 2]")
        self.assertEqual(
            str(caught.exception),
            "Expected ')' at line 1, column 12; found ']'.",
        )

    def test_missing_block_closer_reports_end_of_input(self):
        with self.assertRaises(ParseError) as caught:
            run_source("if true {\n    print 1\n")
        self.assertEqual(
            str(caught.exception),
            "Expected '}' at line 3, column 1; found end of input.",
        )

    def test_unexpected_token_in_function_call_is_identified(self):
        with self.assertRaises(ParseError) as caught:
            run_source("print add(1 2)")
        self.assertEqual(
            str(caught.exception),
            "Expected ')' at line 1, column 13; found 2.",
        )


if __name__ == "__main__":
    unittest.main()
