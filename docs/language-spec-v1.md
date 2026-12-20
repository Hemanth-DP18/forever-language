# Forever Language Specification — Forever 1.x (v1.40.0 baseline)

Status: evolving compatibility specification for the implemented Forever 1.x language. The current repository release is 1.40.0. The Python interpreter is the reference implementation for existing 1.x behavior; the C11 runtime is a tested subset and is not yet feature-equivalent. The language definition is intended to be implementation-neutral; Python-specific embedding details are isolated in Section 7.

**Specification maintenance note:** This document contains historical sections written as the language evolved. In particular, Section 3 is a compact grammar overview rather than a complete EBNF for every construct implemented by v1.35.0. Do not infer that a construct is unsupported merely because it is not listed in that overview. Completing and validating the normative grammar is a Milestone 0 item in [the engineering roadmap](roadmap.md).
Source files use UTF-8 and the `.fr` extension for importable modules.

This document describes the language that the current interpreter implements. It does not promise features that are not listed here. Where behavior is intentionally limited, the limitation is stated.

## 1. Source format

- A program is UTF-8 text.
- Spaces, tabs, and carriage returns separate tokens and are otherwise ignored.
- A newline or semicolon ends a statement.
- A comment begins with `#` or `//` and continues to the end of the line.
- Statements inside a block are enclosed in `{` and `}`.
- Empty lines are allowed.
- Identifiers begin with a Unicode letter or underscore and continue with Unicode letters, digits, or underscores.

## 2. Values

The runtime supports these value types:

| Type | Examples |
| --- | --- |
| Number | `12`, `-3`, `2.5` |
| Integer (typed declaration) | `int age = 20` |
| Float (typed declaration) | `float score = 2.5` |
| Boolean (typed declaration) | `bool active = true` |
| String | `"Forever"`, `'AI'` |
| Boolean | `true`, `false` |
| Null | `null` |
| Null | The value returned by a bare `return` or a function with no return |
| List | `[1, 2, 3]` |
| Dictionary | `{name: "Forever", "version": 1}` |

Numbers are Python integers or finite floating-point values produced by numeric literals and operations. The language does not currently define a separate integer type. Strings use either quote style. Supported escapes are `\
`, `\\t`, `\\r`, `\\\\`, and the active quote character.

List indexes must be integers (Booleans are not accepted as indexes). Dictionaries accept string, number, or identifier keys in literals; runtime dictionary lookup uses the evaluated key. Lists and dictionaries can be nested. Typed declarations include `int`, `float`, `string`, `bool`, typed lists and dictionaries may be nested recursively, for example `list<list<int>>` and `dict<string,list<int>>`. Dictionary keys must be primitive types (`int`, `float`, `string`, or `bool`); dictionary values and list items may use any supported type, including nested collections. Typed dictionaries validate every key and value, and typed lists validate every item, at declaration and reassignment.

## 3. Grammar

The compact historical EBNF below is retained for context. A more complete parser-aligned reference draft is available in [grammar-v1.22.ebnf](grammar-v1.21.ebnf). That draft still needs systematic grammar validation and conformance review. It is not yet a complete, formally validated grammar for every v1.21.0 edge case: later additions such as classes, inheritance, interfaces, object construction, member access, and the full typed-declaration grammar are described in later sections. Semantic restrictions are described below. The complete grammar remains a documented engineering task.

