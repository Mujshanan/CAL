import Mathlib
import CalVerifyFormal.WeightedMatrixSOS

/-
# Exact rational weighted-Gram certificates

A certificate consists of a rational symmetric-form matrix Q, a rational
rectangular factor R, and nonnegative rational diagonal weights d, together
with the exact identity Q = Rᵀ D R.

The theorem below casts this exact identity into ℝ and proves positive
semidefiniteness for every real test vector. It does not parse external
serialization or establish basis/model provenance.
-/

namespace CalVerifyFormal

/-- Entrywise cast of a rational matrix to a real matrix. -/
noncomputable def rationalMatrixToReal {m n : Type*}
    (A : Matrix m n ℚ) : Matrix m n ℝ :=
  A.map (algebraMap ℚ ℝ)

theorem rationalMatrixToReal_mul
    {m n o : Type*} [Fintype n]
    (A : Matrix m n ℚ) (B : Matrix n o ℚ) :
    rationalMatrixToReal (A * B) =
      rationalMatrixToReal A * rationalMatrixToReal B := by
  ext i j
  simp [rationalMatrixToReal, Matrix.mul_apply]

theorem rationalMatrixToReal_transpose
    {m n : Type*} (A : Matrix m n ℚ) :
    rationalMatrixToReal A.transpose =
      (rationalMatrixToReal A).transpose := by
  ext i j
  rfl

theorem rationalMatrixToReal_diagonal
    {m : Type*} [DecidableEq m] (d : m → ℚ) :
    rationalMatrixToReal (Matrix.diagonal d) =
      Matrix.diagonal (fun i => (d i : ℝ)) := by
  ext i j
  by_cases hij : i = j <;> simp [rationalMatrixToReal, Matrix.diagonal, hij]

/-- A rational PSD witness in weighted-Gram form. The factorization equality
is exact over ℚ, and every diagonal weight is certified nonnegative. -/
structure RationalWeightedGramWitness
    (n m : Type*) [Fintype n] [Fintype m] [DecidableEq m] where
  matrix : Matrix n n ℚ
  factor : Matrix m n ℚ
  weights : m → ℚ
  weights_nonnegative : ∀ i, 0 ≤ weights i
  factorization :
    matrix = (factor.transpose * Matrix.diagonal weights) * factor

/-- An exact rational weighted-Gram witness proves that the corresponding
real matrix is positive semidefinite on all real vectors. -/
theorem real_psd_of_rational_weighted_gram_witness
    {n m : Type*} [Fintype n] [Fintype m] [DecidableEq m]
    (w : RationalWeightedGramWitness n m)
    (x : n → ℝ) :
    0 ≤ dotProduct x (Matrix.mulVec (rationalMatrixToReal w.matrix) x) := by
  have hfactor :
      rationalMatrixToReal w.matrix =
        (rationalMatrixToReal w.factor).transpose *
          Matrix.diagonal (fun i => (w.weights i : ℝ)) *
          rationalMatrixToReal w.factor := by
    rw [w.factorization, rationalMatrixToReal_mul,
      rationalMatrixToReal_mul, rationalMatrixToReal_transpose,
      rationalMatrixToReal_diagonal]
  have hd : ∀ i : m, 0 ≤ (w.weights i : ℝ) := by
    intro i
    exact_mod_cast w.weights_nonnegative i
  rw [hfactor, weighted_gram_matrix_quadratic_eq_sum_squares]
  apply Finset.sum_nonneg
  intro i hi
  exact mul_nonneg (hd i) (sq_nonneg (matrixRowFunctionals
    (rationalMatrixToReal w.factor) i x))

end CalVerifyFormal
