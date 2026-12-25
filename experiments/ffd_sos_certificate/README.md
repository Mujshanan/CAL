# FFD SOS certificate experiment

Isolated experiment branch: `experiment/ffd-sos-certificate`.

## Model

- Two-parameter, y-only FFD height field:
  `h(t)=H[1+mu1(1-2t)+mu2(6t^2-6t+1)]`.
- Normalized design variables `z_i=mu_i/b_i` in `[-1,1]`. The default half-widths `(0.2, 0.1)` keep the height field positive over the full box. The previously supplied `(1.5, 0.3)` box is not admissible for this mapping: it permits negative heights and is rejected by the element-Jacobian check.
- Plane-stress Q4 finite elements, 2x2 Gauss integration.
- Left edge fully clamped; unit downward load at the middle node of the right edge.
- Default material and geometry constants are dimensionless benchmark choices.

This is a clamped plate/continuum benchmark, not a Warren truss and not a simply-supported structure. Change the boundary conditions only with a separately documented model revision.

## Run

Python 3.11+ (numerical dependencies are version-pinned):

```bash
python -m pip install -r experiments/ffd_sos_certificate/requirements.txt
python experiments/ffd_sos_certificate/ffd_sos.py --meshes 4x2 8x4 8x2 16x2
```

The script uses CVXPY for polynomial-vector selection and the SOS SDP, plus SciPy sparse coefficient transformations for branch-and-bound. CLARABEL is the sole permitted solver for both optimization stages; there is no silent SCS fallback. Solver tolerances and the numerical package versions are pinned in the script and `requirements.txt`. Use `--degrees 0 1 --skip-bnb` to compare a constant vector (`degree=0`) against a linear polynomial vector (`degree=1`) on the same model and parameter box. Unexpected exceptions terminate the command with a nonzero exit code; `theta >= 1` is an explicit, expected abstention.

## Interpretation and fail-closed status

- `theta >= 1`, invalid element Jacobian, failed Cholesky, or failed SDP: ABSTAIN.
- The dense-grid minimum is a numerical candidate upper bound, not a proof of the global maximum of compliance.
- The inverse-determinant Taylor remainder is bounded elementwise by `rho_e = theta_e**order / ((1-theta_e)*d0_e)`. At each quadrature point, the polynomial numerator `N_e(z)=det(J_e(z))**2 * B_e(z).T @ D @ B_e(z)` is pointwise positive semidefinite when `D` is positive semidefinite and `det(J_e(z))` is positive. The code adds `rho_e*N_e(z)` to the truncated reciprocal-times-numerator polynomial. Since the scalar reciprocal remainder satisfies `R_e(z) <= rho_e`, the difference is `(rho_e-R_e(z))*N_e(z)`, which is pointwise positive semidefinite. This is the tight PSD-numerator correction; the older `rho_e*B_e*I_e` norm correction is not used. The analytical argument depends on exact degree-2 numerator interpolation and the positivity assumptions; numerical interpolation residuals are diagnostics, not exact proofs.
- The sampled `grid_min(g)` and sampled minimum eigenvalue of `K_s-K_exact` are diagnostics, not proofs. The analytical elementwise remainder argument establishes the majorant; the grid check is intended to catch implementation errors.
- Gram eigenvalues and the SOS coefficient identity residual are numerical diagnostics with explicit fail-closed tolerances. A floating-point SDP output is not an exact rational certificate.
- BnB reports subdivision/cap status. A `CAP` result means the requested gap was not closed. Do not describe the output as a completed global certificate unless all numerical and mathematical obligations have been independently discharged.
- Output status is deliberately `NUMERICAL_DIAGNOSTIC_ONLY`, never engineering PASS.

## Scope

This code is an independent experimental scaffold based on the supplied prototype. It is not a reproduction of Li (2026), and it does not establish an engineering design certificate.
