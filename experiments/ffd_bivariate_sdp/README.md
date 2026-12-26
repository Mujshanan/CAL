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
2. Folded net: `P[i,j]=(i/2,(j/2)(1-i))`. Exact map is
   `(u,v(1-2u))`, determinant is `1-2u`. In i-major/j-minor order its
   degree-(3,3) Bernstein coefficient vector is
   `(1,1,1,1, 1/3,1/3,1/3,1/3, -1/3,-1/3,-1/3,-1/3, -1,-1,-1,-1)`.
3. Dual witness for the folded net: evaluate at `(u,v)=(3/4,1/2)` and
   scale by 2. Thus
   `L[x^k y^l]=2(3/4)^k(1/2)^l`, for `0<=k,l<=4`. Then
   `L(det)=-1`; all three moment/localizing matrices are exact PSD
   rank-one matrices.

The verifier has no SDP solver dependency. Stage 2 must not start unless all
Stage 1 tests pass. Timeout and failed rationalization are never separation
evidence. No inclusion claim follows from a null experiment.
