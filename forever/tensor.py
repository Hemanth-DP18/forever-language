"""Pure-Python tensor and reverse-mode automatic differentiation primitives."""

import math
import random


def _is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(float(value))


def _normalize(value, depth=0):
    if isinstance(value, list):
        if depth >= 2:
            raise ValueError("Tensor supports scalars, vectors and matrices only")
        normalized = [_normalize(item, depth + 1) for item in value]
        if normalized:
            first_shape = _shape(normalized[0])
            if any(_shape(item) != first_shape for item in normalized):
                raise ValueError("Tensor data must be rectangular")
        return normalized
    if not _is_number(value):
        raise ValueError("Tensor values must be finite integers or floats")
    return float(value)


def _shape(value):
    if not isinstance(value, list):
        return ()
    if not value:
        return (0,)
    return (len(value),) + _shape(value[0])


def _zeros_like(value):
    if isinstance(value, list):
        return [_zeros_like(item) for item in value]
    return 0.0


def _map(value, function):
    if isinstance(value, list):
        return [_map(item, function) for item in value]
    return function(value)


def _map2(left, right, function):
    if isinstance(left, list) and isinstance(right, list):
        if len(left) != len(right):
            raise ValueError("Tensor shapes do not match")
        return [_map2(a, b, function) for a, b in zip(left, right)]
    if isinstance(left, list):
        return [_map2(item, right, function) for item in left]
    if isinstance(right, list):
        return [_map2(left, item, function) for item in right]
    return function(left, right)


def _broadcast_map2(left, right, function):
    left_shape, right_shape = _shape(left), _shape(right)
    if len(left_shape) == 2 and len(right_shape) == 1 and left_shape[1] == right_shape[0]:
        return [[function(a, b) for a, b in zip(row, right)] for row in left]
    if len(left_shape) == 1 and len(right_shape) == 2 and right_shape[1] == left_shape[0]:
        return [[function(a, b) for a, b in zip(left, row)] for row in right]
    return _map2(left, right, function)


def _sum_all(value):
    if isinstance(value, list):
        return sum(_sum_all(item) for item in value)
    return value


def _count(value):
    if isinstance(value, list):
        return sum(_count(item) for item in value)
    return 1


def _unbroadcast(gradient, target_shape):
    if target_shape == ():
        return _sum_all(gradient)
    gradient_shape = _shape(gradient)
    if gradient_shape == target_shape:
        return gradient
    if len(target_shape) == 1 and len(gradient_shape) == 2 and gradient_shape[1] == target_shape[0]:
        return [sum(row[index] for row in gradient) for index in range(target_shape[0])]
    raise ValueError("Unsupported Tensor gradient broadcast shape")


def _transpose(matrix):
    if not matrix:
        return []
    return [list(column) for column in zip(*matrix)]


def _matmul_data(left, right):
    left_shape, right_shape = _shape(left), _shape(right)
    if len(left_shape) == 1 and len(right_shape) == 1:
        if left_shape[0] != right_shape[0]:
            raise ValueError("Tensor dot dimensions must match")
        return sum(a * b for a, b in zip(left, right))
    if len(left_shape) == 2 and len(right_shape) == 2:
        if left_shape[1] != right_shape[0]:
            raise ValueError("Tensor matrix inner dimensions must match")
        return [
            [sum(left[i][k] * right[k][j] for k in range(left_shape[1]))
             for j in range(right_shape[1])]
            for i in range(left_shape[0])
        ]
    if len(left_shape) == 2 and len(right_shape) == 1:
        if left_shape[1] != right_shape[0]:
            raise ValueError("Tensor matrix/vector dimensions must match")
        return [sum(left[i][k] * right[k] for k in range(left_shape[1]))
                for i in range(left_shape[0])]
    if len(left_shape) == 1 and len(right_shape) == 2:
        if left_shape[0] != right_shape[0]:
            raise ValueError("Tensor vector/matrix dimensions must match")
        return [sum(left[k] * right[k][j] for k in range(left_shape[0]))
                for j in range(right_shape[1])]
    raise ValueError("Tensor matmul supports vector and matrix operands only")


