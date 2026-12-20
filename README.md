# Forever Programming Language

Forever is an experimental general-purpose programming language. Its long-term goal is to support software development, AI/ML workflows, and controlled AI agent development.

**Development branch: 1.41 (list destructuring, structural match patterns, and explicit collection iterators and lazy generator functions added; native parity remains in progress).** The latest merged release may lag this development branch. Forever is a small interpreter, not yet a complete general-purpose language. The interpreter delegates neural-network and agent/task operations to dedicated modules; this keeps ML and agent runtime code separate from language execution while preserving the same `.fr` built-ins.

## Language conformance tests

The implementation-neutral core fixtures live in `tests/conformance/core.json`. They describe Forever source programs and their expected output or expected language errors. The Python reference runtime runs every fixture in CI; the C11 runtime runs its explicitly supported subset from the same fixture file. Native-only tests supplement, but do not replace, shared cases.

## Independence and implementation status

Forever has its own `.fr` syntax, lexer, parser, language runtime, standard built-ins, and command-line interface. The complete reference interpreter is written in Python. A standalone C11 runtime executes a tested subset of the language without Python. Forever is **not yet self-hosting**; the Python implementation remains the complete reference runtime.

The engineering goal is a genuinely independent toolchain:
1. Specify language and runtime behaviour independently of Python implementation details.
2. Build a native compiler/runtime that executes `.fr` programs without Python.
3. Port the existing test suite and verify behavioural compatibility.
4. Write the first Forever compiler in Forever itself (self-hosting), then use it to rebuild and verify later compiler versions.
5. Keep Python as an optional development/reference implementation only after the native toolchain is proven.

We will not call Forever self-hosted or independent of Python until the native toolchain and bootstrap process are working and covered by automated tests.

The native C runtime supports recursive typed collection declarations, including `list<list<int>>` and `dict<string,list<int>>`, as well as primitive-valued typed dictionaries. It validates nested values on declaration and whole-collection reassignment. Native typed dictionaries currently require string keys; the Python reference interpreter has broader typed-collection support. Native-specific tests cover this subset separately from shared cross-runtime conformance fixtures.

## Features in v1.0

- Variables, numbers, strings, Booleans, lists, and dictionaries
- Runtime-checked primitive typed lists and dictionaries (for example, `list<int>` and `dict<string,int>`)
- Arithmetic, comparisons, conditions, and while loops
- Functions, parameters, return values, and recursion
- Reusable modules with `import "file.fr"`
- Runtime type inspection and `try/catch` error handling
- Project-contained text file APIs
- Numerical vector and matrix helpers: `sum`, `mean`, `dot`, `zeros`, `shape`, `transpose`, `matmul`
- Basic linear regression with `linear_fit` and `predict`; JSON model persistence plus strict `json_parse` and compact `json_stringify` serialization
- Agent definitions with explicit tool allowlists
- Task creation and controlled task status transitions
- Host-registered tool calls with a configurable call limit
- Reviewable project update proposals with diffs, explicit host approval, and rollback receipts
- CSV dataset loading with optional headers and project-contained file access
- Reproducible train/test splitting with a configurable seed
- Regression MSE and classification accuracy, precision, recall, and F1 metrics
- Trainable dense neural networks with multiple hidden layers, selectable tanh/ReLU/sigmoid activation, batch prediction, evaluation, full-batch or mini-batch training, validation-based early stopping, and softmax classification

## Language specification and engineering plan

The current development baseline is Forever 1.40.0 on the active feature branch; `main` may lag until the stacked pull requests are merged. The specification is in [`docs/language-spec-v1.md`](docs/language-spec-v1.md); it records implemented behavior and known limits. A parser-aligned [EBNF reference draft](docs/grammar-v1.22.ebnf) is available, but still needs systematic validation before it can be treated as the complete normative grammar.

Architecture choices are recorded in [`docs/decisions.md`](docs/decisions.md). The prioritized development sequence and milestone completion gates are in [`docs/roadmap.md`](docs/roadmap.md). The [Python/native feature-parity matrix](docs/feature-parity.md) identifies implementation-specific gaps. Shared conformance fixtures remain the portable executable contract.

