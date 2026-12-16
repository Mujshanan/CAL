import Mathlib

/-!
# CAL-VERIFY-FORMAL-001

This module proves the order-theoretic consequence of a validated spectral
enclosure. It does NOT prove that a floating-point implementation computed
the enclosure, that Gershgorin's theorem was correctly applied to a concrete
matrix, or that the physical FEM model is adequate.

The executable verifier is responsible for checking and binding its submitted
certificate. This Lean module checks the mathematical implication once the
spectral bounds are supplied as hypotheses.
-/

/-- Theorems in this file are conditional on a supplied, independently validated enclosure. -/
namespace CALVerifyFormal

/-- Spectral enclosure data used by the initial conditioning contract. -/
structure GershgorinSpectralCertificate where
  lambdaMin : ℝ
  lambdaMax : ℝ
  lowerBound : ℝ
  upperBound : ℝ
  lowerBoundPositive : 0 < lowerBound
  upperBoundPositive : 0 < upperBound
  lowerBoundLeLambdaMin : lowerBound ≤ lambdaMin
  lambdaMaxLeUpperBound : lambdaMax ≤ upperBound
  lambdaMaxNonnegative : 0 ≤ lambdaMax

/-- A positive certified lower spectral bound implies a positive minimum
    eigenvalue, provided the enclosure relation is valid. -/
theorem positive_minimum_eigenvalue
    (c : GershgorinSpectralCertificate) :
    0 < c.lambdaMin :=
  lt_of_lt_of_le c.lowerBoundPositive c.lowerBoundLeLambdaMin

/-- The condition-number quotient is bounded by the quotient of the
    certified upper and lower spectral bounds.

    This theorem is conditional on the supplied spectral enclosure. It does
    not itself establish the Gershgorin enclosure for a matrix. -/
theorem condition_number_upper_bound
    (c : GershgorinSpectralCertificate) :
    c.lambdaMax / c.lambdaMin ≤ c.upperBound / c.lowerBound := by
  have hmin : 0 < c.lambdaMin := positive_minimum_eigenvalue c
  rw [div_le_div_iff₀ hmin c.lowerBoundPositive]
  calc
    c.lambdaMax * c.lowerBound ≤
        c.upperBound * c.lowerBound :=
      mul_le_mul_of_nonneg_right c.lambdaMaxLeUpperBound
        (le_of_lt c.lowerBoundPositive)
    _ ≤ c.upperBound * c.lambdaMin :=
      mul_le_mul_of_nonneg_left c.lowerBoundLeLambdaMin
        (le_of_lt c.upperBoundPositive)

/-- If a contract's declared condition bound dominates the certified
    quotient, it also dominates the true quotient under the same enclosure. -/
theorem declared_condition_bound_is_conservative
    (c : GershgorinSpectralCertificate)
    (declared : ℝ)
    (hDeclared : c.upperBound / c.lowerBound ≤ declared) :
    c.lambdaMax / c.lambdaMin ≤ declared :=
  le_trans (condition_number_upper_bound c) hDeclared

end CALVerifyFormal
