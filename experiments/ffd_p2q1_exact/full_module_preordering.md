# Full quadratic-module obstruction and explicit preordering certificate

## Statement

Let
[
f(x,y)=4xy(1-x).
]
For the square generators (g_1=x(1-x)) and (g_2=y(1-y)), the exact conclusions are
[
oxed{
f
otin mathcal Q(g_1,g_2),
qquad
fin mathcal T(g_1,g_2),
}
]
where (mathcal Q) is the unrestricted quadratic module
[
mathcal Q(g_1,g_2)
={sigma_0+g_1sigma_1+g_2sigma_2:sigma_i	ext{ SOS}},
]
and (mathcal T) is the preordering, which also permits the product multiplier (g_1g_2).

In particular, (f) is outside every degree-truncated version of this quadratic module.

## Non-membership in the unrestricted quadratic module

Assume, for contradiction, that
[
f=sigma_0+x(1-x)sigma_1+y(1-y)sigma_2
]
for sums of squares (sigma_0,sigma_1,sigma_2inmathbb R[x,y]), with no degree restrictions.

Set (y=0). Since (f(x,0)=0),
[
0=sigma_0(x,0)+x(1-x)sigma_1(x,0).
]
For (xin[0,1]), both terms are nonnegative. Thus each is zero on ([0,1]), and therefore
[
sigma_0(x,0)=sigma_1(x,0)=0
]
as polynomial identities in (x).

Write, for (k=0,1),
[
sigma_k(x,y)=sum_r h_{k,r}(x,y)^2.
]
The identity (sigma_k(x,0)=0) on the real interval implies
(h_{k,r}(x,0)=0) for every (r): a sum of real squares can vanish only when every summand vanishes. Hence each (h_{k,r}) is divisible by (y). It follows that
[
y^2midsigma_0,qquad y^2midsigma_1,
]
and consequently
[
partial_ysigma_0(x,0)=partial_ysigma_1(x,0)=0.
]

Differentiate the assumed representation with respect to (y) and set (y=0). The terms involving (partial_ysigma_0), (partial_ysigma_1), and (y(1-y)partial_ysigma_2) vanish, leaving
[
partial_y f(x,0)=sigma_2(x,0).
]
But
[
partial_y f(x,0)=4x(1-x).
]
Therefore
[
sigma_2(x,0)=4x(1-x).
]

The left side is an SOS polynomial in (x), hence nonnegative for every real (x). The right side equals (-8) at (x=2), a contradiction. Thus
[
oxed{f
otinmathcal Q(g_1,g_2).}
]

This proof is over (mathbb R) and rules out arbitrary-degree SOS multipliers. It is therefore stronger than a rational or degree-truncated non-membership statement.

## Explicit preordering membership

The preordering includes the product generator (g_1g_2). Take
[
sigma_0=0,qquad
sigma_1=(2y)^2=4y^2,qquad
sigma_2=0,qquad
sigma_{12}=2^2=4.
]
Then
[
egin{aligned}
g_1sigma_1+g_1g_2sigma_{12}
&=x(1-x),4y^2
 +x(1-x)y(1-y),4\
&=4x(1-x)yigl(y+(1-y)igr)\
&=4xy(1-x)\
&=f.
end{aligned}
]
All multipliers are exact rational SOS polynomials. Hence
[
oxed{finmathcal T(g_1,g_2).}
]

## Combined Jacobian–Bernstein theorem

For
[
P(x,y)=yleft(x^2+x-rac12ight),qquad
Q(x,y)=yleft(x^2-3x+rac32ight),
]
both of bidegree at most ((2,1)) over (mathbb Q), direct differentiation gives
[
det D(P,Q)=4xy(1-x)=f.
]
At tensor Bernstein bidegree ((3,1)), the coefficient array (rows indexed by (i=0,1,2,3), columns by (j=0,1)) is
[
egin{pmatrix}
0&0\
0&4/3\
0&4/3\
0&0
end{pmatrix}.
]
Thus all coefficients are nonnegative. Combining the exact statements,
[
oxed{
finmathcal V_{2,1}capmathcal B_{3,1}capmathcal T(g_1,g_2),
qquad
f
otinmathcal Q(g_1,g_2).
}
]

The exact Bernstein and determinant regressions are in `test_exact.py`; the additional exact preordering and boundary-derivative regressions are also recorded there.