## Agent example

`examples/agent_tasks.fr`:

```forever
let assistant = agent("study_helper", "Help organize study tasks", [])
let task = task_create(assistant, "Prepare a revision checklist")

task_update(task, "running")
task_update(task, "completed", "Revision checklist prepared")

print task["status"]
print task["result"]
print task["history"]
```

### Registering a host tool

Forever programs cannot access arbitrary Python functions automatically. The host application must explicitly register tools, and each agent must allowlist the tool before calling it.

```python
from forever.interpreter import run_source

def add_numbers(left, right):
    return left + right

source = """
let assistant = agent("calculator", "Add two numbers", ["add"])
print agent_call(assistant, "add", [10, 20])
"""

run_source(source, tools={"add": add_numbers}, max_tool_calls=10)
```

The tool-call limit applies to each interpreter run. Host tools are trusted Python callbacks supplied by the embedding application; their permissions and side effects must be reviewed by that application. Forever does not provide network, shell, or autonomous model access by default.

## Reviewable update example

Forever includes a Python host API for proposing text-file updates, reviewing a unified diff, applying a change only after explicit host approval, and rolling it back if the file has not changed since. The workflow does not execute generated code and does not let a Forever program approve its own changes.

See `examples/review_updates.py`. The host application must decide whether a proposal is safe and whether tests have passed before calling `apply(..., approved=True)`. This is a controlled update foundation, not autonomous self-upgrading.

## Neural network example

Forever 1.2 introduced an educational fully connected neural network with one hidden layer. Forever 1.3 added selectable hidden activations; Forever 1.6 adds deep networks with multiple hidden layers. `nn_create(input_size, hidden_size, output_size, seed=42, hidden_activation="tanh")` creates a deterministic model, `nn_predict(model, input_row)` predicts one row, `nn_predict_many(model, rows)` predicts a list of rows, `nn_evaluate(model, features, targets)` reports sample count, output count, MSE, MAE, and RMSE, and `nn_train(model, features, targets, epochs=100, learning_rate=0.01)` returns a trained copy. The output layer remains linear. Training uses full-batch gradient descent and mean squared error, so this release is suitable for small educational regression demonstrations—not large datasets or production model training. Use `nn_evaluate` on held-out data to measure prediction error; it does not train or modify the model. Models created before v1.3 that do not contain activation metadata continue to use tanh.

```forever
let model = nn_create(1, 4, 1, 7, "relu")
let trained = nn_train(model, [[0], [1], [2]], [[1], [3], [5]], 300, 0.03)
print nn_predict(trained, [1.5])
print trained["loss_history"]
save_model("my_network.json", trained)
```

For multiple hidden layers, use `nn_create_deep([input, hidden1, ..., output], seed=42, hidden_activation="tanh")`. It uses the same `nn_train`, `nn_predict`, `nn_predict_many`, and `nn_evaluate` functions. `nn_train_batches(model, features, targets, epochs=100, learning_rate=0.01, batch_size=32, seed=42, shuffle=true)` trains in smaller batches and supports both legacy and deep models. The shuffle is reproducible for a fixed seed. Its loss history contains one entry per batch update; `nn_train` retains its original full-batch behavior. `nn_train_early_stop(model, features, targets, validation_features, validation_targets, epochs=100, learning_rate=0.01, patience=10, min_delta=0.0, batch_size=32, seed=42, shuffle=true)` monitors validation MSE, stops after `patience` epochs without sufficient improvement, and returns the best model with `training_history`, `validation_history`, `best_epoch`, and `stopped_early` metadata. For classification, `nn_create_classifier([inputs, hidden..., classes])` creates a softmax-output model. Train it with one-hot target rows using the same training functions; `nn_predict` returns class probabilities, while `nn_classify` and `nn_classify_many` return the winning class index. Classification training uses cross-entropy loss. `nn_classification_evaluate` reports accuracy, cross-entropy, a confusion matrix, per-class precision/recall/F1, and macro-averaged precision/recall/F1. Deep models are JSON-compatible and can be saved with `save_model` and restored with `load_model`. Each layer is limited to 512 units, architectures to 10 layers, total weights to 1,000,000, and training epochs to 100000. Existing one-hidden-layer model files and `nn_create` programs remain supported.

