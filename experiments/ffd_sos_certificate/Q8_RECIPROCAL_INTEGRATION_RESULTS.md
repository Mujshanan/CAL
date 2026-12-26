# Q8 reciprocal integration results

Run configuration:
- Q8 tapered beam, `m=4`, amplitude `0.1`
- mesh `5x2` (10 elements)
- 3x3 Gauss rule: 90 element quadrature points
- 15 unique x-Gauss profiles; each profile is repeated at six y-Gauss locations
- reciprocal degree 4
- full physical control box `[-1,1]^4`, a conservative superset of the volume-preserving slice

## Certified geometry bounds

| Quantity | Result |
|---|---:|
| Maximum `theta_q = ||alpha_q||_1` upper bound | 0.1 |
| Minimum `d0_q` lower bound | 0.1627048399691022 |
| Minimum `d0_q(1-theta_q)` lower bound | 0.16087112932612385 |

These bounds use a rational enclosure of `sqrt(3/5)` and exact-rational interval propagation through the aligned piecewise-linear FFD hats. The determinant identity is
`det J_q(z) = d0_q(1 + alpha_q^T z)`, with
`d0_q = 2 h0(t_q)/(nx ny)` and
`alpha_q,j = A phi_j(t_q)`.
The exact hat partition-of-unity bound gives `theta_q <= A = 0.1`.

## Whole-interval positivity certificates

| Method | Profiles certified | PASS | FAIL | INCONCLUSIVE | Subdivision depth |
|---|---:|---:|---:|---:|---:|
| Taylor | 15 | 15 | 0 | 0 | 0 |
| Chebyshev | 15 | 15 | 0 | 0 | 4–5 |

Total: 30/30 whole-interval scalar certificates passed. The Chebyshev coefficient interval widths were at most approximately `2.1e-48`; Taylor coefficients are exact rational intervals of zero width.

At the worst-case `theta=0.1` and degree 4, the analytic truncation bounds are approximately:
- Taylor: `1.1111111111111111e-5`
- Chebyshev: `6.696461904276875e-7`

The Chebyshev analytic tail bound is about 16.59 times smaller for this scalar setting. This is a scalar approximation-tail comparison, not an SOS gap comparison.

## CI

The dedicated Q8 integration workflow passed:
- exact reciprocal verifier tests: 12/12
- Q8 integration tests: 2/2
- report-generation step: passed

Workflow run: https://github.com/Mujshanan/CAL/actions/runs/51923509200

## Interpretation and limits

The result establishes reciprocal-majorant positivity for the Q8 determinant factor over the full control box, for the stated mesh, amplitude and degree. The full box is conservative relative to the volume-equality constraint.

It does **not** establish a finite-element compliance bound, numerator positivity, stiffness positive definiteness, a Gram PSD decomposition, an SOS certificate, or a Chebyshev-versus-Taylor SOS gap/runtime advantage. Those require the restored SOS backend and independent verification of the numerator and Gram certificate.
