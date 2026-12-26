# FFD bivariate Bernstein vs quadratic-module experiment

## Stage 1 — exact verifier (solver-free)

Specification: `ffd-b-2x2-sdp-v2`, cone tag `qm`.

The verifier uses only Python's standard library and exact `fractions.Fraction`
arithmetic. It implements:

- conversion of a rational 3x3 biquadratic Bezier control net to its exact
  bivariate polynomial map;
- exact Jacobian determinant and degree-(3,3) Bernstein coefficient elevation;
- exact sign checks for the Bernstein coefficients;
- the three-Gram quadratic module
  `Q0 + x(1-x) Q1 + y(1-y) Q2`, with basis sizes 9, 6, and 6;
- exact 25-coordinate coefficient matching over bidegrees 0 through 4;
- symmetric-pivoted rational LDL^T PSD verification, including singular PSD
  matrices and rejection of zero-diagonal/nonzero off-diagonal blocks;
- exact primal Gram and dual moment certificate verification.

The 3x3 control net is a tensor-degree-(2,2) Bezier map. Its Jacobian
determinant lies in the bidegree-(3,3) polynomial space used by the Bernstein
test. The 25 matching equations are for the quadratic-module identity through
bidegree (4,4); coefficients of the determinant outside bidegree (3,3) are
zero.

## Pinned Stage 1 self-tests

1. Identity net: `P[i,j]=(i/2,j/2)`. Exact map is `(u,v)`, determinant is
   `1`, all 16 elevated Bernstein coefficients are `1`. A primal witness
   uses `Q0[constant,constant]=1`, with all other Gram entries zero.
2. Folded net: `P[i,j]=(j/2,i/2)`. Exact map is `(v,u)`, determinant
   `-1`. All 16 elevated degree-(3,3) Bernstein coefficients are exactly
   `-1`. The dual witness is `L=e_(0,0)`: its constant moment is 1 and
   all other moments are zero. Thus `L(det)=-1`; `M0` is the rank-one
   constant-coordinate projector and `M1=M2=0`. The zero localizing
   matrices specifically exercise exact zero-pivot/zero-remainder handling.
3. Nontrivial boundary-feasible QM element:
   `f=x(1-x)+y(1-y)`. Set `Q0=0`, and set only the constant diagonal
   entry of each of `Q1,Q2` to 1. Its degree-(3,3) Bernstein coefficients
   are `b[i,j]=u[i]+u[j]` with
   `u=(0,1/3,1/3,0)`; their exact minimum is 0 and maximum is 2/3.
   The primal matching residual is exactly zero and all three Grams are PSD.

The verifier has no SDP solver dependency. Stage 2 must not start unless all
Stage 1 tests pass. Timeout and failed rationalization are never separation
evidence. No inclusion claim follows from a null experiment.

## Stage 2 — pinned SDP backend and experiment

The selected shared backend is **CVXPY 1.10.0 + SCS 3.4.0**. SCS is called
explicitly; there is no solver auto-fallback. The pins live in
`requirements-sdp.txt`, and the shared adapter is
`experiments/sdp_common/backend.py` so the Q8 SOS work can use the same
backend contract. Runtime artifacts record actual Python, CVXPY, SCS, NumPy,
and SciPy versions.

SCS supports semidefinite cones and a fractional `time_limit_secs` setting.
That solver-side limit does not include all setup/canonicalization time, so
each solve is also isolated in a child process and terminated by the parent
at the 5.0-second hard wall-clock cap. The worker attempts staged limits
0.25/1.0/5.0 seconds, records every attempt, and uses no warm-start cache.
A timeout or inaccurate/non-rationalizable result is ABSTAIN/INCONCLUSIVE,
never separation evidence.

Sampling uses independent `random.Random` draws (Mersenne Twister), with
each control-net coordinate perturbed independently by
`sigma*k/D`, where `k` is discrete-uniform on `[-D,D]` and `D=20`.
Every artifact records the seed, distribution, sigma, actual net denominator
bound, perturbation denominator bound, and exact rational 3x3 grid filter.
The near-fold filter is `0 < grid_det_min <= 1/100` on the exact grid
`{0,1/2,1}^2`; it is a search filter only, not a global positivity proof.

