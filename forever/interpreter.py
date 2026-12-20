"""Tree-walking interpreter for Forever v0.7."""
import csv
import copy
import json
import math
import random
from pathlib import Path
from dataclasses import dataclass, field
from .errors import ForeverError, RuntimeError as ForeverRuntimeError
from .neural import NeuralNetworkMixin
from .agents import AgentRuntimeMixin

@dataclass
class ForeverObject:
    class_name: str
    fields: dict = field(default_factory=dict)


@dataclass(frozen=True)
class SuperProxy:
    instance: ForeverObject
    start_class: str | None


@dataclass(frozen=True)
class ForeverFunction:
    interpreter: object
    name: str


@dataclass
class ForeverIterator:
    source: object
    index: int = 0
    done: bool = False

    def __iter__(self):
        return self

    def __next__(self):
        if self.done or self.index >= len(self.source):
            self.done = True
            raise StopIteration
        value = self.source[self.index]
        self.index += 1
        return value


@dataclass
class ForeverGenerator:
    iterator: object
    done: bool = False

    def __iter__(self):
        return self

    def __next__(self):
        if self.done:
            raise StopIteration
        try:
            return next(self.iterator)
        except StopIteration:
            self.done = True
            raise
        except Exception:
            self.done = True
            raise

    def close(self):
        if self.done:
            return
        self.done = True
        close = getattr(self.iterator, "close", None)
        if close is not None:
            close()


def _validate_json_value(value, depth=0, active=None):
    if depth > 64:
        raise ValueError("JSON nesting exceeds maximum depth 64")
    if active is None:
        active = set()
    if isinstance(value, str):
        if any(0xd800 <= ord(character) <= 0xdfff for character in value):
            raise ValueError("unpaired Unicode surrogate in JSON string")
        return
    if isinstance(value, list):
        identity = id(value)
        if identity in active:
            raise ValueError("cyclic values are not JSON-compatible")
        active.add(identity)
        for item in value:
            _validate_json_value(item, depth + 1, active)
        active.remove(identity)
        return
    if isinstance(value, dict):
        identity = id(value)
        if identity in active:
            raise ValueError("cyclic values are not JSON-compatible")
        active.add(identity)
        for key, item in value.items():
            if not isinstance(key, str):
                raise ValueError("JSON object keys must be strings")
            _validate_json_value(key, depth + 1, active)
            _validate_json_value(item, depth + 1, active)
        active.remove(identity)
        return
    if value is None or isinstance(value, (bool, int, float)):
        return
    raise ValueError(f"unsupported JSON value type: {type(value).__name__}")


def _match_values_equal(left, right):
    """Compare the primitive literal values permitted by match cases."""
    if isinstance(left, bool) or isinstance(right, bool):
        return isinstance(left, bool) and isinstance(right, bool) and left is right
    if left is None or right is None:
        return left is None and right is None
    if isinstance(left, (int, float)) and isinstance(right, (int, float)):
        return left == right
    return isinstance(left, str) and isinstance(right, str) and left == right

def _match_pattern(pattern, value):
    """Return case-local bindings on success, or None when the pattern fails."""
    if not isinstance(pattern, tuple):
        return {} if _match_values_equal(value, pattern) else None
    kind = pattern[0]
    if kind == "wildcard":
        return {}
    if kind == "bind":
        return {pattern[1]: value}
    if kind == "list_pattern":
        if not isinstance(value, list) or len(value) != len(pattern[1]):
            return None
        bindings = {}
        for child, item in zip(pattern[1], value):
            matched = _match_pattern(child, item)
            if matched is None:
                return None
            bindings.update(matched)
        return bindings
    return None


def _strict_json_loads(text):
    def reject_constant(value):
        raise ValueError(f"non-standard JSON constant: {value}")

    def reject_duplicate_keys(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"duplicate JSON object key: {key}")
            result[key] = value
        return result

    value = json.loads(
        text,
        parse_constant=reject_constant,
        object_pairs_hook=reject_duplicate_keys,
    )
    _validate_json_value(value)
    return value

class _BreakSignal(Exception):
    pass

class _ContinueSignal(Exception):
    pass

class _ReturnSignal(Exception):
    def __init__(self, value):
        self.value = value

