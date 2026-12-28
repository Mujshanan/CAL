import Mathlib.Topology.MetricSpace.Basic
import Mathlib.Data.Real.Basic

namespace GlobalSoundness

/-- Data certifying a global lower bound from finitely many local charts.

`fiber_spec` is the local lower-bound statement on each chart.
`K_comp_spec` is the finite covering statement for the competitor set.
-/
structure GlobalSoundnessData
    (X : Type*)
    [PseudoMetricSpace X]
    (J : X → ℝ)
    (C : Set X) where
  /-- Number of localization charts. -/
  n : ℕ

  /-- Chart centers. -/
  center : Fin n → X

  /-- Chart radii. -/
  radius : Fin n → ℝ

  /-- Radii are nonnegative. -/
  radius_nonneg : ∀ i, 0 ≤ radius i

  /-- Certified lower bound on each chart. -/
  localBound : Fin n → ℝ

  /-- Proposed global lower bound. -/
  globalBound : ℝ

  /-- The global bound does not exceed any local bound. -/
  globalBound_le : ∀ i, globalBound ≤ localBound i

  /-- Local soundness on every chart, restricted to competitors in `C`. -/
  fiber_spec :
    ∀ i, ∀ x ∈ C,
      x ∈ Metric.ball (center i) (radius i) →
      localBound i ≤ J x

  /-- Finite localization of the competitor set. -/
  K_comp_spec :
    C ⊆ ⋃ i, Metric.ball (center i) (radius i)

namespace GlobalSoundnessData

variable {X : Type*} [PseudoMetricSpace X]
variable {J : X → ℝ} {C : Set X}

/-- Exact localization: finite chart coverage plus local lower bounds
imply the corresponding global lower bound on all competitors. -/
theorem localization_exact
    (D : GlobalSoundnessData X J C) :
    ∀ x ∈ C, D.globalBound ≤ J x := by
  intro x hxC
  have hxCover := D.K_comp_spec hxC
  simp only [Set.mem_iUnion] at hxCover
  obtain ⟨i, hi⟩ := hxCover
  exact le_trans
    (D.globalBound_le i)
    (D.fiber_spec i x hxC hi)

end GlobalSoundnessData

end GlobalSoundness