## Dataset and evaluation example

Forever 1.1 can load a CSV file, split its rows reproducibly, and evaluate predictions. CSV values are returned as strings; convert numeric fields explicitly in your program before numerical operations. A header row produces a list of dictionaries; without a header, rows are lists.

```forever
let rows = load_csv("data.csv")
let split = train_test_split(rows, 0.2, 42)
print split["train"]
print split["test"]
print mse([3, 5, 7], [2.5, 5, 7.5])
print accuracy([1, 0, 1], [1, 0, 0])
```

`precision`, `recall`, and `f1_score` use positive label `1` by default; pass a third argument to choose another positive label. Undefined precision/recall cases return `0.0`. These are small educational helpers, not a full ML stack.

## Numerical / ML example

`examples/ml_basics.fr`:

```forever
let model = linear_fit([1, 2, 3], [3, 5, 7])
print predict(model, 4)
save_model("linear_model.json", model)
let restored = load_model("linear_model.json")
print predict(restored, 5)
```

This regression helper is an educational baseline, not a neural-network training framework.

## Run

Python 3.10 or newer is required.

```bash
python -m forever.cli examples/hello.fr
python -m forever.cli examples/agent_tasks.fr
python -m forever.cli examples/ml_basics.fr
python -m forever.cli --version
```

The interactive terminal keeps declarations available across commands. Use `:context` to inspect known variables, functions, classes, and interfaces; use `:complete PREFIX` to suggest matching names. For example:

```text
fr> let score = 10
fr> fn double(value) { return value * 2 }
fr> :complete do
['double']
fr> :context
{'variables': ['score'], 'functions': ['double'], ...}
```

Install the command:

```bash
python -m pip install .
forever examples/hello.fr
```

Run tests:

```bash
python -m unittest discover -s tests -v
```

## Roadmap

| Version | Focus |
| --- | --- |
| 0.1–0.4 | Core language, collections, functions |
| 0.5 | Modules and imports |
| 0.6 | Type inspection, error handling, safe file APIs |
| 0.7 | Numerical operations, linear regression, model data persistence |
| 0.8 | Agent definitions, tasks, tool permissions and host integration |
| 0.9 | Reviewable update proposals, host approval, and rollback receipts |
| 1.0 | Initial language and runtime reference specification |
| 1.1 | CSV datasets, reproducible splits, and evaluation metrics |
| 1.2 | One-hidden-layer neural network creation, training, and inference |
| 1.3 | Selectable tanh, ReLU, and sigmoid hidden activations with backward-compatible model loading |
| 1.4 | Batch neural-network inference with row-level validation |
| 1.5 | Neural-network regression evaluation metrics |
| 1.6 | Multiple hidden layers and generalized backpropagation |
| 1.7 | Deterministic mini-batch training with optional shuffling |
| 1.8 | Validation-based early stopping and best-model restoration |
| 1.9 | Softmax classification, cross-entropy training, and class prediction |
| 1.10 | Classification evaluation, per-class metrics, and confusion matrix |

Future capabilities are goals, not implemented features. Forever's long-term self-improvement design requires proposed changes, tests, review, approval, and rollback—not silent self-modification. See [docs/vision.md](docs/vision.md).

## Repository layout

```text
forever-language/
├── forever/
├── examples/
├── docs/
├── tests/
└── pyproject.toml
```

## License

No reuse license has been selected yet. A license will be added before a stable public release.


### Adam optimizer (v1.11)

