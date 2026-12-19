# Forever Programming Language

Forever is an experimental general-purpose programming language. Its long-term goal is to provide readable tools for software development, automation, and later numerical computing and AI/ML work.

**Current version: 0.1.0 (early development).** This is a small interpreter, not yet a complete general-purpose language.

## Features in v0.1

- Variables using \`let\`
- Printing with \`print\`
- Integer and decimal numbers
- Text strings and Boolean values
- Arithmetic: \`+\`, \`-\`, \`*\`, \`/\`, \`%\`
- Comparisons: \`==\`, \`!=\`, \`<\`, \`<=\`, \`>\`, \`>=\`
- Parentheses and arithmetic precedence
- Comments beginning with \`#\`

## Example

Save as \`hello.fr\`:

\`\`\`forever
# My first Forever program
let name = "Forever"
let answer = 6 * 7
print "Hello, " + name
print answer
\`\`\`

Expected output:

\`\`\`text
Hello, Forever
42
\`\`\`

## Run on Python

Python 3.10 or newer is required.

From the repository folder:

\`\`\`bash
python -m forever.cli examples/hello.fr
python -m forever.cli examples/calculator.fr
python -m forever.cli --version
\`\`\`

To install the command on your system:

\`\`\`bash
python -m pip install .
forever examples/hello.fr
\`\`\`

## Run tests

\`\`\`bash
python -m unittest discover -s tests -v
\`\`\`

## Project roadmap

| Version | Planned focus |
| --- | --- |
| 0.1 | Lexer, parser, expressions, variables, output |
| 0.2 | Conditions, loops, lists, dictionaries |
| 0.3 | Functions, parameters, return values |
| 0.4 | Modules, imports, file operations |
| 0.5 | Structured types and object-oriented features |
| 0.6 | Standard library and package tooling |
| 0.7 | Numerical computing and AI/ML integrations |
| 0.8 | Bytecode and compiler research |
| 1.0 | Stable language specification and release |

Future roadmap items are goals, not implemented features.

## Repository layout

\`\`\`text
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
\`\`\`

## License

No reuse license has been selected yet. A license will be added before a stable public release.
