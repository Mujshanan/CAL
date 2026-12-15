import math
import unittest

from reference_harness import (
    ReferenceSolveError,
    analytical_symmetric_vertical_anchor,
    build_reference_corpus,
    generate_cases,
    sha256,
    solve_truss,
)


class ReferenceHarnessTests(unittest.TestCase):
    def test_generated_corpus_is_deterministic(self):
        first = build_reference_corpus()
        second = build_reference_corpus()
        self.assertEqual(sha256(first), sha256(second))
        self.assertEqual(len(first["cases"]), 6)
        self.assertEqual(first["status"], "REFERENCE_CORPUS_GENERATED_NOT_ML_EVALUATION")

    def test_symmetric_vertical_load_matches_closed_form(self):
        for case in generate_cases():
            result = solve_truss(case)
            anchor = analytical_symmetric_vertical_anchor(case)
            self.assertTrue(math.isclose(result["apex_displacement_x"],
                                         anchor["apex_displacement_x"],
                                         rel_tol=1e-9, abs_tol=1e-12))
            self.assertTrue(math.isclose(result["apex_displacement_y"],
                                         anchor["apex_displacement_y"],
                                         rel_tol=1e-9, abs_tol=1e-12))
            self.assertLess(result["free_dof_residual_inf"], 1e-6)

    def test_horizontal_load_breaks_symmetry_but_remains_equilibrated(self):
        case = dict(generate_cases()[0], Fx=25_000.0)
        result = solve_truss(case)
        self.assertGreater(abs(result["apex_displacement_x"]), 1e-12)
        self.assertLess(result["free_dof_residual_inf"], 1e-6)

    def test_rejects_missing_nonfinite_and_nonpositive_inputs(self):
        base = generate_cases()[0]
        with self.assertRaises(ReferenceSolveError):
            solve_truss({k: v for k, v in base.items() if k != "E"})
        for bad in (float("nan"), float("inf"), 0.0, -1.0):
            case = dict(base, A=bad)
            with self.assertRaises(ReferenceSolveError):
                solve_truss(case)

    def test_result_is_repeatable(self):
        case = generate_cases()[2]
        self.assertEqual(solve_truss(case), solve_truss(case))


if __name__ == "__main__":
    unittest.main()