`nn_train_adam(model, features, targets, epochs=100, learning_rate=0.001, batch_size=32, seed=42, shuffle=true)` trains a deep neural network with the Adam optimizer. It supports both linear regression outputs and softmax classification outputs, uses persistent first/second-moment estimates across mini-batches, and returns a new model without mutating the original. The optimizer state is used during training and is not required for inference or model persistence. Existing `nn_train` and `nn_train_batches` keep their original gradient-descent behaviour. This implementation is intended for small educational workloads, not large-scale production training.

```forever
let model = nn_create_deep([2, 8, 2], 7)
let trained = nn_train_adam(model, [[0, 0], [0, 1], [1, 0], [1, 1]], [[1, 0], [1, 0], [0, 1], [0, 1]], 200, 0.01, 4)
print nn_classify_many(trained, [[0, 0], [1, 1]])
```


### Neural-network model compatibility (v1.12)

Saved dense neural-network models now include `model_format_version: 1`. Models written before this field existed are still accepted as legacy version 0 and remain usable; saving them again writes the current version marker. Loading a model marked with a newer unsupported format version fails with a clear error rather than silently interpreting unknown data. Non-neural JSON values saved with `save_model` keep their existing behaviour.


### Restart-safe update rollback (v1.13)

`UpdateManager.export_receipt(receipt)` returns JSON-compatible data that a trusted host can store. After restarting, a new `UpdateManager` can call `restore_receipt(data)` and then `rollback(receipt)`. Rollback still verifies that the target file exactly matches the applied update before restoring previous content or removing a newly created file. The host remains responsible for securely storing the exported receipt; this feature does not automatically run tests, approve updates, or execute proposed code.

### Per-agent memory (v1.14)

Agents can store and retrieve their own key/value memory with `agent_remember(agent, key, value)`, `agent_recall(agent, key, default)`, and `agent_memory(agent)`. Memory belongs to the agent object, is isolated between agents, and can be saved and restored with the existing JSON-compatible model persistence. Hosts should only persist trusted, appropriate data.


### Agent task execution (v1.15)

`task_run(agent, task, tool_name, arguments)` executes a pending task through an explicitly approved and host-registered tool. The task must belong to that agent. Forever records `pending → running → completed` on success or `pending → running → failed` on a tool error. Existing tool allowlists and per-run call limits still apply; the host controls which tools are registered.


### Multi-step agent workflows (v1.16)

`task_run_steps(agent, task, steps)` runs a non-empty list of tool steps in order. Each step has exactly `tool` and `args` fields. Every tool call still passes through the agent allowlist and host registration checks. The task stores each step's result; on failure, later steps do not run and the task records completed steps plus the error.


Multi-step workflows can pass an earlier step's output to a later step using an argument object such as `{"result_of": 0}`. The index is zero-based and must refer to an earlier step; forward references are rejected before the workflow starts.


### Standalone native runtime preview

A first C11 native runtime is now available for a growing subset of Forever. It can be built with `make native` and run with `./build/forever-native program.fr`. The supported subset and current limitations are documented in [native/README.md](native/README.md). The native runtime is checked against selected shared core-language fixtures in CI. This preview does not yet implement the complete 1.x language or replace the Python reference runtime.


### Direct `elif` syntax (v1.17.1)

Forever supports `elif` as a direct keyword for readable multi-branch conditions. Existing `else if` syntax remains compatible.

```forever
let score = 82
if (score >= 90) {
    print("A")
} elif (score >= 80) {
    print("B")
} else {
    print("C")
}
```


## Classes and objects (v1.18.0)

Forever supports classes with an optional `init` constructor, per-instance fields, and methods. Use `this` to access the current object.

```forever
class Person {
    fn init(name) {
        this.name = name
    }
    fn greet() {
        return "Hello " + this.name
    }
}
let person = new Person("Forever")
print(person.greet())
```


## Inheritance (v1.19.0)

A class may extend one previously declared class. It inherits the parent's methods and constructor; a child method with the same name overrides the inherited method.

```forever
class Animal {
    fn init(name) {
        this.name = name
    }
    fn speak() {
        return "..."
    }
}
class Dog extends Animal {
    fn speak() {
        return this.name + " says woof"
    }
}
let pet = new Dog("Milo")
print(pet.speak())
```