Primal candidates are rationalized and repaired by fixing the rounded free
(nullspace) coordinates and solving the 25 pivot coordinates over
`Fraction` so the matching residual is exactly zero. Dual candidates are
rationalized, positively rescaled to exact `L(a(f))=-1`, and checked by the
Stage 1 exact verifier. Failure to preserve exact PSD is inconclusive.

The artifact writer populates all required fields from the run configuration
and fails closed if any required field is absent, null, or empty. The
`experiment.py` runner writes one JSON artifact per sample plus a summary
that explicitly gates Stage 3. It never reports inclusion from a null result.


## Exact rational recovery and solver settings

The staged worker uses SCS tolerances eps_abs=eps_rel=1e-12 and
eps_infeas=1e-13, with Gram-entry rationalization denominator bound 10^12.
The exact coefficient repair holds the rounded free coordinates fixed and
solves the pivot coordinates over Fraction. If the first repair is not PSD,
the verifier retries with exact diagonal lifts
0, 10^-14, 10^-12, 10^-10, 10^-8, 10^-6 on free Gram diagonal variables.
Every accepted candidate still has an exact zero matching residual and passes
the exact rational PSD verifier; solver status or a small numerical eigenvalue
is never accepted as a certificate. The chosen lift and exact LDL failure
pivots are retained in the attempt diagnostics.

## Stage 3 — gated benchmark

benchmark.py runs only when the Stage 2 summary reports either a verified
separation witness or a clean all-sample null result. Otherwise it writes a
BLOCKED report and does not compute benchmark metrics. The report includes:

- wall-clock and solver time per SDP instance, summarized by sampling regime;
- primal and dual exact-rationalization success rates;
- exact Bernstein minimum-coefficient and Gram LDL pivot margin distributions;
- counts and frequencies for both separation directions, NO_SEPARATION_FOUND,
  and INCONCLUSIVE.

The benchmark keeps inconclusive outcomes separate from verified results.
NO_SEPARATION_FOUND is sample-limited and is never an inclusion proof.
Timing is computational diagnostics only, not mathematical evidence. Outputs
are benchmark_summary.json and benchmark_summary.md in the Stage 2 artifact
directory.


## Reduced (2,2) quadratic-module face

The Stage 2 solver now uses the exposed 4x4 face in each Gram block, with
branch-order basis ((0,0),(0,1),(1,0),(1,1)) = (1,y,x,xy).
The retained full-basis indices are Q0 (0,1,3,4), Q1 (0,1,3,4),
and Q2 (0,1,2,3). The nine deleted Gram rows/columns are exact zeros.

The reduced matching map is built in reduced_qm.py as an exact integer
matrix A in Q^(25x30). Its columns follow block order Q0/Q1/Q2 and the ten
upper-triangular pairs of each 4x4 block. Off-diagonal columns include the
factor 2. Structural assertions pin rank(A)=21, nullity 9, and the four
zero rows (3,3),(3,4),(4,3),(4,4). A nonzero right-hand-side entry in one
of those rows is a wiring error and causes a fail-closed abstention. All
other padding coordinates remain explicit matching constraints.

The reduced primal SDP maximizes the common relative eigenvalue margin t
subject to Q_i - t I_4 positive semidefinite and A q = b. Each sample
artifact records relative_margin_t_star. Positive numerical t is a strict
interior diagnostic on this face, not by itself an exact certificate.
Every claimed primal result still pins the nine free coordinates to bounded-
denominator rational approximations, solves the 21 pivot coordinates over Q,
checks all 25 residual coordinates exactly, and verifies rational PSD by
LDL^T. The exact full verifier checks the zero-row-embedded 9x9/6x6/6x6
blocks independently.

The reduced dual imposes PSD only on the three retained 4x4 moment blocks,
the dual cone corresponding to the exposed primal face. The exact reduced
dual verifier uses the same A-derived basis and requires L^T b = -1.
Solver-free acceptance tests cover identity, folded L=e_(0,0), the boundary
element x(1-x)+y(1-y), map rank/nullity/zero rows, and full-block embedding.