class Tensor:
    def __init__(self, data, requires_grad=False, _children=(), _op=""):
        if not isinstance(requires_grad, bool):
            raise ValueError("requires_grad must be a Boolean")
        self.data = _normalize(data)
        self.shape = _shape(self.data)
        self.requires_grad = requires_grad
        self.grad = _zeros_like(self.data) if requires_grad else None
        self._prev = tuple(_children)
        self._op = _op
        self._backward = lambda: None

    @staticmethod
    def _coerce(value):
        return value if isinstance(value, Tensor) else Tensor(value)

    def _accumulate_grad(self, gradient):
        if not self.requires_grad:
            return
        if _shape(gradient) != self.shape:
            raise ValueError("Tensor gradient shape does not match data shape")
        self.grad = _map2(self.grad, gradient, lambda left, right: left + right)

    def _binary(self, other, operator, left_derivative, right_derivative, symbol):
        other = self._coerce(other)
        left_shape, right_shape = self.shape, other.shape
        if left_shape != right_shape and left_shape != () and right_shape != ():
            if not (len(left_shape) == 2 and len(right_shape) == 1 and left_shape[1] == right_shape[0]):
                if not (len(right_shape) == 2 and len(left_shape) == 1 and right_shape[1] == left_shape[0]):
                    raise ValueError("Tensor operands must have matching shapes or supported scalar/vector broadcasting")
        data = _broadcast_map2(self.data, other.data, operator)
        result = Tensor(data, self.requires_grad or other.requires_grad, (self, other), symbol)

        def backward():
            if result.grad is None:
                return
            if self.requires_grad:
                grad_left = _broadcast_map2(result.grad, other.data, left_derivative)
                self._accumulate_grad(_unbroadcast(grad_left, left_shape))
            if other.requires_grad:
                grad_right = _broadcast_map2(result.grad, self.data, right_derivative)
                other._accumulate_grad(_unbroadcast(grad_right, right_shape))

        result._backward = backward
        return result

    def __add__(self, other):
        return self._binary(other, lambda a, b: a + b, lambda g, b: g, lambda g, a: g, "+")

    def __radd__(self, other):
        return self + other

    def __sub__(self, other):
        return self._binary(other, lambda a, b: a - b, lambda g, b: g, lambda g, a: -g, "-")

    def __rsub__(self, other):
        return self._coerce(other) - self

    def __mul__(self, other):
        return self._binary(other, lambda a, b: a * b, lambda g, b: g * b, lambda g, a: g * a, "*")

    def __rmul__(self, other):
        return self * other

    def __truediv__(self, other):
        other = self._coerce(other)
        left_shape, right_shape = self.shape, other.shape
        if left_shape != right_shape and left_shape != () and right_shape != ():
            if not (len(left_shape) == 2 and len(right_shape) == 1 and left_shape[1] == right_shape[0]):
                if not (len(right_shape) == 2 and len(left_shape) == 1 and right_shape[1] == left_shape[0]):
                    raise ValueError("Tensor operands must have matching shapes or supported scalar/vector broadcasting")
        data = _broadcast_map2(self.data, other.data, lambda a, b: a / b)
        result = Tensor(data, self.requires_grad or other.requires_grad, (self, other), "/")

        def backward():
            if result.grad is None:
                return
            if self.requires_grad:
                grad_left = _broadcast_map2(result.grad, other.data, lambda grad, divisor: grad / divisor)
                self._accumulate_grad(_unbroadcast(grad_left, left_shape))
            if other.requires_grad:
                grad_right = _broadcast_map2(result.grad, self.data, lambda grad, numerator: -grad * numerator)
                grad_right = _broadcast_map2(grad_right, other.data, lambda value, divisor: value / (divisor * divisor))
                other._accumulate_grad(_unbroadcast(grad_right, right_shape))

        result._backward = backward
        return result

    def __rtruediv__(self, other):
        return self._coerce(other) / self

    def __neg__(self):
        return self * -1.0

    def __matmul__(self, other):
        other = self._coerce(other)
        left_shape, right_shape = self.shape, other.shape
        data = _matmul_data(self.data, other.data)
        result = Tensor(data, self.requires_grad or other.requires_grad, (self, other), "matmul")

        def backward():
            if result.grad is None:
                return
            if len(left_shape) == 1 and len(right_shape) == 1:
                if self.requires_grad:
                    self._accumulate_grad(_map2(other.data, result.grad, lambda b, g: b * g))
                if other.requires_grad:
                    other._accumulate_grad(_map2(self.data, result.grad, lambda a, g: a * g))
            elif len(left_shape) == 2 and len(right_shape) == 2:
                if self.requires_grad:
                    self._accumulate_grad([
                        [sum(result.grad[i][j] * other.data[k][j] for j in range(right_shape[1]))
                         for k in range(left_shape[1])]
                        for i in range(left_shape[0])
                    ])
                if other.requires_grad:
                    self._accumulate_grad([
                        [sum(self.data[i][k] * result.grad[i][j] for i in range(left_shape[0]))
                         for j in range(right_shape[1])]
                        for k in range(left_shape[1])
                    ])
            elif len(left_shape) == 2 and len(right_shape) == 1:
                if self.requires_grad:
                    self._accumulate_grad([
                        [result.grad[i] * other.data[k] for k in range(left_shape[1])]
                        for i in range(left_shape[0])
                    ])
                if other.requires_grad:
                    other._accumulate_grad([
                        sum(self.data[i][k] * result.grad[i] for i in range(left_shape[0]))
                        for k in range(left_shape[1])
                    ])
            elif len(left_shape) == 1 and len(right_shape) == 2:
                if self.requires_grad:
                    self._accumulate_grad([
                        sum(result.grad[j] * other.data[k][j] for j in range(right_shape[1]))
                        for k in range(left_shape[0])
                    ])
                if other.requires_grad:
                    other._accumulate_grad([
                        [self.data[k] * result.grad[j] for j in range(right_shape[1])]
                        for k in range(left_shape[0])
                    ])

        result._backward = backward
        return result

    def __getitem__(self, index):
        if not isinstance(index, int) or isinstance(index, bool):
            raise TypeError("Tensor indices must be integers")
        selected = self.data[index]
        result = Tensor(selected, self.requires_grad, (self,), "index")

        def backward():
            if not self.requires_grad or result.grad is None:
                return
            gradient = _zeros_like(self.data)
            gradient[index] = result.grad
            self._accumulate_grad(gradient)

        result._backward = backward
        return result

    def __len__(self):
        if not isinstance(self.data, list):
            raise TypeError("scalar Tensor has no length")
        return len(self.data)

    def sum(self):
        result = Tensor(_sum_all(self.data), self.requires_grad, (self,), "sum")

        def backward():
            if self.requires_grad and result.grad is not None:
                self._accumulate_grad(_map(self.data, lambda _value: result.grad))

        result._backward = backward
        return result

    def mean(self):
        count = _count(self.data)
        if count == 0:
            raise ValueError("cannot take mean of an empty Tensor")
        result = Tensor(_sum_all(self.data) / count, self.requires_grad, (self,), "mean")

        def backward():
            if self.requires_grad and result.grad is not None:
                scale = result.grad / count
                self._accumulate_grad(_map(self.data, lambda _value: scale))

        result._backward = backward
        return result

    def relu(self):
        data = _map(self.data, lambda value: max(0.0, value))
        result = Tensor(data, self.requires_grad, (self,), "relu")

        def backward():
            if self.requires_grad and result.grad is not None:
                self._accumulate_grad(_map2(result.grad, self.data, lambda grad, value: grad if value > 0 else 0.0))

        result._backward = backward
        return result

    def sigmoid(self):
        data = _map(self.data, lambda value: (
            1.0 / (1.0 + math.exp(-value))
            if value >= 0 else math.exp(value) / (1.0 + math.exp(value))
        ))
        result = Tensor(data, self.requires_grad, (self,), "sigmoid")

        def backward():
            if self.requires_grad and result.grad is not None:
                self._accumulate_grad(_map2(result.grad, data, lambda grad, value: grad * value * (1.0 - value)))

        result._backward = backward
        return result

    def softmax(self):
        if len(self.shape) != 1 or not self.data:
            raise ValueError("softmax expects a non-empty vector Tensor")
        maximum = max(self.data)
        exponents = [math.exp(value - maximum) for value in self.data]
        total = sum(exponents)
        data = [value / total for value in exponents]
        result = Tensor(data, self.requires_grad, (self,), "softmax")

        def backward():
            if self.requires_grad and result.grad is not None:
                projection = sum(grad * probability for grad, probability in zip(result.grad, data))
                self._accumulate_grad([
                    probability * (grad - projection)
                    for grad, probability in zip(result.grad, data)
                ])

        result._backward = backward
        return result

    def backward(self, gradient=None):
        if not self.requires_grad:
            raise ValueError("cannot backpropagate from a Tensor without gradients enabled")
        if gradient is None:
            if self.shape != ():
                raise ValueError("backward requires a scalar output or an explicit gradient")
            gradient = 1.0
        else:
            gradient = _normalize(gradient)
            if _shape(gradient) != self.shape:
                raise ValueError("backward seed gradient shape does not match output")
        topology = []
        visited = set()

        def visit(node):
            identity = id(node)
            if identity in visited:
                return
            visited.add(identity)
            for parent in node._prev:
                visit(parent)
            topology.append(node)

        visit(self)
        for node in topology:
            if node._prev and node.requires_grad:
                node.grad = _zeros_like(node.data)
        self._accumulate_grad(gradient)
        for node in reversed(topology):
            node._backward()

    def zero_grad(self):
        if self.requires_grad:
            self.grad = _zeros_like(self.data)

    def __repr__(self):
        return f"Tensor(data={self.data!r}, grad={self.grad!r}, requires_grad={self.requires_grad})"


