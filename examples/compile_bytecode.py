"""Print the bytecode generated for an example Forever source file."""
from pathlib import Path
from forever.bytecode import compile_ast
from forever.lexer import Lexer
from forever.parser import Parser

source_path = Path(__file__).with_name("bytecode_preview.fr")
source = source_path.read_text(encoding="utf-8")
syntax_tree = Parser(Lexer(source).tokenize()).parse()
compiled = compile_ast(syntax_tree, name=source_path.name)

print(f"Forever bytecode format: {compiled.format_version}")
print("Constants:", compiled.constants)
for offset, instruction in enumerate(compiled.instructions):
    print(f"{offset:04d}  {instruction.opcode:<16} {instruction.operand!r}")
