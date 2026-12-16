# CAL-VERIFY-FORMAL-001

Lean 4 / Mathlib proof package for the first conditioning-certificate theorem.

## What is proved

Given a valid spectral enclosure:

- 0 < lowerBound ≤ lambdaMin,
- 0 ≤ lambdaMax ≤ upperBound,
- 0 < upperBound,

Lean proves that lambdaMax / lambdaMin ≤ upperBound / lowerBound. It also
proves that the certified lower bound implies a positive minimum eigenvalue,
and that a declared condition bound above upperBound / lowerBound is
conservative.

## What is not proved

This first Lean slice does not prove the Gershgorin eigenvalue enclosure
for a concrete matrix, floating-point rounding soundness, SHA-256 binding,
CSR parsing, solver convergence, or physical-model correctness. Those remain
separate obligations. In particular, the Python/Rust implementation currently
uses floating-point calculations and is not thereby covered by this real-number
theorem.

## Reproducible build

The Lean toolchain is pinned in `lean-toolchain`; Mathlib and all transitive
Lake dependencies are pinned by the committed `lake-manifest.json`.

From this directory, run:

    lake exe cache get
    lake build

The GitHub Actions workflow builds this package on pushes and pull requests.
No theorem in this initial package should use sorry or admit.
Do not run `lake update` during a verification build: it would intentionally
change the locked dependency graph. Update the manifest only in a reviewed
maintenance change.

The CI placeholder scan is restricted to this package's Lean sources; Mathlib's own test files are dependency code and are not part of CAL's proof corpus.
