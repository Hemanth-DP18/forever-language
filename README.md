# Forever Programming Language

Forever is an experimental general-purpose programming language. Its long-term goal is to provide a readable foundation for software development, automation, AI agents, and AI/ML workflows.

**Current version: 0.7.0 (early development).** This is a small interpreter, not yet a complete general-purpose language.

## Features in v0.7

- Variables, numbers, strings, Booleans, lists, and dictionaries
- Arithmetic, comparisons, conditions, and while loops
- Functions, parameters, return values, and recursion
- Reusable source modules with `import "file.fr"`
- Runtime type inspection with `type_of(value)`
- `try { ... } catch error_name { ... }` error handling
- Project-contained `read_text(path)`, `write_text(path, content)`, and `file_exists(path)`
- Numerical helpers: `sum`, `mean`, `dot`, `zeros`, `shape`, `transpose`, and `matmul`
- A simple linear-regression baseline with `linear_fit` and `predict`
- JSON model persistence with `save_model` and `load_model`

## Example

`examples/ml_basics.fr`:

```forever
let features = [[1, 2], [2, 4], [3, 6]]
print shape(features)
print transpose(features)

let model = linear_fit([1, 2, 3], [3, 5, 7])
print model
print predict(model, 4)

save_model("linear_model.json", model)
let restored = load_model("linear_model.json")
print predict(restored, 5)
```

Model files use JSON and are saved/read through the existing project-contained file APIs. File paths are relative to the entry program's directory. This is a useful boundary, not a substitute for operating-system sandboxing when running untrusted programs.

## Run on Python

Python 3.10 or newer is required.

```bash
python -m forever.cli examples/hello.fr
python -m forever.cli examples/functions.fr
python -m forever.cli examples/safe_files.fr
python -m forever.cli examples/ml_basics.fr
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

These are long-term goals, not all features of v0.7. The current linear-regression helper is a small educational baseline, not a neural-network or production ML framework. The detailed architecture and safety principles are in [docs/vision.md](docs/vision.md).

## Roadmap

| Version | Focus |
| --- | --- |
| 0.1–0.4 | Core language, collections, functions |
| 0.5 | Modules and imports |
| 0.6 | Type inspection, error handling, safe file APIs |
| 0.7 | Numerical operations, linear regression, model data persistence |
| 0.8 | Agent tools, task state, and controlled execution |
| 0.9 | Reviewable self-improvement and compiler/bytecode research |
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