class TensorOptimizer:
    def __init__(self, kind, parameters, learning_rate, beta1=0.9, beta2=0.999, epsilon=1e-8):
        if not isinstance(parameters, list) or not parameters:
            raise ValueError("optimizer expects a non-empty list of Tensor parameters")
        if any(not isinstance(parameter, Tensor) or not parameter.requires_grad for parameter in parameters):
            raise ValueError("optimizer parameters must be Tensors with requires_grad enabled")
        if not _is_number(learning_rate) or learning_rate <= 0:
            raise ValueError("learning rate must be a positive finite number")
        if kind not in ("sgd", "adam"):
            raise ValueError("unsupported optimizer")
        if not 0 <= beta1 < 1 or not 0 <= beta2 < 1 or not _is_number(epsilon) or epsilon <= 0:
            raise ValueError("invalid Adam optimizer parameters")
        self.kind = kind
        self.parameters = list(parameters)
        self.learning_rate = float(learning_rate)
        self.beta1 = float(beta1)
        self.beta2 = float(beta2)
        self.epsilon = float(epsilon)
        self.steps = 0
        self.first_moment = [_zeros_like(parameter.data) for parameter in parameters]
        self.second_moment = [_zeros_like(parameter.data) for parameter in parameters]

    def step(self):
        self.steps += 1
        for index, parameter in enumerate(self.parameters):
            gradient = parameter.grad
            if gradient is None:
                continue
            if self.kind == "sgd":
                parameter.data = _map2(
                    parameter.data, gradient,
                    lambda value, grad: value - self.learning_rate * grad,
                )
                continue
            self.first_moment[index] = _map2(
                self.first_moment[index], gradient,
                lambda moment, grad: self.beta1 * moment + (1 - self.beta1) * grad,
            )
            self.second_moment[index] = _map2(
                self.second_moment[index], gradient,
                lambda moment, grad: self.beta2 * moment + (1 - self.beta2) * grad * grad,
            )
            first_scale = 1 - self.beta1 ** self.steps
            second_scale = 1 - self.beta2 ** self.steps
            parameter.data = _map2(
                parameter.data,
                _map2(
                    self.first_moment[index],
                    self.second_moment[index],
                    lambda first, second: (first / first_scale) / (math.sqrt(second / second_scale) + self.epsilon),
                ),
                lambda value, update: value - self.learning_rate * update,
            )

    def zero_grad(self):
        for parameter in self.parameters:
            parameter.zero_grad()


