import unittest
from forever.errors import RuntimeError as ForeverRuntimeError
from forever.interpreter import run_source

class ForeverTests(unittest.TestCase):
    def run_program(self, source):
        output = []
        run_source(source, output=output.append)
        return output

    def test_print_string(self):
        self.assertEqual(self.run_program('print "Hello"'), ["Hello"])

    def test_variables_and_math(self):
        self.assertEqual(self.run_program("let x = 6 * 7\nprint x"), [42])

    def test_variable_reassignment(self):
        self.assertEqual(self.run_program("let score = 10\nscore = 25\nprint score"), [25])

    def test_variable_reassignment_uses_previous_value(self):
        self.assertEqual(self.run_program("let count = 4\ncount = count + 1\nprint count"), [5])

    def test_assignment_to_undefined_variable(self):
        with self.assertRaisesRegex(ForeverRuntimeError, "undefined variable: total"):
            self.run_program("total = 10")

    def test_list_literal(self):
        self.assertEqual(self.run_program("let items = [10, 20, 30]\nprint items"), [[10, 20, 30]])

    def test_empty_list(self):
        self.assertEqual(self.run_program("let items = []\nprint items"), [[]])

    def test_list_index(self):
        self.assertEqual(self.run_program("let items = [10, 20, 30]\nprint items[1]"), [20])

    def test_nested_list_index(self):
        self.assertEqual(self.run_program("let items = [[1, 2], [3, 4]]\nprint items[1][0]"), [3])

    def test_list_index_out_of_range(self):
        with self.assertRaisesRegex(ForeverRuntimeError, "Cannot access item"):
            self.run_program("let items = [1]\nprint items[2]")

    def test_dictionary_literal(self):
        source = 'let person = {"name": "Ada", "age": 20}\nprint person'
        self.assertEqual(self.run_program(source), [{"name": "Ada", "age": 20}])

    def test_empty_dictionary(self):
        self.assertEqual(self.run_program("let data = {}\nprint data"), [{}])

    def test_dictionary_lookup(self):
        source = 'let person = {"name": "Ada", "age": 20}\nprint person["name"]'
        self.assertEqual(self.run_program(source), ["Ada"])

    def test_dictionary_identifier_key(self):
        self.assertEqual(self.run_program('let data = {name: "Forever"}\nprint data["name"]'), ["Forever"])

    def test_missing_dictionary_key(self):
        with self.assertRaisesRegex(ForeverRuntimeError, "Cannot access item"):
            self.run_program('let data = {"name": "Ada"}\nprint data["age"]')

    def test_precedence(self):
        self.assertEqual(self.run_program("print 2 + 3 * 4"), [14])

    def test_comparison(self):
        self.assertEqual(self.run_program("print 5 >= 5"), [True])

    def test_if_true(self):
        self.assertEqual(self.run_program('if true {\n print "yes"\n}'), ["yes"])

    def test_if_false_without_else(self):
        self.assertEqual(self.run_program('if false {\n print "wrong"\n}\nprint "done"'), ["done"])

    def test_if_else(self):
        source = 'let score = 75\nif score >= 50 {\n print "pass"\n} else {\n print "fail"\n}'
        self.assertEqual(self.run_program(source), ["pass"])

    def test_nested_if(self):
        source = 'if true {\n if false {\n print "wrong"\n } else {\n print "nested"\n }\n}'
        self.assertEqual(self.run_program(source), ["nested"])

    def test_while_loop_counts_up(self):
        source = "let count = 0\nwhile count < 3 {\n print count\n count = count + 1\n}"
        self.assertEqual(self.run_program(source), [0, 1, 2])

    def test_while_loop_does_not_run_when_condition_is_false(self):
        self.assertEqual(self.run_program('while false {\n print "wrong"\n}'), [])

    def test_function_call_and_return(self):
        source = "fn add(a, b) {\n return a + b\n}\nprint add(4, 5)"
        self.assertEqual(self.run_program(source), [9])

    def test_function_without_return(self):
        source = 'fn greet(name) {\n print name\n}\ngreet("Ada")'
        self.assertEqual(self.run_program(source), ["Ada"])

    def test_function_local_variables(self):
        source = "fn calculate(value) {\n let doubled = value * 2\n return doubled\n}\nprint calculate(6)"
        self.assertEqual(self.run_program(source), [12])

    def test_function_does_not_leak_local_variables(self):
        source = "fn hidden() {\n let secret = 42\n}\nhidden()\nprint secret"
        with self.assertRaisesRegex(ForeverRuntimeError, "Undefined variable: secret"):
            self.run_program(source)

    def test_function_can_update_global_variable(self):
        source = "let total = 1\nfn increase() {\n total = total + 1\n}\nincrease()\nprint total"
        self.assertEqual(self.run_program(source), [2])

    def test_recursive_function(self):
        source = "fn factorial(n) {\n if n <= 1 {\n return 1\n }\n return n * factorial(n - 1)\n}\nprint factorial(5)"
        self.assertEqual(self.run_program(source), [120])

    def test_function_wrong_argument_count(self):
        with self.assertRaisesRegex(ForeverRuntimeError, "expects 2 argument"):
            self.run_program("fn add(a, b) {\n return a + b\n}\nadd(1)")

    def test_undefined_function(self):
        with self.assertRaisesRegex(ForeverRuntimeError, "Undefined function: missing"):
            self.run_program("missing()")

    def test_return_outside_function(self):
        with self.assertRaisesRegex(ForeverRuntimeError, "only be used inside a function"):
            self.run_program("return 5")


    def test_imported_function(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "math_tools.fr").write_text(
                "fn add(a, b) {\n return a + b\n}\n", encoding="utf-8"
            )
            source = 'import "math_tools.fr"\nprint add(8, 9)'
            output = []
            from forever.interpreter import run_source
            run_source(source, output=output.append, base_dir=root)
            self.assertEqual(output, [17])

    def test_nested_relative_import(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from forever.interpreter import run_source
        with TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "lib").mkdir()
            (root / "lib" / "numbers.fr").write_text(
                "fn double(n) {\n return n * 2\n}\n", encoding="utf-8"
            )
            (root / "lib" / "helpers.fr").write_text(
                'import "numbers.fr"\nfn quadruple(n) {\n return double(double(n))\n}\n',
                encoding="utf-8"
            )
            output = []
            run_source('import "lib/helpers.fr"\nprint quadruple(3)',
                       output=output.append, base_dir=root)
            self.assertEqual(output, [12])

    def test_module_import_runs_only_once(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from forever.interpreter import run_source
        with TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "counter.fr").write_text(
                "let loaded = 1\nloaded = loaded + 1\n", encoding="utf-8"
            )
            output = []
            run_source('import "counter.fr"\nimport "counter.fr"\nprint loaded',
                       output=output.append, base_dir=root)
            self.assertEqual(output, [2])

    def test_module_import_rejects_parent_directory_escape(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from forever.errors import RuntimeError as ForeverRuntimeError
        from forever.interpreter import run_source
        with TemporaryDirectory() as folder:
            root = Path(folder) / "project"
            root.mkdir()
            with self.assertRaisesRegex(ForeverRuntimeError, "inside the project"):
                run_source('import "../outside.fr"', base_dir=root)

    def test_module_import_requires_fr_extension(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from forever.errors import RuntimeError as ForeverRuntimeError
        from forever.interpreter import run_source
        with TemporaryDirectory() as folder:
            with self.assertRaisesRegex(ForeverRuntimeError, "must use the .fr extension"):
                run_source('import "module.py"', base_dir=folder)

    def test_missing_module_has_clear_error(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from forever.errors import RuntimeError as ForeverRuntimeError
        from forever.interpreter import run_source
        with TemporaryDirectory() as folder:
            with self.assertRaisesRegex(ForeverRuntimeError, "Module not found"):
                run_source('import "missing.fr"', base_dir=folder)

    def test_circular_import_is_reported(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from forever.errors import RuntimeError as ForeverRuntimeError
        from forever.interpreter import run_source
        with TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "a.fr").write_text('import "b.fr"\n', encoding="utf-8")
            (root / "b.fr").write_text('import "a.fr"\n', encoding="utf-8")
            with self.assertRaisesRegex(ForeverRuntimeError, "Circular module import"):
                run_source('import "a.fr"', base_dir=root)

    def test_import_inside_function_keeps_module_variables_global(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from forever.interpreter import run_source
        with TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "settings.fr").write_text("""let module_value = 42
""", encoding="utf-8")
            source = """fn load_settings() {
    import "settings.fr"
}
load_settings()
print module_value"""
            output = []
            run_source(source, output=output.append, base_dir=root)
            self.assertEqual(output, [42])

if __name__ == "__main__":
    unittest.main()
