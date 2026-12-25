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

Python 3.10+:

```bash
python -m pip install -r experiments/ffd_sos_certificate/requirements.txt
python experiments/ffd_sos_certificate/ffd_sos.py --meshes 4x2 8x4 8x2 16x2
```

The script uses CVXPY/CLARABEL for polynomial-vector selection and the SOS SDP, plus SciPy sparse coefficient transformations for branch-and-bound. Unexpected exceptions now terminate the command with a nonzero exit code; `theta >= 1` is an explicit, expected abstention.

## Interpretation and fail-closed status

- `theta >= 1`, invalid element Jacobian, failed Cholesky, or failed SDP: ABSTAIN.
- The dense-grid minimum is a numerical candidate upper bound, not a proof of the global maximum of compliance.
- The inverse-determinant Taylor remainder is bounded elementwise by `rho_e = theta_e**order / ((1-theta_e)*d0_e)`. For the symmetric polynomial numerator `N_e(z)=sum_t N_{e,t} z^t`, the code uses `B_e=sum_t ||N_{e,t}||_2`, so `||N_e(z)||_2 <= B_e` on the box. It adds `rho_e*B_e*I_e` to the local constant stiffness coefficient. Thus `K_s(z)-K(z)` is positive semidefinite for every point in the box, subject to the stated polynomial interpolation and symmetry assumptions.
- The sampled `grid_min(g)` and sampled minimum eigenvalue of `K_s-K_exact` are diagnostics, not proofs. The analytical elementwise remainder argument establishes the majorant; the grid check is intended to catch implementation errors.
- Gram eigenvalues and the SOS coefficient identity residual are numerical diagnostics with explicit fail-closed tolerances. A floating-point SDP output is not an exact rational certificate.
- BnB reports subdivision/cap status. A `CAP` result means the requested gap was not closed. Do not describe the output as a completed global certificate unless all numerical and mathematical obligations have been independently discharged.
- Output status is deliberately `NUMERICAL_DIAGNOSTIC_ONLY`, never engineering PASS.

## Scope

This code is an independent experimental scaffold based on the supplied prototype. It is not a reproduction of Li (2026), and it does not establish an engineering design certificate.
