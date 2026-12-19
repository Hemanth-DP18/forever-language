# Forever Programming Language

Forever is an experimental general-purpose programming language. Its long-term goal is to provide readable tools for software development, automation, and later numerical computing and AI/ML work.

**Current version: 0.4.0 (early development).** This is a small interpreter, not yet a complete general-purpose language.

## Features in v0.4

- Variables declared with `let` and updated with assignment
- Printing with `print`
- Integer and decimal numbers
- Text strings and Boolean values
- Arithmetic: `+`, `-`, `*`, `/`, `%`
- Comparisons: `==`, `!=`, `<`, `<=`, `>`, `>=`
- `if` and `else` conditional blocks
- `while` loops
- List literals and zero-based list indexing
- Dictionary literals and key-based lookup
- Functions declared with `fn`, parameters, calls, and `return`
- Function-local variables, global variable updates, and recursion
- Parentheses and arithmetic precedence
- Comments beginning with `#`

## Example

Save as `functions.fr`:

```forever
fn add(a, b) {
    return a + b
}

print add(10, 20)
```

Expected output:

```text
30
```

## Run on Python

Python 3.10 or newer is required.

From the repository folder:

```bash
python -m forever.cli examples/hello.fr
python -m forever.cli examples/functions.fr
python -m forever.cli --version
```

To install the command on your system:

```bash
python -m pip install .
forever examples/hello.fr
```

## Run tests

```bash
python -m unittest discover -s tests -v
```

## Project roadmap

| Version | Planned focus |
| --- | --- |
| 0.1 | Lexer, parser, expressions, variables, output |
| 0.2 | Conditions and variable reassignment |
| 0.3 | While loops, lists, and dictionaries |
| 0.4 | Functions, parameters, and return values |
| 0.5 | Modules, imports, and file operations |
| 0.6 | Structured types and object-oriented features |
| 0.7 | Numerical computing and AI/ML integrations |
| 0.8 | Bytecode and compiler research |
| 1.0 | Stable language specification and release |

Future roadmap items are goals, not implemented features.

## Repository layout

```text
forever-language/
├── forever/
│   ├── lexer.py
│   ├── parser.py
│   ├── interpreter.py
│   └── cli.py
├── examples/
├── tests/
├── pyproject.toml
└── README.md
```

## License

No reuse license has been selected yet. A license will be added before a stable public release.