```ebnf
program       = { separator | statement, { separator } } ;
separator     = newline | ";" ;
block         = "{", { separator | statement, { separator } }, "}" ;

statement     = import_stmt | let_stmt | typed_let_stmt | assign_stmt | print_stmt
              | if_stmt | while_stmt | function_stmt | return_stmt
              | try_stmt | for_stmt | break_stmt | continue_stmt | expression ;

import_stmt   = "import", string ;
let_stmt      = ( "let" | "var" ), identifier, "=", expression ;
typed_let_stmt = ( "int" | "float" | "string" | "bool" ), identifier, "=", expression
              | "list", "<", ( "int" | "float" | "string" | "bool" ), ">", identifier, "=", expression
              | "dict", "<", primitive_type, ",", primitive_type, ">", identifier, "=", expression ;
primitive_type = "int" | "float" | "string" | "bool" ;
type_name = primitive_type | "list", "<", type_name, ">" | "dict", "<", primitive_type, ",", type_name, ">" ;
assign_stmt   = identifier, "=", expression ;
print_stmt    = "print", expression ;
if_stmt       = "if", expression, block, { "elif", expression, block }, [ "else", block ] ;
while_stmt    = "while", expression, block ;
for_stmt      = "for", "(", ( identifier, "in", expression
                             | ( "let" | "var" ), identifier, "=", expression,
                               ";", expression, ";", identifier, "=", expression
                             | identifier, "=", expression, ";", expression,
                               ";", identifier, "=", expression ), ")", block ;
break_stmt    = "break" ;
continue_stmt = "continue" ;
function_stmt = ("fn" | "function"), identifier, "(", [ identifier, { ",", identifier } ], ")", block ;
return_stmt   = "return", [ expression ] ;
try_stmt      = "try", block, "catch", identifier, block ;

expression    = logical_or ;
logical_or    = logical_and, { "or", logical_and } ;
logical_and   = comparison, { "and", comparison } ;
comparison    = additive, { ( "==" | "!=" | "<" | "<=" | ">" | ">=" ), additive } ;
additive      = multiplicative, { ( "+" | "-" ), multiplicative } ;
multiplicative= unary, { ( "*" | "/" | "%" ), unary } ;
unary         = ( "+" | "-" ), unary | postfix ;
postfix       = primary, { call_suffix | index_suffix } ;
call_suffix   = "(", [ expression, { ",", expression } ], ")" ;
index_suffix  = "[", expression, "]" ;
primary       = number | string | "true" | "false" | "null" | identifier
              | list | dictionary | "(", expression, ")" ;
list          = "[", [ expression, { ",", expression }, [ "," ] ], "]" ;
dictionary    = "{", [ entry, { ",", entry }, [ "," ] ], "}" ;
entry         = ( string | number | identifier ), ":", expression ;
```

A call suffix can only be applied to a named function. Chained indexing is supported. Comparisons have lower precedence than addition/subtraction; multiplication/division/remainder have higher precedence. Unary plus and minus bind more tightly than binary operators. Binary operators are evaluated left-to-right at each precedence level.

## 4. Statements

- `if` supports chained `else if` branches and a final optional `else` block.
 and scope

### Variables

`let name = expression` or `var name = expression` declares a dynamically typed variable. `int`, `float`, `string`, and `bool` declarations create type-checked variables, for example `int age = 20` or `string name = "Forever"`. `list<T>` declares a list whose items must all have primitive type `T`, such as `list<int> scores = [85, 90]`. Typed declarations require an initial value. Later assignments must keep the declared type; `float` accepts either an integer or floating-point number, while `int` rejects Boolean values. Typed-list item types are also checked when using `append`, including through a variable alias. Assigning with `name = expression` updates an existing variable and fails if the name is undefined.

Variables declared inside a function belong to that function call. A function can read and update global variables. The current implementation does not provide closures or block-local scopes for `if`, `while`, or `try` blocks.

### Conditions and loops

`if condition { ... } else { ... }` runs one branch. The `else` branch is optional. `while condition { ... }` repeats while the condition evaluates to a truthy value. `for (item in values) { ... }` iterates over a list, string, or dictionary keys. `break` exits the nearest loop and `continue` skips to its next iteration. Both are errors outside loops. `and` and `or` short-circuit and return one of their operand values; `not` returns a Boolean. Conditions currently use the host runtime's truth-value rules; Boolean expressions are recommended for portable code.

### Functions

Functions are declared with `fn`, accept positional arguments, and may return a value with `return`. A bare `return` returns null. Reaching the end of a function also returns null. Recursive calls are supported. Duplicate parameter names are rejected. Function declarations are global and do not capture local variables as closures.

### Error handling

`try { ... } catch error_name { ... }` catches Forever lexer, parser, and runtime errors raised while executing the try body. The catch variable receives the error message as a string. It does not catch arbitrary host-process exceptions outside Forever's error type.

### Modules

`import "relative/path.fr"` loads a UTF-8 Forever module relative to the importing module (or the project root for the entry program). Imports must end in `.fr` and resolve inside the project root. Each module is loaded at most once per interpreter run. Circular imports are rejected.

