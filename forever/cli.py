"""Command-line interface for Forever programs and interactive sessions."""

import argparse
import sys
from pathlib import Path

from . import __version__
from .errors import ForeverError
from .interpreter import run_source
from .checker import check_source
from .session import ForeverSession


def _brace_balance(source):
    """Count structural braces while ignoring strings and comments."""
    balance = 0
    quote = None
    escaped = False
    index = 0
    while index < len(source):
        char = source[index]
        following = source[index + 1] if index + 1 < len(source) else ""
        if quote:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == quote:
                quote = None
            index += 1
            continue
        if char in ('"', "'"):
            quote = char
            index += 1
            continue
        if char == "#" or (char == "/" and following == "/"):
            newline = source.find("\n", index)
            if newline == -1:
                break
            index = newline + 1
            continue
        if char == "{":
            balance += 1
        elif char == "}":
            balance -= 1
        index += 1
    return balance


def run_repl(input_fn=input, output=print, error=None, base_dir=None):
    """Run an interactive Forever session until :quit or end-of-input."""
    error = error or output
    session = ForeverSession(output=output, base_dir=base_dir)
    output(f"Forever Language {__version__}")
    output("Type :help for commands, or :quit to exit.")

    buffer = []
    while True:
        prompt = "... " if buffer else "fr> "
        try:
            line = input_fn(prompt)
        except (EOFError, KeyboardInterrupt):
            if buffer:
                buffer.clear()
                output("\nCancelled incomplete input.")
                continue
            output("\nGoodbye.")
            return 0

        if not buffer and line.strip() in (":quit", ":exit"):
            output("Goodbye.")
            return 0
        if not buffer and line.strip() == ":help":
            output("Enter Forever statements or multiline blocks. Commands: :help, :context, :complete PREFIX, :reset, :quit")
            continue
        if not buffer and line.strip() == ":context":
            output(session.context())
            continue
        if not buffer and line.strip().startswith(":complete"):
            parts = line.strip().split(maxsplit=1)
            prefix = parts[1] if len(parts) > 1 else ""
            output(session.complete(prefix))
            continue
        if not buffer and line.strip() == ":reset":
            session = ForeverSession(output=output, base_dir=base_dir)
            output("Session reset.")
            continue
        if not buffer and not line.strip():
            continue

        buffer.append(line)
        source = "\n".join(buffer)
        if _brace_balance(source) > 0:
            continue

        try:
            session.execute(source)
        except ForeverError as exc:
            error(f"Forever error: {exc}")
        finally:
            buffer.clear()


def package_main(argv=None):
    """Run offline package-management commands for the current Forever project."""
    from .packages import PackageError, create_lock, install_packages, verify_packages

    parser = argparse.ArgumentParser(prog="forever package")
    parser.add_argument("command", choices=("lock", "install", "verify"))
    parser.add_argument("--project-root", default=".", help="Forever project directory")
    arguments = parser.parse_args(argv)
    root = Path(arguments.project_root).resolve()
    try:
        if arguments.command == "lock":
            lock = create_lock(root)
            print(f"Forever package: locked {len(lock['packages'])} package(s)")
        elif arguments.command == "install":
            installed = install_packages(root)
            print(f"Forever package: installed {len(installed)} package(s)")
        else:
            verified = verify_packages(root)
            print(f"Forever package: verified {len(verified)} package(s)")
    except (PackageError, OSError) as exc:
        print(f"Forever package error: {exc}", file=sys.stderr)
        return 1
    return 0


def compile_main(argv=None):
    """Compile the supported numeric subset to WebAssembly Text format."""
    from .wasm import WasmCompileError, compile_wat
    from .errors import ForeverError

    parser = argparse.ArgumentParser(prog="forever compile")
    parser.add_argument("source", help="Forever source file")
    parser.add_argument("--target", choices=("wasm",), required=True)
    parser.add_argument("-o", "--output", help="Output .wat file (default: stdout)")
    arguments = parser.parse_args(argv)
    try:
        source = Path(arguments.source).read_text(encoding="utf-8")
        output = compile_wat(source)
        if arguments.output:
            Path(arguments.output).write_text(output, encoding="utf-8")
        else:
            print(output, end="")
    except (OSError, WasmCompileError, ForeverError) as exc:
        print(f"Forever compile error: {exc}", file=sys.stderr)
        return 1
    return 0


def format_main(argv=None):
    """Format a Forever source file."""
    from .formatter import format_source
    from .errors import ForeverError

    parser = argparse.ArgumentParser(prog="forever fmt")
    parser.add_argument("source")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--write", action="store_true", help="Rewrite the source file")
    mode.add_argument("--check", action="store_true", help="Fail if formatting changes are needed")
    arguments = parser.parse_args(argv)
    path = Path(arguments.source)
    try:
        original = path.read_text(encoding="utf-8")
        formatted = format_source(original)
        if arguments.check:
            if formatted != original:
                print(f"{path}: formatting changes required", file=sys.stderr)
                return 1
        elif arguments.write:
            path.write_text(formatted, encoding="utf-8")
        else:
            print(formatted, end="")
    except (OSError, ForeverError, ValueError) as exc:
        print(f"Forever formatter error: {exc}", file=sys.stderr)
        return 1
    return 0


