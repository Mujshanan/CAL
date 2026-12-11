import Mathlib

/-!
# CAL-VERIFY-FORMAL-002 — Gershgorin/SPD bridge

This module isolates the coercivity implication needed by the eventual
Gershgorin proof.  A strictly positive lower bound on the quadratic form
implies positive definiteness.  The row-diagonal-dominance argument that
constructs this lower bound is deliberately not assumed to have been proved
here; it is the next proof obligation in this milestone.

This boundary is intentional: the theorem below does not claim that
strict diagonal dominance alone has already been formalized.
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
