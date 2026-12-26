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
- The minimum over the evaluated parameter grid is a discrete feasible-point upper bound for that grid's minimum. A verified feasible point also upper-bounds the continuous-box minimum; rigorous interval evaluation of the selected point is still required to make that upper value certified.
- The inverse-determinant Taylor remainder is bounded elementwise by `rho_e = theta_e**order / ((1-theta_e)*d0_e)`. At each quadrature point, the polynomial numerator `N_e(z)=det(J_e(z))**2 * B_e(z).T @ D @ B_e(z)` is pointwise positive semidefinite when `D` is positive semidefinite and `det(J_e(z))` is positive. The code adds `rho_e*N_e(z)` to the truncated reciprocal-times-numerator polynomial. Since the scalar reciprocal remainder satisfies `R_e(z) <= rho_e`, the difference is `(rho_e-R_e(z))*N_e(z)`, which is pointwise positive semidefinite. This is the tight PSD-numerator correction; the older `rho_e*B_e*I_e` norm correction is not used. The analytical argument depends on exact degree-2 numerator interpolation and the positivity assumptions; numerical interpolation residuals are diagnostics, not exact proofs.
- The sampled `grid_min(g)` and sampled minimum eigenvalue of `K_s-K_exact` are diagnostics, not proofs. The analytical elementwise remainder argument establishes the majorant; the grid check is intended to catch implementation errors.
- Gram eigenvalues and the SOS coefficient identity residual are numerical diagnostics with explicit fail-closed tolerances. A floating-point SDP output is not an exact rational certificate.
- BnB reports subdivision/cap status. A `CAP` result means the requested gap was not closed. Do not describe the output as a completed global certificate unless all numerical and mathematical obligations have been independently discharged.
- Output status is deliberately `NUMERICAL_DIAGNOSTIC_ONLY`, never engineering PASS.

## Constant-versus-polynomial vector diagnostic

Pinned CLARABEL sweep, 2x2 mesh, reciprocal order 3, half-widths (0.2, 0.1), with BnB skipped:

| Vector degree | SOS lower estimate | Grid candidate upper | Diagnostic gap | Gram dimensions |
|---:|---:|---:|---:|---|
| 0 (constant) | 77.9409535 | 83.0413273 | 6.14197% | 6, 3, 3, 1 |
| 1 | 81.7425526 | 83.0413273 | 1.56401% | 10, 6, 6, 3 |
| 2 | 81.7425529 | 83.0413273 | 1.56401% | 15, 10, 10, 6 |
| 3 | 81.7425536 | 83.0413273 | 1.56401% | 21, 15, 15, 10 |
| 4 | 81.7425528 | 83.0413273 | 1.56401% | 28, 21, 21, 15 |

Allowing an affine polynomial vector raises the numerical SOS lower estimate by about 3.80160 and reduces the observed grid-to-SOS gap by about 4.58 percentage points. This is evidence that vector selection is a material source of conservatism; a constant vector is inadequate for this benchmark. Increasing the vector degree beyond 1 produces no meaningful improvement (the degree-1-to-4 lower-estimate spread is about 1.0e-6), while Gram dimensions increase substantially. This supports using degree 1 as the current cost-effective candidate basis, not as a proven optimum basis.

The comparison is now solver-controlled: CLARABEL is the only permitted solver, with pinned package versions and explicit tolerances. The vector-selection status is optimal for degrees 0, 1, and 3, and optimal_inaccurate for degrees 2 and 4; those latter candidates pass the direct primal-residual check but should remain identified as such. The SOS SDP status is optimal for all five degrees.

The remaining 1.56401% is not established to be solely an SOS-relaxation gap. The best grid point is a feasible point and therefore gives an upper bound on the discrete grid minimum; once its compliance is rigorously interval-evaluated, it also gives an upper bound on the continuous-box minimum. The grid search alone does not establish near-globality. Smallest Gram eigenvalues range from about -1.41e-8 to -5.96e-8 for degrees 1–4, and -1.47e-7 for degree 0. They lie within the current numerical acceptance tolerance but are not exact PSD proofs. SOS coefficient-identity residuals range from about 7.1e-15 to 1.9e-12; the degree-2 numerator interpolation relative residual is 1.74e-16. These are numerical diagnostics, not exact certificates.

## Scope

This code is an independent experimental scaffold based on the supplied prototype. It is not a reproduction of Li (2026), and it does not establish an engineering design certificate.


## Family B mechanics port