def lint_main(argv=None):
    """Run static lints for a Forever source file."""
    from .linter import lint_source
    from .errors import ForeverError

    parser = argparse.ArgumentParser(prog="forever lint")
    parser.add_argument("source")
    parser.add_argument("--strict", action="store_true", help="Return a failure status when warnings exist")
    arguments = parser.parse_args(argv)
    path = Path(arguments.source)
    try:
        source = path.read_text(encoding="utf-8")
        diagnostics = lint_source(source)
        for diagnostic in diagnostics:
            print(
                f"{path}:{diagnostic.line + 1}: {diagnostic.severity}: "
                f"[{diagnostic.code}] {diagnostic.message}"
            )
    except (OSError, ForeverError, ValueError) as exc:
        print(f"Forever linter error: {exc}", file=sys.stderr)
        return 1
    return 1 if arguments.strict and diagnostics else 0


def debug_main(argv=None):
    """Run the interactive source-level debugger."""
    from .debugger import Debugger, DebuggerQuit
    from .errors import ForeverError
    from .interpreter import Interpreter
    from .lexer import Lexer
    from .parser import Parser

    parser = argparse.ArgumentParser(prog="forever debug")
    parser.add_argument("source")
    arguments = parser.parse_args(argv)
    path = Path(arguments.source)
    try:
        source = path.read_text(encoding="utf-8")
        source_parser = Parser(Lexer(source).tokenize())
        statements = source_parser.parse()
        debugger = Debugger(source)
        interpreter = Interpreter(
            project_root=path.resolve().parent,
            debugger=debugger,
            source_locations=source_parser.locations,
        )
        try:
            interpreter.run(statements)
        except DebuggerQuit:
            return 0
    except (OSError, ForeverError) as exc:
        print(f"Forever debugger error: {exc}", file=sys.stderr)
        return 1
    return 0


def docs_main(argv=None):
    """Generate the Markdown documentation site."""
    from .docsgen import generate_docs, write_docs

    parser = argparse.ArgumentParser(prog="forever docs")
    parser.add_argument("--output", default="build/forever-docs", help="Generated documentation directory")
    parser.add_argument("--check", action="store_true", help="Check generated files without writing")
    arguments = parser.parse_args(argv)
    try:
        if arguments.check:
            if not write_docs(arguments.output, check=True):
                print(f"Generated documentation is out of date: {arguments.output}", file=sys.stderr)
                return 1
        else:
            write_docs(arguments.output)
            print(f"Generated {len(generate_docs())} documentation files in {arguments.output}")
    except OSError as exc:
        print(f"Forever docs error: {exc}", file=sys.stderr)
        return 1
    return 0


def main(argv=None):
    arguments = list(sys.argv[1:] if argv is None else argv)
    if arguments and arguments[0] == "docs":
        return docs_main(arguments[1:])

    if arguments and arguments[0] == "debug":
        return debug_main(arguments[1:])

    if arguments and arguments[0] == "fmt":
        return format_main(arguments[1:])

    if arguments and arguments[0] == "lint":
        return lint_main(arguments[1:])

    if arguments and arguments[0] == "lsp":
        if len(arguments) != 1:
            print("Usage: forever lsp", file=sys.stderr)
            return 2
        from .lsp import serve_lsp
        return serve_lsp()

    if arguments and arguments[0] == "compile":
        return compile_main(arguments[1:])

    if arguments and arguments[0] == "package":
        return package_main(arguments[1:])

    if arguments and arguments[0] == "check":
        if len(arguments) != 2:
            print("Usage: forever check program.fr", file=sys.stderr)
            return 2
        path = Path(arguments[1]).resolve()
        try:
            diagnostics = check_source(path.read_text(encoding="utf-8"))
        except OSError as exc:
            print(f"Forever: cannot read {path}: {exc}", file=sys.stderr)
            return 1
        except ForeverError as exc:
            print(f"Forever error: {exc}", file=sys.stderr)
            return 1
        if diagnostics:
            for diagnostic in diagnostics:
                print(f"Forever type error: {diagnostic}", file=sys.stderr)
            return 1
        print(f"Forever check: no known type errors in {path.name}")
        return 0

    parser = argparse.ArgumentParser(
        prog="forever",
        description="Run Forever language programs or start an interactive session.",
    )
    parser.add_argument("file", nargs="?", help="Forever source file (.fr)")
    parser.add_argument("-i", "--interactive", action="store_true", help="start the interactive terminal")
    parser.add_argument("--version", action="version", version=f"Forever {__version__}")
    args = parser.parse_args(arguments)

    if args.interactive or not args.file:
        return run_repl()

    path = Path(args.file).resolve()
    try:
        run_source(path.read_text(encoding="utf-8"), base_dir=path.parent)
    except OSError as exc:
        print(f"Forever: cannot read {path}: {exc}", file=sys.stderr)
        return 1
    except ForeverError as exc:
        print(f"Forever error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
