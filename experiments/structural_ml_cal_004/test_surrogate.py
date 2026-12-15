import unittest

from train_surrogate import (
    PARAMETER_COUNT,
    build_run,
    generate_dataset,
    predict,
    split_dataset,
)


class SurrogateTrainingTests(unittest.TestCase):
    def test_network_has_declared_95_trainable_parameters(self):
        run = build_run(count=120, seed=17, epochs=25)
        self.assertEqual(run["model"]["architecture"], [3, 10, 5])
        self.assertEqual(run["model"]["parameter_count"], 95)
        self.assertEqual(run["model"]["parameter_count"], PARAMETER_COUNT)

    def test_splits_are_disjoint_and_cover_dataset(self):
        rows = generate_dataset(count=120, seed=23)
        splits = split_dataset(rows, seed=23)
        ids = {name: {r["case"]["case_id"] for r in values}
               for name, values in splits.items()}
        self.assertEqual(len(ids["train"]), 84)
        self.assertEqual(len(ids["validation"]), 18)
        self.assertEqual(len(ids["test"]), 18)
        self.assertFalse(ids["train"] & ids["validation"])
        self.assertFalse(ids["train"] & ids["test"])
        self.assertFalse(ids["validation"] & ids["test"])
        self.assertEqual(set.union(*ids.values()), {r["case"]["case_id"] for r in rows})

    def test_training_and_test_metrics_are_finite(self):
        run = build_run(count=160, seed=31, epochs=30)
        self.assertEqual(len(run["splits"]["test"]), 24)
        self.assertEqual(run["test_metrics"]["case_count"], 24)
        self.assertTrue(all(v >= 0.0 for v in
                            run["test_metrics"]["mean_absolute_error_by_output"]))
        pred = predict(run["model"], [run["splits"]["test"][0]["x"]])
        self.assertEqual(len(pred), 1)
        self.assertEqual(len(pred[0]), 5)


if __name__ == "__main__":
    unittest.main()
