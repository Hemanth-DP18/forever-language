"""Deterministic Markdown documentation generator for Forever."""
from pathlib import Path

BUILTINS = {
    "Core": {
        "print": "Write a value to the configured output stream.",
        "type_of": "Return the runtime type name of a value.",
        "length": "Return the number of items in a supported collection or string.",
    },
    "Collections and iteration": {
        "append": "Append an item to a list.",
        "pop": "Remove and return an item from a list.",
        "iter": "Create or return an iterator.",
        "next": "Advance an iterator and return its next-value result.",
    },
    "Numeric and tensor operations": {
        "sum": "Sum a numeric list.",
        "mean": "Calculate the arithmetic mean of a non-empty numeric list.",
        "dot": "Calculate the dot product of equal-length numeric vectors.",
        "zeros": "Create a zero-filled numeric list.",
        "shape": "Return the dimensions of a numeric vector or matrix.",
        "transpose": "Transpose a numeric matrix.",
        "matmul": "Multiply compatible numeric matrices.",
        "mse": "Calculate mean squared error.",
        "relu": "Apply the ReLU activation.",
        "sigmoid": "Apply the sigmoid activation.",
        "softmax": "Apply softmax to a numeric vector.",
    },
    "Machine learning": {
        "nn_create": "Create a supported neural-network model.",
        "nn_create_classifier": "Create a classification model.",
        "nn_create_deep": "Create a deeper neural-network model.",
        "nn_train": "Train a model using the supported training interface.",
        "nn_train_adam": "Train using the Adam optimizer.",
        "nn_train_batches": "Train using mini-batches.",
        "nn_train_early_stop": "Train with early-stopping controls.",
        "nn_predict": "Predict from a trained model.",
        "nn_predict_many": "Predict for multiple input rows.",
        "nn_classify": "Classify one input.",
        "nn_classify_many": "Classify multiple inputs.",
        "nn_evaluate": "Evaluate a trained model.",
        "nn_classification_evaluate": "Evaluate classification results.",
        "save_model": "Save a supported model artifact.",
        "load_model": "Load a supported model artifact.",
    },
    "Data and evaluation": {
        "load_csv": "Load tabular data from CSV.",
        "train_test_split": "Split data into training and test partitions.",
        "accuracy": "Calculate classification accuracy.",
        "precision": "Calculate precision.",
        "recall": "Calculate recall.",
        "linear_fit": "Fit a linear model to numeric data.",
        "predict": "Run prediction using a supported fitted model.",
    },
    "Serialization and files": {
        "json_parse": "Parse a JSON string.",
        "json_stringify": "Serialize a value to JSON text.",
        "read_text": "Read text through the configured host file capability.",
        "write_text": "Write text through the configured host file capability.",
        "file_exists": "Check a path through the configured host file capability.",
    },
    "Agents and tasks": {
        "agent": "Run a configured agent workflow.",
        "agent_call": "Call an allowlisted agent capability.",
        "agent_remember": "Store agent memory through the configured memory provider.",
        "agent_recall": "Retrieve agent memory through the configured memory provider.",
        "agent_memory": "Inspect or manage configured agent memory.",
        "task_create": "Create a task in the configured task runtime.",
        "task_update": "Update a task in the configured task runtime.",
        "task_run": "Run a task using configured permissions.",
        "task_run_steps": "Run a sequence of approved task steps.",
    },
}


