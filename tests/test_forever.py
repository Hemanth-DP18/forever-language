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

    def test_if_true(self):
        self.assertEqual(self.run_program('if true {\n print "yes"\n}'), ["yes"])

    def test_if_false_without_else(self):
        self.assertEqual(self.run_program('if false {\n print "wrong"\n}\nprint "done"'), ["done"])

    def test_if_else(self):
        source = 'let score = 75\nif score >= 50 {\n print "pass"\n} else {\n print "fail"\n}'
        self.assertEqual(self.run_program(source), ["pass"])

    def test_nested_if(self):
        source = 'if true {\n if false {\n print "wrong"\n } else {\n print "nested"\n }\n}'
        self.assertEqual(self.run_program(source), ["nested"])

if __name__ == "__main__":
    unittest.main()
