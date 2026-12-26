import unittest
from fractions import Fraction as F

from q8_chebyshev_majorant import chebyshev_reciprocal_interval_polynomial
from q8_reciprocal_integration import run_q8_reciprocal_integration


class Q8ReciprocalIntegrationTests(unittest.TestCase):
    def test_all_90_exact_q8_points_crosscheck_and_certify(self):
        report = run_q8_reciprocal_integration(
            m=4, amplitude="0.1", nx=5, ny=2, degree=4, max_depth=16
        )
        self.assertEqual(report["elements"], 10)
        self.assertEqual(report["gauss_points"], 90)
        self.assertEqual(report["unique_exact_determinant_profiles"], 15)
        self.assertEqual(report["q8_scalar_coefficient_crosschecks"], 90)
        self.assertLessEqual(
            F(report["max_certified_theta"]), F(1, 10) + F(1, 10**24)
        )
        self.assertGreater(F(report["min_reference_determinant_lower"]), 0)
        self.assertGreater(F(report["min_jacobian_determinant_lower"]), 0)
        self.assertTrue(report["all_positive_certificates_pass"])
        for method in ("taylor", "chebyshev"):
            self.assertEqual(report["positivity_counts"][method]["PASS"], 90)
            self.assertEqual(report["positivity_counts"][method]["FAIL"], 0)
            self.assertEqual(report["positivity_counts"][method]["INCONCLUSIVE"], 0)

    def test_zero_variation_q8_majorant_has_explicit_dimension(self):
        polynomial, tail = chebyshev_reciprocal_interval_polynomial(
            {}, F(0), order=5, dimension=3
        )
        self.assertEqual(polynomial, {(0, 0, 0): (F(1), F(1))})
        self.assertEqual(tail, 0)

    def test_empty_polynomial_requires_dimension(self):
        with self.assertRaises(ValueError):
            chebyshev_reciprocal_interval_polynomial({}, F(0), order=5)


if __name__ == "__main__":
    unittest.main()
