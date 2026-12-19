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
            "let trained = nn_train(model, [[0], [1], [2]], [[1], [3], [5]], 300, 0.03)\n"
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

    def test_supported_hidden_activations_change_forward_pass(self):
        output = self.run_program(
            'let tanh_model = nn_create(2, 3, 1, 19, "tanh")\n'
            'let relu_model = nn_create(2, 3, 1, 19, "relu")\n'
            'let sigmoid_model = nn_create(2, 3, 1, 19, "sigmoid")\n'
            'print nn_predict(tanh_model, [0.2, 0.8])\n'
            'print nn_predict(relu_model, [0.2, 0.8])\n'
            'print nn_predict(sigmoid_model, [0.2, 0.8])'
        )
        self.assertEqual(len(output), 3)
        self.assertNotEqual(output[0], output[1])
        self.assertNotEqual(output[0], output[2])
        self.assertNotEqual(output[1], output[2])

    def test_batch_prediction_matches_individual_predictions(self):
        output = self.run_program(
            "let model = nn_create(2, 3, 1, 19, \"relu\")\n"
            "let rows = [[0.2, 0.8], [1, 0], [-0.5, 0.3]]\n"
            "let batch = nn_predict_many(model, rows)\n"
            "print batch\n"
            "print nn_predict(model, rows[0])\n"
            "print nn_predict(model, rows[1])\n"
            "print nn_predict(model, rows[2])"
        )
        self.assertEqual(output[0], [output[1], output[2], output[3]])

    def test_batch_prediction_accepts_empty_rows(self):
        output = self.run_program(
            "let model = nn_create(2, 3, 1)\n"
            "print nn_predict_many(model, [])"
        )
        self.assertEqual(output, [[]])

    def test_batch_prediction_reports_invalid_row(self):
        with self.assertRaisesRegex(ForeverRuntimeError, "row 1:.*wrong size"):
            self.run_program(
                "let model = nn_create(2, 3, 1)\n"
                "nn_predict_many(model, [[1, 2], [1]])"
            )

    def test_batch_prediction_requires_list(self):
        with self.assertRaisesRegex(ForeverRuntimeError, "must be a list of rows"):
            self.run_program("let model = nn_create(2, 3, 1)\nnn_predict_many(model, 3)")

    def test_evaluate_reports_regression_metrics(self):
        output = self.run_program(
            "let model = nn_create(1, 2, 1, 4)\n"
            "let features = [[0], [1], [2]]\n"
            "let predictions = nn_predict_many(model, features)\n"
            "let metrics = nn_evaluate(model, features, predictions)\n"
            "print metrics[\"samples\"]\n"
            "print metrics[\"outputs\"]\n"
            "print metrics[\"mse\"]\n"
            "print metrics[\"mae\"]\n"
            "print metrics[\"rmse\"]"
        )
        self.assertEqual(output[:2], [3, 1])
        self.assertAlmostEqual(output[2], 0.0)
        self.assertAlmostEqual(output[3], 0.0)
        self.assertAlmostEqual(output[4], 0.0)

    def test_evaluate_checks_target_dimensions_and_row_count(self):
        with self.assertRaisesRegex(ForeverRuntimeError, "matching row counts"):
            self.run_program("let m = nn_create(1, 2, 1)\nnn_evaluate(m, [[1]], [])")
        with self.assertRaisesRegex(ForeverRuntimeError, "target dimensions"):
            self.run_program("let m = nn_create(1, 2, 1)\nnn_evaluate(m, [[1]], [[1, 2]])")

    def test_evaluate_rejects_empty_dataset(self):
        with self.assertRaisesRegex(ForeverRuntimeError, "non-empty evaluation dataset"):
            self.run_program("let m = nn_create(1, 2, 1)\nnn_evaluate(m, [], [])")

    def test_sigmoid_and_relu_networks_train(self):
        for activation in ("relu", "sigmoid"):
            output = self.run_program(
                f'let model = nn_create(1, 4, 1, 7, "{activation}")\n'
                'let trained = nn_train(model, [[0], [1], [2]], [[1], [3], [5]], 250, 0.02)\n'
                'print trained["loss_history"][0]\n'
                'print trained["loss_history"][249]'
            )
            self.assertLess(output[1], output[0], activation)

    def test_invalid_hidden_activation_is_rejected(self):
        with self.assertRaisesRegex(ForeverRuntimeError, "hidden activation must be"):
            self.run_program('nn_create(1, 2, 1, 42, "softmax")')

    def test_v12_model_without_activation_metadata_uses_tanh(self):
        output = self.run_program(
            'let model = nn_create(2, 3, 1, 19)\n'
            'let old_model = {kind: model["kind"], input_size: model["input_size"], '
            'hidden_size: model["hidden_size"], output_size: model["output_size"], '
            'weights_input_hidden: model["weights_input_hidden"], bias_hidden: model["bias_hidden"], '
            'weights_hidden_output: model["weights_hidden_output"], bias_output: model["bias_output"], '
            'loss_history: []}\n'
            'print nn_predict(model, [0.2, 0.8])\n'
            'print nn_predict(old_model, [0.2, 0.8])'
        )
        self.assertEqual(output[0], output[1])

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
            "let trained = nn_train(model, [[0], [1]], [[0], [1]], 5, 0.01)\n"
            "print model[\"weights_input_hidden\"]\n"
            "print trained[\"weights_input_hidden\"]"
        )
        self.assertNotEqual(output[0], output[1])


    def test_deep_network_predicts_trains_and_evaluates(self):
        output = self.run_program(
            'let model = nn_create_deep([1, 4, 3, 1], 7, "tanh")\n'
            'let initial = nn_predict(model, [1.0])\n'
            'let trained = nn_train(model, [[0], [1], [2]], [[1], [3], [5]], 400, 0.02)\n'
            'let metrics = nn_evaluate(trained, [[0], [1], [2]], [[1], [3], [5]])\n'
            'print initial\n'
            'print nn_predict(trained, [1.5])\n'
            'print trained["loss_history"][0]\n'
            'print trained["loss_history"][399]\n'
            'print metrics["samples"]'
        )
        self.assertEqual(output[0].__len__(), 1)
        self.assertAlmostEqual(output[1][0], 4.0, delta=0.8)
        self.assertLess(output[3], output[2])
        self.assertEqual(output[4], 3)

    def test_deep_network_batch_prediction_and_persistence(self):
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as folder:
            output = []
            run_source(
                'let model = nn_create_deep([2, 5, 4, 1], 12, "relu")\n'
                'save_model("deep.json", model)\n'
                'let restored = load_model("deep.json")\n'
                'print nn_predict_many(restored, [[0.1, 0.2], [0.8, 0.4]])',
                output=output.append, base_dir=folder
            )
            self.assertEqual(len(output[0]), 2)
            self.assertEqual(len(output[0][0]), 1)

    def test_deep_network_rejects_invalid_architecture(self):
        with self.assertRaisesRegex(ForeverRuntimeError, "3 to 10"):
            self.run_program("nn_create_deep([2, 3])")
        with self.assertRaisesRegex(ForeverRuntimeError, "from 1 to 512"):
            self.run_program("nn_create_deep([2, 0, 1])")

    def test_deep_network_reports_invalid_batch_row(self):
        with self.assertRaisesRegex(ForeverRuntimeError, "row 1:.*wrong size"):
            self.run_program(
                "let model = nn_create_deep([2, 4, 3, 1])\n"
                "nn_predict_many(model, [[1, 2], [1]])"
            )



    def test_mini_batch_training_is_deterministic(self):
        source = (
            'let model = nn_create_deep([1, 4, 3, 1], 21, "tanh")\n'
            'let trained = nn_train_batches(model, [[0], [1], [2], [3]], '
            '[[1], [3], [5], [7]], 30, 0.01, 2, 9, true)\n'
            'print trained["weights"]\n'
            'print trained["loss_history"]'
        )
        first = self.run_program(source)
        second = self.run_program(source)
        self.assertEqual(first, second)
        self.assertEqual(len(first[1]), 60)

    def test_mini_batch_training_supports_legacy_models(self):
        output = self.run_program(
            'let model = nn_create(1, 3, 1, 5)\n'
            'let trained = nn_train_batches(model, [[0], [1], [2]], '
            '[[1], [3], [5]], 4, 0.01, 2, 4, false)\n'
            'print nn_predict(trained, [1])\n'
            'print trained["loss_history"]'
        )
        self.assertEqual(len(output[0]), 1)
        self.assertEqual(len(output[1]), 8)

    def test_mini_batch_training_validates_options(self):
        with self.assertRaisesRegex(ForeverRuntimeError, "batch_size"):
            self.run_program(
                "let model = nn_create(1, 2, 1)\n"
                "nn_train_batches(model, [[1]], [[1]], 2, 0.01, 0)"
            )
        with self.assertRaisesRegex(ForeverRuntimeError, "shuffle must be a Boolean"):
            self.run_program(
                "let model = nn_create(1, 2, 1)\n"
                "nn_train_batches(model, [[1]], [[1]], 2, 0.01, 1, 42, 1)"
            )



    def test_early_stopping_tracks_validation_and_restores_best_model(self):
        output = self.run_program(
            'let model = nn_create_deep([1, 4, 3, 1], 13, "tanh")\n'
            'let trained = nn_train_early_stop(model, [[0], [1], [2]], [[1], [3], [5]], '
            '[[0.5], [1.5]], [[2], [4]], 40, 0.02, 5, 0.0, 2, 17, true)\n'
            'print trained["best_epoch"]\n'
            'print trained["stopped_early"]\n'
            'print trained["validation_history"]\n'
            'print trained["training_history"]\n'
            'print nn_predict(trained, [1.0])'
        )
        self.assertGreater(output[0], 0)
        self.assertEqual(len(output[2]), len(output[3]))
        self.assertGreaterEqual(len(output[2]), 1)
        self.assertEqual(len(output[4]), 1)

    def test_early_stopping_halts_after_patience(self):
        output = self.run_program(
            'let model = nn_create(1, 3, 1, 5)\n'
            'let trained = nn_train_early_stop(model, [[0], [1]], [[0], [1]], '
            '[[0.5]], [[100]], 20, 0.000000001, 2, 1000000000.0, 1, 3, false)\n'
            'print trained["best_epoch"]\n'
            'print trained["stopped_early"]\n'
            'print trained["validation_history"]'
        )
        self.assertEqual(output[0], 0)
        self.assertTrue(output[1])
        self.assertEqual(len(output[2]), 2)

    def test_early_stopping_validates_patience_and_min_delta(self):
        with self.assertRaisesRegex(ForeverRuntimeError, "patience must be"):
            self.run_program(
                "let model = nn_create(1, 2, 1)\n"
                "nn_train_early_stop(model, [[1]], [[1]], [[1]], [[1]], 2, 0.01, 0)"
            )
        with self.assertRaisesRegex(ForeverRuntimeError, "min_delta must not be negative"):
            self.run_program(
                "let model = nn_create(1, 2, 1)\n"
                "nn_train_early_stop(model, [[1]], [[1]], [[1]], [[1]], 2, 0.01, 1, -0.1)"
            )



    def test_softmax_classifier_trains_and_predicts_classes(self):
        output = self.run_program(
            'let model = nn_create_classifier([2, 5, 2], 7, "tanh")\n'
            'let trained = nn_train(model, [[-2, 0], [-1, 0], [1, 0], [2, 0]], '
            '[[1, 0], [1, 0], [0, 1], [0, 1]], 350, 0.04)\n'
            'print nn_predict(trained, [-1.5, 0])\n'
            'print nn_classify(trained, [-1.5, 0])\n'
            'print nn_classify_many(trained, [[-2, 0], [-1, 0], [1, 0], [2, 0]])\n'
            'print trained["loss_history"][0]\n'
            'print trained["loss_history"][349]'
        )
        self.assertAlmostEqual(sum(output[0]), 1.0, places=6)
        self.assertEqual(output[1], 0)
        self.assertEqual(output[2], [0, 0, 1, 1])
        self.assertLess(output[4], output[3])

    def test_classifier_rejects_invalid_targets_and_non_classifier(self):
        with self.assertRaisesRegex(ForeverRuntimeError, "sum to 1"):
            self.run_program(
                "let model = nn_create_classifier([2, 3, 2])\n"
                "nn_train(model, [[0, 1]], [[0.2, 0.2]], 1)"
            )
        with self.assertRaisesRegex(ForeverRuntimeError, "at least 2 output classes"):
            self.run_program("nn_create_classifier([2, 3, 1])")
        with self.assertRaisesRegex(ForeverRuntimeError, "expects a classifier"):
            self.run_program(
                "let model = nn_create_deep([2, 3, 2])\n"
                "nn_classify(model, [1, 2])"
            )

    def test_classifier_save_and_load_preserves_softmax(self):
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as folder:
            output = []
            run_source(
                'let model = nn_create_classifier([2, 4, 2], 8)\n'
                'save_model("classifier.json", model)\n'
                'let restored = load_model("classifier.json")\n'
                'print nn_predict(restored, [0.2, 0.4])\n'
                'print nn_classify(restored, [0.2, 0.4])',
                output=output.append, base_dir=folder
            )
            self.assertAlmostEqual(sum(output[0]), 1.0, places=6)
            self.assertIn(output[1], (0, 1))



    def test_classification_evaluation_returns_metrics_and_confusion_matrix(self):
        output = self.run_program(
            'let model = nn_create_classifier([2, 5, 2], 7, "tanh")\n'
            'let trained = nn_train(model, [[-2, 0], [-1, 0], [1, 0], [2, 0]], '
            '[[1, 0], [1, 0], [0, 1], [0, 1]], 250, 0.04)\n'
            'let metrics = nn_classification_evaluate(trained, '
            '[[-2, 0], [-1, 0], [1, 0], [2, 0]], '
            '[[1, 0], [1, 0], [0, 1], [0, 1]])\n'
            'print metrics["samples"]\n'
            'print metrics["classes"]\n'
            'print metrics["accuracy"]\n'
            'print metrics["cross_entropy"]\n'
            'print metrics["confusion_matrix"]\n'
            'print metrics["macro_f1"]'
        )
        self.assertEqual(output[0], 4)
        self.assertEqual(output[1], 2)
        self.assertGreaterEqual(output[2], 0.0)
        self.assertLessEqual(output[2], 1.0)
        self.assertGreaterEqual(output[3], 0.0)
        self.assertEqual(sum(sum(row) for row in output[4]), 4)
        self.assertGreaterEqual(output[5], 0.0)
        self.assertLessEqual(output[5], 1.0)

    def test_classification_evaluation_rejects_regression_and_invalid_targets(self):
        with self.assertRaisesRegex(ForeverRuntimeError, "expects a classifier"):
            self.run_program(
                "let model = nn_create_deep([2, 3, 2])\n"
                "nn_classification_evaluate(model, [[1, 2]], [[1, 0]])"
            )
        with self.assertRaisesRegex(ForeverRuntimeError, "sum to 1"):
            self.run_program(
                "let model = nn_create_classifier([2, 3, 2])\n"
                "nn_classification_evaluate(model, [[1, 2]], [[0.1, 0.1]])"
            )