def dense_layer(input_size, output_size, seed=42):
    for label, value in (("input_size", input_size), ("output_size", output_size)):
        if not isinstance(value, int) or isinstance(value, bool) or not 1 <= value <= 4096:
            raise ValueError(f"{label} must be an integer from 1 to 4096")
    if input_size * output_size > 1_000_000:
        raise ValueError("dense layer has too many weights (maximum 1000000)")
    if not isinstance(seed, int) or isinstance(seed, bool):
        raise ValueError("dense layer seed must be an integer")
    rng = random.Random(seed)
    scale = math.sqrt(6.0 / (input_size + output_size))
    weights = [[rng.uniform(-scale, scale) for _ in range(output_size)] for _ in range(input_size)]
    return {
        "kind": "dense_layer",
        "input_size": input_size,
        "output_size": output_size,
        "weights": Tensor(weights, requires_grad=True),
        "bias": Tensor([0.0 for _ in range(output_size)], requires_grad=True),
    }


def dense_forward(layer, inputs):
    if not isinstance(layer, dict) or layer.get("kind") != "dense_layer":
        raise ValueError("dense_forward expects a dense_layer value")
    if not isinstance(inputs, Tensor):
        raise ValueError("dense_forward inputs must be a Tensor")
    if len(inputs.shape) not in (1, 2) or inputs.shape[-1] != layer["input_size"]:
        raise ValueError("dense_forward input shape does not match layer")
    return (inputs @ layer["weights"]) + layer["bias"]
