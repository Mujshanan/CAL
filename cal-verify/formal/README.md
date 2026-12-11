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

The Lean toolchain and Mathlib release are pinned in lean-toolchain and
lakefile.lean.

From this directory, run:

    lake update
    lake build

The GitHub Actions workflow builds this package on pushes and pull requests.
No theorem in this initial package should use sorry or admit.
lake-manifest.json should be committed after the first successful dependency
resolution so transitive dependency revisions are fixed as well.

## CAL-VERIFY-FORMAL-002 — Gershgorin/SPD bridge

The second slice adds a Lean theorem that turns a *proved uniform quadratic
coercivity bound* into `Matrix.PosDef`, using Mathlib's Hermitian-matrix
positive-definiteness interface. It also exposes the strict positivity of
the quadratic form on every nonzero vector.

This is a verified bridge, not yet the full strict-diagonal-dominance theorem.
The remaining central obligation is to derive a uniform bound of the form

    margin * ‖x‖² ≤ xᵀ A x

from symmetry and the row-wise Gershgorin margins

    A[i,i] - ∑ j ≠ i, |A[i,j]| > 0.

That derivation must be proved from finite-sum inequalities; it is not a field
of the certificate in this package and is not claimed as complete. The
formal milestone remains open until this implication is implemented and
compiled without admitted proofs.
