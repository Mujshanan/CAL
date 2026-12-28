import Mathlib.Topology.MetricSpace.Basic
import Mathlib.Data.Real.Basic
import Mathlib.Data.Set.Lattice

namespace GlobalSoundness

/-- Three-valued verification verdict under fail-closed ordering:
`pass ≤ fail ≤ abstain`. Descriptive order only; no lattice
laws are claimed. -/
inductive Verdict where
  | pass
  | fail
  | abstain
  deriving DecidableEq, Repr, Inhabited

namespace Verdict

def rank : Verdict → ℕ
  | .pass => 0
  | .fail => 1
  | .abstain => 2

instance : LE Verdict where
  le a b := rank a ≤ rank b

instance : LT Verdict where
  lt a b := rank a < rank b

instance : DecidableRel (· ≤ · : Verdict → Verdict → Prop) :=
  fun a b => inferInstanceAs (Decidable (rank a ≤ rank b))

def join : Verdict → Verdict → Verdict
  | .abstain, _ => .abstain
  | _, .abstain => .abstain
  | .fail, _ => .fail
  | _, .fail => .fail
  | .pass, .pass => .pass

instance : Sup Verdict where
  sup := join

theorem pass_le_fail : (pass : Verdict) ≤ fail :=
  Nat.le_step Nat.le_rfl

theorem fail_le_abstain : (fail : Verdict) ≤ abstain :=
  Nat.le_step Nat.le_rfl

theorem join_eq_pass_iff (a b : Verdict) :
    a ⊔ b = pass ↔ a = pass ∧ b = pass := by
  cases a <;> cases b <;> simp [Sup.sup, join]

theorem join_abstain_left (a : Verdict) :
    abstain ⊔ a = abstain := by
  cases a <;> rfl

theorem join_abstain_right (a : Verdict) :
    a ⊔ abstain = abstain := by
  cases a <;> rfl

end Verdict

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
    (hlocal : ∀ i x, x ∈ C → x ∈ U i → localBound i ≤ J x) :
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

/-- Global lower bound from chart data. Pure delegation to
`global_lower_bound_of_cover` with `ι := Fin D.n`. -/
theorem global_lower_bound
    (D : GlobalSoundnessData X J C) :
    ∀ x ∈ C, D.globalBound ≤ J x :=
  global_lower_bound_of_cover J C
    (fun i => Metric.ball (D.center i) (D.radius i))
    D.localBound D.globalBound
    D.K_comp_spec D.globalBound_le D.fiber_spec

/-- Compatibility alias. The statement is the value-level cover
conclusion, not a ball-intersection or attainment witness. -/
theorem localization_exact
    (D : GlobalSoundnessData X J C) :
    ∀ x ∈ C, D.globalBound ≤ J x :=
  D.global_lower_bound

/-- Positive-radius charts are nonempty. At radius `0` an open
ball in a `PseudoMetricSpace` may be empty. -/
theorem ball_nonempty_of_pos
    (D : GlobalSoundnessData X J C)
    (i : Fin D.n) (hi : 0 < D.radius i) :
    (Metric.ball (D.center i) (D.radius i)).Nonempty :=
  ⟨D.center i, Metric.mem_ball_self hi⟩

end GlobalSoundnessData

/-- Policy-level acceptance gate. Records a consistency proof
and per-chart verdicts. Does not by itself discharge the
mathematical cover obligations. -/
structure GlobalAccept
    {X : Type*} [PseudoMetricSpace X]
    {J : X → ℝ} {C : Set X}
    (D : GlobalSoundnessData X J C) where
  consistent : Prop
  consistent_proof : consistent
  chartVerdict : Fin D.n → Verdict
  all_pass : ∀ i, chartVerdict i = .pass

namespace GlobalAccept

theorem to_data_ok
    {X : Type*} [PseudoMetricSpace X]
    {J : X → ℝ} {C : Set X}
    {D : GlobalSoundnessData X J C}
    (hacc : GlobalAccept D) :
    hacc.consistent ∧ (∀ i, hacc.chartVerdict i = .pass) :=
  ⟨hacc.consistent_proof, hacc.all_pass⟩

