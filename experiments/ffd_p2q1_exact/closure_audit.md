# Closure audit for the truncated (2,1) quadratic module

## Result

The prescribed truncated quadratic module is closed in its finite-dimensional
coefficient space. Consequently, the boundary counterexample
\[
f=16x+19x^2+12xy+6x^2y+4x^3
\]
is not merely outside the module: it is outside its closure.

This conclusion uses the exact algebraic nonmembership proof in
boundary_nonmembership.md; it does not depend on an SDP solver.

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
Each \(H_i\) is positive definite. Indeed, for any nonzero coefficient
vector \(c\), its associated polynomial is nonzero and cannot vanish on
the whole open square; the corresponding weight is strictly positive
there. Thus \(c^TH_ic>0\).

For each \(n\),
\[
\int_{[0,1]^2}p_n
=\operatorname{tr}(Q_{0,n}H_0)
 +\operatorname{tr}(Q_{1,n}H_1)
 +\operatorname{tr}(Q_{2,n}H_2).
\]
All three terms are nonnegative. Since coefficientwise convergence implies
that the integrals on the left are bounded, and since
\(H_i\succeq\lambda_i I\) for some \(\lambda_i>0\), we obtain
\[
\lambda_i\operatorname{tr}(Q_{i,n})
\leq \operatorname{tr}(Q_{i,n}H_i)
\leq \int_{[0,1]^2}p_n.
\]
Therefore each PSD Gram sequence is bounded. In finite dimensions, a
subsequence of the triple \((Q_{0,n},Q_{1,n},Q_{2,n})\) converges. Its
limit is PSD, and continuity of the Gram-to-coefficient map represents
\(p\) in the same module. Hence the module is closed.

## Consequence for the counterexample

The exact boundary argument proves \(f\notin\mathcal Q_{2,1}\).
Closedness therefore gives
\[
\boxed{f\notin\overline{\mathcal Q_{2,1}}.}
\]

This resolves the closure question.

## Existence (not yet construction) of a rational dual separator

The finite-dimensional separation theorem for a closed convex cone gives
a real linear functional \(L\) nonnegative on the module and satisfying
\(L(f)<0\). Nonnegativity on the three SOS blocks is equivalent to
positive semidefiniteness of the three prescribed moment matrices.

Moreover, the integration functional
\[
J(g)=\int_{[0,1]^2}g(x,y)\,dx\,dy
\]
has all three moment matrices positive definite, by the same argument
used for \(H_i\). For sufficiently small \(\delta>0\),
\(L+\delta J\) still has negative pairing with \(f\), while all three
moment matrices are positive definite. Positive definiteness and strict
negativity are open conditions. Rational moment vectors are dense, so a
sufficiently close rational approximation preserves all four strict
inequalities.

Thus a rational strict dual separator exists. This is an existence proof;
it does not provide its 15 rational coordinates or an exact LDL^T
certificate. The computational rational-witness audit remains open until
those are explicitly produced and checked.

## Reporting status

- Module closed: proved.
- Counterexample outside module closure: proved.
- Real strict dual separator: existence proved by separation.
- Rational strict dual separator: existence proved by interiorization and
  rational density.
- Explicit rational 15-moment witness and exact PSD verification: not yet
  constructed; report ABSTAIN on the explicit-witness deliverable.
