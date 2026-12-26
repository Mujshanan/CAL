import unittest
from fractions import Fraction as F

from q8_reciprocal_integration import run_q8_reciprocal_integration


class Q8ReciprocalIntegrationTests(unittest.TestCase):
    def test_q8_m4_amplitude_point_one_certifies_both_methods(self):
        report = run_q8_reciprocal_integration(
            m=4, amplitude="0.1", nx=5, ny=2, degree=4, max_depth=16
        )
        self.assertEqual(report["elements"], 10)
        self.assertEqual(report["gauss_points"], 90)
        self.assertEqual(report["unique_x_profiles"], 15)
        self.assertLessEqual(F(report["max_theta_upper"]), F(1,10))
        self.assertGreater(F(report["min_d0_lower"]), 0)
        self.assertGreater(F(report["min_determinant_lower"]), 0)
        self.assertEqual(report["certificate_counts"]["PASS"], 30)
        self.assertEqual(report["certificate_counts"]["FAIL"], 0)
        self.assertEqual(report["certificate_counts"]["INCONCLUSIVE"], 0)

    def test_q8_integration_reports_full_box_as_conservative_domain(self):
        report = run_q8_reciprocal_integration()
        self.assertIn("full box", report["control_domain"])
        self.assertIn("not an SOS", report["scope_note"])


if __name__ == "__main__":
    unittest.main()
