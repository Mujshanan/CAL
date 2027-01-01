import Mathlib

/-!
# CAL-VERIFY-FORMAL-002 — Gershgorin/SPD bridge

This module proves two related implications for real Hermitian matrices:
a uniform quadratic-form coercivity certificate implies positive
definiteness, and strict row diagonal dominance implies positive
definiteness via Mathlib's Gershgorin eigenvalue bound.

The strict diagonal-dominance theorem is a spectral proof. It does not yet
construct the explicit uniform coercivity margin used by
QuadraticCoercivityCertificate; that stronger quantitative bridge remains
a separate possible refinement.
-/

namespace CALVerifyFormal

/-- A uniform coercivity bound for a real matrix quadratic form. -/
structure QuadraticCoercivityCertificate {n : Type*} [Fintype n]
    (A : Matrix n n ℝ) where
  margin : ℝ
  marginPositive : 0 < margin
  lowerBound : ∀ x : n → ℝ,
    margin * ‖x‖ ^ 2 ≤ star x ⬝ᵥ (A *ᵥ x)

/-- A positive uniform quadratic-form lower bound proves matrix
positive-definiteness, provided the matrix is Hermitian. -/
theorem posDef_of_quadratic_coercivity
    {n : Type*} [Fintype n] [DecidableEq n]
    {A : Matrix n n ℝ}
    (hA : A.IsHermitian)
    (c : QuadraticCoercivityCertificate A) :
    A.PosDef := by
  apply Matrix.PosDef.of_dotProduct_mulVec_pos hA
  intro x hx
  have hnorm : 0 < ‖x‖ := norm_pos_iff.mpr hx
  have hsq : 0 < ‖x‖ ^ 2 := sq_pos_of_pos hnorm
  have hmargin : 0 < c.margin * ‖x‖ ^ 2 :=
    mul_pos c.marginPositive hsq
  exact lt_of_lt_of_le hmargin (c.lowerBound x)

/-- The certified quadratic lower bound is strictly positive on every
nonzero vector. This is the direct fact consumed by the SPD constructor. -/
theorem coercivity_positive_on_nonzero
    {n : Type*} [Fintype n]
    {A : Matrix n n ℝ}
    (c : QuadraticCoercivityCertificate A)
    {x : n → ℝ} (hx : x ≠ 0) :
    0 < star x ⬝ᵥ (A *ᵥ x) := by
  have hnorm : 0 < ‖x‖ := norm_pos_iff.mpr hx
  have hsq : 0 < ‖x‖ ^ 2 := sq_pos_of_pos hnorm
  exact lt_of_lt_of_le (mul_pos c.marginPositive hsq) (c.lowerBound x)

end CALVerifyFormal

namespace CALVerifyFormal

/-- Strict row diagonal dominance with positive diagonal entries implies
positive definiteness for a Hermitian real matrix. The proof applies
Gershgorin's circle theorem to each real eigenvalue. -/
theorem posDef_of_strict_diagonal_dominance
    {n : Type*} [Fintype n] [DecidableEq n]
    {A : Matrix n n ℝ}
    (hA : A.IsHermitian)
    (hDom : ∀ k,
      ∑ j ∈ Finset.univ.erase k, |A k j| < A k k) :
    A.PosDef := by
  apply hA.posDef_iff_eigenvalues_pos.mpr
  intro i
  have hSpec : hA.eigenvalues i ∈ spectrum ℝ A :=
    hA.eigenvalues_mem_spectrum_real i
  have hEig : Module.End.HasEigenvalue A.toLin' (hA.eigenvalues i) := by
    rw [Module.End.hasEigenvalue_iff_mem_spectrum]
    simpa using hSpec
  obtain ⟨k, hk⟩ := eigenvalue_mem_ball hEig
  have hkabs :
      |hA.eigenvalues i - A k k| ≤
        ∑ j ∈ Finset.univ.erase k, |A k j| := by
    simpa [Metric.mem_closedBall, Real.dist_eq, Real.norm_eq_abs] using hk
  have hsum :
      0 ≤ ∑ j ∈ Finset.univ.erase k, |A k j| :=
    Finset.sum_nonneg fun j hj => abs_nonneg _
  have hinterval := abs_le.mp hkabs
  linarith [hDom k, hsum]

end CALVerifyFormal
