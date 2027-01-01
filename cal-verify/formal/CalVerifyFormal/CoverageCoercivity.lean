import Mathlib

/-!
# Coverage-to-coercivity transfer

This module proves the analytic implication from two supplied lower bounds:
a coercive lower bound for a target bilinear form, and a coverage lower bound
for a linear observation map on an admissible subspace.

It does not prove that a numerical matrix or interval certificate establishes
either premise. Basis provenance, metric/map assembly, and PSD checker
soundness remain separate obligations.
-/

namespace CalVerifyFormal

/-- A target-form lower bound and an observation-coverage lower bound combine
to give pullback coercivity with the product constant μ * κ.

The theorem is deliberately stated in normed spaces and does not depend on a
matrix representation or finite dimensionality. The hypotheses are the
precise analytic premises that a separate certificate checker must establish.
-/
theorem coverage_implies_pullback_coercivity
    {E F : Type*}
    [NormedAddCommGroup E] [NormedSpace ℝ E]
    [NormedAddCommGroup F] [NormedSpace ℝ F]
    (W : Submodule ℝ E)
    (T : E →ₗ[ℝ] F)
    (form : F →ₗ[ℝ] F →ₗ[ℝ] ℝ)
    (μ κ : ℝ)
    (hμ : 0 ≤ μ)
    (hform : ∀ y : F, μ * ‖y‖ ^ 2 ≤ form y y)
    (hcover : ∀ x : E, x ∈ W → κ * ‖x‖ ^ 2 ≤ ‖T x‖ ^ 2)
    (x : E) (hx : x ∈ W) :
    μ * κ * ‖x‖ ^ 2 ≤ form (T x) (T x) := by
  calc
    μ * κ * ‖x‖ ^ 2 = μ * (κ * ‖x‖ ^ 2) := by ring
    _ ≤ μ * ‖T x‖ ^ 2 :=
      mul_le_mul_of_nonneg_left (hcover x hx) hμ
    _ ≤ form (T x) (T x) := hform (T x)

/-- Positive target coercivity and positive coverage give strict positivity
of the pullback quadratic form on every nonzero admissible direction.
This is the strict-coercivity corollary: both μ > 0 and κ > 0 are required.
-/
theorem pullback_quadratic_strictly_positive
    {E F : Type*}
    [NormedAddCommGroup E] [NormedSpace ℝ E]
    [NormedAddCommGroup F] [NormedSpace ℝ F]
    (W : Submodule ℝ E)
    (T : E →ₗ[ℝ] F)
    (form : F →ₗ[ℝ] F →ₗ[ℝ] ℝ)
    (μ κ : ℝ)
    (hμ : 0 < μ)
    (hκ : 0 < κ)
    (hform : ∀ y : F, μ * ‖y‖ ^ 2 ≤ form y y)
    (hcover : ∀ x : E, x ∈ W → κ * ‖x‖ ^ 2 ≤ ‖T x‖ ^ 2)
    (x : E) (hx : x ∈ W) (hxne : x ≠ 0) :
    0 < form (T x) (T x) := by
  have hnorm : 0 < ‖x‖ := norm_pos_iff.mpr hxne
  have hbase : 0 < μ * κ * ‖x‖ ^ 2 := by
    exact mul_pos (mul_pos hμ hκ) (sq_pos_of_pos hnorm)
  exact lt_of_lt_of_le hbase
    (coverage_implies_pullback_coercivity
      W T form μ κ (le_of_lt hμ) hform hcover x hx)

end CalVerifyFormal