import Mathlib.Topology.MetricSpace.Basic
import Mathlib.Data.Real.Basic

namespace GlobalSoundness

/-- Abstract cover theorem: the actual mathematical content.
No metric, no finiteness, no chart structure is assumed. -/
theorem global_lower_bound_of_cover
    {X ι : Type*}
    (J : X → ℝ)
    (C : Set X)
    (U : ι → Set X)
    (localBound : ι → ℝ)
    (globalBound : ℝ)
    (hcover : C ⊆ ⋃ i, U i)
    (hglobal : ∀ i, globalBound ≤ localBound i)
    (hlocal : ∀ i x, x ∈ C → x ∈ U i →
      localBound i ≤ J x) :
    ∀ x ∈ C, globalBound ≤ J x := by
  intro x hx
  obtain ⟨i, hix⟩ := Set.mem_iUnion.mp (hcover hx)
  exact le_trans (hglobal i) (hlocal i x hx hix)

/-- Metric-ball specialization, retained only because downstream
chart data is naturally presented this way. -/
structure GlobalSoundnessData
    (X : Type*)
    [PseudoMetricSpace X]
    (J : X → ℝ)
    (C : Set X) where
  n : ℕ
  center : Fin n → X
  radius : Fin n → ℝ
  radius_nonneg : ∀ i, 0 ≤ radius i
  localBound : Fin n → ℝ
  globalBound : ℝ
  globalBound_le : ∀ i, globalBound ≤ localBound i
  fiber_spec :
    ∀ i, ∀ x ∈ C,
      x ∈ Metric.ball (center i) (radius i) →
      localBound i ≤ J x
  K_comp_spec :
    C ⊆ ⋃ i, Metric.ball (center i) (radius i)

namespace GlobalSoundnessData

variable {X : Type*} [PseudoMetricSpace X]
variable {J : X → ℝ} {C : Set X}

/-- Derived from the abstract cover theorem, not proved independently. -/
theorem localization_exact
    (D : GlobalSoundnessData X J C) :
    ∀ x ∈ C, D.globalBound ≤ J x :=
  global_lower_bound_of_cover J C
    (fun i => Metric.ball (D.center i) (D.radius i))
    D.localBound D.globalBound
    D.K_comp_spec D.globalBound_le
    (fun i x hxC hxU => D.fiber_spec i x hxC hxU)

end GlobalSoundnessData

end GlobalSoundness