`family_b.py` adds the supplied `PropF` geometry/element routine and a
separately labelled `Prob` contract reconstruction. The historical `Prob`
source was not available, so this file must not be described as recovered
source. Its compatibility constants are taken from the existing experiment
(`L=4`, `H=1`, and the same plane-stress `D)); `C.NY` defaults to 2 and
must be set before model construction. Do not mutate `C.NY` while an instance
is alive.

The first regression gate is `camber+camber2`, `B=(1.2,0.6)`, 41x41
normalized-parameter grid, with expected minima:

| Mesh | Grid minimum |
|---:|---:|
| 4x2 | 120.5604 |
| 8x2 | 236.4227 |
| 16x2 | 253.3779 |

The implementation independently reproduced 120.5603699, 236.4227139,
and 253.3779075, respectively. This is a numerical regression against the
supplied reference values, not proof that the reconstructed `Prob` is
historically identical. The regression is enforced in `test_family_b.py`.

Only after this gate passes should `camber+thick`, `B=(1.5,0.3)`, be used
for the h-refinement and subsequent parameterization sweeps. Its
`numerator identity` check is sampled floating-point evidence; the exact
majorant argument still requires the stated polynomial and positivity
assumptions to be discharged independently.


### Family B regression diagnosis

The first CI attempt initially failed the 4x2 compliance regression: the
reconstructed `Prob.omega` assembled `k/det(J)`. This is inconsistent with
the supplied `PropF.quad`, whose second return is already
`k = B.T @ D @ B * det(J)`, i.e. the Jacobian-weighted Q4 contribution.
The physical quadrature assembly must add `k` directly. Dividing by
`det(J)` removes the integration measure; on the 4x2 reference mesh it
produced 15.0700462 instead of 120.5604. The implementation now assembles
`k` directly. The numerator in `build` remains `N = k * det(J)`, as
required by the reciprocal-determinant representation. This correction is
driven by the mechanics contract and reference regression, not parameter
fitting.


### Family B h-refinement: first SOS diagnostic

Run configuration: `camber+thick`, `B=(1.5,0.3)`, reciprocal order 3,
degree-1 polynomial vector, CLARABEL settings inherited from
`ffd_sos.py`, and a 41x41 grid for the compliance candidate upper value.
The same grid is used to sample `g` for the diagnostic split.

| Mesh | `theta` | Grid UB candidate | Argmin z | SOS lower estimate | Candidate gap |
|---:|---:|---:|---:|---:|---:|
| 4x2 | 0.268301270 | 121.9502312523 | (1, 1) | 120.1085734775 | 1.510172% |
| 8x2 | 0.284150635 | 172.2415486636 | (0, 1) | 169.6292162291 | 1.516668% |
| 16x2 | 0.292075318 | 183.0813085047 | (0, 1) | 180.3676358402 | 1.482223% |

All three `theta` values are below 1. The observed sampled gap split
(`grid UB - min_grid(g)`, then `min_grid(g) - SOS lower`) is:

| Mesh | UB - sampled min(g) | sampled min(g) - SOS |
|---:|---:|---:|
| 4x2 | 1.8416581 | -3.13e-7 |
| 8x2 | 2.6123338 | -1.41e-6 |
| 16x2 | 2.7136727 | -3.50e-9 |

The second term is at solver/numerical scale, so the current observed gap is
dominated by the selected degree-1 vector field rather than by the SOS
relaxation. This is only a diagnostic split: `min_grid(g)` is not a
certified global minimum and cannot be used as an exact gap decomposition.
The grid argmin is a feasible point, hence an upper bound on the discrete
minimum. Rigorous interval evaluation of its compliance is still needed to
certify the corresponding upper bound on the continuous-box minimum; the
grid search itself does not establish near-globality.

SOS statuses were `optimal`; coefficient-identity residuals were
4.26e-14, 1.42e-14, and 2.84e-14. Minimum Gram eigenvalues were
-1.22e-7, -2.94e-7, and -8.74e-9. These small negative eigenvalues mean the
floating-point Gram matrices are not exact PSD certificates. Report the
SOS values as numerical lower estimates, not formal certified lower bounds.
The 13-test suite, including the sampled Family B stiffness-majorant check,
and the complete workflow passed in CI run
[51808084877](https://github.com/Mujshanan/CAL/actions/runs/51808084877).

### Remaining proof and optimization gates

The Family B h-refinement and deterministic Sobol m-sweep are now implemented
and exercised in CI. The Sobol fit is reproducible but has not yet improved
on the grid-SDP vector selector. The Taylor-at-zero trial is rejected for
global approximation quality.

Remaining work:
- test whether higher Sobol sample powers or degree (m=4) improve the
  energy-weighted fit without unstable Gram matrices;
- discharge Gram PSD exactly (or with a separately justified rigorous
  numerical enclosure) before calling any SOS lower estimate certified;
- rigorously interval-evaluate the selected feasible parameter point before
  reporting a certified continuous-box upper value and closed optimization gap;
- recover or independently compare the historical `Prob` source before
  claiming historical-source equivalence.


### Sobol vector m-sweep (energy-weighted fit)

The Taylor expansion about `z=0` was rejected as a useful global trial vector:
for `m=0,...,3`, it produced very negative SOS lower estimates on all
three meshes despite Taylor recurrence residuals around 1e-13. This is a
failure of global approximation quality, not of the coefficient recurrence.

The replacement uses deterministic scrambled Sobol points (128 fit points,
64 independent validation points, seed 20261225). For each degree `m`, the polynomial vector minimizes the sampled stiffness-energy error:

`sum_j (u_m(z_j)-K_s(z_j)^(-1)p)^T K_s(z_j)(u_m(z_j)-K_s(z_j)^(-1)p)`.

The normal equations use `K_s(z_j)u_*(z_j)=p`, so the fit does not require
forming the exact inverse solution at the training points. The resulting
polynomial remains only a trial vector; SOS is still responsible for the
lower-bound construction.

| Mesh | (m=0) lower (gap) | (m=1) lower (gap) | (m=2) lower (gap) | (m=3) lower (gap) |
|---:|---:|---:|---:|---:|
| 4x2 | -1.3576 (101.11%) | 79.8162 (34.55%) | 114.8748 (5.80%) | 117.0401 (4.03%) |
| 8x2 | -0.9989 (100.58%) | 132.3811 (23.14%) | 169.3472 (1.68%) | 169.0454 (1.86%) |
| 16x2 | -0.7024 (100.38%) | 113.6141 (37.94%) | 179.4396 (1.99%) | 180.0787 (1.64%) |

For `m=3`, validation relative energy errors were 5.255%, 4.499%, and
6.181% for 4x2, 8x2, and 16x2. The `m=2` lower estimate is slightly better
than `m=3` on 8x2, so the degree sweep is not monotonically improving on
every mesh. Compared with the degree-1 grid-SDP vector from the preceding
section, the Sobol `m=3` lower estimates are slightly weaker on all three
meshes. Sobol is therefore a reproducible non-grid alternative, not yet a
performance improvement over the grid-SDP selector.

The sampled split `grid UB - min_grid(g)` accounts for essentially all of
the candidate gap; `min_grid(g) - SOS lower` is near solver precision. This
again suggests that vector approximation, not the SOS relaxation, is the
dominant numerical limitation. The split is diagnostic only because neither
grid extremum is a certified global extremum.

All `m=3` SOS statuses were `optimal`, and coefficient identity residuals
were between 5.68e-14 and 8.53e-14. Minimum Gram eigenvalues were
-5.80e-8, -3.05e-7, and -3.14e-8. The numerical SDP outputs are not exact
PSD certificates. The full test, h-refinement, Sobol `m`-sweep, and FFD
smoke workflow passed in CI run
[51808825967](https://github.com/Mujshanan/CAL/actions/runs/51808825967).


### Reciprocal-order and vector-degree isolation (CI run 51809365944)

At fixed Family B model (`camber+thick`, `B=(1.5,0.3)), 8x2 mesh,
degree-1 grid-selected vector, and the same 41x41 candidate grid, the
reciprocal truncation order sweep gave:

| Reciprocal order s | SOS lower estimate | Grid candidate upper | Candidate gap |
|---:|---:|---:|---:|
| 3 | 169.6292162291 | 172.2415486636 | 1.516668% |
| 5 | 172.0714150964 | 172.2415486636 | 0.098776% |
| 7 | 172.2297329113 | 172.2415486636 | 0.006860% |
| 9 | 172.2406855800 | 172.2415486636 | 0.000501% |

This isolates the reciprocal-surrogate truncation as the dominant contributor
to the initial ~1.52% candidate gap for this fixed vector selector. It does
not prove the global optimum: the grid value is a feasible candidate upper
value, and the SOS lower values remain numerical until Gram PSD is discharged.
Minimum Gram eigenvalues across the sweep were approximately
-2.23e-7, -3.73e-8, and -8.24e-8 for s=5,7,9 respectively; s=3 had
-2.94e-7. The coefficient identity residuals remained at or below
5.68e-14.

