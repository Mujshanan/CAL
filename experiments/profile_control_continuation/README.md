# Profile/control state-constrained optimization — continuation record

**Scope:** research evidence only. This directory does not add code to the CAL runtime, change CAL contracts, or claim that CAL is an engineering solver.

## Result recorded

The supplied interval-data archives describe a regularized two-atom KKT branch for the profile/control problem, continued from the exact lower endpoint through the certified interior point and on to the upper atom-removal transition. A one-atom branch is then reported through delta = 0.35.

The recorded parameter ranges are:

- Two-atom branch: delta in [0, 0.3443587541309983], composed of the original 110-segment prefix [0, 0.34] and a 44-segment extension [0.34, 0.3443587541309983].
- One-atom branch: delta in [0.3443587539309983, 0.35], with 12 segments.
- Upper transition center: delta = 0.3443587540309983, Gamma = 0.18698419067438313, mu = 0.8729359134081028, a_minus = 0.3837224641192639, a_plus numerically zero (3.20e-23 in the stored summary).

The two-atom branch uses tau = rho*delta and the regularizing equation 2*rho - mu + a_minus = 0. At the upper transition a_plus vanishes. The one-atom system removes the upper atom and the upper interior state-contact equation; its reported state-contact set is {T_minus, 4}.

## Recorded interval diagnostics

| Archive | Segments | Minimum segment Krawczyk relative margin | Minimum bridge margin |
|---|---:|---:|---:|
| Lower prefix [0, 0.34] | 110 | 0.2693200118625058 | 0.24986619874297392 |
| Two-atom extension | 44 | 0.337344555261356 | 0.7367403948740888 |
| One-atom extension | 12 | 0.34268038169039283 | 0.40671623500395443 |

The two-atom extension also records a bridge margin of 0.3158105174372656 to the lower-prefix archive. The one-atom archive records endpoint projection margin 4.780919924099458e-05.

The stored summary reports positive inequality margins, decreasing a_plus on the two-atom extension, and increasing Gamma on both extensions. The common transition shadow-price center is mu + a_minus = 1.2566583775273668.

## Evidence and limitations

The three NPZ archives and the upper-transition JSON summary were inspected in the ChatGPT working environment. Their SHA-256 hashes and array shapes are recorded in `artifact_manifest.json`.

This commit records the reported numerical/interval evidence; it does **not** independently reproduce every Krawczyk inclusion. The lower-prefix validation source was supplied as chat text. A complete executable validation source for the 44-segment upper extension, the endpoint augmented-system Krawczyk calculation, and the 12-segment one-atom extension was not supplied with these archives. The arrays contain centers, radii, margins and bridges, not the interval evaluation code or preconditioners. Therefore the Krawczyk margins are recorded as artifact-reported diagnostics, not independently re-certified by this commit.

No CI result is implied by these records. A reproducible research release should add the exact scripts, pinned dependency versions, interval backend/version, and an automated test that recomputes archive hashes, shapes, inclusions, bridge checks, derivative enclosures and inequality checks from source.

## CAL boundary

This is a research record under `experiments/`. It is not part of `src/cal/`, does not modify public APIs or runtime behavior, and does not promote a mathematical candidate to a CAL PASS or professional engineering approval. The evidence must remain scoped to its stated model, equations, assumptions and interval implementation.


## 2026-12-28 — A=0 branch endpoint algebra (new exact result)

The first-transition matching condition on the reduced A=0 branch is `phi(0)=tau`. Together with the branch equation `P(N,mu)=0`, this gives the exact polynomial system and resultant documented in [a0_endpoint_algebra.md](a0_endpoint_algebra.md).

The resultant is
```
Res_mu(P,M) = N (N-1)^2 (3N+1)^4 R(N),
R = 4N^9 + 28N^8 + 12N^7 + 183N^6 + 232N^5 + 27N^4
    + 112N^3 - 211N^2 + 64N - 3.
```
The relevant root is isolated in `(0.4328544101930, 0.4328544101932)`; R' has positive Bernstein coefficients on the enclosing branch interval `[0.43159268,0.43285442]`. The corrected linear subresultant gives `mu1≈0.6452927942331904` and `Gamma1≈0.388121647381761`.

**Evidence status:** exact symbolic elimination and rational root isolation, conditional on the reduced A=0 equations and on the preceding two-atom branch reaching this contact. This does not certify the complete preceding continuation or exclude earlier topology changes. The full-branch dual sign audit remains conditional; unsupported coefficient ranges from the preceding chat are explicitly not promoted.

The old one-atom archive `upper_one_atom_chain.npz` remains **UNVERIFIED / QUARANTINED (ABSTAIN)**. Its SHA-256 is unchanged: `29162705212497340b7e0a8eccb58d9ed7291e4e357cb5f753db8223be2e9d82`. No runtime, API, contract, or compatibility code is changed.


## 2026-12-28 — Endpoint audit provenance correction

The initial version of [two_atom_endpoint_opening.md](two_atom_endpoint_opening.md) asserted a six-equation reduction, determinant factorization, endpoint tangent, and margin-opening formulas without recovering those equations from the original six switching contacts. Those dependent claims are withdrawn. The file has been replaced with an explicit provenance correction and a first-principles reconstruction checklist.

Retained endpoint data (quartic, isolating interval, endpoint substitutions, and Gamma expression) remain prior-reported algebra, not independently re-derived in this correction. The actual six contact equations, a reversible reduction, the true Jacobian determinant, endpoint tangent, and one-sided margin signs remain OPEN.

CI run 1369 (`52304954158`) on head `5518c5f6b3cd59dd6f633310785bf842e9cd2e7e` completed successfully: Lean proof build, Python 3.11/3.12 tests and lint, repository-wide Python/Rust conformance, and Tessera sidecar compatibility. This validates repository integration only, not mathematical claims.

The old one-atom archive remains `UNVERIFIED / QUARANTINED (ABSTAIN)`, SHA-256 unchanged: `29162705212497340b7e0a8eccb58d9ed7291e4e357cb5f753db8223be2e9d82`. No runtime/API/contract/compatibility code is changed.
