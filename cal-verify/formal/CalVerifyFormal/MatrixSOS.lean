import Mathlib
import CalVerifyFormal.FactorizedBounds

/-!
# Matrix Gram witnesses as linear-functional SOS certificates

A rectangular matrix witness is converted row-by-row into linear
functionals.  Its Gram matrix RᵀR then gives an exact sum-of-squares
identity for the associated quadratic form.

This proves the representation step only.  It does not decide whether a
given rational symmetric matrix admits such a factor R, nor does it verify
external coefficient encodings or numerical provenance.
-/

namespace CalVerifyFormal

/-- The i-th row of a matrix, viewed as a linear functional on vectors. -/
def matrixRowFunctionals {m n : Type*} [Fintype m] [Fintype n]
    (R : Matrix m n ℝ) : m → (n → ℝ) →ₗ[ℝ] ℝ :=
  fun i => (LinearMap.proj i).comp R.mulVecLin

@[simp]
theorem matrixRowFunctionals_apply
    {m n : Type*} [Fintype m] [Fintype n]
    (R : Matrix m n ℝ) (i : m) (x : n → ℝ) :
    matrixRowFunctionals R i x = Matrix.mulVec R x i := by
  simp [matrixRowFunctionals]

/-- The quadratic form of the Gram matrix RᵀR is exactly the sum of
squares of the row functionals of R. -/
theorem gram_matrix_quadratic_eq_sum_squares
    {m n : Type*} [Fintype m] [Fintype n]
    (R : Matrix m n ℝ) (x : n → ℝ) :
    Matrix.dotProduct x (Matrix.mulVec (R.transpose * R) x) =
      ∑ i : m, (matrixRowFunctionals R i x) ^ 2 := by
  calc
    Matrix.dotProduct x (Matrix.mulVec (R.transpose * R) x) =
        Matrix.dotProduct x
          (Matrix.mulVec R.transpose (Matrix.mulVec R x)) := by
            rw [← Matrix.mulVec_mulVec]
    _ = Matrix.dotProduct (Matrix.mulVec R x) (Matrix.mulVec R x) := by
          exact Matrix.dotProduct_transpose_mulVec R x (Matrix.mulVec R x)
    _ = ∑ i : m, (matrixRowFunctionals R i x) ^ 2 := by
          simp [matrixRowFunctionals, Matrix.dotProduct, pow_two]

/-- An exact Gram-matrix factorization supplies the linear-functional SOS
hypothesis required by the generic lower-bound theorem. -/
theorem lower_bound_of_gram_matrix_factorization
    {m n : Type*} [Fintype m] [Fintype n]
    (q : (n → ℝ) → (n → ℝ) → ℝ)
    (c : ℝ)
    (R : Matrix m n ℝ)
    (hfactor : ∀ x : n → ℝ,
      q x x - c * ‖x‖ ^ 2 =
        Matrix.dotProduct x (Matrix.mulVec (R.transpose * R) x))
    (x : n → ℝ) :
    c * ‖x‖ ^ 2 ≤ q x x := by
  apply lower_bound_of_linear_sum_squares q c (matrixRowFunctionals R)
  intro z
  rw [hfactor z, gram_matrix_quadratic_eq_sum_squares]

end CalVerifyFormal
