import unittest
from forever.interpreter import run_source

class ForeverTests(unittest.TestCase):
    def run_program(self, source):
        output = []
        run_source(source, output=output.append)
        return output

    def test_print_string(self):
        self.assertEqual(self.run_program('print "Hello"'), ["Hello"])

    def test_variables_and_math(self):
        self.assertEqual(self.run_program("let x = 6 * 7\nprint x"), [42])

    def test_precedence(self):
        self.assertEqual(self.run_program("print 2 + 3 * 4"), [14])

    def test_comparison(self):
        self.assertEqual(self.run_program("print 5 >= 5"), [True])

if __name__ == "__main__":
    unittest.main()