if __name__ == "__main__":
    unittest.main()

    def test_adam_training_reduces_deep_regression_loss(self):
        output = self.run_program(
            'let model = nn_create_deep([1, 5, 1], 7)\n'
            'let trained = nn_train_adam(model, [[0], [1], [2]], [[1], [3], [5]], 300, 0.03, 3)\n'
            'print model["loss_history"]\n'
            'print trained["loss_history"][0]\n'
            'print trained["loss_history"][299]\n'
            'print trained["optimizer"]\n'
            'print nn_predict(trained, [1.5])'
        )
        self.assertEqual(output[0], [])
        self.assertLess(output[2], output[1])
        self.assertEqual(output[3], "adam")
        self.assertAlmostEqual(output[4][0], 4.0, delta=0.8)

    def test_adam_training_supports_softmax_classifiers(self):
        output = self.run_program(
            'let model = nn_create_classifier([2, 5, 2], 9)\n'
            'let trained = nn_train_adam(model, [[0, 0], [0, 1], [1, 0], [1, 1]], [[1, 0], [1, 0], [0, 1], [0, 1]], 120, 0.02, 4)\n'
            'print trained["loss_history"][0]\n'
            'print trained["loss_history"][119]\n'
            'print nn_classify_many(trained, [[0, 0], [1, 1]])'
        )
        self.assertLess(output[1], output[0])
        self.assertEqual(output[2], [0, 1])

    def test_adam_training_is_deterministic_and_does_not_mutate_input(self):
        output = self.run_program(
            'let a = nn_create_deep([1, 3, 1], 11)\n'
            'let b = nn_create_deep([1, 3, 1], 11)\n'
            'let ta = nn_train_adam(a, [[0], [1]], [[0], [1]], 8, 0.01, 1, 5)\n'
            'let tb = nn_train_adam(b, [[0], [1]], [[0], [1]], 8, 0.01, 1, 5)\n'
            'print a["weights"]\n'
            'print ta["weights"]\n'
            'print ta["weights"] == tb["weights"]'
        )
        self.assertNotEqual(output[0], output[1])
        self.assertTrue(output[2])

    def test_adam_rejects_invalid_settings_and_legacy_models(self):
        with self.assertRaisesRegex(ForeverRuntimeError, "batch_size must be"):
            self.run_program('let m = nn_create_deep([1, 2, 1])\nnn_train_adam(m, [[1]], [[1]], 2, 0.01, 0)')
        with self.assertRaisesRegex(ForeverRuntimeError, "dimensions do not match"):
            self.run_program('let m = nn_create_deep([2, 2, 1])\nnn_train_adam(m, [[1]], [[1]])')
        with self.assertRaisesRegex(ForeverRuntimeError, "deep model"):
            self.run_program('let m = nn_create(1, 2, 1)\nnn_train_adam(m, [[1]], [[1]])')
    def test_model_format_version_is_written_without_mutating_model(self):
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as folder:
            output = []
            run_source(
                'let model = nn_create_deep([1, 3, 1], 5)\n'
                'save_model("versioned.json", model)\n'
                'let restored = load_model("versioned.json")\n'
                'print model["model_format_version"]\n'
                'print restored["model_format_version"]\n'
                'print nn_predict(restored, [0.5])'
                , output=output.append, base_dir=folder
            )
            self.assertEqual(output[0], 0)
            self.assertEqual(output[1], 1)
            self.assertEqual(len(output[2]), 1)

    def test_legacy_unversioned_model_loads_as_version_zero(self):
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as folder:
            output = []
            run_source(
                'let model = nn_create(1, 2, 1, 4)\n'
                'write_text("legacy.json", "{\\"kind\\":\\"dense_nn\\",\\"input_size\\":1,\\"hidden_size\\":2,\\"output_size\\":1,\\"weights_input_hidden\\":[[0,0],[0,0]],\\"bias_hidden\\":[0,0],\\"weights_hidden_output\\":[[0,0]],\\"bias_output\\":[0],\\"loss_history\\":[]}")\n'
                'let old = load_model("legacy.json")\n'
                'print old["model_format_version"]\n'
                'print nn_predict(old, [0.2])'
                , output=output.append, base_dir=folder
            )
            self.assertEqual(output[0], 0)
            self.assertEqual(output[1], [0.0])

    def test_future_model_format_is_rejected(self):
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as folder:
            with self.assertRaisesRegex(ForeverRuntimeError, "newer than supported"):
                run_source(
                    'write_text("future.json", "{\\"kind\\":\\"dense_nn\\",\\"model_format_version\\":99}")\n'
                    'load_model("future.json")', base_dir=folder
                )
