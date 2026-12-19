"""Command-line interface for Forever."""
import argparse
import sys
from pathlib import Path
from . import __version__
from .errors import ForeverError
from .interpreter import run_source

def main(argv=None):
    parser = argparse.ArgumentParser(prog="forever", description="Run Forever language programs.")
    parser.add_argument("file", nargs="?", help="Forever source file (.fr)")
    parser.add_argument("--version", action="version", version=f"Forever {__version__}")
    args = parser.parse_args(argv)
    if not args.file:
        parser.print_help()
        return 0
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
