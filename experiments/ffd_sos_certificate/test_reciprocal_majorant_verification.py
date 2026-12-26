import unittest
from fractions import Fraction as F
from reciprocal_majorant_verification import (
    reciprocal_polynomial, residual_coefficients, verify_majorant,
    sqrt_enclosure, power_to_bernstein_on_interval,
)

class ReciprocalVerificationTests(unittest.TestCase):
    def test_sqrt_enclosure_is_outward(self):
        x = F(2)
        s = sqrt_enclosure(x, 80)
        self.assertLessEqual(s.lo*s.lo, x)
        self.assertGreaterEqual(s.hi*s.hi, x)

    def test_exact_zero_case(self):
        for method in ("taylor", "chebyshev"):
            self.assertEqual(reciprocal_polynomial(method, F(0), 24)[0].lo, 1)
            self.assertEqual(reciprocal_polynomial(method, F(0), 24)[0].hi, 1)

    def test_taylor_coefficients_are_enclosed(self):
        p = reciprocal_polynomial("taylor", F(1,10), 4)
        expected = [F(1)+F(1,10)**5/F(9,10), -1, 1, -1, 1]
        for got, want in zip(p, expected):
            self.assertLessEqual(got.lo, want)
            self.assertGreaterEqual(got.hi, want)

    def test_invalid_inputs(self):
        with self.assertRaises(ValueError): reciprocal_polynomial("taylor", F(1), 4)
        with self.assertRaises(ValueError): reciprocal_polynomial("bad", F(1,2), 4)
        with self.assertRaises(ValueError): reciprocal_polynomial("taylor", F(1,2), -1)

    def test_bernstein_constant_positive(self):
        b = power_to_bernstein_on_interval([__import__("reciprocal_majorant_verification").I(2)], F(1,2))
        self.assertEqual(len(b), 1)
        self.assertEqual(b[0].lo, 2)

    def test_small_theta_no_float_underflow_path(self):
        p = reciprocal_polynomial("chebyshev", F(1,10**12), 24)
        self.assertEqual(len(p), 25)
        self.assertTrue(all(x.lo <= x.hi for x in p))

if __name__ == "__main__":
    unittest.main()
