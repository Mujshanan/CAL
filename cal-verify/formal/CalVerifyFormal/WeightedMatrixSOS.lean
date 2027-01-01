import Mathlib
import CalVerifyFormal.MatrixSOS

/-
# Weighted Gram witnesses as SOS certificates

A diagonal nonnegative weight matrix D turns a Gram factor RᵀR into
the more general certificate RᵀDR. Its quadratic form is a finite
sum of weighted squares of the rows of R.
-/

namespace CalVerifyFormal

/-- The quadratic form of Rᵀ D R is the weighted sum of squares
of the rows of R, where D is diagonal. -/
theorem weighted_gram_matrix_quadratic_eq_sum_squares
    {m n : Type*} [Fintype m] [Fintype n] [DecidableEq m]
    (R : Matrix m n ℝ) (d : m → ℝ) (x : n → ℝ) :
    dotProduct x
      (Matrix.mulVec ((R.transpose * Matrix.diagonal d) * R) x) =
        ∑ i : m, d i * (matrixRowFunctionals R i x) ^ 2 := by
  calc
    dotProduct x
        (Matrix.mulVec ((R.transpose * Matrix.diagonal d) * R) x) =
      dotProduct x
        (Matrix.mulVec R.transpose
          (Matrix.mulVec (Matrix.diagonal d) (Matrix.mulVec R x))) := by
            rw [Matrix.mul_assoc, ← Matrix.mulVec_mulVec, ← Matrix.mulVec_mulVec]
    _ = dotProduct
          (Matrix.mulVec (Matrix.diagonal d) (Matrix.mulVec R x))
          (Matrix.mulVec R x) := by
            exact Matrix.dotProduct_transpose_mulVec R x
              (Matrix.mulVec (Matrix.diagonal d) (Matrix.mulVec R x))
    _ = ∑ i : m, d i * (matrixRowFunctionals R i x) ^ 2 := by
          simp [dotProduct, Matrix.mulVec_diagonal,
            matrixRowFunctionals, pow_two, mul_assoc]

/-- A nonnegative diagonal Gram factorization of the residual
implies the corresponding quadratic lower bound. -/
theorem lower_bound_of_weighted_gram_factorization
    {m n : Type*} [Fintype m] [Fintype n] [DecidableEq m]
    (q : (n → ℝ) → (n → ℝ) → ℝ)
    (c : ℝ)
    (R : Matrix m n ℝ)
    (d : m → ℝ)
    (hd : ∀ i : m, 0 ≤ d i)
    (hfactor : ∀ x : n → ℝ,
      q x x - c * ‖x‖ ^ 2 =
        dotProduct x
          (Matrix.mulVec ((R.transpose * Matrix.diagonal d) * R) x))
    (x : n → ℝ) :
    c * ‖x‖ ^ 2 ≤ q x x := by
  have hsum : 0 ≤
      ∑ i : m, d i * (matrixRowFunctionals R i x) ^ 2 := by
    apply Finset.sum_nonneg
    intro i hi
    exact mul_nonneg (hd i) (sq_nonneg (matrixRowFunctionals R i x))
  have hres : 0 ≤ q x x - c * ‖x‖ ^ 2 := by
    rw [hfactor x, weighted_gram_matrix_quadratic_eq_sum_squares]
    exact hsum
  linarith

end CalVerifyFormal
