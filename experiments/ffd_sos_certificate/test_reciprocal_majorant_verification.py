import unittest
from fractions import Fraction as F
from reciprocal_majorant_verification import (
    I, reciprocal_polynomial, residual_coefficients, certify_nonnegative,
    verify_majorant, reciprocal_tail_bound, sqrt_enclosure,
    power_to_bernstein_on_interval,
)


def horner_interval(coefficients, x):
    value = I(0)
    for coefficient in reversed(coefficients):
        value = value * I(x) + coefficient
    return value


class ReciprocalVerificationTests(unittest.TestCase):
    def test_sqrt_enclosure_is_outward(self):
        x = F(2)
        s = sqrt_enclosure(x, 80)
        self.assertLessEqual(s.lo*s.lo, x)
        self.assertGreaterEqual(s.hi*s.hi, x)

    def test_exact_zero_case(self):
        for method in ("taylor", "chebyshev"):
            p = reciprocal_polynomial(method, F(0), 24)
            self.assertEqual(p, [I(1)])

    def test_taylor_coefficients_are_enclosed(self):
        p = reciprocal_polynomial("taylor", F(1,10), 4)
        expected = [F(1)+F(1,10)**5/F(9,10), -1, 1, -1, 1]
        for got, want in zip(p, expected):
            self.assertLessEqual(got.lo, want)
            self.assertGreaterEqual(got.hi, want)

    def test_invalid_inputs(self):
        with self.assertRaises(ValueError):
            reciprocal_polynomial("taylor", F(1), 4)
        with self.assertRaises(ValueError):
            reciprocal_polynomial("bad", F(1,2), 4)
        with self.assertRaises(ValueError):
            reciprocal_polynomial("taylor", F(1,2), -1)

    def test_bernstein_constant_positive(self):
        b = power_to_bernstein_on_interval([I(2)], F(1,2))
        self.assertEqual(len(b), 1)
        self.assertEqual(b[0].lo, 2)

    def test_bernstein_verifier_passes_positive_and_finds_negative_witness(self):
        self.assertEqual(
            certify_nonnegative([I(1)], F(1,2))["status"], "PASS"
        )
        failed = certify_nonnegative([I(-1)], F(1,2))
        self.assertEqual(failed["status"], "FAIL")
        self.assertEqual(failed["witness"], "0")

    def test_analytic_tail_bounds(self):
        theta, degree = F(1,10), 4
        taylor = reciprocal_tail_bound("taylor", theta, degree)
        exact_taylor = theta**(degree+1)/(1-theta)
        self.assertLessEqual(taylor.lo, exact_taylor)
        self.assertGreaterEqual(taylor.hi, exact_taylor)
        cheb = reciprocal_tail_bound("chebyshev", theta, degree)
        self.assertGreater(cheb.lo, 0)
        self.assertLessEqual(cheb.lo, cheb.hi)
        self.assertEqual(reciprocal_tail_bound("chebyshev", F(0), 12), I(0))

    def test_taylor_and_chebyshev_whole_interval_certificates(self):
        for method in ("taylor", "chebyshev"):
            result = verify_majorant(method, F(1,10), 4, max_depth=12)
            self.assertEqual(result["positivity"]["status"], "PASS", result)
            self.assertGreaterEqual(
                F(result["positivity"]["terminal_min_bernstein_lower"]), 0
            )
            self.assertGreaterEqual(
                F(result["max_coefficient_interval_width"]), 0
            )

    def test_small_theta_no_float_underflow_path(self):
        p = reciprocal_polynomial("chebyshev", F(1,10**12), 24)
        self.assertEqual(len(p), 25)
        self.assertTrue(all(x.lo <= x.hi for x in p))

    def test_both_methods_have_no_negative_rational_witnesses(self):
        # Pointwise adversarial checks supplement (but do not replace) the
        # whole-interval Bernstein proof.
        for theta in (F(1,100), F(1,10), F(1,2), F(9,10)):
            points = (-theta, -theta/2, F(0), theta/2, theta)
            for method in ("taylor", "chebyshev"):
                for degree in (2, 4, 8, 16):
                    p = reciprocal_polynomial(method, theta, degree)
                    residual = residual_coefficients(p)
                    for point in points:
                        enclosure = horner_interval(residual, point)
                        self.assertGreaterEqual(
                            enclosure.hi, 0,
                            (method, theta, degree, point, enclosure)
                        )

    def test_adversarial_whole_interval_grid(self):
        # These are actual whole-interval certificates, not point samples.
        cases = (
            (F(1,100), 2),
            (F(1,10), 4),
            (F(1,2), 4),
            (F(9,10), 2),
        )
        for theta, degree in cases:
            for method in ("taylor", "chebyshev"):
                result = verify_majorant(method, theta, degree, max_depth=16)
                self.assertEqual(
                    result["positivity"]["status"], "PASS",
                    (method, theta, degree, result["positivity"])
                )

    def test_high_degree_chebyshev_coefficients_remain_defined(self):
        for theta in (F(1,10**12), F(1,10), F(9,10)):
            for degree in (32, 48, 64):
                p = reciprocal_polynomial("chebyshev", theta, degree)
                self.assertEqual(len(p), degree+1)
                self.assertTrue(all(c.lo <= c.hi for c in p))


if __name__ == "__main__":
    unittest.main()