## 5. Operators

| Operator | Meaning |
| --- | --- |
| `+` | Addition; also concatenates compatible strings/lists according to runtime behavior |
| `-` | Subtraction |
| `*` | Multiplication |
| `/` | Division |
| `%` | Remainder |
| `==`, `!=` | Equality and inequality |
| `<`, `<=`, `>`, `>=` | Ordering comparisons |
| unary `+`, `-` | Numeric sign |

Operands must be compatible with the requested operation. Unsupported combinations and division by zero raise a runtime error. The implementation evaluates both operands of binary operators; logical `and` and `or` are not language operators in 1.0.

## 6. Standard built-in functions

| Function | Purpose |
| --- | --- |
| `type_of(value)` | Returns `number`, `string`, `boolean`, `list`, `dictionary`, or `null` |
| `length(value)` | Returns the length of a list or string, or the number of dictionary entries |
| `append(list, value)` | Adds one item to a list and returns the same list; typed lists enforce their item type |
| `pop(list)` | Removes and returns the final list item; errors on an empty list |
| `read_text(path)` | Reads a UTF-8 text file inside the project root |
| `write_text(path, content)` | Writes UTF-8 text inside the project root |
| `file_exists(path)` | Checks whether a project-contained file exists |
| `sum(values)`, `mean(values)` | Numeric list operations |
| `dot(left, right)` | Dot product of equal-length numeric lists |
| `zeros(size)` | Creates a numeric zero list (maximum size 100000) |
| `shape(value)` | Returns dimensions for a numeric vector or matrix |
| `transpose(matrix)` | Transposes a rectangular numeric matrix |
| `matmul(left, right)` | Multiplies compatible rectangular numeric matrices |
| `linear_fit(xs, ys)` | Fits a simple least-squares line |
| `predict(model, x)` | Predicts using a model returned by `linear_fit` |
| `save_model(path, model)` | Saves JSON-compatible model data inside the project |
| `load_model(path)` | Loads JSON model data from inside the project |
| `json_parse(text)` | Parses strict JSON text into Forever values; rejects malformed JSON, duplicate object keys, non-standard constants, invalid UTF-8, and unpaired Unicode surrogates, and JSON values nested deeper than 64 levels. |
| `json_stringify(value)` | Returns compact UTF-8 JSON text for a JSON-compatible value; rejects non-finite numbers and unsupported host values. |
| `agent(name, purpose, allowed_tools)` | Creates an agent descriptor |
| `task_create(agent, input)` | Creates a pending task |
| `task_update(task, status, result?)` | Moves a task through allowed status transitions |
| `agent_call(agent, tool_name, args)` | Calls an explicitly registered and allowlisted host tool |
| `agent_remember(agent, key, value)` | Stores a value in the agent's own memory |
| `agent_recall(agent, key, default?)` | Reads a stored value or returns the optional default |
| `agent_memory(agent)` | Returns a copy of the agent memory dictionary |
| `task_run(agent, task, tool_name, arguments)` | Runs one pending task through an approved host tool and records its outcome |
| `task_run_steps(agent, task, steps)` | Runs sequential approved tool steps and records each result |

Agent memory is stored on the agent value, not in hidden global state. JSON-compatible memory values can be persisted using `save_model` and `load_model`. Agent tool calls do not provide an AI model, network access, or shell access by themselves. In the current Python reference runtime, host tools are callbacks supplied by the embedding application. The host is responsible for callback permissions and side effects. Each interpreter run has a configurable host tool-call limit (default 100).

### AI data and evaluation helpers (1.1–1.7)

| Function | Purpose |
| --- | --- |
| `load_csv(path, has_header=true)` | Loads a project-contained UTF-8 CSV. With headers, returns a list of dictionaries; otherwise returns a list of row lists. CSV cell values remain strings. |
| `train_test_split(data, test_ratio=0.2, seed=42)` | Reproducibly shuffles a list and returns `{train: [...], test: [...]}`. Requires at least two rows and a ratio strictly between 0 and 1. |
| `mse(actual, predicted)` | Mean squared error for equal-length, non-empty numeric lists. |
| `accuracy(actual, predicted)` | Fraction of equal labels in equal-length, non-empty lists. |
| `precision(actual, predicted, positive_label=1)` | Binary precision for the selected positive label. |
| `recall(actual, predicted, positive_label=1)` | Binary recall for the selected positive label. |
| `f1_score(actual, predicted, positive_label=1)` | Harmonic mean of binary precision and recall. |

