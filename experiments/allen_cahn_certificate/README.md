# Allen-Cahn ODE kernel prototype

This is an isolated Rust crate for the interval ODE/Taylor-kernel work. It does
not modify the existing CAL canonical-JSON crate.

## Implemented corrections

- The corner Taylor coefficient for p' now includes the missing -mu term
  in the coefficient multiplying the linear factor r.
- Picard inclusion retains the enclosure for which the self-mapping test
  actually succeeded.
- The order-14 Lagrange remainder coefficient is recomputed with the
  independent variable ranging over the complete step and the state ranging
  over the Picard enclosure.
- Regression tests cover interval arithmetic, the constant solution, the
  corner mass integral, and the direct mu-forcing term in the sensitivity ODE.

## Certification status: NOT CERTIFIED

This crate is only an ODE-kernel prototype. The full shooting/enumeration
program, Krawczyk inclusion/exclusion implementation, objective enclosure,
and complete-box accounting have not been integrated here.

In addition, the corner-series tail allowance of 1e-13 remains provisional;
its majorant proof is not included. The current floating-point constants
(including pi and scalar step arithmetic) also need rigorous directed
enclosures before any theorem-level certificate can rely on these routines.

Passing these tests establishes regression behavior for the implemented
kernel only. It does not establish a unique Allen-Cahn profile or strip
optimality at L=5.

The current branch also rounds the step endpoint and h^14 remainder factor outward.

The regression harness now retries a rejected step by halving its step size.
