"""Persistent execution sessions for line-by-line Forever programs."""

from pathlib import Path

from .interpreter import Interpreter
from .lexer import Lexer
from .parser import Parser


class ForeverSession:
    """Execute successive .fr snippets in one shared program environment.

    Variables, functions, classes, imports, and runtime configuration remain
    available to later calls. Each call must contain a complete statement or
    block; use a .fr file for multi-line constructs while editing.
    """

    def __init__(self, output=print, base_dir=None, tools=None, max_tool_calls=100):
        self.interpreter = Interpreter(
            output=output,
            project_root=Path(base_dir or Path.cwd()).resolve(),
            tools=tools,
            max_tool_calls=max_tool_calls,
        )

    def execute(self, source):
        """Parse and execute one complete source snippet in this session."""
        statements = Parser(Lexer(source).tokenize()).parse()
        return self.interpreter.run(statements)
