import Mathlib
import CalVerifyFormal.RationalWeightedMatrixSOS

/-
# Exact Boolean checker for rational weighted-Gram certificates

The checker validates two finite exact conditions over ℚ:
(1) every diagonal weight is nonnegative;
(2) the submitted matrix is exactly the submitted weighted Gram product.

This is an in-Lean checker interface. Parsing an external byte/string format,
basis provenance, and model-to-matrix assembly are separate obligations.
-/

namespace CalVerifyFormal

/-- Exact Boolean acceptance predicate for a rational weighted-Gram payload. -/
def checkRationalWeightedGram
    {n m : Type*} [Fintype n] [Fintype m] [DecidableEq m]
    (Q : Matrix n n ℚ) (R : Matrix m n ℚ) (d : m → ℚ) : Bool :=
  decide (∀ i : m, 0 ≤ d i) &&
    decide (Q = (R.transpose * Matrix.diagonal d) * R)

/-- A successful exact check constructs the proof-carrying rational
weighted-Gram witness. This is a definition, rather than a theorem, because
the witness is data in Type (with proof fields), not itself a proposition. -/
def rational_weighted_gram_witness_of_check
    {n m : Type*} [Fintype n] [Fintype m] [DecidableEq m]
    (Q : Matrix n n ℚ) (R : Matrix m n ℚ) (d : m → ℚ)
    (hcheck : checkRationalWeightedGram Q R d = true) :
    RationalWeightedGramWitness n m := by
  have hparts :
      decide (∀ i : m, 0 ≤ d i) = true ∧
        decide (Q = (R.transpose * Matrix.diagonal d) * R) = true := by
    simpa [checkRationalWeightedGram] using hcheck
  exact
    { matrix := Q
      factor := R
      weights := d
      weights_nonnegative := of_decide_eq_true hparts.1
      factorization := of_decide_eq_true hparts.2 }

/-- Acceptance by the exact rational checker implies real positive
semidefiniteness for every real test vector. -/
theorem real_psd_of_rational_weighted_gram_check
    {n m : Type*} [Fintype n] [Fintype m] [DecidableEq m]
    (Q : Matrix n n ℚ) (R : Matrix m n ℚ) (d : m → ℚ)
    (hcheck : checkRationalWeightedGram Q R d = true)
    (x : n → ℝ) :
    0 ≤ dotProduct x (Matrix.mulVec (rationalMatrixToReal Q) x) := by
  have hparts :
      decide (∀ i : m, 0 ≤ d i) = true ∧
        decide (Q = (R.transpose * Matrix.diagonal d) * R) = true := by
    simpa [checkRationalWeightedGram] using hcheck
  let w : RationalWeightedGramWitness n m :=
    { matrix := Q
      factor := R
      weights := d
      weights_nonnegative := of_decide_eq_true hparts.1
      factorization := of_decide_eq_true hparts.2 }
  have hw := real_psd_of_rational_weighted_gram_witness w x
  simpa [w] using hw

end CalVerifyFormal
