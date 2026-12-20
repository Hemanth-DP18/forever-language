"""Small interactive source-level debugger for the Python reference runtime."""


class DebuggerQuit(Exception):
    """Raised when the user exits the debugger."""


class Debugger:
    def __init__(self, source, input_fn=input, output_fn=print):
        self.source_lines = source.splitlines()
        self.input_fn = input_fn
        self.output_fn = output_fn
        self.breakpoints = set()
        self.mode = "step"
        self.next_depth = 0
        self.skip_statement_id = None
        self.current_line = 0
        self.current_column = 0

    def _show_locals(self, interpreter):
        values = dict(interpreter.variables)
        for scope in interpreter.scopes:
            values.update(scope)
        if not values:
            self.output_fn("(no variables)")
            return
        for name in sorted(values):
            self.output_fn(f"{name} = {values[name]!r}")

    def _show_value(self, interpreter, name):
        for scope in reversed(interpreter.scopes):
            if name in scope:
                self.output_fn(f"{name} = {scope[name]!r}")
                return
        if name in interpreter.variables:
            self.output_fn(f"{name} = {interpreter.variables[name]!r}")
            return
        self.output_fn(f"Unknown variable: {name}")

    def _help(self):
        self.output_fn("step | s              Execute one statement")
        self.output_fn("next | n              Step over function calls")
        self.output_fn("continue | c          Continue until a breakpoint")
        self.output_fn("break | b LINE        Set a one-based source line breakpoint")
        self.output_fn("clear | cl LINE       Remove a breakpoint")
        self.output_fn("print | p NAME        Inspect one variable (no expression evaluation)")
        self.output_fn("locals | l            List visible variables")
        self.output_fn("where | w             Show current source location")
        self.output_fn("quit | q              Stop debugging")

    def before_statement(self, statement, interpreter, location):
        line, column = location
        line = max(0, line - 1)
        column = max(0, column - 1)
        statement_id = id(statement)
        if self.skip_statement_id == statement_id:
            self.skip_statement_id = None
            return
        line_number = line
        breakpoint_hit = line_number in self.breakpoints
        should_stop = (
            self.mode == "step"
            or (self.mode == "next" and interpreter.call_depth <= self.next_depth)
            or breakpoint_hit
        )
        if not should_stop:
            return
        self.current_line = line
        self.current_column = column
        source = self.source_lines[line] if 0 <= line < len(self.source_lines) else ""
        self.output_fn(f"> {line + 1}:{column + 1}  {source.strip()}")
        while True:
            try:
                command = self.input_fn("(forever) ")
            except EOFError as exc:
                raise DebuggerQuit() from exc
            if command is None:
                raise DebuggerQuit()
            parts = command.strip().split()
            if not parts:
                parts = ["step"]
            action = parts[0].lower()
            if action in ("step", "s"):
                self.mode = "step"
                self.skip_statement_id = statement_id
                return
            if action in ("next", "n"):
                self.mode = "next"
                self.next_depth = interpreter.call_depth
                self.skip_statement_id = statement_id
                return
            if action in ("continue", "c"):
                self.mode = "continue"
                self.skip_statement_id = statement_id
                return
            if action in ("break", "b"):
                if len(parts) != 2 or not parts[1].isdigit() or int(parts[1]) < 1:
                    self.output_fn("Usage: break LINE")
                else:
                    self.breakpoints.add(int(parts[1]) - 1)
                    self.output_fn(f"Breakpoint set at line {int(parts[1])}")
                continue
            if action in ("clear", "cl"):
                if len(parts) != 2 or not parts[1].isdigit() or int(parts[1]) < 1:
                    self.output_fn("Usage: clear LINE")
                else:
                    self.breakpoints.discard(int(parts[1]) - 1)
                    self.output_fn(f"Breakpoint cleared at line {int(parts[1])}")
                continue
            if action in ("print", "p"):
                if len(parts) != 2:
                    self.output_fn("Usage: print NAME")
                else:
                    self._show_value(interpreter, parts[1])
                continue
            if action in ("locals", "l"):
                self._show_locals(interpreter)
                continue
            if action in ("where", "w"):
                self.output_fn(f"line {line + 1}, column {column + 1}: {source.strip()}")
                continue
            if action in ("help", "h", "?"):
                self._help()
                continue
            if action in ("quit", "q"):
                raise DebuggerQuit()
            self.output_fn("Unknown command. Type help.")
