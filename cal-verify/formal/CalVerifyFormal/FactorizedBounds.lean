import Mathlib
import CalVerifyFormal.CoverageCoercivity

/-!
# Sum-of-squares witness transfer

A finite family of linear functionals whose squared values sum exactly to
the residual of a quadratic lower-bound claim supplies that lower bound.
This isolates the mathematical soundness step after a checker has validated
the exact factorization identity. It does not establish that a numerical
factorization routine produced the identity or that its inputs are correctly
bound to an application model.
-/

namespace CalVerifyFormal

/-- A finite exact sum-of-squares representation of the residual
    q(x,x) - c * ‖x‖² implies the corresponding quadratic lower bound. -/
theorem lower_bound_of_linear_sum_squares
    {E : Type*}
    [NormedAddCommGroup E] [NormedSpace ℝ E]
    {ι : Type*} [Fintype ι]
    (q : E → E → ℝ)
    (c : ℝ)
    (rows : ι → E →ₗ[ℝ] ℝ)
    (hfactor : ∀ x : E,
      q x x - c * ‖x‖ ^ 2 = ∑ i, (rows i x) ^ 2)
    (x : E) :
    c * ‖x‖ ^ 2 ≤ q x x := by
  have hsum : 0 ≤ ∑ i, (rows i x) ^ 2 := by
    exact Finset.sum_nonneg fun i _ => sq_nonneg (rows i x)
  have hres : 0 ≤ q x x - c * ‖x‖ ^ 2 := by
    rw [hfactor x]
    exact hsum
  linarith

/-- A finite exact sum-of-squares representation of the observation
    residual on an admissible subspace implies the coverage lower bound. -/
theorem coverage_bound_of_linear_sum_squares
    {E F : Type*}
    [NormedAddCommGroup E] [NormedSpace ℝ E]
    [NormedAddCommGroup F] [NormedSpace ℝ F]
    (W : Submodule ℝ E)
    (T : E →ₗ[ℝ] F)
    {ι : Type*} [Fintype ι]
    (κ : ℝ)
    (rows : ι → E →ₗ[ℝ] ℝ)
    (hfactor : ∀ x : E, x ∈ W →
      ‖T x‖ ^ 2 - κ * ‖x‖ ^ 2 = ∑ i, (rows i x) ^ 2)
    (x : E)
    (hx : x ∈ W) :
    κ * ‖x‖ ^ 2 ≤ ‖T x‖ ^ 2 := by
  have hsum : 0 ≤ ∑ i, (rows i x) ^ 2 := by
    exact Finset.sum_nonneg fun i _ => sq_nonneg (rows i x)
  have hres : 0 ≤ ‖T x‖ ^ 2 - κ * ‖x‖ ^ 2 := by
    rw [hfactor x hx]
    exact hsum
  linarith

/-- Exact factorized witnesses for target-form coercivity and restricted
    observation coverage imply pullback coercivity with product constant
    μ * κ. The theorem is independent of matrices and basis choices. -/
theorem pullback_coercivity_of_factorized_witnesses
    {E F : Type*}
    [NormedAddCommGroup E] [NormedSpace ℝ E]
    [NormedAddCommGroup F] [NormedSpace ℝ F]
    (W : Submodule ℝ E)
    (T : E →ₗ[ℝ] F)
    (form : F →ₗ[ℝ] F →ₗ[ℝ] ℝ)
    (μ κ : ℝ)
    (hμ : 0 ≤ μ)
    {ιForm ιCoverage : Type*}
    [Fintype ιForm] [Fintype ιCoverage]
    (formRows : ιForm → F →ₗ[ℝ] ℝ)
    (coverageRows : ιCoverage → E →ₗ[ℝ] ℝ)
    (hformFactor : ∀ y : F,
      form y y - μ * ‖y‖ ^ 2 = ∑ i, (formRows i y) ^ 2)
    (hcoverageFactor : ∀ x : E, x ∈ W →
      ‖T x‖ ^ 2 - κ * ‖x‖ ^ 2 =
        ∑ i, (coverageRows i x) ^ 2)
    (x : E)
    (hx : x ∈ W) :
    μ * κ * ‖x‖ ^ 2 ≤ form (T x) (T x) := by
  have hformLower : ∀ y : F, μ * ‖y‖ ^ 2 ≤ form y y := by
    intro y
    exact lower_bound_of_linear_sum_squares
      (fun z w => form z w) μ formRows hformFactor y
  have hcoverageLower :
      ∀ z : E, z ∈ W → κ * ‖z‖ ^ 2 ≤ ‖T z‖ ^ 2 := by
    intro z hz
    exact coverage_bound_of_linear_sum_squares
      W T κ coverageRows hcoverageFactor z hz
  exact coverage_implies_pullback_coercivity
    W T form μ κ hμ hformLower hcoverageLower x hx

end CalVerifyFormal
