"""Semantics-preserving optimization passes for Forever bytecode."""
from copy import deepcopy
from .bytecode import CodeObject, Instruction, compile_ast


_PURE_LITERAL_TYPES = (int, float, str, bool, type(None))


def _constant_value(code, instruction):
    return code.constants[instruction.operand]


def _fold_binary(operator, left, right):
    operations = {
        "+": lambda: left + right,
        "-": lambda: left - right,
        "*": lambda: left * right,
        "/": lambda: left / right,
        "%": lambda: left % right,
        "==": lambda: left == right,
        "!=": lambda: left != right,
        "<": lambda: left < right,
        "<=": lambda: left <= right,
        ">": lambda: left > right,
        ">=": lambda: left >= right,
    }
    if operator not in operations:
        return False, None
    if type(left) not in _PURE_LITERAL_TYPES or type(right) not in _PURE_LITERAL_TYPES:
        return False, None
    try:
        value = operations[operator]()
    except (TypeError, ZeroDivisionError, OverflowError):
        return False, None
    if type(value) not in _PURE_LITERAL_TYPES:
        return False, None
    return True, value


def _fold_unary(operator, value):
    if type(value) not in _PURE_LITERAL_TYPES:
        return False, None
    try:
        if operator == "not":
            result = not value
        elif operator == "-":
            result = -value
        elif operator == "+":
            result = +value
        else:
            return False, None
    except (TypeError, OverflowError):
        return False, None
    if type(result) not in _PURE_LITERAL_TYPES:
        return False, None
    return True, result


def _constant_index(constants, value):
    for index, existing in enumerate(constants):
        if type(existing) is type(value) and existing == value:
            return index
    constants.append(value)
    return len(constants) - 1


def fold_constants(code):
    """Fold safe literal operations and remap control-flow offsets."""
    constants = []
    output = []
    origins = []

    def add_constant(value):
        return _constant_index(constants, value)

    for index, instruction in enumerate(code.instructions):
        opcode, operand = instruction.opcode, instruction.operand
        if opcode == "CONST":
            output.append(Instruction("CONST", add_constant(code.constants[operand])))
            origins.append([index])
            continue
        if opcode == "MATCH_EQ":
            output.append(Instruction("MATCH_EQ", add_constant(code.constants[operand])))
            origins.append([index])
            continue
        if opcode == "BINARY" and len(output) >= 2:
            left_instruction, right_instruction = output[-2:]
            if left_instruction.opcode == "CONST" and right_instruction.opcode == "CONST":
                left = constants[left_instruction.operand]
                right = constants[right_instruction.operand]
                folded, value = _fold_binary(operand, left, right)
                if folded:
                    merged_origins = origins[-2] + origins[-1] + [index]
                    output[-2:] = [Instruction("CONST", add_constant(value))]
                    origins[-2:] = [merged_origins]
                    continue
        if opcode == "UNARY" and output and output[-1].opcode == "CONST":
            folded, value = _fold_unary(
                operand, constants[output[-1].operand]
            )
            if folded:
                merged_origins = origins[-1] + [index]
                output[-1] = Instruction("CONST", add_constant(value))
                origins[-1] = merged_origins
                continue
        output.append(instruction)
        origins.append([index])

    old_to_new = {}
    for new_index, old_indexes in enumerate(origins):
        for old_index in old_indexes:
            old_to_new[old_index] = new_index
    old_to_new[len(code.instructions)] = len(output)

    remapped = []
    for instruction in output:
        opcode, operand = instruction.opcode, instruction.operand
        if opcode == "JUMP" or opcode in ("JUMP_IF_FALSE", "JUMP_IF_TRUE"):
            operand = old_to_new[operand]
        elif opcode == "ITER_NEXT":
            operand = (operand[0], old_to_new[operand[1]])
        remapped.append(Instruction(opcode, operand))

    # Remove constants that were made obsolete by folding.
    compact_constants = []
    compacted = []
    for instruction in remapped:
        if instruction.opcode in ("CONST", "MATCH_EQ"):
            value = constants[instruction.operand]
            operand = _constant_index(compact_constants, value)
            compacted.append(Instruction(instruction.opcode, operand))
        else:
            compacted.append(instruction)
    return CodeObject(
        code.format_version, code.name, tuple(compact_constants), tuple(compacted)
    )

