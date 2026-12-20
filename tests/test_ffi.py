import math
import tempfile
import unittest
from pathlib import Path

from forever.errors import RuntimeError as ForeverRuntimeError
from forever.interpreter import Interpreter, run_source


class FfiTests(unittest.TestCase):
    def registry(self, calls=None):
        calls = calls if calls is not None else []
        def add(left, right):
            calls.append((left, right))
            return left + right
        return {
            "math_ext": {
                "add_i64": {
                    "args": ["i64", "i64"],
                    "returns": "i64",
                    "callable": add,
                    "capability": "math.add",
                },
                "identity_string": {
                    "args": ["string"],
                    "returns": "string",
                    "callable": lambda value: value,
                    "capability": "text.identity",
                },
                "is_even": {
                    "args": ["i64"],
                    "returns": "bool",
                    "callable": lambda value: value % 2 == 0,
                    "capability": "math.parity",
                },
                "void_call": {
                    "args": [],
                    "returns": "void",
                    "callable": lambda: None,
                    "capability": "test.void",
                },
            }
        }

    def test_ffi_is_disabled_by_default(self):
        with self.assertRaisesRegex(ForeverRuntimeError, "FFI is disabled"):
            run_source('ffi_call("math_ext", "add_i64", [1, 2])')

    def test_host_allowlisted_ffi_call_and_audit(self):
        interpreter = Interpreter(
            output=lambda _value: None,
            ffi_registry=self.registry(),
            ffi_enabled=True,
        )
        from forever.lexer import Lexer
        from forever.parser import Parser
        statements = Parser(Lexer('let answer = ffi_call("math_ext", "add_i64", [20, 22])').tokenize()).parse()
        interpreter.run(statements)
        self.assertEqual(interpreter.variables["answer"], 42)
        self.assertEqual(
            interpreter.ffi_audit_log,
            [{"library": "math_ext", "symbol": "add_i64", "capability": "math.add"}],
        )

    def test_unregistered_library_or_symbol_is_denied(self):
        with self.assertRaisesRegex(ForeverRuntimeError, "not allowlisted"):
            run_source(
                'ffi_call("system", "exec", [])',
                ffi_registry=self.registry(),
                ffi_enabled=True,
            )

    def test_ffi_requires_exact_arity(self):
        with self.assertRaisesRegex(ForeverRuntimeError, "expects 2 argument"):
            run_source(
                'ffi_call("math_ext", "add_i64", [1])',
                ffi_registry=self.registry(),
                ffi_enabled=True,
            )

    def test_ffi_checks_integer_range_and_rejects_boolean_as_integer(self):
        for value in ("true", "9223372036854775808"):
            with self.subTest(value=value):
                with self.assertRaisesRegex(ForeverRuntimeError, "signed 64-bit integer"):
                    run_source(
                        f'ffi_call("math_ext", "add_i64", [{value}, 1])',
                        ffi_registry=self.registry(),
                        ffi_enabled=True,
                    )

    def test_ffi_checks_return_type(self):
        registry = {
            "bad": {
                "wrong": {
                    "args": [],
                    "returns": "i64",
                    "callable": lambda: "not an integer",
                    "capability": "test.bad",
                }
            }
        }
        with self.assertRaisesRegex(ForeverRuntimeError, "signed 64-bit integer"):
            run_source('ffi_call("bad", "wrong", [])', ffi_registry=registry, ffi_enabled=True)

    def test_ffi_rejects_non_finite_float_arguments(self):
        for value in (float("inf"), float("nan")):
            with self.subTest(value=value):
                with self.assertRaisesRegex(ForeverRuntimeError, "finite"):
                    Interpreter._validate_ffi_value(value, "f64", "FFI argument 1")

    def test_ffi_rejects_invalid_utf8_string_arguments(self):
        with self.assertRaisesRegex(ForeverRuntimeError, "valid UTF-8"):
            Interpreter._validate_ffi_value("\ud800", "string", "FFI argument 1")
    def test_ffi_host_exception_becomes_runtime_error(self):
        def fail():
            raise OSError("host failure")
        registry = {
            "test": {
                "fail": {
                    "args": [],
                    "returns": "void",
                    "callable": fail,
                    "capability": "test.fail",
                }
            }
        }
        with self.assertRaisesRegex(ForeverRuntimeError, "FFI call test.fail failed"):
            run_source('ffi_call("test", "fail", [])', ffi_registry=registry, ffi_enabled=True)

    def test_ffi_call_budget_is_enforced(self):
        interpreter = Interpreter(
            output=lambda _value: None,
            ffi_registry=self.registry(),
            ffi_enabled=True,
            max_ffi_calls=1,
        )
        from forever.lexer import Lexer
        from forever.parser import Parser
        statements = Parser(Lexer(
            'ffi_call("math_ext", "add_i64", [1, 2])\nffi_call("math_ext", "add_i64", [3, 4])'
        ).tokenize()).parse()
        with self.assertRaisesRegex(ForeverRuntimeError, "FFI call limit reached"):
            interpreter.run(statements)
        self.assertEqual(len(interpreter.ffi_audit_log), 1)

    def test_module_namespaces_share_ffi_budget(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "ffi_module.fr").write_text(
                'export fn add() { return ffi_call("math_ext", "add_i64", [1, 2]) }',
                encoding="utf-8",
            )
            interpreter = Interpreter(
                output=lambda _value: None,
                project_root=root,
                ffi_registry=self.registry(),
                ffi_enabled=True,
                max_ffi_calls=1,
            )
            from forever.lexer import Lexer
            from forever.parser import Parser
            statements = Parser(Lexer(
                'import "ffi_module.fr" as module\nmodule.add()\nmodule.add()'
            ).tokenize()).parse()
            with self.assertRaisesRegex(ForeverRuntimeError, "FFI call limit reached"):
                interpreter.run(statements)

    def test_ffi_registry_rejects_unknown_types_and_missing_capability(self):
        invalid = {
            "lib": {
                "bad": {
                    "args": ["pointer"],
                    "returns": "void",
                    "callable": lambda: None,
                    "capability": "unsafe.pointer",
                }
            }
        }
        with self.assertRaisesRegex(ValueError, "Invalid argument signature"):
            Interpreter(ffi_registry=invalid)


    def test_ffi_does_not_coerce_integer_to_f64(self):
        registry = {
            "float_ext": {
                "accept": {
                    "args": ["f64"],
                    "returns": "f64",
                    "callable": lambda value: value,
                    "capability": "float.accept",
                }
            }
        }
        with self.assertRaisesRegex(ForeverRuntimeError, "floating-point number"):
            run_source('ffi_call("float_ext", "accept", [1])', ffi_registry=registry, ffi_enabled=True)

if __name__ == "__main__":
    unittest.main()
