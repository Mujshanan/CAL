import Mathlib
import CalVerifyFormal.DependencyClosure

/-!
# CAL-VERIFY-FORMAL-004 — Finite dependency worklist

A finite, fuel-bounded worklist refinement of the abstract dependency
closure. Vertices are marked as discovered when enqueued, so a vertex is
enqueued at most once. The current theorem establishes soundness for every
fuel value. Exactness at exhaustion and the finite fuel bound are separate
refinement obligations.
-/

namespace CALVerifyFormal.DependencyClosure.Worklist

open CALVerifyFormal.DependencyClosure

variable {V : Type*} [Fintype V] [DecidableEq V] [LinearOrder V]

/-- The finite successors of one artifact. -/
def successors (R : Dependency V) [DecidableRel R] (u : V) : Finset V :=
  Finset.univ.filter (fun v => R u v)

/-- A worklist state: pending vertices, all discovered vertices, and
vertices already processed. -/
structure State where
  pending : Finset V
  seen : Finset V
  done : Finset V
  deriving Repr

/-- Initially, every changed artifact is both discovered and pending. -/
def initial (base : Finset V) : State :=
  ⟨base, base, ∅⟩

/-- Process the least pending vertex and enqueue its as-yet-undiscovered
successors. The seen set prevents duplicate enqueues and cycles. -/
def step (R : Dependency V) [DecidableRel R] (s : State) : State :=
  if h : s.pending.Nonempty then
    let u := s.pending.min' h
    let fresh := (successors R u).filter (fun v => v ∉ s.seen)
    ⟨s.pending.erase u ∪ fresh, s.seen ∪ fresh, s.done ∪ {u}⟩
  else
    s

/-- Run at most fuel worklist steps. This is structurally recursive and
therefore executable for every finite fuel value. -/
def run (R : Dependency V) [DecidableRel R] : Nat → State → State
  | 0, s => s
  | n + 1, s =>
      if s.pending.Nonempty then run R n (step R s) else s

theorem mem_successors {R : Dependency V} [DecidableRel R] {u v : V} :
    v ∈ successors R u ↔ R u v := by
  simp [successors]

/-- One worklist step preserves the invariant that every pending vertex
has already been marked as discovered. -/
theorem step_pending_subset_seen
    (R : Dependency V) [DecidableRel R] (s : State)
    (hPending : s.pending ⊆ s.seen) :
    (step R s).pending ⊆ (step R s).seen := by
  classical
  by_cases h : s.pending.Nonempty
  · simp only [step, dif_pos h]
    intro v hv
    simp only [Finset.mem_union] at hv ⊢
    rcases hv with hv | hv
    · exact Or.inl (hPending (Finset.mem_erase.mp hv).2)
    · exact Or.inr (Finset.mem_filter.mp hv).1
  · simpa [step, h] using hPending

/-- If all discovered vertices are reachable, one worklist step preserves
that soundness property, provided pending vertices are discovered. -/
theorem step_seen_sound
    (R : Dependency V) [DecidableRel R] (base : Set V) (s : State)
    (hPending : s.pending ⊆ s.seen)
    (hSeen : ∀ v ∈ s.seen, Reaches R base v) :
    ∀ v ∈ (step R s).seen, Reaches R base v := by
  classical
  by_cases h : s.pending.Nonempty
  · intro v hv
    simp only [step, dif_pos h] at hv
    simp only [Finset.mem_union] at hv
    rcases hv with hv | hv
    · exact hSeen v hv
    · have hFresh := Finset.mem_filter.mp hv
      have hSucc : R (s.pending.min' h) v :=
        (mem_successors).mp hFresh.1
      have hMin : s.pending.min' h ∈ s.pending :=
        Finset.min'_mem _ _
      exact Reaches.step (hSeen _ (hPending hMin)) hSucc
  · simpa [step, h] using hSeen

/-- Soundness of the bounded worklist: every discovered artifact is in
the mathematical dependency closure, regardless of the chosen fuel. -/
theorem run_seen_sound
    (R : Dependency V) [DecidableRel R] (base : Set V)
    (s : State) (fuel : Nat)
    (hPending : s.pending ⊆ s.seen)
    (hSeen : ∀ v ∈ s.seen, Reaches R base v) :
    ∀ v ∈ (run R fuel s).seen, Reaches R base v := by
  induction fuel generalizing s with
  | zero =>
      simpa [run] using hSeen
  | succ n ih =>
      by_cases h : s.pending.Nonempty
      · simp only [run, h]
        apply ih
        · exact step_pending_subset_seen R s hPending
        · exact step_seen_sound R base s hPending hSeen
      · simpa [run, h] using hSeen

/-- The initial state satisfies the pending/discovered invariant. -/
theorem initial_pending_subset_seen (base : Finset V) :
    (initial base).pending ⊆ (initial base).seen := by
  intro v hv
  exact hv

/-- Every initially changed artifact is discovered. -/
theorem base_subset_initial_seen (base : Finset V) :
    base ⊆ (initial base).seen := by
  intro v hv
  exact hv

end CALVerifyFormal.DependencyClosure.Worklist