## Parent method calls (v1.20.0)

An overriding method can call the implementation it replaces with `super.method()`. The call starts at the parent of the class where the currently executing method was defined, so multi-level inheritance remains predictable.

```forever
class Animal {
    fn speak() {
        return "animal"
    }
}
class Dog extends Animal {
    fn speak() {
        return super.speak() + " woof"
    }
}
let pet = new Dog()
print(pet.speak())
```


## Interfaces (v1.21.0)

Interfaces describe required method names and parameter counts. A class declares one or more interfaces with `implements`. The class may provide methods itself or inherit them from its parent.

```forever
interface Printable {
    fn render()
}

class Report implements Printable {
    fn render() {
        return "ready"
    }
}

let report = new Report()
print(report.render())
```


## Interactive terminal (REPL)

Start Forever without a file, or pass `--interactive`:

```bash
forever
# or
forever --interactive
```

The REPL keeps variables, functions, and objects available between complete commands:

```text
Forever Language 1.21.0
fr> let score = 10
fr> score = score + 5
fr> print score
15
fr> :quit
Goodbye.
```

Multiline blocks can be entered across prompts:

```text
fr> fn double(value) {
...     return value * 2
... }
fr> print double(8)
16
```

REPL commands:
- `:help` — show interactive help.
- `:reset` — start a fresh session and clear its variables.
- `:quit` or `:exit` — leave the terminal.

Run a source file as before with `forever program.fr`. The REPL is a convenience layer over the same parser and interpreter; it does not change the language grammar.


## Bytecode compiler preview (v1.35)

Forever now exposes an additive AST-to-bytecode compiler for an explicitly documented core subset. The tree-walking interpreter remains the default and compatibility reference; bytecode compilation does not execute a program and does not invoke host tools.

```python
from forever.bytecode import compile_ast
from forever.lexer import Lexer
from forever.parser import Parser

source = "let total = 2 + 3 * 4\\nprint total"
tree = Parser(Lexer(source).tokenize()).parse()
code = compile_ast(tree)
for instruction in code.instructions:
    print(instruction)
```

See [the bytecode contract](docs/bytecode.md) for opcodes, stack effects, control-flow rules, and currently unsupported AST forms. A bytecode VM is not included in this release; it is the next milestone.


## Python bytecode VM preview (v1.36)

The optional Python VM executes the v1.35 bytecode contract. It shares the existing runtime for built-ins, values, object operations, host tools and capability checks. It is not the default execution engine.

```python
from forever.bytecode_vm import run_bytecode_source

run_bytecode_source('let answer = 6 * 7\\nprint answer')
```

The VM currently supports the bytecode compiler's documented subset. Unsupported source constructs fail during compilation before program execution. The tree-walking interpreter remains the compatibility reference. See [the VM notes](docs/bytecode-vm.md).


## Native memory verification (v1.38)

The native runtime's managed heap and process-lifetime allocation arena are now exercised by larger repeated-allocation stress cases. CI also runs the native smoke and conformance suites under AddressSanitizer and UndefinedBehaviorSanitizer with leak detection enabled. This verifies the covered execution paths; it is not a blanket guarantee of leak freedom.


## Bytecode optimizer (v1.39)

The optional optimizer applies safe constant folding, control-flow reachability pruning, and narrowly constrained inlining of pure single-return functions with literal arguments. Potentially failing expressions and functions with side effects are left untouched. Run `python benchmarks/optimizer_bench.py` to inspect measurements; CI checks that the optimized bytecode is smaller and does not exceed the 1.5x runtime regression ceiling on the deterministic benchmark workload. This is a regression guard, not a universal performance claim.


## Gradual static checking (v1.40)

Run `forever check program.fr` to check existing primitive and recursive collection annotations before execution. The checker is optional: unannotated values remain dynamic, and normal program execution is unchanged. See [the type-checker scope](docs/type-checker.md) for supported inference and limitations.
