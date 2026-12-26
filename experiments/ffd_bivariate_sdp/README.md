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



## Proposed reduced (2,2) face — diagnostic only

The proposed 30-variable matching map is implemented in reduced_qm.py for
analysis. It has the requested basis order, integer coefficients, rank 21,
nullity 9, and zero rows (3,3),(3,4),(4,3),(4,4). These linear-algebra facts
do not establish that the nine deleted Gram rows are forced to zero by PSD.

An exact counterexample disproves equivalence with the full quadratic-module
cone: in the full bases, take Q0[2,2]=1 at exponent (0,2), and Q2[1,1]=1
at exponent (0,1), all other entries zero. This is an exact PSD certificate
for y^3 because y^4 + y(1-y)y^2 = y^3. The proposed reduced basis deletes
the Q0 row needed for the y^4 cancellation, and no reduced PSD certificate
can represent y^3. The test test_reduced_qm.py checks this obstruction using
the exact full verifier and the reduced matching rows.

There is a second issue with the proposed common margin constraint
Q_i >= t I_4. In the reduced map, the zero-padding equations at (4,0),
(4,2), (0,4), and (2,4) each isolate a negative diagonal entry:
Q1[2,2], Q1[3,3], Q2[1,1], and Q2[3,3], respectively. PSD forces those
diagonals and their rows to zero. Consequently the common four-block margin
cannot be positive; t is bounded above by zero for every feasible sample.
A positive t therefore cannot serve as the stated interior diagnostic.

For these reasons the staged Stage 2 worker remains on the original full
Gram formulation. The reduced model functions are diagnostic prototypes
only; do not use them to classify the ten samples or claim full/reduced
equivalence. A valid next reduction requires a complete facial-reduction
proof that preserves certificates for the determinant support, followed by
a margin defined only on the actually retained positive-definite faces.


## Full-cone margin and facial-reduction policy

The nine-row deletion is not a valid facial reduction: the exact full-cone
certificate for y^3 given above is lost. No reduced t-star is reported.

The replacement diagnostic maximizes a common eigenvalue margin on the
original Gram blocks of sizes 9, 6, and 6, subject to all 25 coefficient
equations. It is implemented in full_margin_experiment.py and runs on the
same ten deterministic samples as Stage 2. The result is a numerical
full-cone relative-interior estimate only. A positive value indicates a
numerically strict feasible point in the original cone; a value near zero
indicates boundary or numerical ambiguity; a negative optimum indicates
infeasibility of the common-margin strengthening, not infeasibility of the
original primal certificate problem.

This is not a substitute for a proof of sample-specific minimal-face
reduction. Such a reduction is admissible only when an exact exposing
functional is supplied: its pairing with the sample RHS must be zero and
its three full moment matrices must be PSD. The exposed kernels then define
the retained Gram faces. In the absence of such an exact exposing
certificate, retain the full 9/6/6 blocks. Solver eigenvectors and small
eigenvalues alone do not justify deleting rows.


The full-margin worker also rationalizes each numerical maximizer through
the original 87-variable exact affine-repair path. When the resulting three
rational Gram matrices pass exact coefficient matching and exact LDL^T with
all 9/6/6 pivots strictly positive, the artifact sets
full_face_interior_verified=true and stores the exact rational primal
certificate. That is a proof that the sample's feasible set contains a point
in the interior of the full product PSD cone; no proper facial reduction is
possible for that sample. If rationalization fails, the positive numerical
t-star remains only numerical evidence and the face is not classified.
