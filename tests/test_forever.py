import unittest
from forever.errors import RuntimeError as ForeverRuntimeError
from forever.interpreter import Interpreter, run_source
from forever.lexer import Lexer
from forever.parser import Parser

class ForeverTests(unittest.TestCase):
    def run_program(self, source):
        output = []
        run_source(source, output=output.append)
        return output

    def test_class_constructor_fields_and_method(self):
        source = """class Person {
    fn init(name) {
        this.name = name
    }
    fn greet() {
        return "Hello " + this.name
    }
}
let person = new Person("Forever")
print(person.greet())"""
        self.assertEqual(self.run_program(source), ["Hello Forever"])

    def test_class_instances_keep_independent_fields(self):
        source = """class Counter {
    fn init(start) {
        this.value = start
    }
    fn current() {
        return this.value
    }
}
let first = new Counter(2)
let second = new Counter(9)
print(first.current())
print(second.current())"""
        self.assertEqual(self.run_program(source), [2, 9])

    def test_class_without_constructor_accepts_no_arguments(self):
        source = """class Empty {
    fn value() {
        return 7
    }
}
let item = new Empty()
print(item.value())"""
        self.assertEqual(self.run_program(source), [7])

    def test_class_constructor_argument_count_is_checked(self):
        source = """class Person {
    fn init(name) {
        this.name = name
    }
}
let person = new Person()"""
        with self.assertRaisesRegex(ForeverRuntimeError, "expects 1 argument"):
            self.run_program(source)

    def test_object_unknown_field_is_rejected(self):
        source = """class Person {
    fn init(name) {
        this.name = name
    }
}
let person = new Person("A")
print(person.age)"""
        with self.assertRaisesRegex(ForeverRuntimeError, "has no field"):
            self.run_program(source)

    def test_object_unknown_method_is_rejected(self):
        source = """class Person {
    fn init(name) {
        this.name = name
    }
}
let person = new Person("A")
person.walk()"""
        with self.assertRaisesRegex(ForeverRuntimeError, "has no method"):
            self.run_program(source)

    def test_inheritance_uses_parent_methods_and_fields(self):
        source = """class Animal {
    fn init(name) {
        this.name = name
    }
    fn speak() {
        return "..."
    }
}
class Dog extends Animal {
    fn bark() {
        return this.name + " says woof"
    }
}
let dog = new Dog("Milo")
print(dog.bark())
print(dog.speak())"""
        self.assertEqual(self.run_program(source), ["Milo says woof", "..."])

    def test_inheritance_allows_method_overrides(self):
        source = """class Animal {
    fn speak() {
        return "generic"
    }
}
class Dog extends Animal {
    fn speak() {
        return "woof"
    }
}
let dog = new Dog()
print(dog.speak())"""
        self.assertEqual(self.run_program(source), ["woof"])

    def test_inheritance_requires_parent_to_be_defined(self):
        source = """class Dog extends Animal {
    fn bark() {
        return "woof"
    }
}"""
        with self.assertRaisesRegex(ForeverRuntimeError, "must be defined before"):
            self.run_program(source)

    def test_class_cannot_extend_itself(self):
        from forever.errors import ParseError
        with self.assertRaisesRegex(ParseError, "cannot extend itself"):
            self.run_program("class Loop extends Loop {}")

    def test_super_calls_overridden_parent_method(self):
        source = """class Animal {
    fn speak() {
        return "animal"
    }
}
class Dog extends Animal {
    fn speak() {
        return super.speak() + " woof"
    }
}
let dog = new Dog()
print(dog.speak())"""
        self.assertEqual(self.run_program(source), ["animal woof"])

    def test_super_uses_parent_of_declaring_class(self):
        source = """class Base {
    fn label() {
        return "base"
    }
}
class Middle extends Base {
    fn label() {
        return super.label() + " middle"
    }
}
class Leaf extends Middle {
    fn label() {
        return super.label() + " leaf"
    }
}
let item = new Leaf()
print(item.label())"""
        self.assertEqual(self.run_program(source), ["base middle leaf"])

    def test_super_missing_parent_method_is_rejected(self):
        source = """class Animal {
    fn speak() {
        return super.speak()
    }
}
let animal = new Animal()
animal.speak()"""
        with self.assertRaisesRegex(ForeverRuntimeError, "has no method 'speak'"):
            self.run_program(source)

    def test_interface_accepts_matching_class(self):
        source = """interface Printable {
    fn render()
}
class Report implements Printable {
    fn render() {
        return "ready"
    }
}
let report = new Report()
print(report.render())"""
        self.assertEqual(self.run_program(source), ["ready"])

    def test_class_can_implement_multiple_interfaces(self):
        source = """interface Printable {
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
print(report.name())"""
        self.assertEqual(self.run_program(source), ["ready", "annual"])

    def test_inherited_method_can_satisfy_interface(self):
        source = """interface Printable {
    fn render()
}
class Base {
    fn render() { return "base" }
}
class Report extends Base implements Printable {}
let report = new Report()
print(report.render())"""
        self.assertEqual(self.run_program(source), ["base"])

    def test_interface_missing_method_is_rejected(self):
        source = """interface Printable {
    fn render()
}
class Report implements Printable {}"""
        with self.assertRaisesRegex(ForeverRuntimeError, "missing method 'render'"):
            self.run_program(source)

    def test_interface_method_arity_is_checked(self):
        source = """interface Drawable {
    fn draw(width, height)
}
class Shape implements Drawable {
    fn draw(width) { return width }
}"""
        with self.assertRaisesRegex(ForeverRuntimeError, "must accept 2 argument"):
            self.run_program(source)

    def test_undefined_interface_is_rejected(self):
        with self.assertRaisesRegex(ForeverRuntimeError, "must be defined before"):
            self.run_program("class Report implements Printable {}")

    def test_duplicate_interface_methods_are_rejected(self):
        from forever.errors import ParseError
        with self.assertRaisesRegex(ParseError, "duplicate methods"):
            self.run_program("interface Broken {\n    fn draw()\n    fn draw()\n}")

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

    def test_null_literal(self):
        self.assertEqual(self.run_program("print null"), [None])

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


    def test_type_of_structured_values(self):
        source = 'print type_of(12)\nprint type_of("hi")\nprint type_of([1])\nprint type_of({x: 1})\nprint type_of(true)'
        self.assertEqual(self.run_program(source),
                         ["number", "string", "list", "dictionary", "boolean"])

    def test_type_of_null_return(self):
        self.assertEqual(self.run_program("fn empty() {\n return\n}\nprint type_of(empty())"),
                         ["null"])

    def test_try_catch_handles_runtime_error(self):
        source = 'try {\n print missing_value\n} catch problem {\n print problem\n}'
        output = self.run_program(source)
        self.assertEqual(len(output), 1)
        self.assertIn("Undefined variable: missing_value", output[0])

    def test_try_catch_does_not_run_when_no_error(self):
        source = 'try {\n print "ok"\n} catch problem {\n print "bad"\n}'
        self.assertEqual(self.run_program(source), ["ok"])

    def test_try_catch_inside_function(self):
        source = 'fn check() {\n try {\n print missing_value\n} catch problem {\n return type_of(problem)\n}\n}\nprint check()'
        self.assertEqual(self.run_program(source), ["string"])

    def test_read_and_write_text_inside_project(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as folder:
            source = """write_text("notes.txt", "Forever\\\\nAI")
print read_text("notes.txt")
print file_exists("notes.txt")"""
            output = []
            run_source(source, output=output.append, base_dir=folder)
            self.assertEqual(output, ["Forever\\nAI", True])
            self.assertEqual((Path(folder) / "notes.txt").read_text(encoding="utf-8"), "Forever\\nAI")

    def test_read_text_missing_file_is_catchable(self):
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as folder:
            source = 'try {\n read_text("missing.txt")\n} catch problem {\n print problem\n}'
            output = []
            run_source(source, output=output.append, base_dir=folder)
            self.assertIn("File not found", output[0])

    def test_file_access_rejects_parent_directory_escape(self):
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as folder:
            source = 'write_text("../outside.txt", "blocked")'
            with self.assertRaisesRegex(ForeverRuntimeError, "inside the project"):
                run_source(source, base_dir=folder)

    def test_file_access_rejects_absolute_path_escape(self):
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as folder:
            source = 'read_text("/etc/passwd")'
            with self.assertRaisesRegex(ForeverRuntimeError, "inside the project"):
                run_source(source, base_dir=folder)

    def test_write_text_requires_string_content(self):
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as folder:
            with self.assertRaisesRegex(ForeverRuntimeError, "content must be a string"):
                run_source('write_text("bad.txt", 123)', base_dir=folder)

    def test_file_exists_false_for_missing_file(self):
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as folder:
            self.assertEqual(self.run_program_with_dir('print file_exists("missing.txt")', folder), [False])

    def run_program_with_dir(self, source, folder):
        output = []
        run_source(source, output=output.append, base_dir=folder)
        return output


    def test_sum_and_mean(self):
        self.assertEqual(self.run_program("print sum([2, 4, 6]); print mean([2, 4, 6])"), [12, 4])

    def test_dot_product(self):
        self.assertEqual(self.run_program("print dot([1, 2, 3], [4, 5, 6])"), [32])

    def test_zeros_and_shape(self):
        self.assertEqual(self.run_program("print zeros(3); print shape([1, 2, 3]); print shape([[1, 2], [3, 4]])"),
                         [[0, 0, 0], [3], [2, 2]])

    def test_transpose_matrix(self):
        self.assertEqual(self.run_program("print transpose([[1, 2, 3], [4, 5, 6]])"),
                         [[[1, 4], [2, 5], [3, 6]]])

    def test_matrix_multiplication(self):
        self.assertEqual(self.run_program("print matmul([[1, 2], [3, 4]], [[5, 6], [7, 8]])"),
                         [[[19, 22], [43, 50]]])

    def test_linear_fit_and_predict(self):
        source = 'let model = linear_fit([1, 2, 3], [3, 5, 7]); print model["slope"]; print model["intercept"]; print predict(model, 4)'
        output = self.run_program(source)
        self.assertAlmostEqual(output[0], 2)
        self.assertAlmostEqual(output[1], 1)
        self.assertAlmostEqual(output[2], 9)

    def test_json_parse_nested_values_and_escaping(self):
        source = 'let data = json_parse("{\\"name\\":\\"Forever\\",\\"items\\":[1,true,null],\\"message\\":\\"line\\\\nnext\\"}"); print data["name"]; print data["items"]; print data["message"]'
        self.assertEqual(self.run_program(source), ["Forever", [1, True, None], "line\nnext"])

    def test_json_parse_rejects_malformed_and_duplicate_keys(self):
        for source in ['json_parse("{")', 'json_parse("{\\"x\\":1,\\"x\\":2}")', 'json_parse("NaN")']:
            with self.subTest(source=source):
                with self.assertRaisesRegex(ForeverRuntimeError, "Invalid JSON text"):
                    self.run_program(source)

    def test_json_parse_unicode_surrogates_and_exponents(self):
        source = 'let data = json_parse("{\\"rocket\\":\\"\\\\uD83D\\\\uDE80\\",\\"values\\":[0,1.5e-3],\\"empty\\":[]}"); print data["rocket"]; print data["values"]; print data["empty"]'
        self.assertEqual(self.run_program(source), ["🚀", [0, 0.0015], []])

    def test_json_stringify_preserves_unicode_utf8(self):
        self.assertEqual(
            self.run_program('print json_stringify({"rocket": "🚀", "values": [0, 0.0015], "empty": []})'),
            ['{"rocket":"🚀","values":[0,0.0015],"empty":[]}'],
        )

    def test_json_parse_rejects_excessive_nesting(self):
        source = 'json_parse("' + ("[" * 65) + "0" + ("]" * 65) + '")'
        with self.assertRaisesRegex(ForeverRuntimeError, "nesting exceeds maximum depth"):
            self.run_program(source)

    def test_json_parse_rejects_unpaired_unicode_surrogates(self):
        with self.assertRaisesRegex(ForeverRuntimeError, "unpaired Unicode surrogate"):
            self.run_program(r'json_parse("\"\\uD800\"")')

    def test_json_parse_requires_string(self):
        with self.assertRaisesRegex(ForeverRuntimeError, "one string argument"):
            self.run_program("json_parse(12)")

    def test_json_stringify_nested_values_and_escaping(self):
        source = 'print json_stringify({"name": "Forever", "ready": true, "scores": [1, 2.5, null], "message": "line\\nquote\\""}); print json_stringify(false); print json_stringify(12)'
        self.assertEqual(self.run_program(source), [
            '{"name":"Forever","ready":true,"scores":[1,2.5,null],"message":"line\\nquote\\""}',
            "false",
            "12",
        ])

    def test_json_stringify_rejects_unpaired_surrogates_and_non_string_keys(self):
        surrogate_source = 'json_stringify("' + chr(0xd800) + '")'
        with self.assertRaisesRegex(ForeverRuntimeError, "JSON-compatible values"):
            self.run_program(surrogate_source)

        source = 'let helper = agent("helper", "test", ["value"]); json_stringify(agent_call(helper, "value", []))'
        with self.assertRaisesRegex(ForeverRuntimeError, "JSON-compatible values"):
            run_source(source, tools={"value": lambda: {1: "one"}})

    def test_json_stringify_rejects_excessive_nesting(self):
        source = "json_stringify(" + ("[" * 65) + "0" + ("]" * 65) + ")"
        with self.assertRaisesRegex(ForeverRuntimeError, "nesting exceeds maximum depth"):
            self.run_program(source)

    def test_json_stringify_rejects_non_finite_numbers(self):
        source = 'let helper = agent("helper", "return a non-finite number", ["infinity"]); json_stringify(agent_call(helper, "infinity", []))'
        with self.assertRaisesRegex(ForeverRuntimeError, "JSON-compatible values"):
            run_source(source, tools={"infinity": lambda: float("inf")})

    def test_json_stringify_rejects_wrong_argument_count(self):
        with self.assertRaisesRegex(ForeverRuntimeError, "expects 1 argument"):
            self.run_program("json_stringify()")

    def test_save_and_load_model(self):
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as folder:
            source = 'let model = linear_fit([1, 2, 3], [3, 5, 7]); save_model("model.json", model); let loaded = load_model("model.json"); print predict(loaded, 5)'
            output = []
            run_source(source, output=output.append, base_dir=folder)
            self.assertAlmostEqual(output[0], 11)

    def test_save_and_load_model_preserves_nested_unicode_values(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as folder:
            source = 'let payload = {"name": "Forever", "ready": true, "scores": [1, 2.5, null], "message": "🚀"}; save_model("payload.json", payload); print load_model("payload.json")'
            output = []
            run_source(source, output=output.append, base_dir=folder)
            self.assertEqual(output, [{
                "name": "Forever", "ready": True, "scores": [1, 2.5, None], "message": "🚀"
            }])
            self.assertIn("🚀", Path(folder, "payload.json").read_text(encoding="utf-8"))

    def test_model_persistence_validates_arguments_and_json_values(self):
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as folder:
            with self.assertRaisesRegex(ForeverRuntimeError, "save_model expects 2 arguments"):
                run_source('save_model("model.json")', base_dir=folder)
            with self.assertRaisesRegex(ForeverRuntimeError, "load_model expects 1 argument"):
                run_source("load_model()", base_dir=folder)
            with self.assertRaisesRegex(ForeverRuntimeError, "JSON-compatible values"):
                run_source('let helper = agent("helper", "test", ["unsupported"]); save_model("model.json", agent_call(helper, "unsupported", []))',
                           base_dir=folder, tools={"unsupported": lambda: object()})

    def test_save_model_rejects_cyclic_values(self):
        from tempfile import TemporaryDirectory

        def cyclic_value():
            value = {}
            value["self"] = value
            return value

        source = 'let helper = agent("helper", "test", ["cyclic"]); save_model("cyclic.json", agent_call(helper, "cyclic", []))'
        with TemporaryDirectory() as folder:
            with self.assertRaisesRegex(ForeverRuntimeError, "cyclic values"):
                run_source(source, base_dir=folder, tools={"cyclic": cyclic_value})

    def test_model_persistence_rejects_project_path_escape(self):
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as folder:
            for source in ('save_model("../outside.json", {"value": 1})',
                           'load_model("../outside.json")'):
                with self.subTest(source=source):
                    with self.assertRaisesRegex(ForeverRuntimeError, "inside the project"):
                        run_source(source, base_dir=folder)

    def test_load_model_rejects_invalid_utf8(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as folder:
            Path(folder, "invalid.json").write_bytes(b'{"value":"\xff"}')
            with self.assertRaisesRegex(ForeverRuntimeError, "valid UTF-8"):
                run_source('load_model("invalid.json")', base_dir=folder)

    def test_load_model_rejects_duplicate_keys_and_nonstandard_numbers(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as folder:
            for content in ('{"kind":"linear","kind":"other"}', '{"value":NaN}'):
                Path(folder, "invalid.json").write_text(content, encoding="utf-8")
                with self.subTest(content=content):
                    with self.assertRaisesRegex(ForeverRuntimeError, "Invalid model data"):
                        run_source('load_model("invalid.json")', base_dir=folder)

    def test_mean_rejects_empty_list(self):
        with self.assertRaisesRegex(ForeverRuntimeError, "non-empty"):
            self.run_program("mean([])")

    def test_dot_rejects_different_lengths(self):
        with self.assertRaisesRegex(ForeverRuntimeError, "equal lengths"):
            self.run_program("dot([1], [1, 2])")

    def test_numeric_functions_reject_booleans(self):
        with self.assertRaisesRegex(ForeverRuntimeError, "must be a number"):
            self.run_program("sum([true, 2])")

    def test_matrix_rejects_ragged_rows(self):
        with self.assertRaisesRegex(ForeverRuntimeError, "equal lengths"):
            self.run_program("transpose([[1, 2], [3]])")

    def test_matmul_rejects_incompatible_dimensions(self):
        with self.assertRaisesRegex(ForeverRuntimeError, "inner dimensions"):
            self.run_program("matmul([[1, 2]], [[3, 4]])")

    def test_linear_fit_rejects_constant_x(self):
        with self.assertRaisesRegex(ForeverRuntimeError, "distinct x values"):
            self.run_program("linear_fit([2, 2], [4, 5])")

    def test_predict_rejects_invalid_model(self):
        with self.assertRaisesRegex(ForeverRuntimeError, "linear_fit"):
            self.run_program('predict({slope: 2}, 3)')


    def test_agent_definition_and_task_lifecycle(self):
        source = """let helper = agent("helper", "Answer arithmetic questions", ["add"])
let work = task_create(helper, "What is 2 + 3?")
task_update(work, "running")
task_update(work, "completed", "5")
print work["status"]
print work["result"]
print work["history"]"""
        self.assertEqual(self.run_program(source),
                         ["completed", "5", ["pending", "running", "completed"]])

    def test_agent_tool_call_uses_registered_host_tool(self):
        output = []
        source = 'let helper = agent("helper", "Add numbers", ["add"]); print agent_call(helper, "add", [7, 8])'
        run_source(source, output=output.append, tools={"add": lambda a, b: a + b})
        self.assertEqual(output, [15])

    def test_agent_cannot_call_unapproved_tool(self):
        source = 'let helper = agent("helper", "Only add", []); agent_call(helper, "add", [1, 2])'
        with self.assertRaisesRegex(ForeverRuntimeError, "not allowed"):
            run_source(source, tools={"add": lambda a, b: a + b})

    def test_agent_cannot_call_unregistered_tool(self):
        source = 'let helper = agent("helper", "Use add", ["add"]); agent_call(helper, "add", [1, 2])'
        with self.assertRaisesRegex(ForeverRuntimeError, "not registered"):
            run_source(source)

    def test_agent_tool_call_limit(self):
        source = 'let helper = agent("helper", "Use add", ["add"]); agent_call(helper, "add", [1, 2]); agent_call(helper, "add", [3, 4])'
        with self.assertRaisesRegex(ForeverRuntimeError, "tool-call limit"):
            run_source(source, tools={"add": lambda a, b: a + b}, max_tool_calls=1)

    def test_agent_tool_failure_becomes_language_error(self):
        def broken():
            raise ValueError("service unavailable")
        source = 'let helper = agent("helper", "Use broken tool", ["broken"]); agent_call(helper, "broken", [])'
        with self.assertRaisesRegex(ForeverRuntimeError, "service unavailable"):
            run_source(source, tools={"broken": broken})

    def test_task_rejects_invalid_status_transition(self):
        source = 'let helper = agent("helper", "Work", []); let work = task_create(helper, "task"); task_update(work, "completed")'
        with self.assertRaisesRegex(ForeverRuntimeError, "invalid task status transition"):
            run_source(source)

    def test_task_cannot_restart_after_completion(self):
        source = 'let helper = agent("helper", "Work", []); let work = task_create(helper, "task"); task_update(work, "running"); task_update(work, "completed"); task_update(work, "running")'
        with self.assertRaisesRegex(ForeverRuntimeError, "invalid task status transition"):
            run_source(source)

    def test_agent_definition_validates_tool_names(self):
        with self.assertRaisesRegex(ForeverRuntimeError, "non-empty strings"):
            self.run_program('agent("helper", "Work", [1])')

    def test_agent_call_requires_argument_list(self):
        source = 'let helper = agent("helper", "Use add", ["add"]); agent_call(helper, "add", 4)'
        with self.assertRaisesRegex(ForeverRuntimeError, "argument list"):
            run_source(source, tools={"add": lambda value: value})

    def test_task_run_calls_approved_tool_and_completes_task(self):
        output = []
        source = 'let bot = agent("helper", "Add values", ["add"])\nlet job = task_create(bot, [4, 5])\nlet done = task_run(bot, job, "add", [4, 5])\nprint done["status"]\nprint done["result"]\nprint done["history"]'
        run_source(source, output=output.append, tools={"add": lambda a, b: a + b})
        self.assertEqual(output, ["completed", 9, ["pending", "running", "completed"]])

    def test_task_run_records_failure_and_rejects_unapproved_tool(self):
        source = 'let bot = agent("helper", "Only add", [])\nlet job = task_create(bot, "task")\ntask_run(bot, job, "add", [1, 2])'
        with self.assertRaisesRegex(ForeverRuntimeError, "not allowed"):
            run_source(source, tools={"add": lambda a, b: a + b})

    def test_task_run_rejects_task_owned_by_another_agent(self):
        source = 'let a = agent("a", "first", ["add"])\nlet b = agent("b", "second", ["add"])\nlet job = task_create(a, "task")\ntask_run(b, job, "add", [1, 2])'
        with self.assertRaisesRegex(ForeverRuntimeError, "different agent"):
            run_source(source, tools={"add": lambda a, b: a + b})


    def test_task_run_steps_executes_tools_in_order(self):
        output = []
        source = 'let bot = agent("helper", "Multi-step", ["double", "add"])\nlet job = task_create(bot, "workflow")\nlet done = task_run_steps(bot, job, [{"tool": "double", "args": [4]}, {"tool": "add", "args": [{"result_of": 0}, 3]}])\nprint done["status"]\nprint done["result"]\nprint done["steps"]'
        tools = {"double": lambda value: value * 2, "add": lambda a, b: a + b}
        run_source(source, output=output.append, tools=tools)
        self.assertEqual(output[0], "completed")
        self.assertEqual(output[1], [8, 11])
        self.assertEqual([item["tool"] for item in output[2]], ["double", "add"])

    def test_task_run_steps_stops_and_records_failure(self):
        source = 'let bot = agent("helper", "Multi-step", ["ok"])\nlet job = task_create(bot, "workflow")\ntask_run_steps(bot, job, [{"tool": "ok", "args": []}, {"tool": "blocked", "args": []}])'
        with self.assertRaisesRegex(ForeverRuntimeError, "not allowed"):
            run_source(source, tools={"ok": lambda: "done", "blocked": lambda: "no"})

    def test_task_run_steps_validates_step_shapes_before_running(self):
        source = 'let bot = agent("helper", "Multi-step", ["ok"])\nlet job = task_create(bot, "workflow")\ntask_run_steps(bot, job, [{"tool": "ok"}])'
        with self.assertRaisesRegex(ForeverRuntimeError, "exactly tool and args"):
            run_source(source, tools={"ok": lambda: "done"})


    def test_task_run_steps_rejects_forward_result_reference(self):
        source = 'let bot = agent("helper", "Multi-step", ["add"])\nlet job = task_create(bot, "workflow")\ntask_run_steps(bot, job, [{"tool": "add", "args": [{"result_of": 1}, 3]}])'
        with self.assertRaisesRegex(ForeverRuntimeError, "earlier step"):
            run_source(source, tools={"add": lambda a, b: a + b})

    def test_task_run_steps_passes_previous_output_to_next_step(self):
        output = []
        source = 'let bot = agent("helper", "Chain tools", ["double", "format"])\nlet job = task_create(bot, "workflow")\nlet done = task_run_steps(bot, job, [{"tool": "double", "args": [6]}, {"tool": "format", "args": [{"result_of": 0}]}])\nprint done["result"]'
        run_source(source, output=output.append, tools={"double": lambda value: value * 2, "format": lambda value: "value=" + str(value)})
        self.assertEqual(output, [[12, "value=12"]])


    def test_list_destructuring_binds_values(self):
        self.assertEqual(self.run_program("let [first, second] = [10, 20]\nprint first\nprint second"), [10, 20])

    def test_list_destructuring_rejects_wrong_shape(self):
        with self.assertRaisesRegex(ForeverRuntimeError, "exactly 2 item"):
            self.run_program("let [first, second] = [10]")

    def test_list_destructuring_evaluates_rhs_once(self):
        source = "let calls = 0\nfn values() {\n calls = calls + 1\n return [3, 4]\n}\nlet [left, right] = values()\nprint calls\nprint left + right"
        self.assertEqual(self.run_program(source), [1, 7])
    def test_list_destructuring_failure_creates_no_partial_bindings(self):
        statements = Parser(Lexer("let [first, second] = [10]").tokenize()).parse()
        interpreter = Interpreter(output=lambda _value: None)
        with self.assertRaisesRegex(ForeverRuntimeError, "exactly 2 item"):
            interpreter.run(statements)
        self.assertEqual(interpreter.variables, {})

    def test_match_supports_list_binding_patterns(self):
        source = """match [4, 9] {
    case [first, second] {
        print first + second
    }
    default { print 0 }
}"""
        self.assertEqual(self.run_program(source), [13])

    def test_match_supports_nested_patterns_and_wildcards(self):
        source = """match [1, [2, 3]] {
    case [0, [_, _]] { print "no" }
    case [outer, [middle, inner]] { print outer + middle + inner }
    default { print "miss" }
}"""
        self.assertEqual(self.run_program(source), [6])

    def test_match_bindings_do_not_escape_case_scope(self):
        source = """match [5] { case [value] { print value } }
print value"""
        with self.assertRaisesRegex(ForeverRuntimeError, "Undefined variable: value"):
            self.run_program(source)

    def test_match_rejects_duplicate_pattern_bindings(self):
        source = "match [1, 2] { case [value, value] { print value } }"
        with self.assertRaisesRegex(Exception, "duplicate binding"):
            self.run_program(source)

    def test_iterator_next_distinguishes_null_from_exhaustion(self):
        source = """let cursor = iter([null, 2])
let first = next(cursor)
let second = next(cursor)
let end = next(cursor)
let end_again = next(cursor)
print first["done"]
print first["value"]
print second["value"]
print end["done"]
print end_again["done"]"""
        self.assertEqual(self.run_program(source), [False, None, 2, True, True])

    def test_foreach_consumes_explicit_iterator(self):
        source = """let cursor = iter([3, 4, 5])
for (value in cursor) {
    print value
}
print next(cursor)["done"]"""
        self.assertEqual(self.run_program(source), [3, 4, 5, True])

    def test_iterator_preserves_dictionary_key_order(self):
        source = """let cursor = iter({"a": 1, "b": 2})
print next(cursor)["value"]
print next(cursor)["value"]"""
        self.assertEqual(self.run_program(source), ["a", "b"])

    def test_iter_rejects_unsupported_values(self):
        with self.assertRaisesRegex(ForeverRuntimeError, "iter expects"):
            self.run_program("iter(42)")

    def test_generator_is_lazy_and_resumes_between_yields(self):
        source = """let started = 0
fn generate() {
    started = started + 1
    yield started
    started = started + 1
    yield null
}
let cursor = generate()
print started
let first = next(cursor)
print first["value"]
let second = next(cursor)
print second["done"]
print second["value"]
print next(cursor)["done"]"""
        self.assertEqual(self.run_program(source), [0, 1, False, None, True])

    def test_generator_supports_while_and_foreach_consumption(self):
        source = """fn countdown(start) {
    let current = start
    while current > 0 {
        yield current
        current = current - 1
    }
}
for (value in countdown(3)) { print value }"""
        self.assertEqual(self.run_program(source), [3, 2, 1])

    def test_generator_scope_is_suspended_while_caller_runs(self):
        source = """fn produce() {
    let private_value = 99
    yield private_value
}
let cursor = produce()
print next(cursor)["value"]
print private_value"""
        with self.assertRaisesRegex(ForeverRuntimeError, "Undefined variable: private_value"):
            self.run_program(source)

    def test_break_closes_generator(self):
        source = """fn produce() {
    yield 1
    yield 2
}
let cursor = produce()
for (value in cursor) { break }
print next(cursor)["done"]"""
        self.assertEqual(self.run_program(source), [True])

    def test_yield_outside_generator_is_rejected(self):
        with self.assertRaisesRegex(ForeverRuntimeError, "only be used while resuming a generator"):
            self.run_program("yield 1")

    def test_generator_yields_inside_match_and_try(self):
        source = """fn select(values) {
    try {
        match values {
            case [item] { yield item }
            default { yield 0 }
        }
    } catch error {
        yield -1
    }
}
let cursor = select([8])
print next(cursor)["value"]"""
        self.assertEqual(self.run_program(source), [8])

    def test_generator_supports_c_style_for_loop(self):
        source = """fn numbers() {
    for (let i = 0
         i < 3
         i = i + 1) {
        yield i
    }
}
for (number in numbers()) { print number }"""
        self.assertEqual(self.run_program(source), [0, 1, 2])

    def test_generator_return_stops_future_yields(self):
        source = """fn values() {
    yield 1
    return
    yield 2
}
let cursor = values()
print next(cursor)["value"]
print next(cursor)["done"]"""
        self.assertEqual(self.run_program(source), [1, True])

    def test_namespaced_import_exposes_only_explicit_exports(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "math.fr").write_text("""let private_value = 99
fn internal(value) { return value + 1 }
export let version = 2
export fn add(left, right) { return internal(left + right) }""", encoding="utf-8")
            output = []
            run_source('import "math.fr" as math\nprint math.version\nprint math.add(2, 3)', output=output.append, base_dir=root)
            self.assertEqual(output, [2, 6])
            with self.assertRaisesRegex(ForeverRuntimeError, "no member"):
                run_source('import "math.fr" as math\nprint math.private_value', base_dir=root)

    def test_namespaced_module_is_cached_across_repeated_imports(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "counter.fr").write_text("""let loaded = 0
loaded = loaded + 1
export let count = loaded""", encoding="utf-8")
            output = []
            source = 'import "counter.fr" as first\nimport "counter.fr" as second\nprint first.count\nprint second.count'
            run_source(source, output=output.append, base_dir=root)
            self.assertEqual(output, [1, 1])

    def test_module_exports_must_be_top_level_and_unique(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "bad.fr").write_text("""export let value = 1
export let value = 2""", encoding="utf-8")
            with self.assertRaisesRegex(ForeverRuntimeError, "Duplicate export"):
                run_source('import "bad.fr" as bad', base_dir=root)

    def test_namespaced_module_cycles_are_reported(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "a.fr").write_text('import "b.fr" as b\nexport fn a() { return 1 }', encoding="utf-8")
            (root / "b.fr").write_text('import "a.fr" as a\nexport fn b() { return 2 }', encoding="utf-8")
            with self.assertRaisesRegex(ForeverRuntimeError, "Circular module import"):
                run_source('import "a.fr" as a', base_dir=root)

    def test_package_import_uses_locked_verified_namespace(self):
        import json
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from forever.packages import create_lock, install_packages, tree_digest
        with TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "registry" / "math_tools" / "1.0.0"
            source.mkdir(parents=True)
            (source / "main.fr").write_text("export fn add(a, b) { return a + b }", encoding="utf-8")
            (root / ".forever").mkdir()
            registry = {"format": 1, "packages": {"math_tools": {"1.0.0": {
                "source": "registry/math_tools/1.0.0", "entry": "main.fr", "sha256": tree_digest(source)
            }}}}
            (root / ".forever" / "registry.json").write_text(json.dumps(registry), encoding="utf-8")
            manifest = {"format": 1, "name": "app", "version": "1.0.0", "dependencies": {"math_tools": "1.0.0"}}
            (root / "forever.json").write_text(json.dumps(manifest), encoding="utf-8")
            create_lock(root)
            install_packages(root)
            output = []
            run_source('import "package:math_tools" as math\nprint math.add(4, 5)', output=output.append, base_dir=root)
            self.assertEqual(output, [9])

    def test_package_import_requires_namespace_alias(self):
        with self.assertRaisesRegex(ForeverRuntimeError, "require a namespace alias"):
            self.run_program('import "package:math_tools"')

    def test_module_namespace_shares_host_tool_call_limit(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "tools.fr").write_text("""let bot = agent("helper", "use ping", ["ping"])
export fn call_ping() { return agent_call(bot, "ping", []) }""", encoding="utf-8")
            interpreter = Interpreter(output=lambda _value: None, project_root=root, tools={"ping": lambda: "pong"}, max_tool_calls=1)
            statements = Parser(Lexer('import "tools.fr" as tools\nprint tools.call_ping()\nprint tools.call_ping()').tokenize()).parse()
            with self.assertRaisesRegex(ForeverRuntimeError, "tool-call limit reached"):
                interpreter.run(statements)

    def test_namespaced_module_functions_resolve_relative_imports_lazily(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "lib").mkdir()
            (root / "lib" / "helper.fr").write_text("export let value = 17", encoding="utf-8")
            (root / "lib" / "main.fr").write_text('export fn read_value() { import "helper.fr" as helper; return helper.value }', encoding="utf-8")
            output = []
            run_source('import "lib/main.fr" as module\\nprint module.read_value()', output=output.append, base_dir=root)
            self.assertEqual(output, [17])

if __name__ == "__main__":
    unittest.main()
