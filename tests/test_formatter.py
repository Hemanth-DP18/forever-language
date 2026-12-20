import unittest

from forever.formatter import format_source
from forever.lexer import Lexer
from forever.parser import Parser


class FormatterTests(unittest.TestCase):
    def parse(self, source):
        return Parser(Lexer(source).tokenize()).parse()

    def test_formatter_is_idempotent_and_preserves_comments(self):
        source = """# leading comment
fn add(a,b){
let values={"x":[1,2]}
if a>0{
return a+b # inline comment
}else{
return -b
}
}
print add(2,3)
"""
        formatted = format_source(source)
        self.assertEqual(format_source(formatted), formatted)
        self.assertIn("# leading comment", formatted)
        self.assertIn("# inline comment", formatted)
        self.assertIn('let values = {"x": [1, 2]}', formatted)
        self.assertIn("} else {", formatted)
        self.assertIn("return -b", formatted)

    def test_formatted_program_parses_to_same_ast(self):
        source = """fn identity<T>(value:T)->T{
return value
}
let result=identity(42)
print result
"""
        formatted = format_source(source)
        self.assertEqual(self.parse(source), self.parse(formatted))
        self.assertIn("->", formatted)

    def test_formatter_preserves_string_values_and_escapes(self):
        source = 'let text = "line one\\nline two\\tend"\nprint text'
        formatted = format_source(source)
        self.assertEqual(self.parse(source), self.parse(formatted))
        self.assertIn(r"\n", formatted)
        self.assertIn(r"\t", formatted)

    def test_formatter_handles_c_style_for_header_newlines(self):
        source = """for(let i=0
i<3
i=i+1){
print i
}
"""
        formatted = format_source(source)
        self.assertEqual(self.parse(source), self.parse(formatted))
        self.assertIn("for (", formatted)


if __name__ == "__main__":
    unittest.main()
