"""Persistent execution sessions for line-by-line Forever programs."""

from pathlib import Path

from .context import ContextEngine
from .interpreter import Interpreter
from .lexer import Lexer
from .parser import Parser


class ForeverSession:
    """Execute successive .fr snippets in one shared program environment."""

    def __init__(self, output=print, base_dir=None, tools=None, max_tool_calls=100, ffi_registry=None, ffi_enabled=False, max_ffi_calls=100):
        self.interpreter = Interpreter(
            output=output,
            project_root=Path(base_dir or Path.cwd()).resolve(),
            tools=tools,
            max_tool_calls=max_tool_calls,
            ffi_registry=ffi_registry,
            ffi_enabled=ffi_enabled,
            max_ffi_calls=max_ffi_calls,
        )
        self.context_engine = ContextEngine(self.interpreter)

    def execute(self, source):
        """Parse and execute one complete source snippet in this session."""
        statements = Parser(Lexer(source).tokenize()).parse()
        return self.interpreter.run(statements)

    def context(self):
        """Describe the symbols declared in this session so far."""
        return self.context_engine.inspect()

    def complete(self, prefix="", limit=20):
        """Suggest known names beginning with prefix."""
        return self.context_engine.complete(prefix, limit)
