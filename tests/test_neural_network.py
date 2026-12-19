import unittest

from forever.errors import RuntimeError as ForeverRuntimeError
from forever.interpreter import run_source


class NeuralNetworkTests(unittest.TestCase):
    def run_program(self, source):
        output = []
        run_source(source, output=output.append)
        return output

    def test_create_predict_and_train_network(self):
        output = self.run_program(
            "let model = nn_create(1, 4, 1, 7)\n"
            "let before = nn_predict(model, [0.5])\n"
            "let trained = nnn_train(model, [[0], [1], [2]], [[1], [3], [5]], 300, 0.03)\n"
            "print before\n"
            "print nn_predict(trained, [1.5])\n"
            "print model[\"loss_history\"]\n"
            "print trained[\"loss_history\"]"
        )
        self.assertEqual(len(output[0]), 1)
        self.assertAlmostEqual(output[1][0], 4.0, delta=0.35)
        self.assertEqual(output[2], [])
        self.assertEqual(len(output[3]), 300)
        self.assertLess(output[3][-1], output[3][0])

    def test_network_is_deterministic_for_same_seed(self):
        output = self.run_program(
            "let a = nn_create(2, 3, 1, 19)\n"
            "let b = nn_create(2, 3, 1, 19)\n"
            "print nn_predict(a, [0.2, 0.8])\n"
            "print nn_predict(b, [0.2, 0.8])"
        )
        self.assertEqual(output[0], output[1])

    def test_model_can_be_saved_and_loaded(self):
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as folder:
            output = []
            run_source(
                'let model = nn_create(2, 3, 1, 4)\n'
                'save_model("network.json", model)\n'
                'let restored = load_model("network.json")\n'
                'print nn_predict(restored, [0.1, 0.9])',
                output=output.append, base_dir=folder
            )
            self.assertEqual(len(output[0]), 1)

    def test_invalid_network_dimensions_are_rejected(self):
        with self.assertRaisesRegex(ForeverRuntimeError, "from 1 to 512"):
            self.run_program("nn_create(0, 2, 1)")

    def test_prediction_checks_input_size(self):
        with self.assertRaisesRegex(ForeverRuntimeError, "wrong size"):
            self.run_program("let model = nn_create(2, 3, 1)\nnn_predict(model, [1])")

    def test_training_checks_dataset_dimensions(self):
        with self.assertRaisesRegex(ForeverRuntimeError, "dimensions do not match"):
            self.run_program("let model = nn_create(2, 3, 1)\nnn_train(model, [[1]], [[1]], 2)")

    def test_training_checks_epoch_and_learning_rate(self):
        with self.assertRaisesRegex(ForeverRuntimeError, "epochs must be"):
            self.run_program("let model = nn_create(1, 2, 1)\nnn_train(model, [[1]], [[1]], 0)")
        with self.assertRaisesRegex(ForeverRuntimeError, "learning rate"):
            self.run_program("let model = nn_create(1, 2, 1)\nnn_train(model, [[1]], [[1]], 2, 0)")

    def test_training_does_not_mutate_original_model(self):
        output = self.run_program(
            "let model = nn_create(1, 2, 1)\n"
            "let trained = nnn_train(model, [[0], [1]], [[0], [1]], 5, 0.01)\n"
            "print model[\"weights_input_hidden\"]\n"
            "print trained[\"weights_input_hidden\"]"
        )
        self.assertNotEqual(output[0], output[1])


if __name__ == "__main__":
    unittest.main()
