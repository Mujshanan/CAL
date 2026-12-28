# Two-atom endpoint audit — provenance correction (ABSTAIN)

**Correction notice (2026-12-28):** The earlier version of this note asserted a six-equation system (F_1,ldots,F_6), its endpoint Jacobian determinant factorization, and tangent formulas as independently reconstructed. That assertion was not justified by the available derivation record. The displayed six equations were not recovered from the original six switching-contact equations or from a documented elimination. They must not be treated as the established reduced system.

This replacement deliberately withdraws those equations and all dependent determinant/tangent claims pending a first-principles reconstruction.

## Endpoint data retained from the earlier research record

The prior discussion records the lower endpoint conditions
[
\tau=0,\quad \mu=1,\quad \lambda=0,\quad a_+=a_-=a,\quad d=\frac32.
]
Writing (b) for the switching coordinate and (n) for the coordinate (N), the recorded reductions are
[
n=\frac32-b,
\qquad
6\alpha=4b^3-10b^2-6b+9,
]
[
R(b)=4b^4-8b^3-11b^2-3b+9=0,
\qquad
a=\frac{3}{2b^2(5-2b)}.
]
The recorded isolating interval is
[
0.688829199973 < b < 0.688829199974.
]
The endpoint state value previously recorded is
[
\Gamma=\frac{2b^3-5b^2-12b+9}{6}.
]

These are preserved as prior research results, but this correction does not claim to have independently re-derived them from the full switching equations in this audit.

## Withdrawn claims

The following claims from the superseded version are withdrawn and are **not evidence**:

- the displayed polynomial six-equation system (F_1,ldots,F_6);
- its claimed symbolic Jacobian determinant factorization and determinant sign;
- the claimed exact formulas for (m_1'(0)) and (m_4'(0));
- the claimed full endpoint tangent vector and its decimal entries as an independently reconstructed result;
- the claimed equality (\phi(D)-\phi(E)=-F_3) for that particular (F_3);
- the consequent assertion that the two degenerate margins have been proved to open to the right.

The decimal values and symbolic expressions in the superseded note were not adequately tied to the original contact equations. Do not cite or reuse them as verified mathematics.

## What is actually established from the retained record

- **PRIOR-REPORTED ALGEBRA:** the endpoint quartic, isolating interval, endpoint substitutions, and endpoint (\Gamma) expression above.
- **OPEN:** derive the actual six switching-contact equations from the original residual and exact breakpoint ordering; eliminate only with documented reversible steps; produce the true reduced system.
- **OPEN:** independently differentiate that true system, substitute the endpoint, factor its Jacobian determinant, and verify nonsingularity.
- **OPEN:** solve the actual implicit tangent and certify the one-sided signs of the two degenerate dual margins.
- **OPEN:** explicit rational local interval, full two-atom continuation, branch-wide primal/dual inequalities, first-transition isolation, and global low-(\Gamma) optimality.

## Correct reconstruction requirements

Start from the original dual residual and the six contacts, without importing the superseded (F_i):
[
\phi(h)=K(h)-\lambda-\mu(4-h)
-a_+(T_+-h)_+ + a_-(T_--h)_+.
]
Use the original definitions
[
t_+=\alpha+b,\quad t_-=d+n-\alpha,\quad
c=b+n,\quad e=d+1-\alpha,\quad f=3+n,
]
and the actual breakpoint order on the endpoint. Write the six equations
[
\phi(\alpha)=\tau,\quad \phi(b)=-\tau,\quad
\phi(c)=-\tau,\quad \phi(d)=\tau,\quad
\phi(e)=\tau,\quad \phi(f)=-\tau
]
piecewise using the correct branch of each positive-part term. Then state exactly which variables are eliminated and show the equivalence of the resulting system to these six contacts. Only after that derive and factor the Jacobian.

## Validation boundary

CI run 1369 (`52304954158`) passed repository integration jobs on the documentation commit. This says nothing about the correctness of the withdrawn mathematical equations.

The quarantined one-atom archive remains `UNVERIFIED / QUARANTINED (ABSTAIN)`; preserve its SHA-256:
`29162705212497340b7e0a8eccb58d9ed7291e4e357cb5f753db8223be2e9d82`.

No CAL runtime, API, contract, or compatibility code is changed.
