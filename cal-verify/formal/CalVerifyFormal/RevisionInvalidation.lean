import Mathlib
import CalVerifyFormal.StructuralManifest

/-!
# Revision-aware evidence invalidation

A revision event names one logical structural input (kind + object ID) and
records a transition from an old revision to a distinct new revision.
Evidence is stale when it is bound to any revision other than the new current
revision of that same logical input. This also catches evidence that was
already behind the event's old revision. Unrelated evidence remains unaffected.

This is a semantic contract: production correctness still requires the
adapter/runtime to emit complete dependency manifests and truthful revision
events.
-/

namespace CALVerifyFormal

/-- Stable logical identity, independent of a particular revision. -/
structure StructuralInputIdentity where
  kind : StructuralInputKind
  objectId : String
  deriving DecidableEq, Repr

/-- Forget the revision while retaining the identity of the input object. -/
def StructuralInputKey.identity (key : StructuralInputKey) :
    StructuralInputIdentity :=
  { kind := key.kind, objectId := key.objectId }

/-- A committed change to one logical input, with distinct old and new
    revisions. -/
structure RevisionChange where
  input : StructuralInputIdentity
  oldRevision : Nat
  newRevision : Nat
  changed : oldRevision ≠ newRevision

/-- Evidence is stale when it depends on the changed logical input at a
    revision other than the new current revision. -/
def EvidenceStale
    (dependencies : Set StructuralInputKey)
    (change : RevisionChange) : Prop :=
  ∃ key, key ∈ dependencies ∧
    key.identity = change.input ∧
    key.revision ≠ change.newRevision

/-- Evidence bound to the old revision becomes stale after the revision
    transition. -/
theorem dependent_evidence_becomes_stale
    (dependencies : Set StructuralInputKey)
    (change : RevisionChange)
    (key : StructuralInputKey)
    (hdep : key ∈ dependencies)
    (hid : key.identity = change.input)
    (hrev : key.revision = change.oldRevision) :
    EvidenceStale dependencies change := by
  refine ⟨key, hdep, hid, ?_⟩
  intro heq
  exact change.changed (hrev.symm.trans heq)

/-- If none of an evidence record's dependencies belongs to the changed
    logical input, this revision event does not stale that evidence. -/
theorem unrelated_evidence_remains_valid
    (dependencies : Set StructuralInputKey)
    (change : RevisionChange)
    (hunrelated : ∀ key, key ∈ dependencies →
      key.identity ≠ change.input) :
    ¬ EvidenceStale dependencies change := by
  intro hstale
  rcases hstale with ⟨key, hdep, hid, _hrev⟩
  exact (hunrelated key hdep) hid

/-- Evidence already bound to the new current revision is not stale for this
    change, provided every dependency on the changed object has that revision. -/
theorem evidence_at_new_revision_is_fresh
    (dependencies : Set StructuralInputKey)
    (change : RevisionChange)
    (hcurrent : ∀ key, key ∈ dependencies →
      key.identity = change.input → key.revision = change.newRevision) :
    ¬ EvidenceStale dependencies change := by
  intro hstale
  rcases hstale with ⟨key, hdep, hid, hrev⟩
  exact hrev (hcurrent key hdep hid)

/-- The section revision transition used in the adversarial example. -/
def columnSectionChange : RevisionChange :=
  { input := { kind := .memberSection, objectId := "column-C17" }
    oldRevision := 1
    newRevision := 2
    changed := by decide }

/-- A column design certificate bound to section revision 1. -/
def columnDesignEvidenceDependencies : Set StructuralInputKey :=
  { { kind := .memberSection, objectId := "column-C17", revision := 1 } }

/-- A beam certificate bound to a different member's section revision. -/
def beamDesignEvidenceDependencies : Set StructuralInputKey :=
  { { kind := .memberSection, objectId := "beam-B03", revision := 1 } }

theorem column_design_evidence_is_stale :
    EvidenceStale columnDesignEvidenceDependencies columnSectionChange := by
  apply dependent_evidence_becomes_stale
    columnDesignEvidenceDependencies columnSectionChange
    { kind := .memberSection, objectId := "column-C17", revision := 1 }
  · simp [columnDesignEvidenceDependencies]
  · rfl
  · rfl

theorem beam_design_evidence_is_not_stale :
    ¬ EvidenceStale beamDesignEvidenceDependencies columnSectionChange := by
  apply unrelated_evidence_remains_valid
  intro key hkey
  simp only [beamDesignEvidenceDependencies, Set.mem_singleton_iff] at hkey
  subst key
  decide

end CALVerifyFormal
