# A=0 branch: exact first-transition endpoint algebra

**Scope.** Research-only algebraic audit for the state-constrained profile/control optimization problem. No CAL runtime/API/contract changes.

## Reduced branch and matching condition

Let
```
a = (2N^2 mu + N mu + 2N + mu - 2)/(N(3N+1)),
B = 1 + N(a-mu),
D = 1 + mu - N a,
lambda = -Lnum/(2N(3N+1)^2),
tau = -(N-1)(N mu+mu-2)S/(2N(3N+1)^2),
```
where
```
Lnum = 11N^4 mu^2 - 15N^4 mu - 6N^3 mu^2 + 53N^3 mu - 42N^3
       - 4N^2 mu^2 + 21N^2 mu - 12N^2 - 2N mu^2 + 11N mu
       - 18N + mu^2 - 6mu + 8,
S = N^2 mu + 3N^2 - 2N mu + 5N + mu - 4.
```
At the first transition the matching condition is
`phi(0)=tau`, with `phi(0)=3-lambda-4mu+a(D+N)`. Clearing the positive denominator yields
```
M = 2N^4 mu^2 - 2N^3 mu^2 - 5N^3 mu + 9N^3
    - 2N^2 mu^2 + 5N^2 mu + 8N^2
    + 2N mu^2 - 3N mu + 5N + 3mu - 6 = 0.
```
The branch equation is
```
P = 5N^4 mu^2 - 9N^4 - 2N^3 mu^2 + 22N^3 mu - 15N^3
    - 2N^2 mu^2 + 6N^2 mu + N^2 - 2N mu^2 + 10N mu - 17N
    + mu^2 - 6mu + 8 = 0.
```

## Exact elimination and root isolation

Symbolic resultant:
```
Res_mu(P,M) = N (N-1)^2 (3N+1)^4 R(N),
R = 4N^9 + 28N^8 + 12N^7 + 183N^6 + 232N^5 + 27N^4
    + 112N^3 - 211N^2 + 64N - 3.
```
The relevant root satisfies
`0.4328544101930 < N1 < 0.4328544101932`.
Endpoint evaluations have opposite signs:
`R(0.4328544101930)<0<R(0.4328544101932)`.
The degree-eight Bernstein coefficients of R' on
`[0.43159268,0.43285442]` are all positive; their numerical range is approximately
`[11.04057462619,11.68897325954]`. This proves strict monotonicity and uniqueness of the root on that interval.

The correct linear subresultant is
```
mu = (6N^6 + 23N^5 + 8N^4 + 18N^3 - 16N^2 - 13N + 6)
     / ((N-1)(23N^4 + 16N^3 + 12N^2 - 3)).
```
At the isolated root:
- `mu1≈0.6452927942331904`
- `a1≈0.0322906435024632`
- `tau1≈0.142155787541101`
- `lambda1≈0.343326414964482`
- `Gamma1≈0.388121647381761`

**Correction:** the alternative C(N)/L(N) formula previously stated in chat was incorrect and is withdrawn.

## Evidence classification and limitations

- **PROVED:** resultant identity, linear subresultant identity, rational sign change, and uniqueness of the R-root on the stated interval (using exact rational arithmetic/Bernstein coefficients).
- **CONDITIONAL:** interpretation as the first transition of the full optimization problem; it assumes the reduced A=0 equations are valid and the preceding two-atom branch reaches this contact.
- **OPEN:** independent interval continuation of the preceding two-atom branch; exclusion of earlier topology changes; full-branch dual residual inequalities and primal feasibility audit.

Do not promote the full-branch dual sign ranges previously asserted in chat: reproducible coefficient arrays were not supplied or independently reconstructed in this audit. The old one-atom archive remains UNVERIFIED / QUARANTINED (ABSTAIN), with its original SHA-256 preserved:
`29162705212497340b7e0a8eccb58d9ed7291e4e357cb5f753db8223be2e9d82`.