def remove_unreachable(code):
    """Remove unreachable instructions and remap every control-flow target."""
    instructions = code.instructions
    count = len(instructions)
    if not count:
        return code
    reachable = set()
    pending = [0]
    while pending:
        index = pending.pop()
        if index == count or index in reachable:
            continue
        if index < 0 or index > count:
            raise ValueError(f"Invalid bytecode jump target: {index}")
        reachable.add(index)
        instruction = instructions[index]
        opcode, operand = instruction.opcode, instruction.operand
        if opcode == "RETURN":
            continue
        if opcode == "JUMP":
            pending.append(operand)
        elif opcode in ("JUMP_IF_FALSE", "JUMP_IF_TRUE"):
            pending.extend((index + 1, operand))
        elif opcode == "ITER_NEXT":
            pending.extend((index + 1, operand[1]))
        else:
            pending.append(index + 1)

    ordered = sorted(reachable)
    mapping = {old: new for new, old in enumerate(ordered)}
    mapping[count] = len(ordered)
    output = []
    for old in ordered:
        instruction = instructions[old]
        opcode, operand = instruction.opcode, instruction.operand
        if opcode == "JUMP" or opcode in ("JUMP_IF_FALSE", "JUMP_IF_TRUE"):
            operand = mapping[operand]
        elif opcode == "ITER_NEXT":
            operand = (operand[0], mapping[operand[1]])
        output.append(Instruction(opcode, operand))
    return CodeObject(code.format_version, code.name, code.constants, tuple(output))


def optimize_code(code):
    """Apply constant folding followed by control-flow reachability pruning."""
    return remove_unreachable(fold_constants(code))


def _pure_expression(node, parameters):
    kind = node[0]
    if kind == "literal":
        return True
    if kind == "variable":
        return node[1] in parameters
    if kind == "unary":
        return _pure_expression(node[2], parameters)
    if kind == "binary":
        return _pure_expression(node[2], parameters) and _pure_expression(node[3], parameters)
    if kind == "list":
        return all(_pure_expression(item, parameters) for item in node[1])
    if kind == "dict":
        return all(
            _pure_expression(key, parameters) and _pure_expression(value, parameters)
            for key, value in node[1]
        )
    if kind == "index":
        return _pure_expression(node[1], parameters) and _pure_expression(node[2], parameters)
    return False


def _count_parameter_uses(node, parameters, counts):
    if not isinstance(node, tuple):
        return
    if node[0] == "variable" and node[1] in parameters:
        counts[node[1]] += 1
        return
    for item in node[1:]:
        if isinstance(item, tuple):
            _count_parameter_uses(item, parameters, counts)
        elif isinstance(item, list):
            for child in item:
                if isinstance(child, tuple):
                    _count_parameter_uses(child, parameters, counts)


def _substitute(node, replacements):
    if isinstance(node, tuple):
        if node[0] == "variable" and node[1] in replacements:
            return deepcopy(replacements[node[1]])
        return tuple(_substitute(item, replacements) for item in node)
    if isinstance(node, list):
        return [_substitute(item, replacements) for item in node]
    return deepcopy(node)


def _eligible_functions(statements):
    eligible = {}
    for statement in statements:
        if statement[0] != "function":
            continue
        name, parameters, body = statement[1], statement[2], statement[3]
        if len(body) != 1 or body[0][0] != "return":
            continue
        expression = body[0][1]
        parameter_set = set(parameters)
        if not _pure_expression(expression, parameter_set):
            continue
        counts = {parameter: 0 for parameter in parameters}
        _count_parameter_uses(expression, parameter_set, counts)
        if any(count > 1 for count in counts.values()):
            continue
        eligible[name] = (tuple(parameters), expression)
    return eligible


def optimize_ast(statements):
    """Inline tiny pure single-return functions with literal-only arguments."""
    tree = deepcopy(statements)
    functions = _eligible_functions(tree)
    if not functions:
        return tree
    called = set()

    def transform(node):
        if isinstance(node, list):
            result = []
            for child in node:
                updated = transform(child)
                if updated is not None:
                    result.append(updated)
            return result
        if not isinstance(node, tuple):
            return node
        if node[0] == "call" and node[1] in functions:
            parameters, expression = functions[node[1]]
            arguments = node[2]
            if (len(arguments) == len(parameters)
                    and all(arg[0] == "literal" and type(arg[1]) in _PURE_LITERAL_TYPES
                            for arg in arguments)):
                called.add(node[1])
                replacements = dict(zip(parameters, arguments))
                return transform(_substitute(expression, replacements))
        return tuple(transform(item) if isinstance(item, (tuple, list)) else item
                     for item in node)

    transformed = transform(tree)
    return [
        statement for statement in transformed
        if not (statement[0] == "function" and statement[1] in called)
    ]


def compile_optimized(statements, name="<main>"):
    """Inline safe AST functions, compile, then optimize the resulting code."""
    return optimize_code(compile_ast(optimize_ast(statements), name=name))
