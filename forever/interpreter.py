"""Tree-walking interpreter for Forever v0.7."""
import csv
import copy
import json
import math
import random
from pathlib import Path
from .errors import ForeverError, RuntimeError as ForeverRuntimeError

class _ReturnSignal(Exception):
    def __init__(self, value):
        self.value = value

class Interpreter:
    def __init__(self, output=print, project_root=None, tools=None, max_tool_calls=100):
        self.variables = {}
        self.scopes = []
        self.functions = {}
        self.output = output
        self.project_root = Path(project_root or Path.cwd()).resolve()
        self.module_stack = []
        self.imported_modules = set()
        self.loading_modules = set()
        self.tools = dict(tools or {})
        if any(not isinstance(name, str) or not callable(tool) for name, tool in self.tools.items()):
            raise ValueError('tools must map string names to callable host tools')
        if not isinstance(max_tool_calls, int) or isinstance(max_tool_calls, bool) or max_tool_calls < 0:
            raise ValueError('max_tool_calls must be a non-negative integer')
        self.max_tool_calls = max_tool_calls
        self.tool_call_count = 0

    def run(self, statements):
        for statement in statements:
            self.execute(statement)

    def _safe_path(self, relative_path):
        if not isinstance(relative_path, str) or not relative_path:
            raise ForeverRuntimeError("File path must be a non-empty string")
        requested = (self.project_root / relative_path).resolve()
        if not requested.is_relative_to(self.project_root):
            raise ForeverRuntimeError("File access must stay inside the project directory")
        return requested

    def _read_text(self, relative_path):
        path = self._safe_path(relative_path)
        try:
            if not path.is_file():
                raise ForeverRuntimeError(f"File not found: {relative_path}")
            return path.read_text(encoding="utf-8")
        except OSError as exc:
            raise ForeverRuntimeError(f"Cannot read file {relative_path!r}: {exc}") from exc

    def _write_text(self, relative_path, content):
        if not isinstance(content, str):
            raise ForeverRuntimeError("write_text content must be a string")
        path = self._safe_path(relative_path)
        try:
            if not path.parent.is_dir():
                raise ForeverRuntimeError(f"Parent directory does not exist: {path.parent.name}")
            path.write_text(content, encoding="utf-8")
            return None
        except OSError as exc:
            raise ForeverRuntimeError(f"Cannot write file {relative_path!r}: {exc}") from exc

    def _import_module(self, relative_path):
        base = self.module_stack[-1].parent if self.module_stack else self.project_root
        requested = (base / relative_path).resolve()
        if requested.suffix != ".fr":
            raise ForeverRuntimeError("Imported modules must use the .fr extension")
        if not requested.is_relative_to(self.project_root):
            raise ForeverRuntimeError("Module imports must stay inside the project directory")
        if requested in self.imported_modules:
            return
        if requested in self.loading_modules:
            raise ForeverRuntimeError(f"Circular module import: {requested.name}")
        if not requested.is_file():
            raise ForeverRuntimeError(f"Module not found: {relative_path}")
        try:
            source = requested.read_text(encoding="utf-8")
        except OSError as exc:
            raise ForeverRuntimeError(f"Cannot read module {relative_path!r}: {exc}") from exc

        from .lexer import Lexer
        from .parser import Parser
        self.loading_modules.add(requested)
        self.module_stack.append(requested)
        caller_scopes = self.scopes
        self.scopes = []
        try:
            statements = Parser(Lexer(source).tokenize()).parse()
            self.run(statements)
            self.imported_modules.add(requested)
        finally:
            self.scopes = caller_scopes
            self.module_stack.pop()
            self.loading_modules.remove(requested)

    def _get_variable(self, name):
        for scope in reversed(self.scopes):
            if name in scope:
                return scope[name]
        if name in self.variables:
            return self.variables[name]
        raise ForeverRuntimeError(f"Undefined variable: {name}")

    def _set_variable(self, name, value, declare=False):
        if declare and self.scopes:
            self.scopes[-1][name] = value
            return
        if not declare:
            for scope in reversed(self.scopes):
                if name in scope:
                    scope[name] = value
                    return
            if name not in self.variables:
                raise ForeverRuntimeError(f"Cannot assign to undefined variable: {name}")
        self.variables[name] = value

    def execute(self, statement):
        kind = statement[0]
        if kind == "import":
            self._import_module(statement[1])
        elif kind == "function":
            self.functions[statement[1]] = (statement[2], statement[3])
        elif kind == "try":
            try:
                self.run(statement[1])
            except ForeverError as exc:
                self._set_variable(statement[2], str(exc), declare=True)
                self.run(statement[3])
        elif kind == "return":
            if not self.scopes:
                raise ForeverRuntimeError("'return' can only be used inside a function")
            raise _ReturnSignal(self.evaluate(statement[1]))
        elif kind == "let":
            self._set_variable(statement[1], self.evaluate(statement[2]), declare=True)
        elif kind == "assign":
            self._set_variable(statement[1], self.evaluate(statement[2]))
        elif kind == "print":
            self.output(self.evaluate(statement[1]))
        elif kind == "expr":
            self.evaluate(statement[1])
        elif kind == "if":
            condition = self.evaluate(statement[1])
            body = statement[2] if condition else statement[3]
            if body is not None:
                self.run(body)
        elif kind == "while":
            while self.evaluate(statement[1]):
                self.run(statement[2])

    @staticmethod
    def _number(value, label="value"):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ForeverRuntimeError(f"{label} must be a number")
        if isinstance(value, float) and not math.isfinite(value):
            raise ForeverRuntimeError(f"{label} must be finite")
        return value

    def _numeric_list(self, value, label="vector"):
        if not isinstance(value, list):
            raise ForeverRuntimeError(f"{label} must be a list")
        return [self._number(item, f"{label} item") for item in value]

    def _matrix(self, value, label="matrix"):
        if not isinstance(value, list):
            raise ForeverRuntimeError(f"{label} must be a list of lists")
        if not value:
            return [], 0
        if not all(isinstance(row, list) for row in value):
            raise ForeverRuntimeError(f"{label} must be a list of lists")
        width = len(value[0])
        if any(len(row) != width for row in value):
            raise ForeverRuntimeError(f"{label} rows must have equal lengths")
        rows = [self._numeric_list(row, label) for row in value]
        return rows, width

    def _load_csv(self, relative_path, has_header=True):
        if not isinstance(has_header, bool):
            raise ForeverRuntimeError("load_csv has_header must be a Boolean")
        path = self._safe_path(relative_path)
        try:
            if not path.is_file():
                raise ForeverRuntimeError(f"File not found: {relative_path}")
            with path.open("r", encoding="utf-8", newline="") as stream:
                rows = list(csv.reader(stream))
        except (OSError, UnicodeError, csv.Error) as exc:
            raise ForeverRuntimeError(f"Cannot read CSV {relative_path!r}: {exc}") from exc
        if not rows:
            return []
        if has_header:
            headers = rows[0]
            if not headers or any(not name for name in headers):
                raise ForeverRuntimeError("CSV headers must be non-empty")
            if len(headers) != len(set(headers)):
                raise ForeverRuntimeError("CSV headers must be unique")
            if any(len(row) != len(headers) for row in rows[1:]):
                raise ForeverRuntimeError("CSV rows must match the header width")
            return [dict(zip(headers, row)) for row in rows[1:]]
        width = len(rows[0])
        if any(len(row) != width for row in rows):
            raise ForeverRuntimeError("CSV rows must have equal lengths")
        return rows

    def _train_test_split(self, data, test_ratio=0.2, seed=42):
        if not isinstance(data, list) or len(data) < 2:
            raise ForeverRuntimeError("train_test_split needs a list with at least two rows")
        ratio = self._number(test_ratio, "test ratio")
        if not 0 < ratio < 1:
            raise ForeverRuntimeError("test ratio must be between 0 and 1")
        if not isinstance(seed, int) or isinstance(seed, bool):
            raise ForeverRuntimeError("train_test_split seed must be an integer")
        indices = list(range(len(data)))
        random.Random(seed).shuffle(indices)
        test_size = min(len(data) - 1, max(1, int(round(len(data) * ratio))))
        test_indices = set(indices[:test_size])
        return {"train": [row for i, row in enumerate(data) if i not in test_indices],
                "test": [row for i, row in enumerate(data) if i in test_indices]}

    def _nn_deep_validate(self, model):
        if not isinstance(model, dict) or model.get("kind") != "dense_nn" or "architecture" not in model:
            raise ForeverRuntimeError("expected a deep model returned by nn_create_deep")
        sizes = model["architecture"]
        if not isinstance(sizes, list) or not 3 <= len(sizes) <= 10:
            raise ForeverRuntimeError("deep network architecture must contain 3 to 10 layers")
        if any(not isinstance(size, int) or isinstance(size, bool) or not 1 <= size <= 512 for size in sizes):
            raise ForeverRuntimeError("deep network layer sizes must be integers from 1 to 512")
        if sum(sizes[i] * sizes[i + 1] for i in range(len(sizes) - 1)) > 1000000:
            raise ForeverRuntimeError("deep network has too many parameters (maximum 1000000 weights)")
        activation = model.get("hidden_activation", "tanh")
        if activation not in ("tanh", "relu", "sigmoid"):
            raise ForeverRuntimeError("neural network model has an unsupported hidden activation")
        output_activation = model.get("output_activation", "linear")
        if output_activation not in ("linear", "softmax"):
            raise ForeverRuntimeError("neural network model has an unsupported output activation")
        weights, biases = model.get("weights"), model.get("biases")
        if not isinstance(weights, list) or not isinstance(biases, list) or len(weights) != len(sizes) - 1 or len(biases) != len(weights):
            raise ForeverRuntimeError("deep network parameter layer count is invalid")
        checked_weights, checked_biases = [], []
        for layer, (matrix, bias) in enumerate(zip(weights, biases)):
            rows, width = self._matrix(matrix, "deep network weights")
            if len(rows) != sizes[layer + 1] or width != sizes[layer]:
                raise ForeverRuntimeError("deep network weight shape is invalid")
            vector = self._numeric_list(bias, "deep network bias")
            if len(vector) != sizes[layer + 1]:
                raise ForeverRuntimeError("deep network bias shape is invalid")
            checked_weights.append(rows)
            checked_biases.append(vector)
        return sizes, checked_weights, checked_biases

    def _nn_create_deep(self, layer_sizes, seed=42, hidden_activation="tanh"):
        if not isinstance(layer_sizes, list) or not 3 <= len(layer_sizes) <= 10:
            raise ForeverRuntimeError("nn_create_deep expects 3 to 10 layer sizes")
        if any(not isinstance(size, int) or isinstance(size, bool) or not 1 <= size <= 512 for size in layer_sizes):
            raise ForeverRuntimeError("deep network layer sizes must be integers from 1 to 512")
        if sum(layer_sizes[i] * layer_sizes[i + 1] for i in range(len(layer_sizes) - 1)) > 1000000:
            raise ForeverRuntimeError("deep network has too many parameters (maximum 1000000 weights)")
        if not isinstance(seed, int) or isinstance(seed, bool):
            raise ForeverRuntimeError("neural network seed must be an integer")
        if hidden_activation not in ("tanh", "relu", "sigmoid"):
            raise ForeverRuntimeError("hidden activation must be tanh, relu, or sigmoid")
        rng = random.Random(seed)
        weights, biases = [], []
        for index in range(len(layer_sizes) - 1):
            fan_in, fan_out = layer_sizes[index], layer_sizes[index + 1]
            scale = math.sqrt(6 / (fan_in + fan_out))
            weights.append([[rng.uniform(-scale, scale) for _ in range(fan_in)] for _ in range(fan_out)])
            biases.append([0.0 for _ in range(fan_out)])
        return {"kind": "dense_nn", "architecture": list(layer_sizes),
                "input_size": layer_sizes[0], "hidden_size": layer_sizes[1],
                "output_size": layer_sizes[-1], "hidden_activation": hidden_activation,
                "output_activation": "linear",
                "weights": weights, "biases": biases, "loss_history": []}

    def _nn_create_classifier(self, layer_sizes, seed=42, hidden_activation="tanh"):
        if not isinstance(layer_sizes, list) or len(layer_sizes) < 3 or layer_sizes[-1] < 2:
            raise ForeverRuntimeError("nn_create_classifier requires at least 2 output classes")
        model = self._nn_create_deep(layer_sizes, seed, hidden_activation)
        model["output_activation"] = "softmax"
        return model

    def _nn_classify(self, model, sample):
        if not isinstance(model, dict) or model.get("output_activation") != "softmax":
            raise ForeverRuntimeError("nn_classify expects a classifier returned by nn_create_classifier")
        _, probabilities = self._nn_deep_forward(model, sample)
        return max(range(len(probabilities)), key=lambda index: probabilities[index])

    def _nn_classify_many(self, model, samples):
        if not isinstance(model, dict) or model.get("output_activation") != "softmax":
            raise ForeverRuntimeError("nn_classify_many expects a classifier returned by nn_create_classifier")
        predictions = self._nn_predict_many(model, samples)
        return [max(range(len(row)), key=lambda index: row[index]) for row in predictions]

    def _nn_classification_evaluate(self, model, features, targets):
        if not isinstance(model, dict) or model.get("output_activation") != "softmax":
            raise ForeverRuntimeError("nn_classification_evaluate expects a classifier")
        sizes, _, _ = self._nn_deep_validate(model)
        if not isinstance(features, list) or not features:
            raise ForeverRuntimeError("nn_classification_evaluate needs a non-empty dataset")
        if not isinstance(targets, list) or len(targets) != len(features):
            raise ForeverRuntimeError("classification features and targets must have matching row counts")
        target_rows, target_width = self._matrix(targets, "classification targets")
        if target_width != sizes[-1]:
            raise ForeverRuntimeError("classification target dimensions do not match the classifier")
        for row_index, row in enumerate(target_rows):
            if any(value < 0 or value > 1 for value in row) or abs(sum(row) - 1.0) > 1e-6:
                raise ForeverRuntimeError(
                    f"classification target row {row_index} must contain probabilities that sum to 1"
                )
        probability_rows = self._nn_predict_many(model, features)
        classes = sizes[-1]
        confusion = [[0 for _ in range(classes)] for _ in range(classes)]
        cross_entropy = 0.0
        correct = 0
        for expected, probabilities in zip(target_rows, probability_rows):
            actual_class = max(range(classes), key=lambda index: expected[index])
            predicted_class = max(range(classes), key=lambda index: probabilities[index])
            confusion[actual_class][predicted_class] += 1
            correct += actual_class == predicted_class
            cross_entropy -= sum(
                target * math.log(max(probability, 1e-15))
                for target, probability in zip(expected, probabilities)
            )
        precisions, recalls, f1_scores = [], [], []
        for class_index in range(classes):
            true_positive = confusion[class_index][class_index]
            false_positive = sum(confusion[row][class_index] for row in range(classes) if row != class_index)
            false_negative = sum(confusion[class_index][column] for column in range(classes) if column != class_index)
            precision = true_positive / (true_positive + false_positive) if true_positive + false_positive else 0.0
            recall = true_positive / (true_positive + false_negative) if true_positive + false_negative else 0.0
            f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
            precisions.append(precision)
            recalls.append(recall)
            f1_scores.append(f1)
        return {
            "samples": len(target_rows),
            "classes": classes,
            "accuracy": correct / len(target_rows),
            "cross_entropy": cross_entropy / len(target_rows),
            "confusion_matrix": confusion,
            "precision_per_class": precisions,
            "recall_per_class": recalls,
            "f1_per_class": f1_scores,
            "macro_precision": sum(precisions) / classes,
            "macro_recall": sum(recalls) / classes,
            "macro_f1": sum(f1_scores) / classes,
        }

    def _nn_deep_forward(self, model, sample, cache=False):
        sizes, weights, biases = self._nn_deep_validate(model)
        values = self._numeric_list(sample, "neural network input")
        if len(values) != sizes[0]:
            raise ForeverRuntimeError("neural network input has the wrong size")
        activations = [values]
        activation_name = model.get("hidden_activation", "tanh")
        for layer, (matrix, bias) in enumerate(zip(weights, biases)):
            raw = [sum(w * x for w, x in zip(row, activations[-1])) + b
                   for row, b in zip(matrix, bias)]
            if layer == len(weights) - 1:
                if model.get("output_activation", "linear") == "softmax":
                    peak = max(raw)
                    exponentials = [math.exp(value - peak) for value in raw]
                    total = sum(exponentials)
                    current = [value / total for value in exponentials]
                else:
                    current = raw
            else:
                current = [self._nn_activation(value, activation_name) for value in raw]
            activations.append(current)
        return (activations[-1], activations) if cache else (None, activations[-1])

    def _nn_deep_train(self, model, features, targets, epochs, learning_rate):
        sizes, weights, biases = self._nn_deep_validate(model)
        if not isinstance(features, list) or not features:
            raise ForeverRuntimeError("nn_train features must be a non-empty list of rows")
        if not isinstance(targets, list) or len(targets) != len(features):
            raise ForeverRuntimeError("nn_train targets must match the feature row count")
        if not isinstance(epochs, int) or isinstance(epochs, bool) or not 1 <= epochs <= 100000:
            raise ForeverRuntimeError("nn_train epochs must be an integer from 1 to 100000")
        rate = self._number(learning_rate, "learning rate")
        if not 0 < rate <= 1:
            raise ForeverRuntimeError("nn_train learning rate must be greater than 0 and at most 1")
        x_rows, x_width = self._matrix(features, "training features")
        y_rows, y_width = self._matrix(targets, "training targets")
        if x_width != sizes[0] or y_width != sizes[-1]:
            raise ForeverRuntimeError("training data dimensions do not match the neural network")
        if len(x_rows) != len(y_rows):
            raise ForeverRuntimeError("training feature and target rows must match")
        is_classifier = model.get("output_activation", "linear") == "softmax"
        if is_classifier:
            for row_index, row in enumerate(y_rows):
                if any(value < 0 or value > 1 for value in row) or abs(sum(row) - 1.0) > 1e-6:
                    raise ForeverRuntimeError(
                        f"classification target row {row_index} must contain probabilities that sum to 1"
                    )
        trained = dict(model)
        trained["weights"] = [[row[:] for row in matrix] for matrix in weights]
        trained["biases"] = [row[:] for row in biases]
        history = list(model.get("loss_history", []))
        count, outputs = len(x_rows), sizes[-1]
        activation_name = model.get("hidden_activation", "tanh")
        for _ in range(epochs):
            grad_w = [[[0.0 for _ in range(sizes[layer])] for _ in range(sizes[layer + 1])]
                      for layer in range(len(sizes) - 1)]
            grad_b = [[0.0 for _ in range(sizes[layer + 1])] for layer in range(len(sizes) - 1)]
            loss = 0.0
            for sample, expected in zip(x_rows, y_rows):
                _, acts = self._nn_deep_forward(trained, sample, cache=True)
                if is_classifier:
                    delta = [(predicted - actual) / count
                             for predicted, actual in zip(acts[-1], expected)]
                    loss -= sum(actual * math.log(max(predicted, 1e-15))
                                for predicted, actual in zip(acts[-1], expected)) / count
                else:
                    delta = [2 * (predicted - actual) / (count * outputs)
                             for predicted, actual in zip(acts[-1], expected)]
                    loss += sum((predicted - actual) ** 2
                                for predicted, actual in zip(acts[-1], expected)) / (count * outputs)
                deltas = [None] * (len(sizes) - 1)
                deltas[-1] = delta
                for layer in range(len(sizes) - 3, -1, -1):
                    next_delta = deltas[layer + 1]
                    next_weights = trained["weights"][layer + 1]
                    hidden = acts[layer + 1]
                    deltas[layer] = [
                        sum(next_weights[out][unit] * next_delta[out] for out in range(sizes[layer + 2])) *
                        self._nn_activation_derivative(hidden[unit], activation_name)
                        for unit in range(sizes[layer + 1])]
                for layer, layer_delta in enumerate(deltas):
                    for unit, value in enumerate(layer_delta):
                        grad_b[layer][unit] += value
                        for prev, activation_value in enumerate(acts[layer]):
                            grad_w[layer][unit][prev] += value * activation_value
            history.append(loss)
            for layer in range(len(sizes) - 1):
                for unit in range(sizes[layer + 1]):
                    trained["biases"][layer][unit] -= rate * grad_b[layer][unit]
                    for prev in range(sizes[layer]):
                        trained["weights"][layer][unit][prev] -= rate * grad_w[layer][unit][prev]
        trained["loss_history"] = history
        return trained

    def _nn_train_adam(self, model, features, targets, epochs=100, learning_rate=0.001,
                       batch_size=32, seed=42, shuffle=True):
        sizes, weights, biases = self._nn_deep_validate(model)
        if not isinstance(features, list) or not features:
            raise ForeverRuntimeError("nn_train_adam features must be a non-empty list of rows")
        if not isinstance(targets, list) or len(targets) != len(features):
            raise ForeverRuntimeError("nn_train_adam targets must match the feature row count")
        if not isinstance(epochs, int) or isinstance(epochs, bool) or not 1 <= epochs <= 100000:
            raise ForeverRuntimeError("nn_train_adam epochs must be an integer from 1 to 100000")
        rate = self._number(learning_rate, "learning rate")
        if not 0 < rate <= 1:
            raise ForeverRuntimeError("nn_train_adam learning rate must be greater than 0 and at most 1")
        if not isinstance(batch_size, int) or isinstance(batch_size, bool) or not 1 <= batch_size <= 100000:
            raise ForeverRuntimeError("nn_train_adam batch_size must be an integer from 1 to 100000")
        if not isinstance(seed, int) or isinstance(seed, bool):
            raise ForeverRuntimeError("nn_train_adam seed must be an integer")
        if not isinstance(shuffle, bool):
            raise ForeverRuntimeError("nn_train_adam shuffle must be a Boolean")
        x_rows, x_width = self._matrix(features, "training features")
        y_rows, y_width = self._matrix(targets, "training targets")
        if x_width != sizes[0] or y_width != sizes[-1]:
            raise ForeverRuntimeError("training data dimensions do not match the neural network")
        if len(x_rows) != len(y_rows):
            raise ForeverRuntimeError("training feature and target rows must match")
        classifier = model.get("output_activation", "linear") == "softmax"
        if classifier:
            for row_index, row in enumerate(y_rows):
                if any(value < 0 or value > 1 for value in row) or abs(sum(row) - 1.0) > 1e-6:
                    raise ForeverRuntimeError(
                        f"classification target row {row_index} must contain probabilities that sum to 1")
        trained = dict(model)
        trained["weights"] = [[row[:] for row in matrix] for matrix in weights]
        trained["biases"] = [row[:] for row in biases]
        first_w = [[[0.0 for _ in row] for row in matrix] for matrix in weights]
        second_w = [[[0.0 for _ in row] for row in matrix] for matrix in weights]
        first_b = [[0.0 for _ in row] for row in biases]
        second_b = [[0.0 for _ in row] for row in biases]
        beta1, beta2, epsilon = 0.9, 0.999, 1e-8
        step = 0
        history = list(model.get("loss_history", []))
        rng = random.Random(seed)
        indexes = list(range(len(x_rows)))
        activation_name = model.get("hidden_activation", "tanh")
        for _ in range(epochs):
            if shuffle:
                rng.shuffle(indexes)
            else:
                indexes = list(range(len(x_rows)))
            epoch_loss = 0.0
            for start in range(0, len(indexes), batch_size):
                batch = indexes[start:start + batch_size]
                count = len(batch)
                grad_w = [[[0.0 for _ in range(sizes[layer])] for _ in range(sizes[layer + 1])]
                          for layer in range(len(sizes) - 1)]
                grad_b = [[0.0 for _ in range(sizes[layer + 1])] for layer in range(len(sizes) - 1)]
                for sample_index in batch:
                    _, acts = self._nn_deep_forward(trained, x_rows[sample_index], cache=True)
                    expected = y_rows[sample_index]
                    if classifier:
                        delta = [predicted - actual for predicted, actual in zip(acts[-1], expected)]
                        epoch_loss -= sum(actual * math.log(max(predicted, 1e-15))
                                          for predicted, actual in zip(acts[-1], expected)) / len(x_rows)
                    else:
                        delta = [2 * (predicted - actual) / sizes[-1]
                                 for predicted, actual in zip(acts[-1], expected)]
                        epoch_loss += sum((predicted - actual) ** 2
                                          for predicted, actual in zip(acts[-1], expected)) / (len(x_rows) * sizes[-1])
                    deltas = [None] * (len(sizes) - 1)
                    deltas[-1] = delta
                    for layer in range(len(sizes) - 3, -1, -1):
                        next_delta = deltas[layer + 1]
                        next_weights = trained["weights"][layer + 1]
                        hidden = acts[layer + 1]
                        deltas[layer] = [
                            sum(next_weights[out][unit] * next_delta[out] for out in range(sizes[layer + 2])) *
                            self._nn_activation_derivative(hidden[unit], activation_name)
                            for unit in range(sizes[layer + 1])]
                    for layer, layer_delta in enumerate(deltas):
                        for unit, value in enumerate(layer_delta):
                            grad_b[layer][unit] += value / count
                            for prev, activation_value in enumerate(acts[layer]):
                                grad_w[layer][unit][prev] += value * activation_value / count
                step += 1
                correction1 = 1.0 - beta1 ** step
                correction2 = 1.0 - beta2 ** step
                for layer in range(len(sizes) - 1):
                    for unit in range(sizes[layer + 1]):
                        gradient = grad_b[layer][unit]
                        first_b[layer][unit] = beta1 * first_b[layer][unit] + (1 - beta1) * gradient
                        second_b[layer][unit] = beta2 * second_b[layer][unit] + (1 - beta2) * gradient * gradient
                        trained["biases"][layer][unit] -= (rate * (first_b[layer][unit] / correction1) /
                                                          (math.sqrt(second_b[layer][unit] / correction2) + epsilon))
                        for prev in range(sizes[layer]):
                            gradient = grad_w[layer][unit][prev]
                            first_w[layer][unit][prev] = beta1 * first_w[layer][unit][prev] + (1 - beta1) * gradient
                            second_w[layer][unit][prev] = beta2 * second_w[layer][unit][prev] + (1 - beta2) * gradient * gradient
                            trained["weights"][layer][unit][prev] -= (rate * (first_w[layer][unit][prev] / correction1) /
                                                                      (math.sqrt(second_w[layer][unit][prev] / correction2) + epsilon))
            history.append(epoch_loss)
        trained["loss_history"] = history
        trained["optimizer"] = "adam"
        return trained
    def _nn_validate_model(self, model):
        if not isinstance(model, dict) or model.get("kind") != "dense_nn":
            raise ForeverRuntimeError("expected a model returned by nn_create")
        for key in ("input_size", "hidden_size", "output_size"):
            value = model.get(key)
            if not isinstance(value, int) or isinstance(value, bool) or value < 1:
                raise ForeverRuntimeError(f"neural network model has invalid {key}")
        activation = model.get("hidden_activation", "tanh")
        if activation not in ("tanh", "relu", "sigmoid"):
            raise ForeverRuntimeError("neural network model has an unsupported hidden activation")
        inputs, _ = self._matrix(model.get("weights_input_hidden"), "input-hidden weights")
        outputs, _ = self._matrix(model.get("weights_hidden_output"), "hidden-output weights")
        if len(inputs) != model["hidden_size"] or any(len(row) != model["input_size"] for row in inputs):
            raise ForeverRuntimeError("neural network input-hidden weight shape is invalid")
        if len(outputs) != model["output_size"] or any(len(row) != model["hidden_size"] for row in outputs):
            raise ForeverRuntimeError("neural network hidden-output weight shape is invalid")
        hidden_bias = self._numeric_list(model.get("bias_hidden"), "hidden bias")
        output_bias = self._numeric_list(model.get("bias_output"), "output bias")
        if len(hidden_bias) != model["hidden_size"] or len(output_bias) != model["output_size"]:
            raise ForeverRuntimeError("neural network bias shape is invalid")
        return inputs, hidden_bias, outputs, output_bias

    @staticmethod
    def _nn_activation(value, name):
        if name == "tanh":
            return math.tanh(value)
        if name == "relu":
            return max(0.0, value)
        if name == "sigmoid":
            if value >= 0:
                return 1.0 / (1.0 + math.exp(-value))
            exp_value = math.exp(value)
            return exp_value / (1.0 + exp_value)
        raise ForeverRuntimeError("hidden activation must be tanh, relu, or sigmoid")

    @staticmethod
    def _nn_activation_derivative(activated, name):
        if name == "tanh":
            return 1.0 - activated * activated
        if name == "relu":
            return 1.0 if activated > 0 else 0.0
        if name == "sigmoid":
            return activated * (1.0 - activated)
        raise ForeverRuntimeError("hidden activation must be tanh, relu, or sigmoid")

    def _nn_forward(self, model, sample):
        if isinstance(model, dict) and "architecture" in model:
            return self._nn_deep_forward(model, sample)
        weights_ih, bias_h, weights_ho, bias_o = self._nn_validate_model(model)
        values = self._numeric_list(sample, "neural network input")
        if len(values) != model["input_size"]:
            raise ForeverRuntimeError("neural network input has the wrong size")
        activation = model.get("hidden_activation", "tanh")
        hidden = [self._nn_activation(sum(w * x for w, x in zip(row, values)) + bias, activation)
                  for row, bias in zip(weights_ih, bias_h)]
        output = [sum(w * h for w, h in zip(row, hidden)) + bias
                  for row, bias in zip(weights_ho, bias_o)]
        return hidden, output

    def _nn_predict_many(self, model, samples):
        if isinstance(model, dict) and "architecture" in model:
            self._nn_deep_validate(model)
        else:
            self._nn_validate_model(model)
        if not isinstance(samples, list):
            raise ForeverRuntimeError("nn_predict_many inputs must be a list of rows")
        predictions = []
        for index, sample in enumerate(samples):
            try:
                _, predicted = self._nn_forward(model, sample)
            except ForeverRuntimeError as exc:
                raise ForeverRuntimeError(f"nn_predict_many row {index}: {exc}") from exc
            predictions.append(predicted)
        return predictions

    def _nn_evaluate(self, model, features, targets):
        if not isinstance(features, list) or not features:
            raise ForeverRuntimeError("nn_evaluate needs a non-empty evaluation dataset")
        if not isinstance(targets, list) or len(targets) != len(features):
            raise ForeverRuntimeError("evaluation features and targets must have matching row counts")
        predictions = self._nn_predict_many(model, features)
        actual_rows, actual_width = self._matrix(targets, "evaluation targets")
        if len(predictions) != len(actual_rows):
            raise ForeverRuntimeError("evaluation features and targets must have matching row counts")
        if actual_width != model["output_size"]:
            raise ForeverRuntimeError("evaluation target dimensions do not match the neural network")
        errors = [predicted - actual
                  for predicted_row, actual_row in zip(predictions, actual_rows)
                  for predicted, actual in zip(predicted_row, actual_row)]
        if not errors:
            raise ForeverRuntimeError("nn_evaluate needs a non-empty evaluation dataset")
        mse_value = sum(error * error for error in errors) / len(errors)
        mae_value = sum(abs(error) for error in errors) / len(errors)
        return {"samples": len(actual_rows), "outputs": actual_width,
                "mse": mse_value, "mae": mae_value, "rmse": math.sqrt(mse_value)}

    def _nn_create(self, input_size, hidden_size, output_size, seed=42, hidden_activation="tanh"):
        sizes = (input_size, hidden_size, output_size)
        if any(not isinstance(size, int) or isinstance(size, bool) or size < 1 or size > 512 for size in sizes):
            raise ForeverRuntimeError("neural network layer sizes must be integers from 1 to 512")
        if not isinstance(seed, int) or isinstance(seed, bool):
            raise ForeverRuntimeError("neural network seed must be an integer")
        if hidden_activation not in ("tanh", "relu", "sigmoid"):
            raise ForeverRuntimeError("hidden activation must be tanh, relu, or sigmoid")
        rng = random.Random(seed)
        scale_ih = math.sqrt(6 / (input_size + hidden_size))
        scale_ho = math.sqrt(6 / (hidden_size + output_size))
        return {
            "kind": "dense_nn", "input_size": input_size,
            "hidden_size": hidden_size, "output_size": output_size,
            "hidden_activation": hidden_activation,
            "weights_input_hidden": [[rng.uniform(-scale_ih, scale_ih) for _ in range(input_size)]
                                     for _ in range(hidden_size)],
            "bias_hidden": [0.0 for _ in range(hidden_size)],
            "weights_hidden_output": [[rng.uniform(-scale_ho, scale_ho) for _ in range(hidden_size)]
                                      for _ in range(output_size)],
            "bias_output": [0.0 for _ in range(output_size)],
            "loss_history": [],
        }

    def _nn_train(self, model, features, targets, epochs=100, learning_rate=0.01):
        if isinstance(model, dict) and "architecture" in model:
            return self._nn_deep_train(model, features, targets, epochs, learning_rate)
        weights_ih, bias_h, weights_ho, bias_o = self._nn_validate_model(model)
        if not isinstance(features, list) or not features:
            raise ForeverRuntimeError("nn_train features must be a non-empty list of rows")
        if not isinstance(targets, list) or len(targets) != len(features):
            raise ForeverRuntimeError("nn_train targets must match the feature row count")
        if not isinstance(epochs, int) or isinstance(epochs, bool) or not 1 <= epochs <= 100000:
            raise ForeverRuntimeError("nn_train epochs must be an integer from 1 to 100000")
        rate = self._number(learning_rate, "learning rate")
        if rate <= 0 or rate > 1:
            raise ForeverRuntimeError("nn_train learning rate must be greater than 0 and at most 1")
        x_rows, x_width = self._matrix(features, "training features")
        y_rows, y_width = self._matrix(targets, "training targets")
        if x_width != model["input_size"] or y_width != model["output_size"]:
            raise ForeverRuntimeError("training data dimensions do not match the neural network")
        if len(x_rows) != len(y_rows):
            raise ForeverRuntimeError("training feature and target rows must match")

        trained = dict(model)
        trained["weights_input_hidden"] = [row[:] for row in weights_ih]
        trained["bias_hidden"] = bias_h[:]
        trained["weights_hidden_output"] = [row[:] for row in weights_ho]
        trained["bias_output"] = bias_o[:]
        history = list(model.get("loss_history", []))
        count = len(x_rows)
        for _ in range(epochs):
            grad_ho = [[0.0 for _ in range(model["hidden_size"])] for _ in range(model["output_size"])]
            grad_bo = [0.0 for _ in range(model["output_size"])]
            grad_ih = [[0.0 for _ in range(model["input_size"])] for _ in range(model["hidden_size"])]
            grad_bh = [0.0 for _ in range(model["hidden_size"])]
            loss = 0.0
            for sample, expected in zip(x_rows, y_rows):
                hidden, predicted = self._nn_forward(trained, sample)
                output_delta = [2 * (actual - target) / (count * model["output_size"])
                                for actual, target in zip(predicted, expected)]
                loss += sum((actual - target) ** 2 for actual, target in zip(predicted, expected)) / (count * model["output_size"])
                hidden_delta = [
                    (sum(trained["weights_hidden_output"][out][h] * output_delta[out]
                         for out in range(model["output_size"])) *
                     self._nn_activation_derivative(hidden[h], trained.get("hidden_activation", "tanh")))
                    for h in range(model["hidden_size"])
                ]
                for out in range(model["output_size"]):
                    grad_bo[out] += output_delta[out]
                    for h in range(model["hidden_size"]):
                        grad_ho[out][h] += output_delta[out] * hidden[h]
                for h in range(model["hidden_size"]):
                    grad_bh[h] += hidden_delta[h]
                    for i in range(model["input_size"]):
                        grad_ih[h][i] += hidden_delta[h] * sample[i]
            history.append(loss)
            for out in range(model["output_size"]):
                trained["bias_output"][out] -= rate * grad_bo[out]
                for h in range(model["hidden_size"]):
                    trained["weights_hidden_output"][out][h] -= rate * grad_ho[out][h]
            for h in range(model["hidden_size"]):
                trained["bias_hidden"][h] -= rate * grad_bh[h]
                for i in range(model["input_size"]):
                    trained["weights_input_hidden"][h][i] -= rate * grad_ih[h][i]
        trained["loss_history"] = history
        return trained

    def _nn_train_batches(self, model, features, targets, epochs=100, learning_rate=0.01,
                          batch_size=32, seed=42, shuffle=True):
        if not isinstance(features, list) or not features:
            raise ForeverRuntimeError("nn_train_batches features must be a non-empty list of rows")
        if not isinstance(targets, list) or len(targets) != len(features):
            raise ForeverRuntimeError("nn_train_batches targets must match the feature row count")
        if not isinstance(batch_size, int) or isinstance(batch_size, bool) or not 1 <= batch_size <= 100000:
            raise ForeverRuntimeError("nn_train_batches batch_size must be an integer from 1 to 100000")
        if not isinstance(seed, int) or isinstance(seed, bool):
            raise ForeverRuntimeError("nn_train_batches seed must be an integer")
        if not isinstance(shuffle, bool):
            raise ForeverRuntimeError("nn_train_batches shuffle must be a Boolean")
        if not isinstance(epochs, int) or isinstance(epochs, bool) or not 1 <= epochs <= 100000:
            raise ForeverRuntimeError("nn_train_batches epochs must be an integer from 1 to 100000")
        rate = self._number(learning_rate, "learning rate")
        if not 0 < rate <= 1:
            raise ForeverRuntimeError("nn_train_batches learning rate must be greater than 0 and at most 1")
        x_rows, _ = self._matrix(features, "training features")
        y_rows, _ = self._matrix(targets, "training targets")
        trained = model
        rng = random.Random(seed)
        indexes = list(range(len(x_rows)))
        for _ in range(epochs):
            if shuffle:
                rng.shuffle(indexes)
            else:
                indexes = list(range(len(x_rows)))
            for start in range(0, len(indexes), batch_size):
                batch = indexes[start:start + batch_size]
                batch_features = [x_rows[index] for index in batch]
                batch_targets = [y_rows[index] for index in batch]
                trained = self._nn_train(trained, batch_features, batch_targets, 1, rate)
        return trained

    def _nn_train_early_stop(self, model, features, targets, validation_features,
                             validation_targets, epochs=100, learning_rate=0.01,
                             patience=10, min_delta=0.0, batch_size=32,
                             seed=42, shuffle=True):
        if not isinstance(epochs, int) or isinstance(epochs, bool) or not 1 <= epochs <= 100000:
            raise ForeverRuntimeError("nn_train_early_stop epochs must be an integer from 1 to 100000")
        if not isinstance(patience, int) or isinstance(patience, bool) or not 1 <= patience <= 100000:
            raise ForeverRuntimeError("nn_train_early_stop patience must be an integer from 1 to 100000")
        threshold = self._number(min_delta, "min_delta")
        if threshold < 0:
            raise ForeverRuntimeError("nn_train_early_stop min_delta must not be negative")
        # Validate the held-out dataset before starting any training updates.
        initial_metrics = self._nn_evaluate(model, validation_features, validation_targets)
        trained = model
        best_model = copy.deepcopy(model)
        best_score = initial_metrics["mse"]
        best_epoch = 0
        stale_epochs = 0
        training_history, validation_history = [], []
        stopped_early = False
        for epoch in range(epochs):
            previous_losses = len(trained.get("loss_history", []))
            trained = self._nn_train_batches(
                trained, features, targets, 1, learning_rate,
                batch_size, seed + epoch, shuffle
            )
            new_losses = trained.get("loss_history", [])[previous_losses:]
            training_history.append(sum(new_losses) / len(new_losses) if new_losses else 0.0)
            score = self._nn_evaluate(trained, validation_features, validation_targets)["mse"]
            validation_history.append(score)
            if score < best_score - threshold:
                best_score = score
                best_epoch = epoch + 1
                best_model = copy.deepcopy(trained)
                stale_epochs = 0
            else:
                stale_epochs += 1
                if stale_epochs >= patience:
                    stopped_early = epoch + 1 < epochs
                    break
        best_model["training_history"] = training_history
        best_model["validation_history"] = validation_history
        best_model["best_epoch"] = best_epoch
        best_model["stopped_early"] = stopped_early
        return best_model

    def _classification_counts(self, actual, predicted, positive_label=1):
        if not isinstance(actual, list) or not isinstance(predicted, list):
            raise ForeverRuntimeError("metric inputs must be lists")
        if not actual or len(actual) != len(predicted):
            raise ForeverRuntimeError("metric inputs must be non-empty lists of equal length")
        tp = sum(a == positive_label and p == positive_label for a, p in zip(actual, predicted))
        fp = sum(a != positive_label and p == positive_label for a, p in zip(actual, predicted))
        fn = sum(a == positive_label and p != positive_label for a, p in zip(actual, predicted))
        return tp, fp, fn

    def _linear_fit(self, xs, ys):
        x_values = self._numeric_list(xs, "x values")
        y_values = self._numeric_list(ys, "y values")
        if not x_values or len(x_values) != len(y_values):
            raise ForeverRuntimeError("linear_fit needs equally sized, non-empty x and y lists")
        x_mean = sum(x_values) / len(x_values)
        y_mean = sum(y_values) / len(y_values)
        denominator = sum((x - x_mean) ** 2 for x in x_values)
        if denominator == 0:
            raise ForeverRuntimeError("linear_fit needs at least two distinct x values")
        slope = sum((x - x_mean) * (y - y_mean)
                    for x, y in zip(x_values, y_values)) / denominator
        return {"slope": slope, "intercept": y_mean - slope * x_mean}

    def _call_builtin(self, name, arguments):
        if name == "agent":
            if len(arguments) != 3:
                raise ForeverRuntimeError("agent expects name, purpose, and allowed tools")
            agent_name, purpose, allowed = arguments
            if not isinstance(agent_name, str) or not agent_name:
                raise ForeverRuntimeError("agent name must be a non-empty string")
            if not isinstance(purpose, str) or not purpose:
                raise ForeverRuntimeError("agent purpose must be a non-empty string")
            if not isinstance(allowed, list) or any(not isinstance(item, str) or not item for item in allowed):
                raise ForeverRuntimeError("agent allowed tools must be a list of non-empty strings")
            if len(allowed) != len(set(allowed)):
                raise ForeverRuntimeError("agent allowed tools must not contain duplicates")
            return {"kind": "agent", "name": agent_name, "purpose": purpose,
                    "allowed_tools": list(allowed)}
        if name == "task_create":
            if len(arguments) != 2:
                raise ForeverRuntimeError("task_create expects an agent and input")
            agent, task_input = arguments
            if not isinstance(agent, dict) or agent.get("kind") != "agent":
                raise ForeverRuntimeError("task_create expects an agent definition")
            return {"kind": "task", "agent": agent["name"], "input": task_input,
                    "status": "pending", "result": None, "history": ["pending"]}
        if name == "task_update":
            if len(arguments) not in (2, 3):
                raise ForeverRuntimeError("task_update expects task, status, and optional result")
            task, status = arguments[:2]
            if not isinstance(task, dict) or task.get("kind") != "task":
                raise ForeverRuntimeError("task_update expects a task")
            if status not in ("running", "completed", "failed"):
                raise ForeverRuntimeError("task status must be running, completed, or failed")
            current = task.get("status")
            allowed_transitions = {"pending": ("running", "failed"),
                                   "running": ("completed", "failed")}
            if status not in allowed_transitions.get(current, ()):
                raise ForeverRuntimeError(f"invalid task status transition: {current} to {status}")
            task["status"] = status
            task["history"].append(status)
            if len(arguments) == 3:
                task["result"] = arguments[2]
            return task
        if name == "agent_call":
            if len(arguments) != 3:
                raise ForeverRuntimeError("agent_call expects agent, tool name, and argument list")
            agent, tool_name, tool_args = arguments
            if not isinstance(agent, dict) or agent.get("kind") != "agent":
                raise ForeverRuntimeError("agent_call expects an agent definition")
            if not isinstance(tool_name, str):
                raise ForeverRuntimeError("tool name must be a string")
            if tool_name not in agent["allowed_tools"]:
                raise ForeverRuntimeError(f"Agent {agent['name']!r} is not allowed to use tool {tool_name!r}")
            if tool_name not in self.tools:
                raise ForeverRuntimeError(f"Host tool is not registered: {tool_name}")
            if not isinstance(tool_args, list):
                raise ForeverRuntimeError("tool argument list must be a list")
            if self.tool_call_count >= self.max_tool_calls:
                raise ForeverRuntimeError("agent tool-call limit reached")
            self.tool_call_count += 1
            try:
                return self.tools[tool_name](*tool_args)
            except Exception as exc:
                raise ForeverRuntimeError(f"Host tool {tool_name!r} failed: {exc}") from exc
        if name == "sum":
            if len(arguments) != 1:
                raise ForeverRuntimeError("sum expects 1 argument")
            return sum(self._numeric_list(arguments[0]))
        if name == "mean":
            if len(arguments) != 1:
                raise ForeverRuntimeError("mean expects 1 argument")
            values = self._numeric_list(arguments[0])
            if not values:
                raise ForeverRuntimeError("mean needs a non-empty list")
            return sum(values) / len(values)
        if name == "dot":
            if len(arguments) != 2:
                raise ForeverRuntimeError("dot expects 2 arguments")
            left = self._numeric_list(arguments[0], "left vector")
            right = self._numeric_list(arguments[1], "right vector")
            if len(left) != len(right):
                raise ForeverRuntimeError("dot vectors must have equal lengths")
            return sum(a * b for a, b in zip(left, right))
        if name == "zeros":
            if len(arguments) != 1:
                raise ForeverRuntimeError("zeros expects 1 argument")
            size = arguments[0]
            if not isinstance(size, int) or isinstance(size, bool) or size < 0:
                raise ForeverRuntimeError("zeros size must be a non-negative integer")
            if size > 100000:
                raise ForeverRuntimeError("zeros size is too large (maximum 100000)")
            return [0 for _ in range(size)]
        if name == "shape":
            if len(arguments) != 1:
                raise ForeverRuntimeError("shape expects 1 argument")
            value = arguments[0]
            if not isinstance(value, list):
                raise ForeverRuntimeError("shape expects a list or matrix")
            if not value:
                return [0]
            if all(isinstance(row, list) for row in value):
                rows, width = self._matrix(value)
                return [len(rows), width]
            if any(isinstance(item, list) for item in value):
                raise ForeverRuntimeError("shape does not support mixed or nested dimensions")
            self._numeric_list(value)
            return [len(value)]
        if name == "transpose":
            if len(arguments) != 1:
                raise ForeverRuntimeError("transpose expects 1 argument")
            rows, width = self._matrix(arguments[0])
            return [[rows[i][j] for i in range(len(rows))] for j in range(width)]
        if name == "matmul":
            if len(arguments) != 2:
                raise ForeverRuntimeError("matmul expects 2 arguments")
            left, left_width = self._matrix(arguments[0], "left matrix")
            right, right_width = self._matrix(arguments[1], "right matrix")
            if left_width != len(right):
                raise ForeverRuntimeError("matmul inner dimensions must match")
            return [[sum(left[i][k] * right[k][j] for k in range(left_width))
                     for j in range(right_width)] for i in range(len(left))]
        if name == "nn_create_classifier":
            if len(arguments) not in (1, 2, 3):
                raise ForeverRuntimeError("nn_create_classifier expects layer sizes, optional seed, and optional hidden activation")
            return self._nn_create_classifier(*arguments)
        if name == "nn_classify":
            if len(arguments) != 2:
                raise ForeverRuntimeError("nn_classify expects a classifier and one input row")
            return self._nn_classify(*arguments)
        if name == "nn_classify_many":
            if len(arguments) != 2:
                raise ForeverRuntimeError("nn_classify_many expects a classifier and a list of input rows")
            return self._nn_classify_many(*arguments)
        if name == "nn_classification_evaluate":
            if len(arguments) != 3:
                raise ForeverRuntimeError("nn_classification_evaluate expects classifier, features, and targets")
            return self._nn_classification_evaluate(*arguments)
        if name == "nn_create_deep":
            if len(arguments) not in (1, 2, 3):
                raise ForeverRuntimeError("nn_create_deep expects layer sizes, optional seed, and optional hidden activation")
            return self._nn_create_deep(*arguments)
        if name == "nn_create":
            if len(arguments) not in (3, 4, 5):
                raise ForeverRuntimeError("nn_create expects input size, hidden size, output size, optional seed, and optional hidden activation")
            return self._nn_create(*arguments)
        if name == "nn_predict":
            if len(arguments) != 2:
                raise ForeverRuntimeError("nn_predict expects model and one input row")
            _, predicted = self._nn_forward(arguments[0], arguments[1])
            return predicted
        if name == "nn_predict_many":
            if len(arguments) != 2:
                raise ForeverRuntimeError("nn_predict_many expects model and a list of input rows")
            return self._nn_predict_many(arguments[0], arguments[1])
        if name == "nn_evaluate":
            if len(arguments) != 3:
                raise ForeverRuntimeError("nn_evaluate expects model, features, and targets")
            return self._nn_evaluate(*arguments)
        if name == "nn_train_early_stop":
            if len(arguments) not in (5, 6, 7, 8, 9, 10, 11, 12):
                raise ForeverRuntimeError("nn_train_early_stop expects model, training features and targets, validation features and targets, and optional training settings")
            defaults = [100, 0.01, 10, 0.0, 32, 42, True]
            values = list(arguments) + defaults[len(arguments) - 5:]
            return self._nn_train_early_stop(*values)
        if name == "nn_train_batches":
            if len(arguments) not in (3, 4, 5, 6, 7, 8):
                raise ForeverRuntimeError("nn_train_batches expects model, features, targets, optional epochs, learning rate, batch size, seed, and shuffle")
            defaults = [100, 0.01, 32, 42, True]
            values = list(arguments) + defaults[len(arguments) - 3:]
            return self._nn_train_batches(*values)
        if name == "nn_train_adam":
            if len(arguments) not in (3, 4, 5, 6, 7, 8):
                raise ForeverRuntimeError("nn_train_adam expects model, features, targets, and optional epochs, learning rate, batch size, seed, and shuffle")
            defaults = [100, 0.001, 32, 42, True]
            values = list(arguments) + defaults[len(arguments) - 3:]
            return self._nn_train_adam(*values)
        if name == "nn_train":
            if len(arguments) not in (3, 4, 5):
                raise ForeverRuntimeError("nn_train expects model, features, targets, optional epochs, and optional learning rate")
            defaults = [100, 0.01]
            values = list(arguments) + defaults[len(arguments) - 3:]
            return self._nn_train(*values)
        if name == "load_csv":
            if len(arguments) not in (1, 2):
                raise ForeverRuntimeError("load_csv expects path and optional has_header")
            return self._load_csv(*arguments)
        if name == "train_test_split":
            if len(arguments) not in (1, 2, 3):
                raise ForeverRuntimeError("train_test_split expects data, optional test ratio, and optional seed")
            return self._train_test_split(*arguments)
        if name == "mse":
            if len(arguments) != 2:
                raise ForeverRuntimeError("mse expects actual and predicted lists")
            actual = self._numeric_list(arguments[0], "actual values")
            predicted = self._numeric_list(arguments[1], "predicted values")
            if not actual or len(actual) != len(predicted):
                raise ForeverRuntimeError("mse needs non-empty lists of equal length")
            return sum((a - p) ** 2 for a, p in zip(actual, predicted)) / len(actual)
        if name in ("accuracy", "precision", "recall", "f1_score"):
            if len(arguments) not in (2, 3):
                raise ForeverRuntimeError(f"{name} expects actual, predicted, and optional positive label")
            actual, predicted = arguments[:2]
            positive = arguments[2] if len(arguments) == 3 else 1
            if name == "accuracy":
                if not isinstance(actual, list) or not isinstance(predicted, list):
                    raise ForeverRuntimeError("accuracy inputs must be lists")
                if not actual or len(actual) != len(predicted):
                    raise ForeverRuntimeError("accuracy needs non-empty lists of equal length")
                return sum(a == p for a, p in zip(actual, predicted)) / len(actual)
            tp, fp, fn = self._classification_counts(actual, predicted, positive)
            precision = tp / (tp + fp) if tp + fp else 0.0
            recall = tp / (tp + fn) if tp + fn else 0.0
            if name == "precision":
                return precision
            if name == "recall":
                return recall
            return 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        if name == "linear_fit":
            if len(arguments) != 2:
                raise ForeverRuntimeError("linear_fit expects 2 arguments")
            return self._linear_fit(arguments[0], arguments[1])
        if name == "predict":
            if len(arguments) != 2:
                raise ForeverRuntimeError("predict expects 2 arguments")
            model, x_value = arguments
            if not isinstance(model, dict) or "slope" not in model or "intercept" not in model:
                raise ForeverRuntimeError("predict expects a model returned by linear_fit")
            slope = self._number(model["slope"], "model slope")
            intercept = self._number(model["intercept"], "model intercept")
            x_value = self._number(x_value, "prediction input")
            return slope * x_value + intercept
        if name == "save_model":
            if len(arguments) != 2:
                raise ForeverRuntimeError("save_model expects 2 arguments")
            model = arguments[1]
            if isinstance(model, dict) and model.get("kind") == "dense_nn":
                model = dict(model)
                version = model.get("model_format_version", 1)
                if not isinstance(version, int) or isinstance(version, bool) or version not in (0, 1):
                    raise ForeverRuntimeError("Unsupported neural network model format version")
                model["model_format_version"] = 1
            try:
                content = json.dumps(model, allow_nan=False, separators=(",", ":"))
            except (TypeError, ValueError) as exc:
                raise ForeverRuntimeError(f"Model must contain JSON-compatible values: {exc}") from exc
            return self._write_text(arguments[0], content)
        if name == "load_model":
            if len(arguments) != 1:
                raise ForeverRuntimeError("load_model expects 1 argument")
            try:
                model = json.loads(self._read_text(arguments[0]))
                if isinstance(model, dict) and model.get("kind") == "dense_nn":
                    version = model.get("model_format_version", 0)
                    if not isinstance(version, int) or isinstance(version, bool) or version < 0:
                        raise ForeverRuntimeError("Invalid neural network model format version")
                    if version > 1:
                        raise ForeverRuntimeError(
                            f"Neural network model format version {version} is newer than supported version 1"
                        )
                    if version == 0:
                        # Models saved before format versioning remain valid as legacy version 0.
                        model["model_format_version"] = 0
                return model
            except (json.JSONDecodeError, ValueError) as exc:
                raise ForeverRuntimeError(f"Invalid model data: {exc}") from exc
        if name == "type_of":
            if len(arguments) != 1:
                raise ForeverRuntimeError("type_of expects 1 argument")
            value = arguments[0]
            if value is None:
                return "null"
            if isinstance(value, bool):
                return "boolean"
            if isinstance(value, (int, float)):
                return "number"
            if isinstance(value, str):
                return "string"
            if isinstance(value, list):
                return "list"
            if isinstance(value, dict):
                return "dictionary"
        if name == "read_text":
            if len(arguments) != 1:
                raise ForeverRuntimeError("read_text expects 1 argument")
            return self._read_text(arguments[0])
        if name == "write_text":
            if len(arguments) != 2:
                raise ForeverRuntimeError("write_text expects 2 arguments")
            return self._write_text(arguments[0], arguments[1])
        if name == "file_exists":
            if len(arguments) != 1:
                raise ForeverRuntimeError("file_exists expects 1 argument")
            path = self._safe_path(arguments[0])
            return path.is_file()
        raise ForeverRuntimeError(f"Undefined function: {name}")

    def _call_function(self, name, arguments):
        builtins = {"nn_create_classifier", "nn_classify", "nn_classify_many", "nn_classification_evaluate", "nn_train_early_stop", "nn_train_batches", "nn_create_deep", "nn_create", "nn_predict", "nn_predict_many", "nn_evaluate", "nn_train", "load_csv", "train_test_split", "mse", "accuracy", "precision", "recall", "f1_score", "type_of", "read_text", "write_text", "file_exists", "sum", "mean", "dot", "zeros", "shape", "transpose", "matmul", "linear_fit", "predict", "save_model", "load_model", "agent", "task_create", "task_update", "agent_call"}
        if name in builtins:
            return self._call_builtin(name, arguments)
        if name not in self.functions:
            raise ForeverRuntimeError(f"Undefined function: {name}")
        parameters, body = self.functions[name]
        if len(arguments) != len(parameters):
            raise ForeverRuntimeError(
                f"Function {name!r} expects {len(parameters)} argument(s), got {len(arguments)}"
            )
        self.scopes.append(dict(zip(parameters, arguments)))
        try:
            try:
                self.run(body)
            except _ReturnSignal as signal:
                return signal.value
            return None
        finally:
            self.scopes.pop()

    def evaluate(self, node):
        kind = node[0]
        if kind == "literal":
            return node[1]
        if kind == "variable":
            return self._get_variable(node[1])
        if kind == "call":
            arguments = [self.evaluate(argument) for argument in node[2]]
            return self._call_function(node[1], arguments)
        if kind == "list":
            return [self.evaluate(item) for item in node[1]]
        if kind == "dict":
            result = {}
            for key_node, value_node in node[1]:
                key = self.evaluate(key_node)
                try:
                    result[key] = self.evaluate(value_node)
                except TypeError as exc:
                    raise ForeverRuntimeError(f"Invalid dictionary value for key {key!r}: {exc}") from exc
            return result
        if kind == "index":
            value = self.evaluate(node[1])
            index = self.evaluate(node[2])
            try:
                if isinstance(value, list):
                    if not isinstance(index, int) or isinstance(index, bool):
                        raise TypeError("list index must be an integer")
                    return value[index]
                if isinstance(value, dict):
                    return value[index]
                raise TypeError("only lists and dictionaries can be indexed")
            except (TypeError, IndexError, KeyError) as exc:
                raise ForeverRuntimeError(f"Cannot access item: {exc}") from exc
        if kind == "unary":
            value = self.evaluate(node[2])
            try:
                return -value if node[1] == "-" else +value
            except TypeError as exc:
                raise ForeverRuntimeError(f"Cannot apply unary {node[1]!r}: {exc}") from exc
        if kind == "binary":
            op = node[1]
            left = self.evaluate(node[2])
            right = self.evaluate(node[3])
            try:
                operations = {
                    "+": lambda: left + right, "-": lambda: left - right,
                    "*": lambda: left * right, "/": lambda: left / right,
                    "%": lambda: left % right, "==": lambda: left == right,
                    "!=": lambda: left != right, "<": lambda: left < right,
                    "<=": lambda: left <= right, ">": lambda: left > right,
                    ">=": lambda: left >= right,
                }
                return operations[op]()
            except (TypeError, ZeroDivisionError) as exc:
                raise ForeverRuntimeError(f"Cannot evaluate operation {op!r}: {exc}") from exc
        raise ForeverRuntimeError(f"Unknown expression type: {kind}")

def run_source(source, output=print, base_dir=None, tools=None, max_tool_calls=100):
    from .lexer import Lexer
    from .parser import Parser
    root = Path(base_dir or Path.cwd()).resolve()
    statements = Parser(Lexer(source).tokenize()).parse()
    Interpreter(output=output, project_root=root, tools=tools, max_tool_calls=max_tool_calls).run(statements)
