# Closure audit for the truncated (2,1) quadratic module

## Result

The prescribed truncated quadratic module is closed in its finite-dimensional
coefficient space. Consequently the simpler boundary counterexample
\[
f=4xy(1-x)
\]
is not merely outside the module: it is outside its closure.

## Proof that the Gram image is closed

Let \(v_0,v_1,v_2\) be the prescribed monomial vectors for the three SOS
blocks:
\[
v_0=(1,y,x,xy,x^2,x^2y)^T,\quad
v_1=(1,y,x,xy)^T,\quad
v_2=(1,x,x^2)^T.
\]
The module consists of polynomials
\[
p=v_0^TQ_0v_0+x(1-x)v_1^TQ_1v_1
  +y(1-y)v_2^TQ_2v_2,
\qquad Q_i\succeq0.
\]

Suppose \(p_n\) is a coefficientwise convergent sequence in the module,
with limit \(p\). Choose PSD Gram matrices \(Q_{i,n}\) representing
each \(p_n\).

Integrate over the unit square. Define
\[
H_0=\int_{[0,1]^2}v_0v_0^T,\quad
H_1=\int_{[0,1]^2}x(1-x)v_1v_1^T,\quad
H_2=\int_{[0,1]^2}y(1-y)v_2v_2^T.
\]
Each \(H_i\) is positive definite: a nonzero polynomial in the relevant
basis cannot vanish on the whole open square, and each weight is strictly
positive there. Thus \(H_i\succeq\lambda_i I\) for some \(\lambda_i>0\).

For each \(n\),
\[
\int_{[0,1]^2}p_n
=\operatorname{tr}(Q_{0,n}H_0)
 +\operatorname{tr}(Q_{1,n}H_1)
 +\operatorname{tr}(Q_{2,n}H_2).
\]
All three terms are nonnegative. Coefficientwise convergence bounds the
integrals on the left. Hence
\[
\lambda_i\operatorname{tr}(Q_{i,n})
\leq \operatorname{tr}(Q_{i,n}H_i)
\leq \int_{[0,1]^2}p_n,
\]
so all three Gram sequences are bounded. A convergent subsequence of
the Gram triples has a PSD limit, and continuity of the Gram-to-
coefficient map represents \(p\) in the same module. The module is closed.

## Consequence for the simple counterexample

The exact coefficient-comparison argument in boundary_nonmembership.md
proves \(f=4xy(1-x)\notin\mathcal Q_{2,1}\). Closedness therefore gives
\[
\boxed{f\notin\overline{\mathcal Q_{2,1}}.}
\]

## Existence (not construction) of a rational strict dual separator

Finite-dimensional separation gives a real linear functional \(L\)
nonnegative on the module and satisfying \(L(f)<0\). Nonnegativity on
the three SOS blocks is equivalent to positive semidefiniteness of the
three prescribed moment matrices.

The integration functional
\[
J(g)=\int_{[0,1]^2}g(x,y)\,dx\,dy
\]
has all three moment matrices positive definite, by the same argument
used for \(H_i\). For sufficiently small \(\delta>0\), \(L+\delta J\)
retains negative pairing and all three moment matrices become positive
definite. These strict conditions are open; rational moment vectors are
dense. Thus a rational strict dual separator exists.

This proof does not provide its 15 rational coordinates or exact
\(LDL^\top\) pivots. The explicit dual-witness audit remains open.

## Reporting status

- Module closed: proved.
- Counterexample outside the module and its closure: proved.
- Rational strict dual separator: existence proved.
- Explicit rational 15-moment witness and exact PSD verification: outstanding.
