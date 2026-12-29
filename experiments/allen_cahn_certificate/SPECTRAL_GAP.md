# Weighted Allen–Cahn spectral-gap certificate

## Purpose and fail-closed rule

This document specifies the missing certificate for the constrained weighted Hessian in the radial shooting formulation. It does **not** assert that the target value c0=0.313 has been proved. Until every item below has a validated witness, the spectral verdict is ABSTAIN.

## 1. Operator and norm

For the radial energy
\[
E(v)=\int_0^{25}\left(\frac12 I(t)^2v'(t)^2+
\frac14(1-v(t)^2)^2\right)dt,
\qquad
I(t)=\min\{\sqrt{\pi t},5,\sqrt{\pi(25-t)}\},
\]
a constrained stationary profile v_* satisfies
\[
-(I^2v_*')'+v_*^3-v_*=\mu_*.
\]
The tangent space is
\[
T_0=\{w:\int_0^{25}w(t)dt=0\}.
\]
The Hessian and proposed Hilbert norm are
\[
Q_*(w)=\int_0^{25}\left[I^2|w'|^2+(3v_*^2-1)w^2\right]dt,
\quad
\|w\|_H^2=\int_0^{25}(I^2|w'|^2+w^2)dt.
\]
The required statement is Q_*(w) >= 0.313 ||w||_H^2 for every w in T_0.

Equivalently, with H as the inner product,
\[
Q_*(w)=\|w\|_H^2+\int_0^{25}(3v_*^2-2)w^2dt.
\]
The coefficient 3v_*^2-2, not 3v_*^2-1, is the perturbation relative to this particular norm.

## 2. Validated finite-rank-plus-complement strategy

Let P_N be an H-orthogonal projection onto a finite-dimensional subspace of T_0, with an explicitly verified orthonormal basis e_1,...,e_N. Define the self-adjoint operator B_* by
\[
\langle B_*f,g\rangle_H
=\int_0^{25}(3v_*^2-2)fg\,dt.
\]
Then Q_*(w)=< (I+B_*)w,w >_H.

Compute a validated enclosure for the symmetric matrix
\[
M_N=I_N+
\left[\int_0^{25}(3v_*^2-2)e_i e_jdt\right]_{i,j=1}^N.
\]
The matrix calculation must use interval-enclosed v_*, outward-rounded quadrature, and a validated lower bound m_N for its smallest eigenvalue (for example, an interval LDL^T or verified inertia calculation).

A finite matrix eigenvalue alone is **not** a lower bound for the infinite-dimensional operator. Also prove an operator-norm complement estimate
\[
\|B_*-P_NB_*P_N\|_{H\to H}\le\varepsilon_N.
\]
Then, since B_* is self-adjoint,
\[
\langle(I+B_*)w,w\rangle_H
\ge
\left(\min\{m_N,1\}-\varepsilon_N\right)\|w\|_H^2.
\]
Thus a sufficient acceptance condition is
\[
\min\{m_N,1\}-\varepsilon_N\ge0.313.
\]

The complement estimate must be derived, not guessed. It may be obtained from a proved compact-embedding/tail theorem for the weighted space and explicit bounds on the omitted basis modes, or from another rigorous operator-norm enclosure. The degeneracy I(0)=I(25)=0 means ordinary unweighted H1 compactness results cannot be imported without a norm-equivalence or weighted-space proof.

## 3. Required input witnesses

1. **Profile enclosure:** validated V_*(t) covering the exact stationary profile on the full interval, including the endpoint/corner series remainder. A floating-point shooting trajectory is not sufficient.
2. **Stationarity and mass:** validated residual/root certificate for the matching equations and the zero-mass constraint.
3. **Weighted-space definition:** domain, endpoint behavior, closedness of the quadratic form, and proof that the selected basis is complete in T_0.
4. **Matrix enclosure:** outward-rounded entries and a verified lower eigenvalue bound m_N.
5. **Complement enclosure:** a theorem and numerical witness for epsilon_N.
6. **Acceptance check:** exact/rational comparison proving min(m_N,1)-epsilon_N >= 0.313.

Any missing witness returns ABSTAIN.

## 4. Nonlinear energy consequence

For v=v_*+w, with integral w=0, the expansion is exact:
\[
E(v_*+w)-E(v_*)=
\frac12Q_*(w)+\int_0^{25}v_*w^3dt+
\frac14\int_0^{25}w^4dt.
\]
If Q_*(w) >= c0 ||w||_H^2, and a validated embedding bound gives
\[
|\int v_*w^3|\le C_3\|w\|_H^3,
\]
then for ||w||_H <= rho and C_3 rho <= c0/4,
\[
E(v_*+w)\ge E(v_*)+\frac{c_0}{4}\|w\|_H^2.
\]
The constants C3 and rho are separate certificate obligations.

## 5. Current repository blocker

The current src/ode.rs corner initialization explicitly labels its 1e-13 tail widening as provisional and says it has no majorant proof. Therefore the profile enclosure required in item 1 is not yet a rigorous enclosure. The current shooting kernel cannot be used as the profile witness for a spectral PASS.

The numerical target c0=0.313 remains a conjectural threshold until items 1–6 are discharged. No finite-element Ritz value, by itself, changes this verdict.
