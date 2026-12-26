# Exact boundary sample and quadratic-module obstruction at (2,1)

This note records a rational determinant-image sample found by the seeded search
in \`search.py\`. It is an exact Bernstein-positive sample with an exact
algebraic proof that it is not in the prescribed truncated quadratic module.

## Rational map and determinant

Let
\[
P=1+2y-x+2xy+2x^2+2x^2y,
\qquad
Q=2+2y-x+2xy-2x^2-x^2y.
\]
Both have bidegree at most \((2,1)\), and direct differentiation gives
\[
f=P_xQ_y-P_yQ_x
 =16x+19x^2+12xy+6x^2y+4x^3.
\]

Its degree-\((3,1)\) tensor Bernstein coefficients, in order
\((i,j)=(0,0),(0,1),(1,0),(1,1),\ldots,(3,1)\), are
\[
\left(0,0,\frac{16}{3},\frac{28}{3},17,27,39,57\right).
\]
Thus every coefficient is nonnegative, exactly, and the sample lies on the
Bernstein boundary.

## Exact obstruction to membership in the stated module

Suppose, for contradiction, that
\[
f=s_0+x(1-x)s_1+y(1-y)s_2,
\]
where \(s_0\) is SOS of polynomials of bidegree at most \((2,1)\),
\(s_1\) is SOS of polynomials of bidegree at most \((1,1)\), and \(s_2\)
is SOS of polynomials of bidegree at most \((2,0)\).

Set \(x=0\). Since \(f(0,y)=0\), for every \(0<y<1\) we have
\[
0=s_0(0,y)+y(1-y)s_2(0).
\]
Both terms are nonnegative, so \(s_0(0,y)=0\) on the interval and
\(s_2(0)=0\). Because each is a sum of squares, every square summand in
\(s_0\) vanishes identically after setting \(x=0\), and every square
summand in \(s_2\) vanishes at \(x=0\). Hence
\[
s_0\in x^2\mathbb R[x,y],\qquad
s_2\in x^2\mathbb R[x].
\]

Differentiate the proposed identity with respect to \(x\), then set \(x=0\).
The \(s_0\) and \(y(1-y)s_2\) derivatives vanish, giving
\[
s_1(0,y)=\partial_x f(0,y)=16+12y.
\]

But \(s_1\) is SOS of polynomials of bidegree at most \((1,1)\).
After setting \(x=0\), it is a sum of squares of affine polynomials in \(y\):
\[
s_1(0,y)=\sum_k(a_k+c_ky)^2.
\]
Its \(y^2\)-coefficient is \(\sum_k c_k^2\). Since \(16+12y\) has
zero \(y^2\)-coefficient, every \(c_k=0\), forcing its \(y\)-coefficient
to be zero. This contradicts the coefficient \(12\).

Therefore
\[
\boxed{f\notin\mathcal Q_{2,1}.}
\]

This is an exact rational counterexample to the \((2,1)\) inclusion, proved
directly by a boundary-vanishing argument. It does **not** yet supply the
separate rational dual functional with all three prescribed moment matrices
PSD. Under the stricter dual-certificate reporting gate, that dual audit
remains open; the algebraic nonmembership proof itself is complete.
