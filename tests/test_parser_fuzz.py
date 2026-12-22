"""Deterministic lexer/parser fuzz smoke tests for the Python reference runtime."""
import random
import unittest

from forever.errors import ForeverError
from forever.interpreter import run_source


class ParserFuzzTests(unittest.TestCase):
    def test_randomized_bounded_token_streams_never_leak_host_exceptions(self):
        rng = random.Random(20261222)
        atoms = [
            "let", "var", "print", "true", "false", "null",
            "int", "float", "string", "bool", "list", "dict",
            "alpha", "beta", "x", "y", "0", "1", "2", "-3", "4.5",
            '"text"', "'word'", "+", "-", "*", "/", "%", "==", "!=",
            "<", ">", "<=", ">=", "!", "=", "(", ")", "[", "]",
            "{", "}", ",", ":", ";", "\\n",
        ]
        for case_id in range(400):
            source = " ".join(rng.choice(atoms) for _ in range(rng.randint(1, 36)))
            with self.subTest(case=case_id, source=source):
                try:
                    run_source(source, output=lambda _value: None)
                except ForeverError:
                    pass


if __name__ == "__main__":
    unittest.main()