When precision or recall has a zero denominator, the result is `0.0`. These metrics are educational primitives. CSV loading does not infer numeric types or handle missing-value imputation; programs must preprocess values explicitly.

### Neural network helpers (1.2–1.10)

| Function | Purpose |
| --- | --- |
| `nn_create(input_size, hidden_size, output_size, seed=42, hidden_activation="tanh")` | Creates a deterministic, one-hidden-layer dense network with tanh, ReLU, or sigmoid hidden activation and linear outputs. Each layer size must be 1–512. |
| `nn_create_deep(layer_sizes, seed=42, hidden_activation="tanh")` | Creates a dense network with one or more hidden layers and a linear output layer. `layer_sizes` contains input, hidden layer(s), and output sizes; it must contain 3–10 values. |
| `nn_create_classifier(layer_sizes, seed=42, hidden_activation="tanh")` | Creates a deep classifier with at least two output classes and a softmax output layer. Training targets must be probability rows that sum to 1, usually one-hot rows. |
| `nn_classify(model, input_row)` | Returns the index of the highest-probability class for one row. |
| `nn_classify_many(model, rows)` | Returns the highest-probability class index for each row. |
| `nn_classification_evaluate(model, features, targets)` | Returns sample/class counts, accuracy, cross-entropy, confusion matrix, per-class precision/recall/F1, and macro-averaged precision/recall/F1. Targets must be probability rows that sum to 1. |
| `nn_predict(model, input_row)` | Returns the model output list for one numeric input row. |
| `nn_predict_many(model, rows)` | Returns one output list per numeric input row; an empty input list returns an empty list. Errors identify the invalid row index. |
| `nn_evaluate(model, features, targets)` | Evaluates regression predictions and returns `samples`, `outputs`, `mse`, `mae`, and `rmse`. Requires non-empty matching datasets and target width equal to the model output size. |
| `nn_train(model, features, targets, epochs=100, learning_rate=0.01)` | Returns a trained copy using full-batch gradient descent. Linear-output regression uses mean squared error; softmax classifiers use cross-entropy. Epochs must be 1–100000; learning rate must be greater than 0 and at most 1. |
| `nn_train_adam(model, features, targets, epochs=100, learning_rate=0.001, batch_size=32, seed=42, shuffle=true)` | Trains a deep network using mini-batch Adam with persistent first/second moment estimates and bias correction. Supports deep regression and softmax classification. |
| `nn_train_batches(model, features, targets, epochs=100, learning_rate=0.01, batch_size=32, seed=42, shuffle=true)` | Trains using mini-batch gradient descent. Batch size must be 1–100000; seed must be an integer; shuffle must be Boolean. A fixed seed gives reproducible batch order. Loss history records each batch update. Supports legacy regression models and deep regression/classification models. |
| `nn_train_early_stop(model, features, targets, validation_features, validation_targets, epochs=100, learning_rate=0.01, patience=10, min_delta=0.0, batch_size=32, seed=42, shuffle=true)` | Trains with mini-batches and monitors validation MSE. Stops after `patience` epochs without an improvement greater than `min_delta`, then returns the best model with training/validation histories and stopping metadata. For classifiers, validation MSE is computed over the softmax probability outputs. |

A model is a JSON-compatible dictionary with weight matrices, biases, architecture sizes, hidden activation metadata, and loss history. It can be persisted using `save_model` and `load_model`. Models created before v1.3 without hidden activation metadata use tanh when loaded. Dense neural-network models use `kind: "dense_nn"` and `model_format_version`: saving writes version 1; loading a model without a version treats it as legacy version 0; negative, non-integer, or newer unsupported versions are rejected. Deep models use `architecture`, `weights`, and `biases` fields and are trained with backpropagation across every hidden layer. Deep architectures are limited to 10 layers, 512 units per layer, and 1,000,000 weights. Legacy one-hidden-layer models retain their original format and remain loadable. Training expects rectangular, non-empty numeric feature and target matrices with matching row counts and dimensions. The original model is not modified. These are small educational regression/classification networks, not a deep-learning framework; there is no GPU, automatic differentiation, or optimizer selection.