def generate_docs():
    """Return generated relative paths mapped to deterministic Markdown."""
    index = """# Forever documentation

Forever is an experimental general-purpose programming language. Its long-term direction includes software development, AI/ML workflows and controlled agent development.

## Start here

- [Language tour](tour.md)
- [Standard library reference](standard-library.md)
- [Tooling and developer workflow](tooling.md)
- [Engineering roadmap](../roadmap.md)
- [Feature parity](../feature-parity.md)

## Important implementation status

The Python interpreter is the reference runtime. The C11 runtime and WebAssembly target support explicitly documented subsets; they are not yet feature-equivalent. The generated reference describes implemented public built-ins and current tools, not a promise of complete language or runtime parity.

## Build the documentation

Run forever docs with an output directory such as docs/site. The generator uses only the Python standard library and produces deterministic Markdown files.
"""
    tour = """# Forever language tour

This tour shows the core syntax. Check the current parser and feature-parity document before relying on advanced or runtime-specific features.

## Values and variables

~~~fr
let name = "Forever"
let count = 3
int score = 42
bool enabled = true
list<int> values = [1, 2, 3]
dict<string,int> points = {"alpha": 10, "beta": 20}
~~~

## Functions and conditions

~~~fr
fn add(left, right) {
    return left + right
}

let total = add(20, 22)
if total > 40 {
    print total
} else {
    print 0
}
~~~

## Loops

~~~fr
let index = 0
while index < 3 {
    print index
    index = index + 1
}

for item in [10, 20, 30] {
    print item
}
~~~

C-style loops, break and continue are also supported by the reference interpreter.

## Pattern matching

~~~fr
match 2 {
    case 1 { print "one" }
    case 2 { print "two" }
    default { print "other" }
}
~~~

## Modules

~~~fr
import "math_tools.fr" as math_tools
print math_tools.add(2, 3)
~~~

Module imports resolve within the configured project root. Package installation and dependency resolution are described in the package-manager documentation.

## AI/ML and agents

Forever provides numeric, model and agent/task built-ins. Their availability can depend on configured runtime modules, host providers and explicit permissions. See the standard-library reference and agent security documentation.

## FFI

The Python reference runtime supports host-registered FFI calls only when the embedding host explicitly enables FFI and supplies an allowlist. FFI is disabled by default. Source code cannot load arbitrary libraries or symbols.

## Keep learning

- [Type checker](../type-checker.md)
- [Bytecode](../bytecode.md)
- [Optimizer](../optimizer.md)
- [WASM target](../wasm.md)
- [Language server](../lsp.md)
- [Formatter and linter](../formatter-linter.md)
- [Debugger](../debugger.md)
"""
    stdlib_lines = [
        "# Standard library reference",
        "",
        "This generated page documents the current built-in function catalog. Exact argument validation and provider requirements remain defined by the implementation and the linked subsystem documentation.",
        "",
    ]
    for category, entries in BUILTINS.items():
        stdlib_lines.extend([f"## {category}", "", "| Built-in | Description |", "|---|---|"])
        for name, description in entries.items():
            stdlib_lines.append(f"| **{name}** | {description} |")
        stdlib_lines.append("")
    stdlib_lines.extend([
        "## Host-dependent capabilities",
        "",
        "File operations, agent/task operations, model persistence and FFI may require host-provided capabilities, configured providers or explicit permissions. A built-in name in this reference does not grant those permissions.",
        "",
        "For the exact FFI boundary, see [Permission-gated FFI](../ffi.md). For agent permissions, review the agent runtime and security documentation.",
    ])
    tooling = """# Tooling reference

## Source quality

- Format with the fmt command.
- Check formatting without writing with fmt --check.
- Rewrite a file with fmt --write.
- Run lint for static and control-flow warnings.
- Use lint --strict to make warnings fail a CI step.

## Debugging

Use the debug command to start the Python reference-runtime debugger. It supports step, next, continue, line breakpoints and read-only variable inspection.

## Compilation targets

- The bytecode compiler and VM are documented separately.
- The current WASM backend emits WAT for a restricted numeric subset; it does not yet emit a WASM binary or run a WASM engine.
- Native C11 runtime support is a separate, explicitly tested subset.

## Editor integration

The LSP server uses JSON-RPC over stdio and provides syntax/type diagnostics, completion and hover. Workspace indexing, formatting, rename and definition navigation are not yet implemented.
"""
    summary = """# Documentation navigation

- [Home](index.md)
- [Language tour](tour.md)
- [Standard library](standard-library.md)
- [Tooling](tooling.md)
"""
    return {
        "index.md": index,
        "tour.md": tour,
        "standard-library.md": "\n".join(stdlib_lines) + "\n",
        "tooling.md": tooling,
        "SUMMARY.md": summary,
    }


def write_docs(output_dir, check=False):
    """Write generated Markdown, or return False when check finds drift."""
    output = Path(output_dir)
    generated = generate_docs()
    if check:
        return all(
            (output / name).is_file()
            and (output / name).read_text(encoding="utf-8") == content
            for name, content in generated.items()
        )
    output.mkdir(parents=True, exist_ok=True)
    for name, content in generated.items():
        (output / name).write_text(content, encoding="utf-8")
    return True
