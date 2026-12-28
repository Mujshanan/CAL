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

/-- Raw chart data: geometry and bounds only.
No proof obligations are stored here. -/
structure ChartData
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

/-- Per-chart mathematical obligation: the local lower-bound
claim on the portion of the constraint set covered by chart i. -/
def ChartObligation
    {X : Type*} [PseudoMetricSpace X]
    {J : X → ℝ} {C : Set X}
    (D : ChartData X J C) (i : Fin D.n) : Prop :=
  ∀ x ∈ C,
    x ∈ Metric.ball (D.center i) (D.radius i) →
    D.localBound i ≤ J x

/-- Coverage obligation for the chart family. -/
def CoverObligation
    {X : Type*} [PseudoMetricSpace X]
    {J : X → ℝ} {C : Set X}
    (D : ChartData X J C) : Prop :=
  C ⊆ ⋃ i, Metric.ball (D.center i) (D.radius i)

namespace ChartData

variable {X : Type*} [PseudoMetricSpace X]
variable {J : X → ℝ} {C : Set X}

/-- Positive-radius charts are nonempty. At radius zero an open
ball in a pseudometric space may be empty. -/
theorem ball_nonempty_of_pos
    (D : ChartData X J C)
    (i : Fin D.n) (hi : 0 < D.radius i) :
    (Metric.ball (D.center i) (D.radius i)).Nonempty :=
  ⟨D.center i, Metric.mem_ball_self hi⟩

end ChartData

/-- Evidence-carrying acceptance certificate.
A chart verdict of pass must discharge that chart's obligation;
the coverage verdict of pass must discharge coverage.
The consistency field is an independent policy-level condition. -/
structure GlobalAccept
    {X : Type*} [PseudoMetricSpace X]
    {J : X → ℝ} {C : Set X}
    (D : ChartData X J C) where
  consistent : Prop
  consistent_proof : consistent
  chartVerdict : Fin D.n → Verdict
  coverVerdict : Verdict
  fiber_of_pass :
    ∀ i, chartVerdict i = .pass → ChartObligation D i
  cover_of_pass :
    coverVerdict = .pass → CoverObligation D
  all_pass : ∀ i, chartVerdict i = .pass
  cover_pass : coverVerdict = .pass

namespace GlobalAccept

/-- Extract the mathematical evidence guaranteed by an accepted
certificate. -/
theorem obligations
    {X : Type*} [PseudoMetricSpace X]
    {J : X → ℝ} {C : Set X}
    {D : ChartData X J C}
    (hacc : GlobalAccept D) :
    CoverObligation D ∧ ∀ i, ChartObligation D i :=
  ⟨hacc.cover_of_pass hacc.cover_pass,
    fun i => hacc.fiber_of_pass i (hacc.all_pass i)⟩

/-- Construct an accepted certificate from explicit consistency,
chart, and coverage evidence. -/
def mkOfAllPass
    {X : Type*} [PseudoMetricSpace X]
    {J : X → ℝ} {C : Set X}
    {D : ChartData X J C}
    (consistent : Prop)
    (consistent_proof : consistent)
    (chartVerdict : Fin D.n → Verdict)
    (coverVerdict : Verdict)
    (fiber_of_pass :
      ∀ i, chartVerdict i = .pass → ChartObligation D i)
    (cover_of_pass :
      coverVerdict = .pass → CoverObligation D)
    (all_pass : ∀ i, chartVerdict i = .pass)
    (cover_pass : coverVerdict = .pass) :
    GlobalAccept D where
  consistent := consistent
  consistent_proof := consistent_proof
  chartVerdict := chartVerdict
  coverVerdict := coverVerdict
  fiber_of_pass := fiber_of_pass
  cover_of_pass := cover_of_pass
  all_pass := all_pass
  cover_pass := cover_pass

end GlobalAccept

/-- Global soundness follows from the evidence carried by an
accepted certificate and the abstract cover theorem. -/
theorem accept_sound
    {X : Type*} [PseudoMetricSpace X]
    {J : X → ℝ} {C : Set X}
    (D : ChartData X J C)
    (hacc : GlobalAccept D) :
    ∀ x ∈ C, D.globalBound ≤ J x :=
  global_lower_bound_of_cover J C
    (fun i => Metric.ball (D.center i) (D.radius i))
    D.localBound D.globalBound
    (hacc.cover_of_pass hacc.cover_pass)
    D.globalBound_le
    (fun i => hacc.fiber_of_pass i (hacc.all_pass i))

/-- A non-vacuous smoke test: the accepted chart covers the
singleton constraint set and proves its lower bound. -/
def smokeData : ChartData ℝ (fun x => x) ({0} : Set ℝ) where
  n := 1
  center := fun _ => 0
  radius := fun _ => 1
  radius_nonneg := fun _ => le_of_lt zero_lt_one
  localBound := fun _ => 0
  globalBound := 0
  globalBound_le := fun _ => le_rfl

def smokeAccept : GlobalAccept smokeData where
  consistent := True
  consistent_proof := trivial
  chartVerdict := fun _ => .pass
  coverVerdict := .pass
  fiber_of_pass := by
    intro i _ x hxC _
    have hx0 : x = 0 := Set.mem_singleton_iff.mp hxC
    subst x
    exact le_rfl
  cover_of_pass := by
    intro _ x hxC
    have hx0 : x = 0 := Set.mem_singleton_iff.mp hxC
    subst x
    exact Set.mem_iUnion.mpr
      ⟨0, Metric.mem_ball_self zero_lt_one⟩
  all_pass := by
    intro i
    rfl
  cover_pass := rfl

example : ∀ x ∈ ({0} : Set ℝ), 0 ≤ x :=
  accept_sound smokeData smokeAccept

-- Type & signature checks
#check @ChartData
#check @ChartObligation
#check @CoverObligation
#check @GlobalAccept.mkOfAllPass
#check @accept_sound

end GlobalSoundness