## 7. Host API and command line

Python entry point:

```python
from forever.interpreter import run_source

run_source(
    'print "Hello"',
    output=print,
    base_dir=".",
    tools={},
    max_tool_calls=100,
)
```

- `source` is Forever source text.
- `output` is a host callback used by the `print` statement.
- `base_dir` is the project root used for imports and file APIs.
- `tools` maps names to trusted host callables.
- `max_tool_calls` must be a non-negative integer.

Command line:

```bash
python -m forever.cli program.fr
python -m forever.cli --version
```

## 8. Errors

The public error hierarchy is:

- `ForeverError`: base class.
- `LexerError`: invalid source character or string escape.
- `ParseError`: invalid syntax.
- `RuntimeError`: execution, type, lookup, file, module, or host-tool failure.

Errors include source line and column for lexer/parser failures where available. When a parser expects a token but encounters something else, the diagnostic reports both the expected token and the token found (or end of input). The CLI prints a concise error message and exits with status 1.

## 9. Security and compatibility boundaries

- File APIs and imports are intended to stay inside the configured project root. This is not an operating-system sandbox for hostile code.
- Registered host tools are trusted code and can perform side effects beyond Forever's own file restrictions.
- The update manager is a separate host-side API. It requires host approval and is not a built-in language feature.
- Forever 1.x does not include classes, object methods, asynchronous execution, logical operators, built-in network access, shell execution, GPU acceleration, automatic differentiation, or a built-in autonomous LLM agent. Host-provided tools remain explicit and permission-checked. The 1.x neural-network API includes selectable hidden activations, deep networks, batch inference, evaluation metrics, softmax classifiers, mini-batch training, early stopping, and Adam optimization.
- Future language changes should preserve this specification or introduce a documented breaking-version change.

## 10. Conformance

An implementation claiming Forever Language Specification 1.0 conformance must pass the repository test suite, the implementation-neutral fixtures in `tests/conformance/core.json`, and the examples documented in the README. The fixtures use the `forever-conformance-v1` JSON format and contain named source programs with either expected output arrays or expected error-message fragments. Tests are the executable reference for edge cases not fully expressed by this document.


### Saved neural-network model versions

`save_model(path, model)` writes dense neural-network models with `model_format_version: 1`. `load_model(path)` accepts unversioned neural-network models as legacy version 0 and marks them as version 0 in memory. Saving a version-0 model upgrades its marker to version 1 without changing its network parameters. Unknown future versions are rejected rather than interpreted. Other JSON-compatible values retain the generic save/load behaviour.


### Implementation architecture

The Python runtime separates neural-network operations into `forever/neural.py`. The interpreter exposes those operations through the existing built-in function names. This is an internal organization change; it does not change `.fr` syntax, model behaviour, or the public Python `run_source` entry point.


Agent and task runtime operations are implemented in `forever/agents.py` and are exposed through the existing `agent`, `task_create`, `task_update`, and `agent_call` built-ins. The host-tool allowlist and per-run tool-call limit remain enforced by the runtime.


### Persistent update receipts

Hosts may persist the JSON-compatible value returned by `UpdateManager.export_receipt(receipt)` and restore it with `restore_receipt(data)` after restarting. A restored receipt can only roll back a file whose current digest still matches the recorded applied digest. Receipt storage and explicit approval remain host responsibilities; Forever does not execute proposed code during the update workflow.


### Agent memory

`agent_remember(agent, key, value)` stores a value under a non-empty string key on the agent definition and returns the value. `agent_recall(agent, key, default)` returns a stored value or the optional default (otherwise null). `agent_memory(agent)` returns a copy of the agent's memory dictionary. Each agent has independent memory. JSON-compatible memory values can be persisted by saving and loading the agent object with the generic persistence functions.


### Agent task execution

`task_run(agent, task, tool_name, arguments)` requires a pending task owned by the supplied agent. It transitions the task to running, invokes the existing permission-checked `agent_call` path, and records the result and completed status. If the host tool fails or permission checks reject the call, the task is marked failed with an error result and the runtime error is re-raised. The tool must be explicitly allowed by the agent and registered by the host.


