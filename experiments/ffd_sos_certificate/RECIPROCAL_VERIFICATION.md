# Reciprocal majorant verification

This module is an independent, exact-rational interval verifier for Taylor and
Chebyshev reciprocal majorants on `[-theta, theta]`.

## What is certified

- Rational enclosures for square roots using integer arithmetic.
- Interval monomial coefficients for both constructions.
- Interval coefficients of `(1+r) P(r) - 1`.
- Bernstein positivity on the entire interval, with exact-rational
  de Casteljau subdivision.
- A negative rational witness when interval evaluation proves violation.

A result is one of `PASS`, `FAIL`, or `INCONCLUSIVE`. Failure to prove
positivity within the subdivision budget is never reported as success.

## Important limitation

The verifier deliberately does not claim that every degree/parameter pair
will pass. Interval dependency and endpoint zeros can cause an inconclusive
result. Such cases require tighter arithmetic, symbolic endpoint factorization,
or a different positivity certificate. It is safer to return inconclusive than
to accept a floating-point grid check.

## Run

```bash
python -m unittest discover -s experiments/ffd_sos_certificate -p 'test_reciprocal_majorant_verification.py'
```

The implementation uses only the Python standard library. It does not invoke
an SOS solver and does not report SOS gaps or runtimes.
