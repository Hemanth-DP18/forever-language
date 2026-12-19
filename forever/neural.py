"""Neural-network operations used by the Forever interpreter."""
import copy
import math
import random

from .errors import RuntimeError as ForeverRuntimeError


class NeuralNetworkMixin:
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