### Multi-step agent workflows

`task_run_steps(agent, task, steps)` requires a pending task owned by the agent and a non-empty list of step dictionaries. Each step contains exactly `tool` (string) and `args` (list). Steps execute sequentially through the permission-checked host tool call path. The task records each completed step; on a failure it records the failed step and error, marks the task failed, and re-raises the runtime error. Later steps are not run.


### Passing results between workflow steps

An argument exactly shaped as `{"result_of": N}` is replaced by the output of the earlier step at zero-based index `N`. References must point to an earlier step; self and forward references are invalid. Other argument values are passed unchanged. Forever copies referenced results before passing them to the next host tool.

## 11. Independent implementation and bootstrap

Forever is a language, not a Python dialect. The syntax, values, operators, grammar, scope rules, error behaviour, module rules, and standard built-in contracts in this document define the language independently of the current implementation language.

The current 1.17.0 reference interpreter is implemented in Python. Therefore, the current distribution still requires Python and is not yet a standalone native or self-hosted toolchain. The Python implementation is currently the executable reference, not a permanent language requirement.

A future independent implementation must:
- implement this specification without embedding or invoking the Python interpreter;
- pass the same implementation-neutral conformance fixtures and regression tests;
- preserve `.fr` source compatibility and documented model/file formats;
- provide a native executable and documented build process;
- keep host capabilities such as file access and tools behind explicit runtime interfaces;
- define a reproducible bootstrap chain before claiming self-hosting.

Forever may only be called **self-hosting** after a Forever-written compiler can compile itself and the resulting compiler can reproduce a verified build. Until then, self-hosting describes a goal, not a current capability.

## 12. Conditional shorthand (1.17.1)

The `elif` keyword introduces another condition in an existing `if` chain. It is equivalent to a nested `else if` and may be followed by another `elif` or a final `else` block. Existing `else if` programs remain supported.

```forever
let score = 82
if (score >= 90) {
    print("A")
} elif (score >= 80) {
    print("B")
} elif (score >= 70) {
    print("C")
} else {
    print("Try again")
}
```


## 13. Classes and objects (1.18.0)

A class declaration has a name and a brace-delimited body containing method declarations. Methods use the existing `fn` parameter syntax. A class may define `init` as its constructor. Instances are created with `new ClassName(arguments)`. The constructor receives the supplied arguments and assigns instance fields through `this.field = value`. Methods access fields through `this.field` and may return values. Each instance has independent fields. A class without `init` accepts no constructor arguments. Inheritance, static members, access modifiers, and property deletion are not part of this release.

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


## 14. Single inheritance (1.19.0)

A class may declare one parent using `class Child extends Parent`. The parent must already be declared. A child inherits parent methods and its constructor when no child method named `init` is declared. A child method with the same name overrides the inherited method. Each instance retains its own fields. Multiple inheritance is not supported. An overriding method may call `+"`super.method()`"+` to invoke the nearest inherited implementation. The lookup starts at the parent of the class that declared the currently executing method, including when that method was itself inherited.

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


## 15. Parent method calls (1.20.0)

Inside a class method, `super.method(arguments)` invokes the nearest inherited implementation of `method`. Lookup begins at the parent of the class that declared the currently executing method. The same instance is used as `this` in the parent method. If no inherited implementation exists, a runtime error is raised. `super` is only meaningful as the receiver of a method call.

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


## 16. Interfaces (1.21.0)

An interface declares method signatures without method bodies. A signature uses `fn name(parameters)` and ends at the line break. A class may implement one or more previously declared interfaces using `class Name implements First, Second`. A class may combine inheritance and interfaces with `class Name extends Parent implements First`. Each required method must exist on the class or one of its parents and must have the same number of parameters. Parameter names do not need to match. Interface declarations and class declarations share a type-name namespace. Interfaces cannot be instantiated and do not provide method implementations.

```forever
interface Printable {
    fn render()
}
interface Named {
    fn name()
}
class Report implements Printable, Named {
    fn render() { return "ready" }
    fn name() { return "annual" }
}
let report = new Report()
print(report.render())
```
