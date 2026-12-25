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

The script uses CVXPY/CLARABEL for the grid-based polynomial-vector selection and SOS SDP, plus SciPy sparse coefficient transformations for branch-and-bound.

## Interpretation and fail-closed status

- `theta >= 1`, invalid element Jacobian, failed Cholesky, or failed SDP: ABSTAIN.
- The dense-grid minimum is a numerical candidate upper bound, not a proof of the global maximum of compliance.
- The sampled `grid_min(g)` is only a diagnostic, not an SOS certificate.
- Gram eigenvalues are numerical diagnostics. A research-grade certificate additionally requires checking the polynomial coefficient identity residual, PSD residuals with a declared tolerance, and the direction/validity of the stiffness majorant `K(z) <= K_s(z)` over the full box.
- BnB currently reports subdivision/cap status; its lower-bound validity depends on the surrogate and interval arithmetic assumptions. Do not label the output a rigorous proof until those assumptions are independently discharged.
- Output status is deliberately `NUMERICAL_DIAGNOSTIC_ONLY`, never engineering PASS.

## Scope

This code is an independent experimental scaffold based on the supplied prototype. It is not a reproduction of Li (2026), and it does not establish an engineering design certificate.
