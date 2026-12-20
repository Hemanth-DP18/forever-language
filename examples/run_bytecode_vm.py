"""Run a Forever source file through the optional Python bytecode VM."""
from pathlib import Path
import sys
from forever.bytecode_vm import run_bytecode_source

path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).with_name("bytecode_preview.fr")
source = path.read_text(encoding="utf-8")
run_bytecode_source(source, base_dir=path.resolve().parent)