/-- Canonical acceptance certificate from a consistency proof
and per-chart passes. -/
def mkOfAllPass
    {X : Type*} [PseudoMetricSpace X]
    {J : X → ℝ} {C : Set X}
    {D : GlobalSoundnessData X J C}
    (consistent : Prop)
    (consistent_proof : consistent)
    (chartVerdict : Fin D.n → Verdict)
    (all_pass : ∀ i, chartVerdict i = .pass) :
    GlobalAccept D where
  consistent := consistent
  consistent_proof := consistent_proof
  chartVerdict := chartVerdict
  all_pass := all_pass

end GlobalAccept

/-- Soundness wrapper: `GlobalAccept` stays explicit as the
policy certificate while the value bound delegates to the
cover theorem. `_hacc` is unused by design. -/
theorem accept_sound
    {X : Type*} [PseudoMetricSpace X]
    {J : X → ℝ} {C : Set X}
    (D : GlobalSoundnessData X J C)
    (_hacc : GlobalAccept D) :
    ∀ x ∈ C, D.globalBound ≤ J x :=
  D.global_lower_bound

theorem accept_sound_of_mkOfAllPass
    {X : Type*} [PseudoMetricSpace X]
    {J : X → ℝ} {C : Set X}
    (D : GlobalSoundnessData X J C)
    (consistent : Prop)
    (consistent_proof : consistent)
    (chartVerdict : Fin D.n → Verdict)
    (all_pass : ∀ i, chartVerdict i = .pass) :
    ∀ x ∈ C, D.globalBound ≤ J x :=
  accept_sound D
    (GlobalAccept.mkOfAllPass consistent consistent_proof
      chartVerdict all_pass)

/-- Congruence is proof irrelevance: both sides prove the same
proposition, so no chart data can distinguish them. -/
theorem accept_sound_congr
    {X : Type*} [PseudoMetricSpace X]
    {J : X → ℝ} {C : Set X}
    (D : GlobalSoundnessData X J C)
    (h₁ h₂ : GlobalAccept D) :
    accept_sound D h₁ = accept_sound D h₂ :=
  rfl

theorem accept_sound_of_mkOfAllPass_congr
    {X : Type*} [PseudoMetricSpace X]
    {J : X → ℝ} {C : Set X}
    (D : GlobalSoundnessData X J C)
    (consistent : Prop)
    (consistent_proof : consistent)
    (v₁ v₂ : Fin D.n → Verdict)
    (h₁ : ∀ i, v₁ i = .pass)
    (h₂ : ∀ i, v₂ i = .pass) :
    accept_sound_of_mkOfAllPass D consistent consistent_proof v₁ h₁ =
      accept_sound_of_mkOfAllPass D consistent consistent_proof v₂ h₂ :=
  rfl

-- Type & signature checks
#check @GlobalSoundnessData
#check @GlobalAccept.mkOfAllPass
#check @accept_sound
#check @accept_sound_of_mkOfAllPass
#check @accept_sound_congr
#check @accept_sound_of_mkOfAllPass_congr

/-- Smoke-test data on `ℝ` with `n = 1` and `C = ∅`.
Exercises construction and the acceptance plumbing only;
the cover conclusion is vacuous, so this is not a
soundness test. -/
def smokeData : GlobalSoundnessData ℝ (fun x => x) (∅ : Set ℝ) where
  n := 1
  center := fun _ => 0
  radius := fun _ => 1
  radius_nonneg := fun _ => zero_le_one
  localBound := fun _ => 0
  globalBound := 0
  globalBound_le := fun _ => le_rfl
  fiber_spec := fun _ _ hx _ => False.elim hx
  K_comp_spec := Set.empty_subset _

example :
    accept_sound_of_mkOfAllPass smokeData True trivial
        (fun _ => .pass) (fun _ => rfl) =
      accept_sound_of_mkOfAllPass smokeData True trivial
        (fun _ => .pass) (fun _ => rfl) :=
  accept_sound_of_mkOfAllPass_congr smokeData True trivial
    (fun _ => .pass) (fun _ => .pass)
    (fun _ => rfl) (fun _ => rfl)

end GlobalSoundness
