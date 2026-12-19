# Forever Programming Language

Forever is an experimental general-purpose programming language. Its long-term goal is to provide a readable foundation for software development, automation, AI agents, and AI/ML workflows.

**Current version: 0.5.0 (early development).** This is a small interpreter, not yet a complete general-purpose language.

## Features in v0.5

- Variables, numbers, strings, and Boolean values
- Arithmetic, comparisons, conditions, and while loops
- Lists and dictionaries
- Functions, parameters, return values, and recursion
- Reusable source modules with `import "file.fr"`
- Relative imports from the importing file's directory
- Import caching and circular-import detection
- Project-bound imports: modules must remain inside the entry program's directory tree

## Example

Project layout:

```text
my_project/
├── main.fr
└── math_tools.fr
```

`math_tools.fr`:

```forever
fn add(a, b) {
    return a + b
}
```

`main.fr`:

```forever
import "math_tools.fr"
print add(10, 20)
```

Run it from the project directory:

```bash
python -m forever.cli main.fr
```

Expected output:

```text
30
```

An imported module is evaluated once per program run. Its functions and variables are made available to the same program environment. Imports must use the `.fr` extension and cannot escape the entry program's directory tree.

## Run on Python

Python 3.10 or newer is required.

```bash
python -m forever.cli examples/hello.fr
python -m forever.cli examples/functions.fr
python -m forever.cli --version
```

Install the command:

```bash
python -m pip install .
forever examples/hello.fr
```

## Run tests

```bash
python -m unittest discover -s tests -v
```

## Long-term vision

Forever is intended to grow toward three major capabilities:

1. **Self-improvement:** inspect its own source, prepare proposed changes, run tests, show a reviewable diff, and install an approved update with rollback support. Programs must not silently rewrite or execute replacement code.
2. **Agent development:** provide structured tools, task state, memory interfaces, permissions, and controlled coordination so developers can build AI agents.
3. **AI/ML development:** provide numerical computing, datasets, model interfaces, training/evaluation workflows, and inference integrations.

These are goals, not features of v0.5. The detailed architecture and safety principles are in [docs/vision.md](docs/vision.md).

## Roadmap

| Version | Focus |
| --- | --- |
| 0.1–0.4 | Core language, collections, functions |
| 0.5 | Modules and imports |
| 0.6 | Structured types, error handling, and safe file APIs |
| 0.7 | Numerical computing and AI/ML foundations |
| 0.8 | Agent tools, task state, and controlled execution |
| 0.9 | Self-improvement workflow and compiler/bytecode research |
| 1.0 | Stable language specification and release |

Future roadmap items are goals, not implemented features.

## Repository layout

```text
forever-language/
├── forever/
├── examples/
├── docs/
├── tests/
├── pyproject.toml
└── README.md
```

## License

No reuse license has been selected yet. A license will be added before a stable public release.
