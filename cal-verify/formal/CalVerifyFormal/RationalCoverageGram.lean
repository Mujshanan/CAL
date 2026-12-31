import Mathlib
import CalVerifyFormal.RationalWeightedGramChecker

/-
# Exact rational Gram certificate for an observation-coverage bound

This layer supplies the coordinate-matrix statement Q = G - κ M.
An accepted rational weighted-Gram checker result proves Q is PSD, hence
the observation Gram dominates κ times the domain Gram on every real
coordinate vector.

The correspondence of M,G to an application's actual basis, metrics,
and observation map remains a separate provenance obligation.
-/

namespace CalVerifyFormal

theorem rationalMatrixToReal_sub
    {m n : Type*} (A B : Matrix m n ℚ) :
    rationalMatrixToReal (A - B) =
      rationalMatrixToReal A - rationalMatrixToReal B := by
  ext i j
  simp [rationalMatrixToReal]

theorem rationalMatrixToReal_smul
    {m n : Type*} (c : ℚ) (A : Matrix m n ℚ) :
    rationalMatrixToReal (c • A) =
      (c : ℝ) • rationalMatrixToReal A := by
  ext i j
  simp [rationalMatrixToReal]

/-- Exact rational data for a coverage inequality. The checker validates
the PSD residual Q = G - κ M through a weighted-Gram factorization. -/
structure RationalCoverageGramCertificate
    (n m : Type*) [Fintype n] [Fintype m] [DecidableEq m] where
  domainGram : Matrix n n ℚ
  observationGram : Matrix n n ℚ
  residual : Matrix n n ℚ
  kappa : ℚ
  factor : Matrix m n ℚ
  weights : m → ℚ
  residual_eq :
    residual = observationGram - kappa • domainGram
  accepted :
    checkRationalWeightedGram residual factor weights = true

/-- An accepted rational coverage Gram certificate proves the matrix
inequality G ⪰ κ M on all real coordinate vectors. -/
theorem coverage_matrix_bound_of_rational_certificate
    {n m : Type*} [Fintype n] [Fintype m] [DecidableEq m]
    (cert : RationalCoverageGramCertificate n m)
    (x : n → ℝ) :
    (cert.kappa : ℝ) *
        dotProduct x (Matrix.mulVec (rationalMatrixToReal cert.domainGram) x)
      ≤ dotProduct x
          (Matrix.mulVec (rationalMatrixToReal cert.observationGram) x) := by
  have hpsd :
      0 ≤ dotProduct x
        (Matrix.mulVec (rationalMatrixToReal cert.residual) x) :=
    real_psd_of_rational_weighted_gram_check
      cert.residual cert.factor cert.weights cert.accepted x
  have hres :
      rationalMatrixToReal cert.residual =
        rationalMatrixToReal cert.observationGram -
          (cert.kappa : ℝ) • rationalMatrixToReal cert.domainGram := by
    rw [cert.residual_eq, rationalMatrixToReal_sub, rationalMatrixToReal_smul]
  rw [hres, Matrix.sub_mulVec, Matrix.smul_mulVec,
    Matrix.dotProduct_sub, Matrix.dotProduct_smul] at hpsd
  simp only [smul_eq_mul] at hpsd
  linarith

end CalVerifyFormal
