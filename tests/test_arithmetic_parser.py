"""End-to-end tests for the recursive-descent .fr calculator example."""
from pathlib import Path
import unittest

from forever.interpreter import run_source


EXAMPLE = Path(__file__).parent.parent / "examples" / "arithmetic_parser.fr"


class ArithmeticParserExampleTests(unittest.TestCase):
    def test_calculator_and_error_cases(self):
        source = EXAMPLE.read_text(encoding="utf-8")
        source += '''
print calculate("2 + 3 * 4")
print calculate("-(2 + 3) * 4")
let zero_result = calculate("10 / (5 - 5)")
print error
let malformed_result = calculate("(2 + 3")
print error
'''
        output = []
        run_source(source, output=output.append)
        self.assertEqual(
            output,
            [-9.0, 14, -20, "DivisionByZeroError", "Expected closing parenthesis"],
        )


if __name__ == "__main__":
    unittest.main()
