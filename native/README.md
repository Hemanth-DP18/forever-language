# Native Forever runtime prototype

This directory contains a standalone C11 runtime prototype. It is intentionally a tested subset of Forever 1.x and does not yet claim full language conformance.

Current supported subset:
- UTF-8 source files with comments, newlines and semicolon separators;
- numeric, string, Boolean, null, list and dictionary values;
- recursive typed collection declarations such as `list<list<int>>` and `dict<string,list<int>>`; native typed dictionaries currently require string keys;
- variables, declaration and reassignment;
- arithmetic, numeric comparisons, string concatenation and equality;
- `print`, `if/else`, `while`, and `for (item in iterable)` over lists, UTF-8 strings (Unicode characters), and dictionaries (keys in insertion order); `break` and `continue` target the nearest active loop. C-style three-part `for (let i = 0; condition; i = i + 1)` loops with `let` or `var` initializers;
- `match value { case literal { ... } default { ... } }` with primitive literal cases, first-match selection, one optional default, and no fallthrough;
- named functions, positional parameters, return values, local variables and recursion;
- list literals, nested list values, printing and integer indexing;
- UTF-8 string indexing by Unicode character position, including negative indexes, with rejection of overlong encodings, surrogate code points, truncated sequences and values above U+10FFFF;
- dictionary literals with string keys, nested dictionaries, keyed indexing, and `dict()`, `dict_set`, `dict_get`, `dict_has` and `dict_keys`;
- project-contained `read_text`, `write_text` and `file_exists` operations;
- `try/catch` runtime and parser error handling;
- `load_csv(path, has_header=true)` with quoted fields, escaped quotes, optional headers, and row-width validation;
- `mse`, `accuracy`, `precision`, `recall` and `f1_score` evaluation metrics, including custom positive labels;
- `json_parse(text)` and `json_stringify(value)` for strict JSON parsing and encoding of nested native values, including escaped strings, UTF-8 validation, duplicate-key rejection, and a 64-level nesting limit;
- `save_model(path, value)` and `load_model(path)` for project-contained JSON model persistence;
- `nn_predict(model, input)` and `nn_predict_many(model, rows)` for native inference with persisted `dense_nn` models, including tanh, ReLU and sigmoid hidden activations and linear or softmax outputs; `nn_classify` and `nn_classify_many` for softmax class-index predictions; `nn_evaluate(model, features, targets)` for regression sample/output counts and MSE, MAE and RMSE; `nn_classification_evaluate(model, features, targets)` for softmax classification accuracy, cross-entropy, confusion matrix, per-class precision/recall/F1 and macro averages; `nn_train(model, features, targets, epochs, learning_rate)` for deterministic full-batch gradient descent on one-hidden-layer dense networks with tanh, ReLU or sigmoid hidden activation and linear outputs; it returns a copied model with updated weights, biases and loss history, leaving the input model unchanged; smoke tests cover probability output, normalized softmax results, batch class predictions, regression and classification evaluation metrics, invalid target dimensions, and legacy version-0 model loading;
- `type_of`, `sum`, `mean`, `dot`, `zeros`, `shape`, `transpose`, `matmul`, `linear_fit` and `predict` numeric/model built-ins;
- a native command-line executable that runs supported `.fr` files without Python; a tracing object heap for strings, lists and dictionaries, with threshold-triggered mark-and-sweep collection after complete outermost statements and between top-level loop iterations. The collector traces variables, the active return value, and explicitly rooted active control-flow conditions, recursively follows nested collection values, and conservatively skips a collection cycle if its graph exceeds the marking-depth guard. Collection is deferred while a function call is active or when the temporary-root stack is full. Non-object runtime allocations remain in a tracked process-lifetime arena and are released at shutdown.

Not yet supported: multi-hidden-layer native training, softmax classifier training, mini-batch/Adam optimizers, agent APIs, and the host embedding API. Native imports are currently limited to local `.fr` modules under the project root. Unsupported syntax returns an error instead of being silently ignored.

For dictionaries marked with `kind: "dense_nn"`, native `save_model` writes `model_format_version: 1`. `load_model` treats a missing version as legacy version 0 and rejects invalid or newer unsupported versions. The native runtime supports `nn_predict(model, input)` for validated dense-network inference. It checks model version, architecture, activation names, parameter shapes, finite numeric values and input dimensions. Native `nn_train` currently supports one hidden layer, full-batch gradient descent, and linear outputs. Multi-hidden-layer training, softmax classifier training, mini-batch/Adam optimizers and early stopping are not yet implemented natively.


The native tracing heap is deliberately conservative: collection runs only at safe statement boundaries, never in the middle of expression evaluation or a function call. This avoids reclaiming values temporarily held in C locals. Long-running loop bodies and a single large expression can therefore retain temporary objects until the enclosing outermost statement completes. The collector is an initial runtime foundation, not a compacting collector or a substitute for a future explicit rooting API for embedders.

Build and run:

```sh
cc -std=c11 -Wall -Wextra -Werror -O2 native/forever.c -lm -o forever-native
./forever-native examples/native_smoke.fr
```

The Python interpreter remains the complete reference implementation for now. Selected shared core cases are checked by `python tests/native_conformance.py ./build/forever-native` in CI. The selection is explicit: unsupported fixtures are not silently treated as passing. Native support will expand in small tested increments against `tests/conformance/core.json`. Do not use this prototype as a replacement for the full runtime yet.


## Memory verification (v1.38)

The native runtime uses a tracing mark-and-sweep heap for managed strings, lists and dictionaries, plus a tracked process-lifetime arena for other runtime allocations. At process shutdown the managed heap and allocation arena are explicitly destroyed. CI now builds a second native binary with AddressSanitizer and UndefinedBehaviorSanitizer, enables leak detection, and runs both the native smoke suite and the expanded allocation/GC conformance stress cases. This is evidence for the exercised paths, not a proof that all possible programs are leak-free. The collector remains non-moving and conservative at documented safe points; non-managed allocations are retained until process shutdown.
