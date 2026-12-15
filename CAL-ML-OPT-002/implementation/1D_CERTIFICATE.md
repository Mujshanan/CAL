# First Numerical Certificate: 1D Equilibrated-Flux Bound

**Benchmark:** CAL-ML-OPT-002 v0.1.0  
**Problem:** CAL-1D-POISSON-PIECEWISE-A-001  
**Status:** Exact-rational Python prototype; analytic theorem documented, not yet Lean-verified.

## 1. Problem

Let I=(0,1), let a(x) be piecewise constant and strictly positive on mesh-aligned elements, and let f(x)=1. Find u in H0^1(I) such that

\[
-(a(x)u'(x))'=1,\qquad u(0)=u(1)=0.
\]

Define the energy norm

\[
\|v\|_a^2=\int_0^1 a(x)|v'(x)|^2\,dx.
\]

The solver constructs a conforming continuous piecewise-linear approximation u_h using exact rational arithmetic.

## 2. Equilibrated-flux certificate

Let q in H^1(I) be a continuous flux satisfying

\[
q'(x)=-1
\]

on the full interval. The prototype uses q(x)=C-x, with rational C. The solver chooses C so that

\[
\int_0^1 q(x)/a(x)\,dx=0,
\]

which also makes this flux the exact flux for the specified one-dimensional problem.

The checker does not trust the producer's claimed estimator. It independently recomputes

\[
\eta^2=\int_0^1 \frac{|q(x)-a(x)u_h'(x)|^2}{a(x)}\,dx
\]

element by element using exact rational arithmetic.

## 3. Bound

Let sigma=a u' be the exact flux. The weak problem gives sigma'=-1, so q-sigma is constant. Since e=u-u_h belongs to H0^1(I),

\[
\int_0^1 (q-\sigma)e'\,dx=0.
\]

Using q-a u_h'=(q-sigma)+a(u'-u_h'), expansion gives

\[
\eta^2
=
\int_0^1\frac{|q-\sigma|^2}{a}\,dx
+
\|u-u_h\|_a^2.
\]

Consequently,

\[
\boxed{\|u-u_h\|_a^2\leq\eta^2.}
\]

For the flux selected by this prototype, q=sigma, so equality holds mathematically. The certificate remains a valid upper bound for another exactly equilibrated affine flux q=C-x.

## 4. Independent checker obligations

The checker verifies:

1. The problem identifier, domain, and unit forcing match the declared benchmark.
2. Mesh nodes form a strictly increasing partition of [0,1].
3. There is exactly one positive diffusion coefficient per element.
4. The piecewise-linear field is dimensionally consistent and satisfies homogeneous Dirichlet data.
5. The affine flux slope is exactly -1, hence it is equilibrated with the declared forcing.
6. The reported squared majorant exactly equals the independently recomputed rational integral, and the verified majorant does not exceed the declared squared acceptance tolerance.

A missing or malformed certificate field returns ABSTAIN. A proven contradiction returns FAIL. If the verified upper bound exceeds the declared accuracy tolerance, the result is ABSTAIN rather than FAIL: the bound is valid but insufficient to establish the requested accuracy. Only a complete, matching certificate within tolerance returns PASS.

## 5. Exact arithmetic and limits

Mesh coordinates, coefficients, nodal values, flux offset, and estimator are represented as reduced rational strings. The checker uses Python Fraction; no floating-point arithmetic is used in this prototype.

This establishes exact arithmetic for the implemented rational fixture domain, subject to the correctness of Python's integer and Fraction operations and the checker implementation. It is not yet a Lean-verified theorem, a Rust-parity result, or a certificate for arbitrary floating-point FEM output.

The prototype does not certify FFD path admissibility, arbitrary meshes, multidimensional PDEs, nonlinear materials, code compliance, or general structural safety.