The degree-2 grid SDP at s=3 returned lower estimate 169.6292158530,
essentially identical to degree 1 (169.6292162291), with the same
1.516668% candidate gap. Its minimum Gram eigenvalue was -2.02e-8.
Increasing vector degree from 1 to 2 therefore did not improve this case.
Both jobs and the test suite passed in
[CI run 51809365944](https://github.com/Mujshanan/CAL/actions/runs/51809365944).

### Next refinement gates

The next CI batch increases Sobol fitting to 256 and 512 points at degree 3,
and extends the Family B h-refinement to 32x2. These are empirical
sensitivity checks only. A boundary-weighted fit centered at the observed
grid candidate is not yet implemented. Exact/rational Gram PSD discharge
and a rigorous global upper bound remain open before any formal optimality
claim.


### 32x2 refinement and larger Sobol fits (CI run 51809804430)

The degree-1 grid-selector refinement extends the Family B `camber+thick`
case to 32x2:

| Mesh | theta | Grid candidate upper | SOS lower estimate | Candidate gap |
|---|---:|---:|---:|---:|
| 4x2 | 0.26830127 | 121.9502312523 | 120.1085734775 | 1.510172% |
| 8x2 | 0.28415064 | 172.2415486636 | 169.6292162291 | 1.516668% |
| 16x2 | 0.29207532 | 183.0813085047 | 180.3676358402 | 1.482223% |
| 32x2 | 0.29603766 | 186.1343447565 | 183.3929837911 | 1.472786% |

The reciprocal parameter remains below 0.30 and its incremental growth
decreases over this sequence. The candidate gap remains near 1.5%; this is
evidence of stable numerical behavior, not a mesh-independent theorem.

At 8x2, degree-3 Sobol fitting with 256 and 512 points returned lower
estimates 169.0563567230 and 169.0579394445, respectively, corresponding
to candidate gaps 1.849259% and 1.848340%. These are only small improvements
over neither the 128-point Sobol result (1.855611%) nor the grid selector
(1.516668%). Validation relative energy errors were about 4.50% for both
larger sample counts. Uniform sample-count growth is therefore not an
effective fix for the observed vector-fit gap in this experiment.

The boundary-weighted Sobol experiment is tracked separately; it is not
included in these conclusions until its CLI path and CI run pass. All SOS
lower estimates remain numerical pending rigorous Gram PSD discharge.

### Exact rational Gram discharge (4x2; CI run 51811700171)

The numerical SOS Gram matrices are now rationalized entrywise, symmetrized,
and shifted by a rational diagonal amount. Each shifted rational matrix is
checked by exact Fraction LDL^T arithmetic. The coefficient identity is then
reconstructed exactly from the unshifted rational matrices. Its exact
coefficient residual is bounded in the l1 norm. On [-1,1]^2, every monomial
square and each of the four localizing polynomials is between zero and one;
therefore the residual l1 norm plus the diagonal-shift allowance
(delta times the sum of Gram dimensions) gives a valid uniform correction
to the numerical t.

For the Family B `camber+thick`, B=(1.5,0.3), 4x2, order-3,
degree-1 grid-selector case:

| Quantity | Result |
|---|---:|
| Numerical SOS t | 120.1085734775 |
| Rationally discharged lower bound | 120.108570188 |
| Rational diagonal shift | 1.316e-7 |
| Exact coefficient-residual l1 allowance | 5.681e-14 |
| Exact LDL^T checks | all four shifted Gram matrices positive definite |

This is an exact rational certificate for nonnegativity of the represented
floating-coefficient polynomial g-(120.108570188...) on the box. It is not
by itself an end-to-end proof for the physical compliance problem: the
floating-point construction of the polynomial stiffness majorant and its
interpolation identities still require independent rigorous enclosures or
exact derivations. The selected feasible-point compliance has since been
enclosed by outward-rounded interval arithmetic (see the interval upper-bound
section below). A feasible point gives an upper bound on the box minimum;
the grid search itself does not establish near-globality.

### Frozen-rule high-order exact discharge gate

The 8x2 exact-discharge workflow is being advanced from order 3 to the
frozen-rule reciprocal order 9. The order-9 numerical SOS lower estimate is
172.2406855800 against grid feasible value 172.2415486636, an observed gap
of 0.000501%. The purpose of the high-order exact run is to report, at this
same order, the rational diagonal shift, exact coefficient-residual
allowance, total correction, correction relative to the feasible upper
value, and Gram dimensions. 

### Boundary-weighted Sobol: positive but masked result (CI run 51810390063)

At Family B 8x2, degree 3, 256 fit points, seed 20261225, Gaussian weights
centered at z=(0,1) with scale 0.35 produced:

| Selector | SOS lower estimate | Candidate gap | Validation energy error |
|---|---:|---:|---:|
| Uniform Sobol | 169.0563567230 | 1.849259% | 4.504% |
| Boundary-weighted Sobol | 169.6014352060 | 1.532797% | 9.739% |
| Degree-1 grid selector | 169.6292162291 | 1.516668% | — |

Boundary weighting improved the Sobol lower estimate and narrowed the
candidate gap, at the cost of a larger validation energy error. It is
classified as a positive-but-masked result: its value depends on the
downstream certificate, and it did not outperform the grid selector in this
comparison. It is not classified as a negative result.
The boundary-weighted Gram minimum eigenvalue was -3.621e-7 before rational
discharge; this is not an exact PSD test. CI run
[51810390063](https://github.com/Mujshanan/CAL/actions/runs/51810390063)
passed syntax, tests, and all numerical commands.


### Frozen-rule order-9 exact discharge and mesh scaling (CI run 51813339119)

The order-9 exact rational discharge passed for 8x2, 16x2, and 32x2.
The exact Fraction LDL^T check passed for all four shifted Gram matrices
at every mesh. The SOS polynomial degree at s=9 gives Gram dimensions
[28, 21, 21, 15] (total dimension 85), unchanged across these meshes.
The earlier 4x2 order-3 regression has dimensions [10, 6, 6, 3]
(total 25).

| Mesh | s | Numerical t | Exact discharged lower | Shift | Exact residual l1 | Total correction (t - lower) | Correction / feasible candidate |
|---|---:|---:|---:|---:|---:|---:|---:|
| 4x2 | 3 | 120.1085734775 | 120.108570188 | 1.316e-7 | 5.681e-14 | 3.2895e-6 | 2.70e-8 |
| 8x2 | 9 | 172.2406855800 | 172.24067773 | 9.235e-8 | 9.851e-14 | 7.8500e-6 | 4.56e-8 |
| 16x2 | 9 | 183.0804182782 | 183.0804043 | 1.645e-7 | 1.158e-13 | 1.39782e-5 | 7.63e-8 |
| 32x2 | 9 | 186.1334481762 | 186.133434829 | 1.570e-7 | 1.708e-13 | 1.33472e-5 | 7.17e-8 |

The total correction is the difference between the numerical t and the
exact discharged lower bound; it includes the diagonal-shift allowance
and the exact coefficient-identity residual. Ratios use the respective
grid feasible candidate values (121.9502312523, 172.2415486636,
183.0813085047, and 186.1343447565). The displayed shifts and residuals
are rounded; the lower-bound differences are the authoritative total
corrections.

At s=9 the relative correction remains below 8e-8 across 8x2--32x2.
Its absolute size grows from 7.85e-6 to about 1.4e-5 and then slightly
falls; it does not scale monotonically with mesh. The correction is
negligible relative to the candidate value, but this does not close the
separate physical-proof obligations: exact/interval validation of the
stiffness-majorant and interpolation identities, and continuum convergence.
The feasible-point interval enclosure is now completed for all four meshes
(see below).
CI run [51813339119](https://github.com/Mujshanan/CAL/actions/runs/51813339119)
passed both smoke and syntax jobs, including tests and all three order-9
exact-discharge commands.


### Interval-certified feasible-point upper bounds (CI run 51815104525)

The selected 41x41-grid minimizer was evaluated independently using
outward-rounded interval arithmetic. The implementation encloses the
geometry, trigonometric terms, Gauss-point Jacobians, element stiffnesses,
global assembly, and free-DOF linear solve. Every interval LU pivot was
required to exclude zero. The resulting interval encloses the compliance at
the exact decimal parameter point used by the run.

| Mesh | Selected feasible point | Interval compliance enclosure (reported endpoints) | Exact SOS lower bound | Certified gap ceiling |
|---|---:|---:|---:|---:|
| 4x2 (s=3) | (1, 1) | [121.95023125230916122, 121.95023125230916122] | 120.108570188 | 1.51018% |
| 8x2 (s=9) | (0, 1) | [172.24154866358462407, 172.24154866358462407] | 172.24067773 | 0.000506% |
| 16x2 (s=9) | (0, 1) | [183.08130850469948571, 183.08130850469948571] | 183.0804043 | 0.000494% |
| 32x2 (s=9) | (0, 1) | [186.13434475650426657, 186.13434475650426657] | 186.133434829 | 0.000489% |

The displayed interval endpoints are rounded for readability; the runtime
interval objects retain their outward-rounded endpoints. Gap ceilings are
rounded upward using the reported interval upper endpoint and a conservative
downward rounding of the displayed exact lower bound. The interval point
evaluation supplies a rigorous feasible-point upper bound, while the exact
rational Gram discharge supplies the lower bound for the represented
polynomial optimization problem. Consequently, these are mesh-wise
optimization-gap certificates for the represented finite-element model,
conditional on the already stated stiffness-majorant and numerator
interpolation identities being exact or rigorously enclosed.

The 8x2--32x2 gaps are below 0.00051%. The 4x2 case retains the earlier
order-3 reciprocal surrogate and is not directly comparable as a same-order
mesh sequence. These results do not prove continuum convergence, certify
the underlying engineering model, or replace independent verification of
the stiffness-majorant/interpolation derivation.

CI [run 51815104525](https://github.com/Mujshanan/CAL/actions/runs/51815104525)
passed syntax, the full experiment test suite, and all four interval
upper-bound evaluations, including 32x2.


### Interval coefficient enclosure for the Family B SOS polynomial

The Family B exact-Gram path now constructs the scalar polynomial coefficients
from outward-rounded interval arithmetic rather than treating the floating
coefficient assembly as exact. The enclosure module independently evaluates
the quadrature-point determinant and the affine numerator factor at the
reference and parameter-direction points, forms the degree-two numerator
coefficients, propagates the determinant-reciprocal series and its
`theta^s/(1-theta)` correction, and contracts the assembled local
coefficients against the selected trial vector.

The interval computation interprets the geometry dimensions, parameter-box
half-widths, unit load, and plane-stress material constants as exact decimal
rationals. In particular, the material matrix is exactly
`[[100/91,30/91,0],[30/91,100/91,0],[0,0,35/91]]`, consistent with
`E=1` and `nu=0.3`. The Gauss coordinate is enclosed by mpmath interval
arithmetic. The interval path checks positive lower bounds for every reference
determinant, checks interval consistency with the analytically established determinant z0-independence identity, and obtains a
certified upper bound for each reciprocal parameter `theta_q`; it abstains
if any `theta_q >= 1`.

Each scalar polynomial coefficient is returned as an IEEE-754 midpoint with
an exact rational radius. The l1 sum of those radii, including midpoint-to-
binary-float conversion, is subtracted in the exact rational SOS discharge.
The numerical SDP is solved for the midpoint polynomial, and exact Fraction
LDL^T checks still discharge the rationalized Gram matrices. Thus the
coefficient uncertainty is now paid for explicitly rather than supplied as
an assumed zero radius.

This is an interval enclosure for the scalar `g` polynomial generated by
the stated Family B geometry and exact rational material model. It does not
by itself replace the separate analytic proof that the determinant is affine
and independent of z0 for this geometry class, the pointwise PSD proof for
the numerator, or the constrained stiffness positive-definiteness condition
needed for inverse order. The interval path also does not prove continuum
convergence or engineering validity. The exact-Gram command reports the
certified `theta_upper`, minimum `d0_lower`, coefficient count, and total
coefficient l1 radius so these quantities can be audited per mesh.


### Coefficient-enclosed two-sided results (Family B: camber+thick)

The integrated interval-coefficient plus exact-rational-Gram workflow completed
successfully on the four benchmark meshes. The table below reports bounds
rounded **outward** to six decimal places: lower bounds are rounded down and
feasible-point interval upper bounds are rounded up. The gap column is computed
from those conservative displayed endpoints.

| Mesh | reciprocal order | certified lower (down) | interval feasible upper (up) | gap ceiling |
|---|---:|---:|---:|---:|
| 4x2 | 3 | 120.108561 | 121.950232 | 1.510183% |
| 8x2 | 9 | 172.240677 | 172.241549 | 0.000507% |
| 16x2 | 9 | 183.080404 | 183.081309 | 0.000495% |
| 32x2 | 9 | 186.133434 | 186.134345 | 0.000490% |

The interval coefficient diagnostics were:

| Mesh | certified theta upper | reference determinant lower | scalar coefficients | coefficient l1 radius |
|---|---:|---:|---:|---:|
| 4x2 | 0.268301270189 | 0.125 | 25 | 1.462e-14 |
| 8x2 | 0.284150635095 | 0.0625 | 55 | 1.703e-14 |
| 16x2 | 0.292075317547 | 0.03125 | 55 | 2.120e-14 |
| 32x2 | 0.296037658774 | 0.015625 | 55 | 1.517e-14 |

For all four runs, exact rational LDL^T verification returned positive
definiteness for the shifted Gram matrices. The corresponding diagonal shifts
were 3.322e-7, 9.236e-8, 1.645e-7, and 1.570e-7; coefficient-identity l1
residuals were 1.535e-13, 7.716e-14, 1.440e-13, and 1.146e-13, respectively.
The interval coefficient radii are explicitly subtracted by the exact SOS
discharge. Reported floating-point lower bounds are rounded downward from the
exact rational lower bounds.

These are bounds for the stated discrete Q4 model, material constants,
parameter box, and chosen trial polynomials. They do not establish continuum
convergence, physical-model validation, or positive definiteness of the
constrained stiffness beyond the assumptions separately proved for the
geometry class. The 4x2 result uses order 3; the refined meshes use order 9.


### Bottleneck isolation: reciprocal order versus trial-vector degree (CI runs 51841299290 and 51841214115)

This section records the diagnostic interpretation of the reciprocal-order and
vector-degree experiments. The two sweeps vary different components and must
not be conflated with the interval-coefficient/exact-rational two-sided
certificates above.

**Reciprocal-order sweep (diagnostic).** At fixed Family B
`camber+thick`, `B=(1.5,0.3)`, 8x2 mesh, degree-1 grid-selected vector,
and 41x41 candidate grid, the order sweep was:

| Reciprocal order s | SOS lower estimate | Grid feasible candidate | Candidate gap | Gap ratio to previous row | Per-order factor |
|---:|---:|---:|---:|---:|---:|
| 3 | 169.6292162291 | 172.2415486636 | 1.516668% | — | — |
| 5 | 172.0714150964 | 172.2415486636 | 0.098776% | 0.06512 | 0.2552 |
| 7 | 172.2297329113 | 172.2415486636 | 0.006860% | 0.06945 | 0.2635 |
| 9 | 172.2406855800 | 172.2415486636 | 0.000501% | 0.07303 | 0.2702 |

The end-to-end gap reduction from s=3 to s=9 is about 3.03e3-fold;
the geometric mean factor per added reciprocal order is about 0.263.
The interval-enclosed upper bound for the quadrature reciprocal parameter on
this mesh is `theta_upper=0.284150635095`. The observed per-order factors
(about 0.255--0.270) are of the same scale and approach this geometric
contraction factor. This is consistent with the reciprocal-series remainder
being the dominant *controllable* source of the gap in this fixed-vector
sweep. It is not a proof that the full compliance-gap ratio equals theta:
the scalar remainder is multiplied by parameter-dependent PSD numerators,
and the observed candidate gap also includes the trial-vector, SOS
representation, and feasible-point effects. In particular, this table is a
numerical diagnostic, not an interval-certified order-by-order gap table.

For a target candidate-gap tolerance of 0.01% in this specific 8x2
experiment, s=7 already gives 0.006860%, while s=9 gives 0.000501%.
Thus s=7 is the lower-cost tested order meeting that diagnostic tolerance;
s=9 supplies substantially more margin. This is a benchmark-specific
cost/accuracy observation, not a universal order-selection rule.

**Trial-vector degree comparison (diagnostic; s=3, not s=9).** The
degree-1 and degree-2 runs were both performed on the 8x2 mesh at reciprocal
order s=3 with the same 41x41 grid candidate. Their numerical SOS lower
estimates were:

| Vector degree | SOS lower estimate | Grid feasible candidate | Candidate gap |
|---:|---:|---:|---:|
| 1 | 169.6292162291 | 172.2415486636 | 1.516668% |
| 2 | 169.6292158530 | 172.2415486636 | 1.516668% |

The degree-2 lower estimate is lower by
`3.761e-7` (about `2.22e-9` relative to the degree-1 lower estimate);
it is not an improvement. The difference is negligible at the displayed
gap precision, but it should be reported rather than described only as
"essentially the same". This comparison supports retaining degree 1 as the
cost-effective choice for this tested model, box, mesh, load, and reciprocal
order. It does **not** establish that the exact optimizer field
`K(z)^(-1)f` is generally affine, nor does it establish that degree 2
would be unhelpful at s=9, on a wider box, under a different load, or for
another geometry family. The larger degree increases polynomial/SOS
representation size without a measured gain in this particular comparison.

**Evidence classes and proof boundary.** The reciprocal-order and degree
tables above are solver-generated diagnostics from the smoke workflow.
They are not themselves rigorous lower/upper-bound certificates. By
contrast, the coefficient-enclosed two-sided table earlier in this README
uses interval coefficient radii, exact rational Gram discharge, and
outward-rounded feasible-point evaluation for its stated configurations.
Do not visually or verbally label the diagnostic sweep rows as certified.
The exact-rational/interval pipeline is currently reported for s=3 on 4x2
and s=9 on 8x2--32x2; it does not certify the s=5 and s=7 rows.

CI status at the time of this update:
- [Run 51841299290](https://github.com/Mujshanan/CAL/actions/runs/51841299290):
  syntax, tests, all four exact-Gram benchmark commands, reciprocal-order
  sweep, degree comparison, and all four interval feasible-point evaluations
  completed successfully.
- [Run 51841214115](https://github.com/Mujshanan/CAL/actions/runs/51841214115):
  syntax and tests passed; the 32x2 interval-upper step and a final
  boundary-weighted Sobol diagnostic were still running/pending at the
  latest status check. This run is not marked green here.

These results narrow the numerical bottleneck but do not close all analytical
proof obligations. In particular, the constrained free-DOF stiffness
positive-definiteness needed to infer inverse order must be established
uniformly on the parameter box. The determinant/numerator identities and
their hypotheses (including pointwise PSD of the numerator and the
stiffness-majorant order) must also remain explicit proof obligations unless
discharged by a written analytic derivation or rigorous enclosure. No claim
of continuum convergence or engineering-model validation follows from these
finite-dimensional experiments.


### Degree-1 versus degree-2 vector at the certified reciprocal order (CI run 51842509364)

The degree comparison was repeated at the reciprocal order used by the
8x2 coefficient-enclosed benchmark. Configuration is unchanged:
Family B `camber+thick`, `B=(1.5,0.3)`, 8x2 mesh, 41x41 candidate
grid, and CLARABEL vector/SOS selection. Both degrees use the same
feasible candidate upper value, 172.2415486636 at `z=(0,1)`.

| Trial-vector degree | SOS lower estimate | Candidate gap |
|---:|---:|---:|
| 1 | 172.2406855806 | 0.000501% |
| 2 | 172.2406844393 | 0.000502% |

At `s=9`, degree 2 is lower by approximately `1.1413e-6`
(about `6.62e-9` relative to the degree-1 lower estimate); its displayed
candidate gap is very slightly worse, not better. The degree-2 solve reports
SOS status `optimal`, coefficient-identity residual `2.842e-14`, and
minimum numerical Gram eigenvalue `-1.021e-8`. Its sampled split is
`UB - min_grid(g) = 0.00086435893` and
`min_grid(g) - SOS = -1.3464182e-7`. For degree 1 at the same order,
the corresponding split is `0.00086387885` and
`-7.9585041e-7`.

These are solver/grid diagnostics, not exact-rational Gram discharges for
the degree-2 candidate. The degree-1 `s=9` lower estimate has a separate
exact-rational Gram discharge recorded in the coefficient-enclosed benchmark
table; that proof does not transfer to the degree-2 polynomial.

**Decision for the tested configuration:** retain degree 1. Raising the
trial-vector degree to 2 at `s=9` does not improve the observed lower
estimate or candidate gap, while increasing the polynomial/SOS representation.
This supports the cost choice at the actual 8x2, `s=9` benchmark, but does
not show that the exact optimizer is affine, that degree 2 is unhelpful for
other meshes/boxes/loads, or that higher degrees can never help.

The dedicated degree-2-at-`s=9` step, all existing smoke steps, and the
syntax job passed in CI run
[51842509364](https://github.com/Mujshanan/CAL/actions/runs/51842509364).

### Next priority: uniform positive definiteness

With the benchmark-matched degree comparison complete, further vector-degree
sweeps are not the next priority. The next proof task is to establish
`K(z) \succ 0` uniformly on the full parameter box for the constrained
free-DOF system. This is a validity condition for the inverse-order argument,
not a gap-tuning exercise. The geometry/Jacobian, local Q4 kernel, assembly,
and clamped-boundary steps must be stated and checked explicitly; compactness
then upgrades pointwise positive definiteness to a uniform positive lower
eigenvalue on the compact parameter box. The determinant/numerator
polynomial identities and the assumptions behind the stiffness majorant
remain separate proof obligations and must not be silently subsumed into
this argument.


## Analytic positive-definiteness proof for the constrained Family B Q4 system

This section establishes the missing pointwise kernel argument for the fixed,
finite-dimensional Family B meshes. Combined with compactness of the
parameter box, it gives a mesh-specific uniform positive-definiteness
constant. It does **not** claim a lower eigenvalue bound uniform in mesh
refinement.

### 1. Positive Jacobian throughout the parameter box

For the camber+thick family,
x=Lt and y=eH[1+mu1(1-2t)]+mu0 sin(pi t), with
mu1=0.3 z1, z1 in [-1,1], and t in [0,1].
On an element with reference coordinates (xi,eta), the isoparametric Q4
geometry has the bilinear form

\[
x=x_c+a\xi,\qquad
y=y_c+b\xi+c\eta+r\xi\eta,
\qquad a=\frac{L}{2N_x}>0.
\]

Because adjacent vertical edge levels differ by 1/N_y in coordinate e,
the vertical Jacobian factor is

\[
c+r\xi
=\frac{H}{2N_y}
\left[1+\mu_1(1-2t_i(\xi))\right],
\qquad t_i(\xi)\in[0,1].
\]

The camber term mu0 sin(pi t) is independent of e, so it does not enter
this factor. Since |mu1|<=0.3,

\[
c+r\xi\ge\frac{0.7H}{2N_y}>0,
\qquad
\det J=a(c+r\xi)
\ge\frac{0.7LH}{4N_xN_y}>0.
\]

Thus every element map is orientation-preserving throughout the full
parameter box. This is an analytic bound, not a quadrature-grid check.

### 2. Kernel of one fully integrated Q4 element

The plane-stress constitutive matrix is positive definite:
its eigenvalues are 70/91, 130/91, and 35/91.
All four 2x2 Gauss weights and all four Jacobian determinants are
positive. Therefore zero element energy implies that all three
engineering-strain components vanish at each of the four Gauss points.

Write the bilinear displacement interpolation as

\[
u=u_0+u_1\xi+u_2\eta+u_3\xi\eta,
\qquad
v=v_0+v_1\xi+v_2\eta+v_3\xi\eta.
\]

For the geometry above,

\[
\partial_x=\frac1a\left(
\partial_\xi-\frac{b+r\eta}{c+r\xi}\partial_\eta
\right),
\qquad
\partial_y=\frac1{c+r\xi}\partial_\eta.
\]

At the four Gauss points (xi,eta)=(+/-1/sqrt(3),+/-1/sqrt(3)),
zero epsilon_yy=v_y gives
v2+v3 xi=0 at both distinct xi-coordinates, hence v2=v3=0.
Zero engineering shear gamma_xy=u_y+v_x then gives

\[
u_2+u_3\xi+(c+r\xi)\frac{v_1}{a}=0
\quad\text{at }\xi=\pm1/\sqrt3,
\]

so u2=-c v1/a and u3=-r v1/a.
Finally, zero epsilon_xx=u_x at both distinct eta-coordinates
gives u1=-b v1/a. Consequently

\[
u=u_0-\frac{v_1}{a}(y-y_c),
\qquad
v=v_0+\frac{v_1}{a}(x-x_c).
\]

This is exactly a planar rigid-body displacement (two translations and
one infinitesimal rotation). Conversely, every such rigid displacement
has zero strain. Hence the local 8x8 Q4 stiffness matrix has kernel
dimension exactly three and rank exactly five for every element in this
geometry class. The proof uses the four full-integration Gauss points
and the nonvanishing factor c+r xi; it is not an inference from
numerical matrix ranks.

### 3. Assembly and clamped-boundary kernel

If a global assembled displacement has zero energy, positivity of the
element energies implies that its restriction to every element is a
rigid-body displacement of the form just derived. Two adjacent elements
share two distinct physical nodes. Their rigid-body displacement fields
agree at those nodes by conformity; two planar infinitesimal rigid
motions agreeing at two distinct points are identical. Since the
structured mesh is connected, all elements therefore carry the same
global rigid-body displacement.

The full clamp on the left edge fixes at least two distinct nodes.
A planar rigid-body displacement vanishing at two distinct points is
identically zero. Thus the assembled stiffness restricted to the free
DOFs has trivial kernel:

\[
K(z)\succ0
\quad\text{for every }z\in[-1,1]^2.
\]

### 4. Uniformity on the compact parameter box

For each fixed mesh, the entries of the assembled free-DOF matrix
K(z) are continuous in z: the nodal coordinates are continuous,
the Jacobian determinant is bounded away from zero by Step 1, and the
Gauss-point element integrands are continuous rational functions with
nonvanishing denominators. The smallest eigenvalue is therefore a
continuous positive function on the compact box [-1,1]^2. It attains
a strictly positive minimum:

\[
\exists\,\kappa_{N_x,N_y}>0:\qquad
K(z)\succeq\kappa_{N_x,N_y}I
\quad\forall z\in[-1,1]^2.
\]

The constant is mesh-specific; no mesh-independent coercivity estimate
is asserted here.

### Consequence and remaining certification boundary

This closes the positive-definiteness hypothesis needed for the
finite-dimensional inverse-order implication
K_s(z) >= K(z) > 0 implies K_s(z)^(-1) <= K(z)^(-1),
provided the separately stated polynomial stiffness-majorant
inequality has been established.

It does not by itself discharge the other majorant obligations:
the determinant and numerator identities, pointwise positive
semidefiniteness of the numerator, and the exact coefficient/interval
enclosures used by the SOS certificate remain separate checks. In
particular, the finite-dimensional result does not establish continuum
coercivity or a mesh-independent lower eigenvalue bound.


## Analytic determinant and numerator identities for Family B camber+thick

The preceding positive-definiteness proof closes the inverse-order
hypothesis for each fixed mesh. The following algebra records why the
quadrature-local reciprocal majorant has the required polynomial structure;
it is specific to the camber+thick mapping and the vertical-column mesh.

At a fixed element and quadrature point, the isoparametric coordinate map
has
\[
J=
\begin{pmatrix}
a & \beta_q(z_0,z_1)\\
0 & c(z_1)
\end{pmatrix},
\qquad a>0.
\]
Here \(a=L/(2N_x)\) is parameter-independent. At the fixed quadrature ordinate, the upper-right entry
\(\beta_q(z_0,z_1)=b(z_0,z_1)+r(z_0,z_1)\eta_q\)
contains both camber and thickness contributions and is affine in
\((z_0,z_1)\). The lower-right entry is the vertical derivative. The
camber displacement \(\mu_0\sin(\pi t)\) is identical at the two vertical
nodes of a column, so it cancels from this derivative; consequently
\(c\) is affine in \(z_1\) and independent of \(z_0\).

It follows exactly that
\[
\Delta_q(z)=\det J=a\,c(z_1)=\Delta_{0,q}(1+\alpha_q z_1),
\]
where \(\Delta_{0,q}=\Delta_q(0)>0\). This is an identity from the bilinear Q4 coordinate
map, not a fit to parameter samples.

For the code's convention \(J=dN\,X\), let
\(G=J^{-1}dN\) be the \(2\times4\) physical shape-function gradient
matrix. The \(3\times8\) engineering-strain matrix \(\mathcal B\) is
obtained from \(G\) by the fixed linear strain-assembly map
(the rows are \(\epsilon_{xx},\epsilon_{yy},\gamma_{xy}\), with
interleaved nodal displacement columns). Therefore
\[
F_q(z):=\Delta_q(z)\mathcal B_q(z)
=\mathcal E\!\left(\operatorname{adj}(J_q(z))\,dN\right),
\]
where \(\mathcal E\) denotes that fixed linear assembly map. Since
\[
\operatorname{adj}(J_q)=
\begin{pmatrix}
c(z_1)&-\beta_q(z_0,z_1)\\
0&a
\end{pmatrix},
\]
\(F_q(z)\) is affine in \((z_0,z_1)\). With the fixed positive-definite
plane-stress matrix \(D\), define
\[
N_q(z):=\Delta_q(z)^2\mathcal B_q(z)^TD\mathcal B_q(z)=F_q(z)^TDF_q(z).
\]
Thus \(N_q(z)\) is a matrix polynomial of total degree at most two and
\(N_q(z)\succeq0\) pointwise, because
\[
w^TN_q(z)w=(F_q(z)w)^TD(F_q(z)w)\ge0
\quad\text{for every vector }w.
\]
The degree-two coefficient construction in the implementation is exactly
the expansion of this Gram form; no numerical interpolation assumption
is needed for the identity.

Finally, with \(t_q=\alpha_q z_1\), \(|t_q|\le\theta_q<1\), and
\[
P_{s,q}(t_q)=\sum_{k=0}^{s-1}(-t_q)^k+\frac{\theta_q^s}{1-\theta_q},
\]
the finite geometric-series identity gives
\[
P_{s,q}(t_q)-\frac1{1+t_q}
=\frac{\theta_q^s}{1-\theta_q}
-\frac{(-t_q)^s}{1+t_q}\ge0.
\]
The inequality follows from \(|t_q|\le\theta_q<1\) and
\(1+t_q\ge1-\theta_q\). Therefore, at this quadrature point,
\[
K_{s,q}(z)-K_q(z)
=\frac{1}{\Delta_{0,q}}
\left(P_{s,q}(t_q)-\frac1{1+t_q}\right)N_q(z)
\succeq0.
\]
Positive Gauss weights, element assembly, and restriction to free DOFs
preserve this Loewner order. Together with the constrained
positive-definiteness result above, this supplies the mathematical
hypotheses for the inverse-order comparison on the tested finite-element
family.

**Scope.** The argument depends on the vertical-column geometry
\(x=Lt\), the fact that the camber term is independent of the vertical
coordinate, the affine thickness factor, constant positive-definite
material matrix, and positive quadrature weights. It must not be
transferred without a new derivation to camber+camber2, camber+thick2,
other FFD maps, or meshes with a parameter-dependent horizontal
coordinate. The interval coefficient enclosure and exact rational Gram
discharge remain necessary to certify the scalar SOS lower bound; the
algebra above establishes the structural identities and pointwise
matrix order, not those numerical certificate steps.


## Multi-parameter tapered-beam scaling gate (preflight only)

A new geometry preflight is provided in `tapered_beam_scaling.py`, with
regressions in `test_tapered_beam_scaling.py`. It uses a linearly tapered
cantilever-like Q4 domain,

`x=L t`, `y=eta H0(t)(1+a sum_j z_j phi_j(t))`,

where `H0(t)=1.4-0.6t`, `eta in [-1/2,1/2]`, `z in [-1,1]^m`,
`a=0.20`, and the `phi_j` are nonnegative local hat functions with
bounded overlap and `sum_j phi_j(t) <= 1`. This is a four-, six-, or
eight-parameter geometry test, not yet a completed structural compliance
benchmark.

For this vertical-column mapping, the Q4 quadrature determinant is affine
in the FFD parameters. Its normalized coefficient l1 bound satisfies
`theta <= a = 0.20`: the determinant's parameter weights are nonnegative
interpolants of the hat values, whose sum is at most one. Thus
`det J(z) >= 0.8 det J(0) > 0` throughout the normalized box. The absolute
determinant lower bound decreases under h-refinement, as expected; the
mesh-independent statement is the normalized ratio bound, not an
absolute mesh-independent Jacobian bound.

For clarity, the mesh-independent bound follows directly from the Q4
mapping. Write the nodal section heights as

\[
H_i(z)=H_{0,i}\left(1+a\sum_j\phi_j(t_i)z_j\right).
\]

At a Gauss abscissa \(\xi\in(-1,1)\) in column \(i\), the vertical
Jacobian factor is the positive convex combination

\[
c_i(\xi,z)=\frac{(1-\xi)H_i(z)+(1+\xi)H_{i+1}(z)}{4}.
\]

Consequently

\[
\frac{c_i(\xi,z)}{c_i(\xi,0)}
=1+a\sum_j w_{ij}(\xi)z_j,
\quad
w_{ij}(\xi)=
\frac{(1-\xi)H_{0,i}\phi_j(t_i)
 +(1+\xi)H_{0,i+1}\phi_j(t_{i+1})}
 {(1-\xi)H_{0,i}+(1+\xi)H_{0,i+1}}.
\]

All \(w_{ij}\geq0\), and \(\sum_jw_{ij}\leq1\), because the nodal
hat functions are nonnegative and sum to at most one. Thus
\(\sum_j|a w_{ij}|\leq a\), which proves the normalized
coefficient-l1 bound at every quadrature point, for every mesh and every
parameter count. It also gives the full-box positivity estimate
\(c_i(\xi,z)\geq(1-a)c_i(\xi,0)\). This is an analytic theorem for
this specified vertical-column Q4 geometry, not an inference from the
finite mesh sweep. The sweep is a regression check of the implementation.

The numerical preflight checked the affine determinant identity and found
the following values for `NY=2`, meshes `NX=16,32,64,128`, and
`m=4,6,8`:

| Parameters m | NX | theta | reciprocal order for remainder <= 1% |
|---:|---:|---:|---:|
| 4 | 16, 32, 64, 128 | 0.200000000000 | 3 |
| 6 | 16, 32, 64, 128 | 0.200000000000 | 3 |
| 8 | 16, 32, 64, 128 | 0.200000000000 | 3 |

Here the scalar reciprocal remainder is
`theta^s/(1-theta)`; at `theta=0.2`, order `s=3` gives 1%.
This is a mesh- and parameter-count-independent reciprocal approximation
order for this deliberately structured local-hat geometry class.

**Critical limitation:** this is only the geometry/`theta` gate. It does
not assemble or solve the tapered-beam elasticity problem, construct a
four- to eight-variable polynomial compliance lower bound, discharge a
multivariate SOS certificate, or compare end-to-end certification cost
against subdivision. The current `interval_coefficients.py` and
`exact_sos.py` pipeline is bivariate and cannot certify this model as-is.
Accordingly, no sub-1% compliance gap and no engineering PASS are claimed.
The next blocker is a multivariate coefficient-enclosed certificate (or a
rigorous Bernstein/subdivision lower-bound backend) coupled to an actual
Q4 compliance solve and measured subdivision baseline.

The preflight is intentionally fail-closed on `theta >= 1` or a
non-positive determinant lower bound. Its output status is
`GEOMETRY_AND_THETA_PREFLIGHT_PASSED`, never a compliance certificate.


## Tapered-beam Q4 compliance model (numerical candidate stage)

The new tapered_beam_fe.py module assembles and solves the actual
plane-stress Q4 cantilever problem for the multi-parameter tapered geometry.
It uses the same 2x2 Gauss rule, plane-stress constitutive matrix, full left
clamp, and unit downward load at the middle node of the right edge. The
model reports compliance values at deterministic scrambled-Sobol feasible
parameter points for 4, 6, or 8 local FFD controls and multiple mesh
resolutions.

Run:

~~~bash
python experiments/ffd_sos_certificate/tapered_beam_fe.py \
  --meshes 4 8 16 --parameters 4 --sobol-power 6
~~~

The selected point is a numerical feasible candidate, not a certified
minimizer. The compliance evaluations use floating-point assembly and
linear solves. They do not supply a rigorous interval upper bound, a
box-wide lower bound, a multivariate SOS certificate, or a subdivision
comparison. The Q4 stiffness regression checks symmetry, positive
definiteness, finite positive compliance, parameter dependence, and
deterministic feasible-point selection. CI runs this stage alongside the
geometry preflight.

The research gate is therefore now split cleanly:
1. geometry/reciprocal theorem: analytically established for the specified
   vertical-column local-hat Q4 class;
2. physical compliance model: implemented, with floating-point regression
   tests;
3. certified optimization gap and comparison with subdivision: still open.

Do not label the tapered-beam result certified until interval coefficient
enclosures, multivariate positivity/SOS (or a rigorous alternative),
independent certificate verification, and a rigorous feasible-point
compliance enclosure are implemented and pass.


## Multi-parameter tapered-beam FE scaling gate

The separate `tapered_beam_scaling.py` geometry preflight and
`tapered_beam_fe.py` elasticity model are intentionally different evidence
levels. The latter assembles plane-stress Q4 stiffness matrices, applies a
full left clamp and a unit downward load at the middle node of the right
edge, solves the free system, and evaluates the physical compliance
`p.T @ solve(K,p)`.

The FFD field is vertical and uses localized nonnegative hat functions
`phi_j(t)` with centers `j/(m+1)` and support radius `1/(m+1)`:

`h(t,z) = H0(t) * (1 + a * sum_j phi_j(t) z_j)`, with `a=0.20` and
`z in [-1,1]^m`. The hats have bounded overlap and
`sum_j phi_j(t) <= 1`. For the piecewise-linear nodal geometry used by the
Q4 model, the normalized determinant perturbation therefore has the
uniform bound `theta <= a = 0.20`. Consequently the reciprocal-series
remainder is bounded by `theta^s/(1-theta)`; order 3 makes this scalar
remainder at most 1%, independently of mesh size and parameter count in
this geometry class. This statement concerns the reciprocal approximation
only, not the final compliance gap.

The FE driver searches for a low-compliance feasible parameter point using
a deterministic scrambled Sobol sequence. A feasible point gives an upper
bound on the box minimum, but the Sobol search does not provide a global
lower bound. It is therefore explicitly labelled
`FLOATING_POINT_FE_CANDIDATE_SEARCH_ONLY`. No certified optimization gap
or superiority over subdivision follows from these runs.

The CI scaling sweep now exercises `m=4,6,8` at `Nx=16,32` with
`Ny=2` and 128 Sobol points per case. It records best feasible compliance,
parameter vector, evaluation count, and runtime. These measurements test
the cost of actual elasticity solves as dimension and mesh size increase.
They do not yet test the cost of a rigorous multivariate lower-bound
certificate. The current exact SOS and interval-polynomial pipeline remains
bivariate; the multi-parameter FE experiment must not be described as
certified until a multivariate certificate and independent verifier are
implemented.

**Current gate status:** geometry and reciprocal-order theorem are
established for this restricted tapered vertical-column map; physical FE
candidate search is exercised in CI; certified sub-1% compliance gap and
runtime comparison against subdivision remain open.


## Exact multivariate Bernstein lower-bound primitive

`bernstein_bounds.py` adds a standalone exact-rational lower-bound verifier for
sparse multivariate polynomials. It maps an arbitrary rational box to the unit
cube, converts the polynomial to tensor-product Bernstein form, and uses the
minimum Bernstein coefficient as a rigorous lower bound. If that bound does
not reach a requested target, longest-side bisection recursively subdivides
the box. Every terminal leaf is retained in the returned certificate record;
the result is marked certified only when every leaf reaches the target.

The test suite covers exact affine box mapping, a nonnegative polynomial
whose initial Bernstein coefficients are inconclusive, a multivariate
sum-of-squares example, coefficient-error subtraction, and depth exhaustion.

**Scope boundary:** this primitive certifies the exact rational polynomial
provided as input. Exact arithmetic does not retroactively validate
floating-point finite-element assembly or polynomial fitting. To use it for
those data, the upstream construction must supply a rigorous uniform bound
on the coefficient-induced function error; the verifier subtracts the
caller-supplied bound from each leaf lower bound. No current tapered-beam
compliance certificate is claimed, and this primitive is not yet connected
to the FE solver or a multivariate trial-vector construction.


The verifier also provides `coefficient_l1_error_bound`: given independent
radii for the monomial coefficients, it computes the exact box-dependent
uniform error bound
[
\sum_\alpha r_\alpha\prod_i
\max(|\ell_i|,|u_i|)^{\alpha_i}.
]
This is a conservative enclosure for the difference between the represented
polynomial and any polynomial whose coefficients lie in the supplied
intervals. It can be passed directly as the verifier's coefficient-error
allowance. It does not generate coefficient intervals; those must come from
a separate validated assembly or symbolic derivation.


## Tapered-beam route to a multivariate compliance lower bound

There is a concrete variational route from the FE model to the Bernstein
backend. Fix any parameter-independent, rational free-DOF trial vector
\(v\). The compliance variational principle gives
\[
C(z)=f^T K(z)^{-1}f
=\max_w\{2f^Tw-w^TK(z)w\}
\ge 2f^Tv-v^TK(z)v.
\]

At a Q4 quadrature point the tapered vertical-column map has triangular
Jacobian
\[
J_q(z)=\begin{pmatrix}a&b_q(z)\\0&h_q(z)\end{pmatrix},
\qquad \det J_q=a h_q(z),
\]
where both \(b_q\) and \(h_q\) are affine in the FFD parameters. For the
trial displacement derivatives in reference coordinates, define
\[
W_q(z)=\begin{pmatrix}
h_q v_{x,\xi}-b_q v_{x,\eta}\\
a v_{y,\eta}\\
a v_{x,\eta}+h_q v_{y,\xi}-b_q v_{y,\eta}
\end{pmatrix}.
\]
The engineering-strain vector is \(W_q/(a h_q)\), so the quadrature
contribution to the trial energy is exactly
\[
\omega_q\frac{W_q(z)^T D W_q(z)}{a h_q(z)}.
\]
Its numerator is a nonnegative polynomial of degree at most two.

Write \(h_q(z)=h_{0,q}(1+t_q(z))\), with a proved
\(|t_q(z)|\le\theta_q<1\). The existing reciprocal majorant
\[
P_{s,q}(t)=\sum_{k=0}^{s-1}(-t)^k+
\frac{\theta_q^s}{1-\theta_q}
\ge\frac1{1+t}
\]
therefore gives a polynomial upper bound on each nonnegative trial-energy
contribution. Summing these terms yields a polynomial \(U_s(z)\) satisfying
\(v^TK(z)v\le U_s(z)\) throughout the parameter box. Consequently,
\[
\min_z C(z)\ge
2f^Tv-\max_z U_s(z).
\]
The new Bernstein upper-bound routine can bound \(\max_z U_s(z)\) by the
largest Bernstein coefficient (and subdivision can tighten it). This gives
a mathematically valid route to a multivariate global compliance lower bound.

The construction is now implemented in
`tapered_beam_trial_bound.py`. It encloses \(1/\sqrt3\) by rational
endpoints verified by exact squaring, propagates interval coefficients
through the Q4 quadrature-point strain numerator and reciprocal majorant,
rationalizes a reference-state displacement into a fixed trial vector, and
passes the resulting coefficient centers and radii to the Bernstein upper
bound. The floating-point solve is used only to choose the trial vector; the
variational inequality is then applied to the exact rationalized vector.
The resulting output is a global lower bound on the minimum compliance for
the same 2x2-Gauss Q4 stiffness model.

**Remaining gap-closing requirement:** a certified compliance upper bound
at a feasible parameter point is still needed to turn this lower bound into
a certified relative gap. The current Sobol/FE candidate values are not such
upper bounds. CI is being extended to test the new interval assembly and
lower-bound path; no relative-gap or performance claim is made yet.


For the variational route above, the companion
`subdivided_bernstein_upper_bound` routine adaptively subdivides until every
leaf's Bernstein upper coefficient is below a requested threshold. Its
returned global upper bound remains valid even if the depth limit is reached;
the separate `certified` flag is true only when all leaves meet the target.
A regression uses \(x(1-x)\): the unsplit Bernstein upper bound is
\(1/2\), while one bisection certifies the exact maximum \(1/4\).


A certified feasible upper bound is now also constructed at the reference
design \(z=0\). The code assembles an exact-rational interval enclosure of
the free stiffness matrix \(K(0)\). A floating-point inverse of its midpoint
is used only to select a rational matrix \(B\); the exact interval residual
then verifies
\[
\|I-BK(0)\|_2\le\|I-BK(0)\|_F\le\delta<1.
\]
It follows that \(K(0)\) is invertible and
\[
\|K(0)^{-1}\|_2\le
\frac{\|B\|_F}{1-\delta}.
\]
For the same rational trial vector \(v\), let \(r=f-K(0)v\). The identity
\[
C(0)=2f^Tv-v^TK(0)v+r^TK(0)^{-1}r
\]
and interval bounds on the energy and residual therefore give a certified
upper bound on \(C(0)\). Since \(\min_z C(z)\le C(0)\), this supplies the
upper side of the global compliance bracket. When the polynomial lower bound
is positive, the script reports the conservative relative bracket width
\((U-L)/L\).

The approximate solve and inverse are proposal mechanisms only. Both are
rationalized, and their roles in the proof are discharged by the exact
interval residual checks. This is not a floating-point optimizer claim.

## Certified-atlas margin and load-scope contract

The atlas reference operator is constant on each registered cell
\(\mathcal Z_\alpha\). Write
\(K_\alpha\succ0\), with fixed nonzero load \(f\), and
\[
-\eta_\alpha K_\alpha\preceq K(z)-K_\alpha
\preceq\eta_\alpha K_\alpha,
\qquad 0\le\eta_\alpha<1.
\]
The SPD and nonzero-load assumptions ensure
\(C_\alpha=f^TK_\alpha^{-1}f>0\), so the logarithmic margin is
well-defined. The resulting compliance enclosure is
\[
\frac{C_\alpha}{1+\eta_\alpha}
\le C(z)\le
\frac{C_\alpha}{1-\eta_\alpha}.
\]
No smooth intra-cell trend \(\widehat C_\alpha(z)\) is used: the
certified perturbation is relative to the constant cell operator
\(K_\alpha\). A trend model is out of scope unless a separate
operator/compliance deviation bound around that trend is proved.

For \(x_\alpha=\log(C_\alpha/C_{\max})\), the pass-first
three-state rule makes the undecided margin band half-open:
\[
\log(1-\eta_\alpha)<x_\alpha
\le\log(1+\eta_\alpha).
\]
Because the margin is constant on each cell, there is no within-cell
density \(f_{X,\alpha}(0)\). For a partition with cell measure
\(\mu(\mathcal Z_\alpha)\), the exact fallback mass is
\[
p_{\rm atlas}=\sum_\alpha\mu(\mathcal Z_\alpha)
\mathbf 1\!\left[
\log(1-\eta_\alpha)<x_\alpha
\le\log(1+\eta_\alpha)
\right].
\]
The code computes this discrete sum from cell margins. The heuristic
\(2\eta f_X(0)\) is retired for this piecewise-constant model. A
density approximation may be reconsidered only after specifying a
continuous margin distribution (for example, across cells or from a
validated true-margin surrogate) and stating its approximation error.

The current Family B benchmark uses a fixed, nonzero unit downward
point load at the middle node of the right edge. Self-weight and
geometry-dependent surface pressure are explicitly excluded. If either
is introduced, the load perturbation must also be bounded; the
stiffness-only \(\eta_\alpha\) certificate does not cover it.

The reference compliance is not taken from an inexact solve as if it
were exact. For a rationalized computed vector \(\hat u\), define
\(r=f-K_\alpha\hat u\). Then
\[
C_\alpha=f^T\hat u+\hat u^Tr+
r^TK_\alpha^{-1}r.
\]
The implementation encloses the first two terms using outward-rounded
interval stiffness entries and bounds the nonnegative final term by
\[
0\le r^TK_\alpha^{-1}r
\le \|K_\alpha^{-1}\|_2\,\|r\|_2^2.
\]
The inverse norm and residual norm are themselves bounded by rational
outward enclosures. Only after obtaining this reference-compliance
interval is the multiplicative \(\eta_\alpha\) enclosure applied.
Thus floating-point factorization selects a candidate vector; it is not
the proof of the compliance bound.

The current atlas uses a disjoint registered partition. If future
certificates cover overlapping cells, their valid compliance intervals
at a query point may be intersected by taking the maximum lower endpoint
and minimum upper endpoint; an empty intersection is a certificate
inconsistency and must cause ABSTAIN.
