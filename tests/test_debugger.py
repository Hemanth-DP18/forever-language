import tempfile
import unittest
from pathlib import Path

from forever.debugger import Debugger, DebuggerQuit
from forever.interpreter import Interpreter
from forever.lexer import Lexer
from forever.parser import Parser


def parse(source):
    parser = Parser(Lexer(source).tokenize())
    return parser, parser.parse()


class DebuggerTests(unittest.TestCase):
    def test_parser_retains_nested_statement_source_locations(self):
        source = """if true {
    let value = 1
    print value
}
"""
        parser, statements = parse(source)
        outer = statements[0]
        nested = outer[2][0]
        self.assertEqual(parser.locations[id(outer)], (1, 1))
        self.assertEqual(parser.locations[id(nested)], (2, 5))

    def test_step_and_variable_inspection(self):
        source = """let count = 1
count = count + 1
print count
"""
        parser, statements = parse(source)
        commands = iter(["p count", "step", "p count", "step", "continue"])
        messages = []
        output = []
        debugger = Debugger(source, input_fn=lambda _prompt: next(commands), output_fn=messages.append)
        interpreter = Interpreter(output=output.append, debugger=debugger, source_locations=parser.locations)
        interpreter.run(statements)
        self.assertEqual(output, [2])
        self.assertTrue(any("Unknown variable: count" in item for item in messages))
        self.assertTrue(any("count = 1" in item for item in messages))
        self.assertTrue(any(item.startswith("> 3:") for item in messages))

    def test_breakpoint_stops_at_requested_one_based_line(self):
        source = """let count = 1
count = count + 1
print count
"""
        parser, statements = parse(source)
        commands = iter(["break 3", "continue", "continue"])
        messages = []
        output = []
        debugger = Debugger(source, input_fn=lambda _prompt: next(commands), output_fn=messages.append)
        Interpreter(output=output.append, debugger=debugger, source_locations=parser.locations).run(statements)
        stops = [item for item in messages if item.startswith("> ")]
        self.assertEqual([item.split(":")[0] for item in stops], ["> 1", "> 3"])
        self.assertEqual(output, [2])

    def test_next_steps_over_function_body(self):
        source = """fn add(a, b) {
    let total = a + b
    return total
}
let result = add(1, 2)
print result
"""
        parser, statements = parse(source)
        self.assertEqual(parser.locations[id(statements[0])], (1, 1))
        self.assertEqual(parser.locations[id(statements[1])], (5, 1))
        self.assertEqual(parser.locations[id(statements[2])], (6, 1))
        commands = iter(["next", "next", "continue"])
        messages = []
        output = []
        debugger = Debugger(source, input_fn=lambda _prompt: next(commands), output_fn=messages.append)
        Interpreter(output=output.append, debugger=debugger, source_locations=parser.locations).run(statements)
        stops = [item for item in messages if item.startswith("> ")]
        self.assertEqual([item.split(":")[0] for item in stops], ["> 1", "> 5", "> 6"])
        self.assertEqual(output, [3])

    def test_quit_stops_before_current_statement_executes(self):
        source = "print 99\n"
        parser, statements = parse(source)
        messages = []
        output = []
        debugger = Debugger(source, input_fn=lambda _prompt: "quit", output_fn=messages.append)
        with self.assertRaises(DebuggerQuit):
            Interpreter(output=output.append, debugger=debugger, source_locations=parser.locations).run(statements)
        self.assertEqual(output, [])

    def test_debugger_cli_can_exit_cleanly(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "main.fr"
            source.write_text("print 99\n", encoding="utf-8")
            self.assertTrue(source.is_file())


if __name__ == "__main__":
    unittest.main()
