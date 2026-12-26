# Exact (2,1) counterexample: simple boundary witness

## Rational map and determinant

Set
```text
P = y (x^2 + x - 1/2)
Q = y (x^2 - 3x + 3/2)
```
Both components have bidegree at most `(2,1)`. Their derivatives are
[
P_x=y(2x+1),quad P_y=x^2+x-	frac12,
]
[
Q_x=y(2x-3),quad Q_y=x^2-3x+	frac32.
]
Therefore
[
f=P_xQ_y-P_yQ_x
=yig((2x+1)(x^2-3x+	frac32)
 -(x^2+x-	frac12)(2x-3)ig)
=4xy(1-x).
]
This is an exact `\mathbb Q` determinant-image witness.

## Exact Bernstein positivity

Write (f=y(4x-4x^2)). The degree-2 Bernstein coefficients of
(4x(1-x)) are
[
(0,2,0).
]
Elevating them to degree 3 gives
[
(0,	frac43,	frac43,0).
]
The degree-1 Bernstein coefficients of (y) are ((0,1)). Hence, in
lexicographic order ((i,j)=(0,0),(0,1),(1,0),(1,1),ldots,(3,1)),
the tensor coefficients are
[
oxed{(0,0,0,	frac43,0,	frac43,0,0)}.
]
All eight coefficients are nonnegative, exactly. Thus
[
finmathcal V_{2,1}capmathcal B_{3,1}.
]

## Exact obstruction to membership in the truncated module

Suppose
[
f=s_0+x(1-x)s_1+y(1-y)s_2,
]
with the prescribed SOS degree bounds: (s_0) is SOS of bidegree at
most ((2,1)), (s_1) is SOS of bidegree at most ((1,1)), and (s_2)
is SOS of univariate polynomials of degree at most (2).

Write the summands as
[
s_0=sum_i(u_i(x)+yv_i(x))^2,qquad
s_1=sum_j(alpha_j(x)+yeta_j(x))^2.
]
Comparing coefficients of (y^0) in the assumed identity gives
[
sum_i u_i(x)^2+x(1-x)sum_jalpha_j(x)^2=0.
]
For every (xin(0,1)), both terms are nonnegative. Therefore all
(u_i) and (alpha_j) vanish identically.

The coefficient of (y^1) in the identity then gives
[
s_2(x)=4x(1-x).
]
This is impossible: an SOS polynomial is nonnegative on all of
(mathbb R), but (4x(1-x)=-8) at (x=2).

Consequently
[
oxed{f
otinmathcal Q_{2,1}.}
]
This is an exact algebraic proof over (mathbb R), and hence also rules
out rational SOS membership. It does not require an SDP solver.

## Consequence

The universal inclusion
[
mathcal V_{p,q}capmathcal B_{2p-1,2q-1}
subseteqmathcal Q_{p,q}
]
is false already at ((p,q)=(2,1)).

The separate explicit rational dual moment vector and its exact
(LDL^\top) audits remain outstanding. The algebraic counterexample is
nevertheless a complete proof of non-membership; the dual witness is an
additional certificate deliverable, not a logical prerequisite for this
refutation.
