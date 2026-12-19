import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from forever.errors import RuntimeError as ForeverRuntimeError
from forever.interpreter import run_source


class AIFoundationTests(unittest.TestCase):
    def run_program(self, source, folder=None):
        output = []
        run_source(source, output=output.append, base_dir=folder)
        return output

    def test_load_csv_with_header(self):
        with TemporaryDirectory() as folder:
            Path(folder, "people.csv").write_text("name,age\nAda,36\nLin,28\n", encoding="utf-8")
            self.assertEqual(self.run_program('print load_csv("people.csv")', folder),
                             [[{"name": "Ada", "age": "36"}, {"name": "Lin", "age": "28"}]])

    def test_load_csv_without_header(self):
        with TemporaryDirectory() as folder:
            Path(folder, "values.csv").write_text("1,2\n3,4\n", encoding="utf-8")
            self.assertEqual(self.run_program('print load_csv("values.csv", false)', folder),
                             [[["1", "2"], ["3", "4"]]])

    def test_load_csv_rejects_duplicate_headers(self):
        with TemporaryDirectory() as folder:
            Path(folder, "bad.csv").write_text("x,x\n1,2\n", encoding="utf-8")
            with self.assertRaisesRegex(ForeverRuntimeError, "unique"):
                self.run_program('load_csv("bad.csv")', folder)

    def test_load_csv_rejects_rows_with_wrong_width(self):
        with TemporaryDirectory() as folder:
            Path(folder, "bad.csv").write_text("x,y\n1\n", encoding="utf-8")
            with self.assertRaisesRegex(ForeverRuntimeError, "header width"):
                self.run_program('load_csv("bad.csv")', folder)

    def test_load_csv_stays_inside_project(self):
        with TemporaryDirectory() as folder:
            with self.assertRaisesRegex(ForeverRuntimeError, "inside the project"):
                self.run_program('load_csv("../outside.csv")', folder)

    def test_train_test_split_is_reproducible_and_keeps_rows(self):
        output = self.run_program('let parts = train_test_split([1, 2, 3, 4, 5], 0.4, 7)\nprint parts["train"]\nprint parts["test"]')
        self.assertEqual(sorted(output[0] + output[1]), [1, 2, 3, 4, 5])
        self.assertEqual(len(output[0]), 3)
        self.assertEqual(len(output[1]), 2)
        self.assertEqual(output, self.run_program('let parts = train_test_split([1, 2, 3, 4, 5], 0.4, 7)\nprint parts["train"]\nprint parts["test"]'))

    def test_train_test_split_validates_inputs(self):
        with self.assertRaisesRegex(ForeverRuntimeError, "at least two"):
            self.run_program("train_test_split([1])")
        with self.assertRaisesRegex(ForeverRuntimeError, "between 0 and 1"):
            self.run_program("train_test_split([1, 2], 1)")

    def test_regression_mse(self):
        self.assertAlmostEqual(self.run_program("print mse([1, 2, 3], [1, 3, 2])")[0], 2 / 3)

    def test_classification_metrics(self):
        output = self.run_program("print accuracy([1, 0, 1, 1], [1, 0, 0, 1])\nprint precision([1, 0, 1, 1], [1, 0, 0, 1])\nprint recall([1, 0, 1, 1], [1, 0, 0, 1])\nprint f1_score([1, 0, 1, 1], [1, 0, 0, 1])")
        self.assertEqual(output, [0.75, 1.0, 2 / 3, 0.8])

    def test_metrics_validate_lengths_and_empty_inputs(self):
        with self.assertRaisesRegex(ForeverRuntimeError, "equal length"):
            self.run_program("accuracy([1], [1, 0])")
        with self.assertRaisesRegex(ForeverRuntimeError, "equal length"):
            self.run_program("mse([], [])")

    def test_metrics_allow_custom_positive_label(self):
        self.assertEqual(self.run_program('print precision(["yes", "no"], ["yes", "yes"], "yes")'), [0.5])


if __name__ == "__main__":
    unittest.main()

    def test_agent_memory_remembers_and_recalls_values(self):
        output = self.run_program(
            'let bot = agent("helper", "remember preferences", [])\n'
            'agent_remember(bot, "language", "Forever")\n'
            'print agent_recall(bot, "language")\n'
            'print agent_recall(bot, "missing", "default")\n'
            'print agent_memory(bot)'
        )
        self.assertEqual(output, ["Forever", "default", {"language": "Forever"}])

    def test_agent_memory_is_independent_per_agent(self):
        output = self.run_program(
            'let a = agent("a", "first", [])\n'
            'let b = agent("b", "second", [])\n'
            'agent_remember(a, "count", 3)\n'
            'print agent_recall(b, "count", 0)\n'
            'print agent_recall(a, "count")'
        )
        self.assertEqual(output, [0, 3])

    def test_agent_memory_survives_json_save_and_load(self):
        with TemporaryDirectory() as folder:
            output = self.run_program(
                'let bot = agent("helper", "remember", [])\n'
                'agent_remember(bot, "topic", ["AI", "ML"])\n'
                'save_model("agent.json", bot)\n'
                'let restored = load_model("agent.json")\n'
                'print agent_recall(restored, "topic")',
                folder
            )
            self.assertEqual(output, [["AI", "ML"]])

    def test_agent_memory_validates_inputs(self):
        with self.assertRaisesRegex(ForeverRuntimeError, "non-empty string"):
            self.run_program('let bot = agent("helper", "remember", [])\nagent_remember(bot, "", 1)')
        with self.assertRaisesRegex(ForeverRuntimeError, "expects an agent"):
            self.run_program('agent_memory({})')