class Interpreter(AgentRuntimeMixin, NeuralNetworkMixin):
    def __init__(self, output=print, project_root=None, tools=None, max_tool_calls=100,
                 ffi_registry=None, ffi_enabled=False, max_ffi_calls=100,
                 debugger=None, source_locations=None, _module_state=None):
        self.variables = {}
        self.variable_types = {}
        self.scope_types = {}
        self.typed_lists = {}
        self.scopes = []
        self.functions = {}
        self.classes = {}
        self.interfaces = {}
        self.module_exports = {}
        self.output = output
        self.project_root = Path(project_root or Path.cwd()).resolve()
        self.module_origin = None
        self._module_state = _module_state or {
            "stack": [], "loading": set(), "cache": {}, "tool_calls": [0],
            "ffi_calls": [0], "ffi_audit": [],
        }
        self.module_stack = self._module_state["stack"]
        self.imported_modules = set()
        self.loading_modules = self._module_state["loading"]
        self.module_cache = self._module_state["cache"]
        self._tool_call_state = self._module_state["tool_calls"]
        self._ffi_call_state = self._module_state["ffi_calls"]
        self.ffi_audit_log = self._module_state["ffi_audit"]
        self.tools = dict(tools or {})
        if any(not isinstance(name, str) or not callable(tool) for name, tool in self.tools.items()):
            raise ValueError('tools must map string names to callable host tools')
        if not isinstance(max_tool_calls, int) or isinstance(max_tool_calls, bool) or max_tool_calls < 0:
            raise ValueError('max_tool_calls must be a non-negative integer')
        self.max_tool_calls = max_tool_calls
        if not isinstance(ffi_enabled, bool):
            raise ValueError("ffi_enabled must be a Boolean")
        if not isinstance(max_ffi_calls, int) or isinstance(max_ffi_calls, bool) or max_ffi_calls < 0:
            raise ValueError("max_ffi_calls must be a non-negative integer")
        self.ffi_enabled = ffi_enabled
        self.max_ffi_calls = max_ffi_calls
        self.ffi_registry = self._validate_ffi_registry(ffi_registry)
        self.loop_depth = 0
        self.debugger = debugger
        self.source_locations = dict(source_locations or {})
        self.call_depth = 0

    @property
    def tool_call_count(self):
        return self._tool_call_state[0]

    @tool_call_count.setter
    def tool_call_count(self, value):
        self._tool_call_state[0] = value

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
        except UnicodeDecodeError as exc:
            raise ForeverRuntimeError(f"Text file is not valid UTF-8: {relative_path!r}") from exc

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

    def _import_module(self, relative_path, alias=None):
        if relative_path.startswith("package:"):
            if alias is None:
                raise ForeverRuntimeError("Package imports require a namespace alias")
            package_name = relative_path[len("package:"):]
            try:
                from .packages import PackageError, resolve_package_entry
                requested = resolve_package_entry(self.project_root, package_name)
            except PackageError as exc:
                raise ForeverRuntimeError(str(exc)) from exc
        else:
            base = (
                self.module_stack[-1].parent if self.module_stack
                else self.module_origin.parent if self.module_origin
                else self.project_root
            )
            requested = (base / relative_path).resolve()
            if requested.suffix != ".fr":
                raise ForeverRuntimeError("Imported modules must use the .fr extension")
            if not requested.is_relative_to(self.project_root):
                raise ForeverRuntimeError("Module imports must stay inside the project directory")
        if alias is not None:
            if requested in self.module_cache:
                return self.module_cache[requested]
            if requested in self.loading_modules:
                chain = " -> ".join(path.name for path in [*self.module_stack, requested])
                raise ForeverRuntimeError(f"Circular module import: {chain}")
        else:
            if requested in self.imported_modules:
                return None
            if requested in self.loading_modules:
                chain = " -> ".join(path.name for path in [*self.module_stack, requested])
                raise ForeverRuntimeError(f"Circular module import: {chain}")
        if not requested.is_file():
            raise ForeverRuntimeError(f"Module not found: {relative_path}")
        try:
            source = requested.read_text(encoding="utf-8")
        except OSError as exc:
            raise ForeverRuntimeError(f"Cannot read module {relative_path!r}: {exc}") from exc

        from .lexer import Lexer
        from .parser import Parser
        statements = Parser(Lexer(source).tokenize()).parse()
        self.loading_modules.add(requested)
        self.module_stack.append(requested)
        if alias is not None:
            child = Interpreter(
                output=self.output,
                project_root=self.project_root,
                tools=self.tools,
                max_tool_calls=self.max_tool_calls,
                ffi_registry=self.ffi_registry,
                ffi_enabled=self.ffi_enabled,
                max_ffi_calls=self.max_ffi_calls,
                _module_state=self._module_state,
            )
            child.module_origin = requested
            child.tool_call_count = self.tool_call_count
            try:
                child.run(statements)
                self.tool_call_count = child.tool_call_count
                namespace = dict(child.module_exports)
                self.module_cache[requested] = namespace
                self.imported_modules.add(requested)
                return namespace
            finally:
                self.module_stack.pop()
                self.loading_modules.remove(requested)
        caller_scopes = self.scopes
        self.scopes = []
        try:
            self.run(statements)
            self.imported_modules.add(requested)
        finally:
            self.scopes = caller_scopes
            self.module_stack.pop()
            self.loading_modules.remove(requested)
        return None

    def _get_variable(self, name):
        for scope in reversed(self.scopes):
            if name in scope:
                return scope[name]
        if name in self.variables:
            return self.variables[name]
        raise ForeverRuntimeError(f"Undefined variable: {name}")

    def _check_declared_type(self, name, value, declared_type):
        if declared_type.startswith("list<") and declared_type.endswith(">"):
            element_type = declared_type[5:-1]
            valid = isinstance(value, list)
            if valid:
                for item in value:
                    self._check_declared_type(name + " item", item, element_type)
        elif declared_type.startswith("dict<") and declared_type.endswith(">"):
            inner = declared_type[5:-1]
            depth = 0
            separator = -1
            for index, character in enumerate(inner):
                if character == "<":
                    depth += 1
                elif character == ">":
                    depth -= 1
                elif character == "," and depth == 0:
                    separator = index
                    break
            if separator < 0:
                raise ForeverRuntimeError(f"Invalid declared dictionary type: {declared_type}")
            key_type, value_type = inner[:separator], inner[separator + 1:]
            valid = isinstance(value, dict)
            if valid:
                for key, item in value.items():
                    self._check_declared_type(name + " key", key, key_type)
                    self._check_declared_type(name + " value", item, value_type)
        else:
            valid = {
                "int": lambda item: isinstance(item, int) and not isinstance(item, bool),
                "float": lambda item: isinstance(item, (int, float)) and not isinstance(item, bool),
                "string": lambda item: isinstance(item, str),
                "bool": lambda item: isinstance(item, bool),
            }[declared_type](value)
        if not valid:
            raise ForeverRuntimeError(
                f"Variable {name!r} must be {declared_type}, got {self._runtime_type_name(value)}"
            )

    @staticmethod
    def _runtime_type_name(value):
        if isinstance(value, bool):
            return "bool"
        if isinstance(value, int):
            return "int"
        if isinstance(value, float):
            return "float"
        if isinstance(value, str):
            return "string"
        if value is None:
            return "null"
        if isinstance(value, list):
            return "list"
        if isinstance(value, dict):
            return "dictionary"
        return type(value).__name__

    def _set_variable(self, name, value, declare=False):
        if declare and self.scopes:
            self.scopes[-1][name] = value
            return
        if not declare:
            for scope in reversed(self.scopes):
                if name in scope:
                    expected = self.scope_types.get(id(scope), {}).get(name)
                    if expected:
                        self._check_declared_type(name, value, expected)
                        if expected.startswith("list<"):
                            self.typed_lists[id(value)] = (value, expected[5:-1])
                    scope[name] = value
                    return
            if name not in self.variables:
                raise ForeverRuntimeError(f"Cannot assign to undefined variable: {name}")
            expected = self.variable_types.get(name)
            if expected:
                self._check_declared_type(name, value, expected)
                if expected.startswith("list<"):
                    self.typed_lists[id(value)] = (value, expected[5:-1])
        self.variables[name] = value

    def _declare_typed_variable(self, declared_type, name, value):
        self._check_declared_type(name, value, declared_type)
        self._set_variable(name, value, declare=True)
        if self.scopes:
            self.scope_types.setdefault(id(self.scopes[-1]), {})[name] = declared_type
        else:
            self.variable_types[name] = declared_type
        if declared_type.startswith("list<"):
            self.typed_lists[id(value)] = (value, declared_type[5:-1])

    def execute(self, statement):
        if self.debugger is not None:
            location = self.source_locations.get(id(statement))
            if location is not None:
                self.debugger.before_statement(statement, self, location)
        kind = statement[0]
        if kind == "import":
            alias = statement[2] if len(statement) > 2 else None
            namespace = self._import_module(statement[1], alias)
            if alias is not None:
                self._set_variable(alias, namespace, declare=True)
        elif kind == "export":
            if not self.module_stack or self.scopes:
                raise ForeverRuntimeError("'export' is only allowed at the top level of an imported module")
            declaration = statement[1]
            declaration_kind = declaration[0]
            if declaration_kind == "function":
                name = declaration[1]
                if name in self.module_exports:
                    raise ForeverRuntimeError(f"Duplicate export: {name}")
                self.execute(declaration)
                self.module_exports[name] = ForeverFunction(self, name)
            elif declaration_kind in ("let", "typed_let"):
                name = declaration[1] if declaration_kind == "let" else declaration[2]
                if name in self.module_exports:
                    raise ForeverRuntimeError(f"Duplicate export: {name}")
                self.execute(declaration)
                self.module_exports[name] = self._get_variable(name)
            else:
                raise ForeverRuntimeError("Only functions and variables can be exported in this version")
        elif kind == "function":
            self.functions[statement[1]] = (statement[2], statement[3])
        elif kind == "interface":
            interface_name = statement[1]
            if interface_name in self.interfaces or interface_name in self.classes:
                raise ForeverRuntimeError(f"Type already defined: {interface_name}")
            self.interfaces[interface_name] = dict(statement[2])
        elif kind == "class":
            class_name = statement[1]
            if class_name in self.classes or class_name in self.interfaces:
                raise ForeverRuntimeError(f"Type already defined: {class_name}")
            parent_name = statement[2]
            if parent_name is not None and parent_name not in self.classes:
                raise ForeverRuntimeError(
                    f"Parent class {parent_name!r} must be defined before {class_name!r}"
                )
            interface_names = statement[4]
            for interface_name in interface_names:
                if interface_name not in self.interfaces:
                    raise ForeverRuntimeError(
                        f"Interface {interface_name!r} must be defined before {class_name!r}"
                    )
            self.classes[class_name] = {
                "parent": parent_name,
                "methods": {
                    name: (parameters, body)
                    for name, parameters, body in statement[3]
                },
            }
            try:
                for interface_name in interface_names:
                    for method_name, parameters in self.interfaces[interface_name].items():
                        found = self._find_method(class_name, method_name)
                        if found is None:
                            raise ForeverRuntimeError(
                                f"Class {class_name!r} does not implement {interface_name!r}: missing method {method_name!r}"
                            )
                        (actual_parameters, _), _owner = found
                        if len(actual_parameters) != len(parameters):
                            raise ForeverRuntimeError(
                                f"Class {class_name!r} method {method_name!r} must accept {len(parameters)} argument(s) for interface {interface_name!r}"
                            )
            except Exception:
                self.classes.pop(class_name, None)
                raise
        elif kind == "member_assign":
            target = self.evaluate(statement[1])
            if not isinstance(target, ForeverObject):
                raise ForeverRuntimeError("Fields can only be assigned on Forever objects")
            target.fields[statement[2]] = self.evaluate(statement[3])
        elif kind == "try":
            try:
                self.run(statement[1])
            except ForeverError as exc:
                self._set_variable(statement[2], str(exc), declare=True)
                self.run(statement[3])
        elif kind == "break":
            if self.loop_depth == 0:
                raise ForeverRuntimeError("'break' can only be used inside a loop")
            raise _BreakSignal()
        elif kind == "continue":
            if self.loop_depth == 0:
                raise ForeverRuntimeError("'continue' can only be used inside a loop")
            raise _ContinueSignal()
        elif kind == "return":
            if not self.scopes:
                raise ForeverRuntimeError("'return' can only be used inside a function")
            raise _ReturnSignal(self.evaluate(statement[1]))
        elif kind == "yield":
            raise ForeverRuntimeError("'yield' can only be used while resuming a generator")
        elif kind == "destructure_let":
            value = self.evaluate(statement[2])
            names = statement[1]
            if not isinstance(value, list) or len(value) != len(names):
                raise ForeverRuntimeError(
                    f"List destructuring expects a list with exactly {len(names)} item(s)"
                )
            # Validate the entire shape before binding anything.
            for name, item in zip(names, value):
                self._set_variable(name, item, declare=True)
        elif kind == "let":
            self._set_variable(statement[1], self.evaluate(statement[2]), declare=True)
        elif kind == "typed_let":
            self._declare_typed_variable(statement[1], statement[2], self.evaluate(statement[3]))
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
        elif kind == "match":
            selected = self.evaluate(statement[1])
            body = statement[3]
            bindings = {}
            for pattern, case_body in statement[2]:
                matched = _match_pattern(pattern, selected)
                if matched is not None:
                    body = case_body
                    bindings = matched
                    break
            if body is not None:
                if bindings:
                    local_scope = dict(bindings)
                    self.scopes.append(local_scope)
                    try:
                        self.run(body)
                    finally:
                        self.scopes.pop()
                        self.scope_types.pop(id(local_scope), None)
                else:
                    self.run(body)
        elif kind == "while":
            self.loop_depth += 1
            try:
                while self.evaluate(statement[1]):
                    try:
                        self.run(statement[2])
                    except _ContinueSignal:
                        continue
                    except _BreakSignal:
                        break
            finally:
                self.loop_depth -= 1
        elif kind == "for_c":
            self.execute(statement[1])
            self.loop_depth += 1
            try:
                while self.evaluate(statement[2]):
                    try:
                        self.run(statement[4])
                    except _ContinueSignal:
                        pass
                    except _BreakSignal:
                        break
                    self.execute(statement[3])
            finally:
                self.loop_depth -= 1
        elif kind == "for":
            iterable = self.evaluate(statement[2])
            iterator = iterable if isinstance(iterable, ForeverIterator) else self._make_iterator(iterable)
            self.loop_depth += 1
            try:
                while True:
                    result = self._iterator_next(iterator)
                    if result["done"]:
                        break
                    self._set_variable(statement[1], result["value"], declare=True)
                    try:
                        self.run(statement[3])
                    except _ContinueSignal:
                        continue
                    except _BreakSignal:
                        self._close_iterator(iterator)
                        break
            finally:
                self._close_iterator(iterator)
                self.loop_depth -= 1

    @staticmethod
    def _make_iterator(value):
        if isinstance(value, (ForeverIterator, ForeverGenerator)):
            return value
        if isinstance(value, (list, tuple, str)):
            return ForeverIterator(value)
        if isinstance(value, dict):
            return ForeverIterator(list(value.keys()))
        raise ForeverRuntimeError("iter expects a list, string, dictionary, or iterator")

    @staticmethod
    def _close_iterator(iterator):
        close = getattr(iterator, "close", None)
        if close is not None:
            close()

    def _iterator_next(self, iterator):
        if isinstance(iterator, ForeverGenerator):
            if iterator.done:
                return {"done": True, "value": None}
            try:
                return {"done": False, "value": next(iterator)}
            except StopIteration:
                return {"done": True, "value": None}
        if iterator.done:
            return {"done": True, "value": None}
        source = iterator.source
        if iterator.index >= len(source):
            iterator.done = True
            return {"done": True, "value": None}
        value = source[iterator.index]
        iterator.index += 1
        return {"done": False, "value": value}

    @staticmethod
    def _contains_yield(statements):
        for node in statements:
            kind = node[0]
            if kind == "yield":
                return True
            if kind == "if":
                if Interpreter._contains_yield(node[2]) or (
                    node[3] is not None and Interpreter._contains_yield(node[3])
                ):
                    return True
            elif kind == "while":
                if Interpreter._contains_yield(node[2]):
                    return True
            elif kind == "for":
                if Interpreter._contains_yield(node[3]):
                    return True
            elif kind == "for_c":
                if Interpreter._contains_yield(node[4]):
                    return True
            elif kind == "match":
                if any(Interpreter._contains_yield(body) for _pattern, body in node[2]):
                    return True
                if node[3] is not None and Interpreter._contains_yield(node[3]):
                    return True
            elif kind == "try":
                if Interpreter._contains_yield(node[1]) or Interpreter._contains_yield(node[3]):
                    return True
        return False

    def _generator_body(self, local_scope, statements):
        base_depth = len(self.scopes)
        self.scopes.append(local_scope)
        try:
            try:
                yield from self._run_generator_statements(statements, base_depth)
            except _ReturnSignal:
                return
        finally:
            if len(self.scopes) > base_depth:
                del self.scopes[base_depth:]

    def _run_generator_statements(self, statements, base_depth):
        for statement in statements:
            kind = statement[0]
            if kind == "yield":
                value = self.evaluate(statement[1])
                suspended_scopes = self.scopes[base_depth:]
                del self.scopes[base_depth:]
                try:
                    yield value
                finally:
                    self.scopes.extend(suspended_scopes)
            elif kind == "if":
                branch = statement[2] if self.evaluate(statement[1]) else statement[3]
                if branch is not None:
                    yield from self._run_generator_statements(branch, base_depth)
            elif kind == "while":
                self.loop_depth += 1
                try:
                    while self.evaluate(statement[1]):
                        try:
                            yield from self._run_generator_statements(statement[2], base_depth)
                        except _ContinueSignal:
                            continue
                        except _BreakSignal:
                            break
                finally:
                    self.loop_depth -= 1
            elif kind == "for":
                iterator = self._make_iterator(self.evaluate(statement[2]))
                self.loop_depth += 1
                try:
                    while True:
                        result = self._iterator_next(iterator)
                        if result["done"]:
                            break
                        self._set_variable(statement[1], result["value"], declare=True)
                        try:
                            yield from self._run_generator_statements(statement[3], base_depth)
                        except _ContinueSignal:
                            continue
                        except _BreakSignal:
                            self._close_iterator(iterator)
                            break
                finally:
                    self._close_iterator(iterator)
                    self.loop_depth -= 1
            elif kind == "for_c":
                self.execute(statement[1])
                self.loop_depth += 1
                try:
                    while self.evaluate(statement[2]):
                        try:
                            yield from self._run_generator_statements(statement[4], base_depth)
                        except _ContinueSignal:
                            pass
                        except _BreakSignal:
                            break
                        self.execute(statement[3])
                finally:
                    self.loop_depth -= 1
            elif kind == "try":
                try:
                    yield from self._run_generator_statements(statement[1], base_depth)
                except ForeverError as exc:
                    self._set_variable(statement[2], str(exc), declare=True)
                    yield from self._run_generator_statements(statement[3], base_depth)
            elif kind == "match":
                selected = self.evaluate(statement[1])
                body = statement[3]
                bindings = {}
                for pattern, case_body in statement[2]:
                    matched = _match_pattern(pattern, selected)
                    if matched is not None:
                        body, bindings = case_body, matched
                        break
                if body is not None:
                    if bindings:
                        scope = dict(bindings)
                        self.scopes.append(scope)
                        try:
                            yield from self._run_generator_statements(body, base_depth)
                        finally:
                            if self.scopes and self.scopes[-1] is scope:
                                self.scopes.pop()
                    else:
                        yield from self._run_generator_statements(body, base_depth)
            else:
                self.execute(statement)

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

    @staticmethod
    def _validate_ffi_registry(registry):
        allowed_types = {"i64", "f64", "bool", "string", "void"}
        if registry is None:
            return {}
        if not isinstance(registry, dict):
            raise ValueError("ffi_registry must be a mapping of logical library names")
        normalized = {}
        for library, symbols in registry.items():
            if not isinstance(library, str) or not library or not isinstance(symbols, dict):
                raise ValueError("FFI library names must be non-empty strings mapped to symbol tables")
            normalized_symbols = {}
            for symbol, metadata in symbols.items():
                if not isinstance(symbol, str) or not symbol or not isinstance(metadata, dict):
                    raise ValueError("FFI symbols must have non-empty names and metadata")
                argument_types = metadata.get("args")
                return_type = metadata.get("returns")
                callable_value = metadata.get("callable")
                capability = metadata.get("capability")
                if (
                    not isinstance(argument_types, (list, tuple))
                    or any(not isinstance(item, str) or item not in allowed_types - {"void"} for item in argument_types)
                ):
                    raise ValueError(f"Invalid argument signature for FFI symbol {library}.{symbol}")
                if not isinstance(return_type, str) or return_type not in allowed_types or not callable(callable_value):
                    raise ValueError(f"Invalid return type or host callable for FFI symbol {library}.{symbol}")
                if not isinstance(capability, str) or not capability:
                    raise ValueError(f"FFI symbol {library}.{symbol} requires a capability label")
                normalized_symbols[symbol] = {
                    "args": tuple(argument_types),
                    "returns": return_type,
                    "callable": callable_value,
                    "capability": capability,
                }
            normalized[library] = normalized_symbols
        return normalized

    @staticmethod
    def _validate_ffi_value(value, type_name, label):
        if type_name == "i64":
            if not isinstance(value, int) or isinstance(value, bool) or not -(2 ** 63) <= value < 2 ** 63:
                raise ForeverRuntimeError(f"{label} must be a signed 64-bit integer")
            return value
        if type_name == "f64":
            if type(value) is not float:
                raise ForeverRuntimeError(f"{label} must be a floating-point number")
            if not math.isfinite(value):
                raise ForeverRuntimeError(f"{label} must be finite")
            return value
        if type_name == "bool":
            if not isinstance(value, bool):
                raise ForeverRuntimeError(f"{label} must be a Boolean")
            return value
        if type_name == "string":
            if not isinstance(value, str):
                raise ForeverRuntimeError(f"{label} must be a string")
            try:
                value.encode("utf-8", errors="strict")
            except UnicodeEncodeError as exc:
                raise ForeverRuntimeError(f"{label} must contain valid UTF-8 text") from exc
            return value
        if type_name == "void":
            if value is not None:
                raise ForeverRuntimeError(f"{label} must be void")
            return None
        raise ForeverRuntimeError(f"Unsupported FFI type: {type_name}")

    def _call_ffi(self, arguments):
        if not self.ffi_enabled:
            raise ForeverRuntimeError("FFI is disabled by the host")
        if len(arguments) != 3:
            raise ForeverRuntimeError("ffi_call expects library name, symbol name, and an argument list")
        library, symbol, values = arguments
        if not isinstance(library, str) or not isinstance(symbol, str):
            raise ForeverRuntimeError("FFI library and symbol names must be strings")
        if not isinstance(values, list):
            raise ForeverRuntimeError("FFI arguments must be a list")
        symbols = self.ffi_registry.get(library)
        if symbols is None or symbol not in symbols:
            raise ForeverRuntimeError(f"FFI symbol is not allowlisted: {library}.{symbol}")
        metadata = symbols[symbol]
        if len(values) != len(metadata["args"]):
            raise ForeverRuntimeError(
                f"FFI symbol {library}.{symbol} expects {len(metadata['args'])} argument(s), got {len(values)}"
            )
        converted = [
            self._validate_ffi_value(value, type_name, f"FFI argument {index + 1}")
            for index, (value, type_name) in enumerate(zip(values, metadata["args"]))
        ]
        if self._ffi_call_state[0] >= self.max_ffi_calls:
            raise ForeverRuntimeError("FFI call limit reached")
        self._ffi_call_state[0] += 1
        self.ffi_audit_log.append({
            "library": library,
            "symbol": symbol,
            "capability": metadata["capability"],
        })
        try:
            result = metadata["callable"](*converted)
        except Exception as exc:
            raise ForeverRuntimeError(f"FFI call {library}.{symbol} failed: {exc}") from exc
        return self._validate_ffi_value(result, metadata["returns"], "FFI return value")

    def _call_builtin(self, name, arguments):
        if name == "ffi_call":
            return self._call_ffi(arguments)
        if name in ("agent", "task_create", "task_update", "task_run", "task_run_steps", "agent_call", "agent_remember", "agent_recall", "agent_memory"):
            return self._call_agent_builtin(name, arguments)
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
        if name == "json_parse":
            if len(arguments) != 1 or not isinstance(arguments[0], str):
                raise ForeverRuntimeError("json_parse expects one string argument")

            try:
                return _strict_json_loads(arguments[0])
            except (json.JSONDecodeError, ValueError) as exc:
                raise ForeverRuntimeError(f"Invalid JSON text: {exc}") from exc
        if name == "json_stringify":
            if len(arguments) != 1:
                raise ForeverRuntimeError("json_stringify expects 1 argument")
            try:
                _validate_json_value(arguments[0])
                return json.dumps(arguments[0], allow_nan=False, ensure_ascii=False, separators=(",", ":"))
            except (TypeError, ValueError) as exc:
                raise ForeverRuntimeError(f"Value must contain JSON-compatible values: {exc}") from exc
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
                _validate_json_value(model)
                content = json.dumps(model, allow_nan=False, ensure_ascii=False, separators=(",", ":"))
            except (TypeError, ValueError) as exc:
                raise ForeverRuntimeError(f"Model must contain JSON-compatible values: {exc}") from exc
            return self._write_text(arguments[0], content)
        if name == "load_model":
            if len(arguments) != 1:
                raise ForeverRuntimeError("load_model expects 1 argument")
            try:
                model = _strict_json_loads(self._read_text(arguments[0]))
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
        if name == "iter":
            if len(arguments) != 1:
                raise ForeverRuntimeError("iter expects one list, string, dictionary, or iterator")
            value = arguments[0]
            if isinstance(value, (ForeverIterator, ForeverGenerator)):
                return value
            return self._make_iterator(value)
        if name == "next":
            if len(arguments) != 1 or not isinstance(arguments[0], (ForeverIterator, ForeverGenerator)):
                raise ForeverRuntimeError("next expects one iterator")
            return self._iterator_next(arguments[0])
        if name == "length":
            if len(arguments) != 1 or not isinstance(arguments[0], (list, str, dict)):
                raise ForeverRuntimeError("length expects one list, string, or dictionary")
            return len(arguments[0])
        if name == "append":
            if len(arguments) != 2 or not isinstance(arguments[0], list):
                raise ForeverRuntimeError("append expects a list and one value")
            target, item = arguments
            typed = self.typed_lists.get(id(target))
            if typed and typed[0] is target:
                self._check_declared_type("list item", item, typed[1])
            target.append(item)
            return target
        if name == "pop":
            if len(arguments) != 1 or not isinstance(arguments[0], list):
                raise ForeverRuntimeError("pop expects one list")
            if not arguments[0]:
                raise ForeverRuntimeError("pop cannot remove an item from an empty list")
            return arguments[0].pop()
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
            if isinstance(value, ForeverIterator):
                return "iterator"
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

    def _find_method(self, class_name, method_name, start_class=...):
        current = class_name if start_class is ... else start_class
        while current is not None:
            class_info = self.classes[current]
            if method_name in class_info["methods"]:
                return class_info["methods"][method_name], current
            current = class_info["parent"]
        return None

    def _invoke_method(self, instance, method_name, arguments, start_class=...):
        found = self._find_method(instance.class_name, method_name, start_class)
        if found is None:
            raise ForeverRuntimeError(
                f"Class {instance.class_name!r} has no method {method_name!r}"
            )
        (parameters, body), owner_class = found
        if len(arguments) != len(parameters):
            raise ForeverRuntimeError(
                f"Method {method_name!r} expects {len(parameters)} argument(s), got {len(arguments)}"
            )
        parent_class = self.classes[owner_class]["parent"]
        local_scope = {
            "this": instance,
            "super": SuperProxy(instance, parent_class),
            **dict(zip(parameters, arguments)),
        }
        self.scopes.append(local_scope)
        self.call_depth += 1
        try:
            try:
                self.run(body)
            except _ReturnSignal as signal:
                return signal.value
            return None
        finally:
            self.call_depth -= 1
            self.scopes.pop()
            self.scope_types.pop(id(local_scope), None)

    def _instantiate(self, class_name, arguments):
        if class_name not in self.classes:
            raise ForeverRuntimeError(f"Undefined class: {class_name}")
        instance = ForeverObject(class_name)
        constructor = self._find_method(class_name, "init")
        if constructor is not None:
            self._invoke_method(instance, "init", arguments)
        elif arguments:
            raise ForeverRuntimeError(
                f"Class {class_name!r} has no constructor and accepts no arguments"
            )
        return instance

    def _call_function(self, name, arguments):
        builtins = {"nn_create_classifier", "nn_classify", "nn_classify_many", "nn_classification_evaluate", "nn_train_early_stop", "nn_train_batches", "nn_create_deep", "nn_create", "nn_predict", "nn_predict_many", "nn_evaluate", "nn_train", "load_csv", "train_test_split", "mse", "accuracy", "precision", "recall", "f1_score", "type_of", "length", "iter", "next", "ffi_call", "append", "pop", "read_text", "write_text", "file_exists", "sum", "mean", "dot", "zeros", "shape", "transpose", "matmul", "linear_fit", "predict", "json_parse", "json_stringify", "save_model", "load_model", "agent", "task_create", "task_update", "task_run", "task_run_steps", "agent_call", "agent_remember", "agent_recall", "agent_memory"}
        if name in builtins:
            return self._call_builtin(name, arguments)
        if name not in self.functions:
            raise ForeverRuntimeError(f"Undefined function: {name}")
        parameters, body = self.functions[name]
        if len(arguments) != len(parameters):
            raise ForeverRuntimeError(
                f"Function {name!r} expects {len(parameters)} argument(s), got {len(arguments)}"
            )
        local_scope = dict(zip(parameters, arguments))
        if self._contains_yield(body):
            return ForeverGenerator(self._generator_body(local_scope, body))
        self.scopes.append(local_scope)
        self.call_depth += 1
        try:
            try:
                self.run(body)
            except _ReturnSignal as signal:
                return signal.value
            return None
        finally:
            self.call_depth -= 1
            self.scopes.pop()
            self.scope_types.pop(id(local_scope), None)

    def evaluate(self, node):
        kind = node[0]
        if kind == "literal":
            return node[1]
        if kind == "variable":
            return self._get_variable(node[1])
        if kind == "call":
            arguments = [self.evaluate(argument) for argument in node[2]]
            return self._call_function(node[1], arguments)
        if kind == "new":
            arguments = [self.evaluate(argument) for argument in node[2]]
            return self._instantiate(node[1], arguments)
        if kind == "member":
            target = self.evaluate(node[1])
            if isinstance(target, dict):
                if node[2] not in target:
                    raise ForeverRuntimeError(f"Module or dictionary has no member {node[2]!r}")
                return target[node[2]]
            if not isinstance(target, ForeverObject):
                raise ForeverRuntimeError("Only Forever objects and dictionaries have members")
            if node[2] not in target.fields:
                raise ForeverRuntimeError(
                    f"Object of class {target.class_name!r} has no field {node[2]!r}"
                )
            return target.fields[node[2]]
        if kind == "method_call":
            target = self.evaluate(node[1])
            arguments = [self.evaluate(argument) for argument in node[3]]
            if isinstance(target, dict):
                if node[2] not in target:
                    raise ForeverRuntimeError(f"Module or dictionary has no member {node[2]!r}")
                function = target[node[2]]
                if isinstance(function, ForeverFunction):
                    return function.interpreter._call_function(function.name, arguments)
                raise ForeverRuntimeError(f"Module member {node[2]!r} is not callable")
            if isinstance(target, SuperProxy):
                return self._invoke_method(
                    target.instance, node[2], arguments, start_class=target.start_class
                )
            if not isinstance(target, ForeverObject):
                raise ForeverRuntimeError("Methods can only be called on Forever objects or modules")
            return self._invoke_method(target, node[2], arguments)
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
                if isinstance(value, (list, str)):
                    if not isinstance(index, int) or isinstance(index, bool):
                        raise TypeError("sequence index must be an integer")
                    return value[index]
                if isinstance(value, dict):
                    return value[index]
                raise TypeError("only lists, strings, and dictionaries can be indexed")
            except (TypeError, IndexError, KeyError) as exc:
                raise ForeverRuntimeError(f"Cannot access item: {exc}") from exc
        if kind == "unary":
            value = self.evaluate(node[2])
            if node[1] == "not":
                return not value
            try:
                return -value if node[1] == "-" else +value
            except TypeError as exc:
                raise ForeverRuntimeError(f"Cannot apply unary {node[1]!r}: {exc}") from exc
        if kind == "binary":
            op = node[1]
            left = self.evaluate(node[2])
            if op == "and":
                return self.evaluate(node[3]) if left else left
            if op == "or":
                return left if left else self.evaluate(node[3])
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

def run_source(source, output=print, base_dir=None, tools=None, max_tool_calls=100, ffi_registry=None, ffi_enabled=False, max_ffi_calls=100):
    from .lexer import Lexer
    from .parser import Parser
    root = Path(base_dir or Path.cwd()).resolve()
    statements = Parser(Lexer(source).tokenize()).parse()
    Interpreter(output=output, project_root=root, tools=tools, max_tool_calls=max_tool_calls, ffi_registry=ffi_registry, ffi_enabled=ffi_enabled, max_ffi_calls=max_ffi_calls).run(statements)
