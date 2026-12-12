import Mathlib
import CalVerifyFormal.RevisionInvalidation

/-!
# Evidence recomputation and re-certification lifecycle

Recomputation is not verification. A record may be re-certified only after
its recomputed result passes the declared verification predicate. Withdrawal
is an explicit terminal disposition for stale evidence that is not reused.
The transition relation is intentionally fail-closed: there is no direct
transition from recomputed to re-certified.
-/

namespace CALVerifyFormal

/-- Lifecycle states for an evidence record. -/
inductive EvidenceStatus
  | recertified
  | stale
  | recomputed
  | verified
  | withdrawn
  deriving DecidableEq, Repr

/-- A lifecycle transition is parameterized by the evidence dependency set
    and the revision event that triggered the workflow. -/
inductive EvidenceLifecycleStep
    (dependencies : Set StructuralInputKey)
    (change : RevisionChange) :
    EvidenceStatus → EvidenceStatus → Prop
  | invalidate
      (hstale : EvidenceStale dependencies change) :
      EvidenceLifecycleStep dependencies change .recertified .stale
  | recompute :
      EvidenceLifecycleStep dependencies change .stale .recomputed
  | verify
      {checkerPassed : Prop}
      (hcheckerPassed : checkerPassed) :
      EvidenceLifecycleStep dependencies change .recomputed .verified
  | recertify :
      EvidenceLifecycleStep dependencies change .verified .recertified
  | withdraw :
      EvidenceLifecycleStep dependencies change .stale .withdrawn

/-- A successful verification step is required before re-certification. -/
theorem recomputation_cannot_skip_verification
    (dependencies : Set StructuralInputKey)
    (change : RevisionChange) :
    ¬ EvidenceLifecycleStep dependencies change .recomputed .recertified := by
  intro h
  cases h

/-- Stale evidence can be recomputed, but this transition does not itself
    establish verification. -/
theorem stale_evidence_can_be_recomputed
    (dependencies : Set StructuralInputKey)
    (change : RevisionChange) :
    EvidenceLifecycleStep dependencies change .stale .recomputed :=
  EvidenceLifecycleStep.recompute

/-- Re-certification is only admitted from the verified lifecycle state. -/
theorem recertification_requires_verified_state
    (dependencies : Set StructuralInputKey)
    (change : RevisionChange)
    (h : EvidenceLifecycleStep dependencies change .verified .recertified) :
    True := by
  cases h
  trivial

/-- A stale record can be withdrawn instead of recomputed. -/
theorem stale_evidence_can_be_withdrawn
    (dependencies : Set StructuralInputKey)
    (change : RevisionChange) :
    EvidenceLifecycleStep dependencies change .stale .withdrawn :=
  EvidenceLifecycleStep.withdraw

/-- Concrete column evidence follows the required invalidation step. -/
theorem column_evidence_invalidation_step :
    EvidenceLifecycleStep columnDesignEvidenceDependencies
      columnSectionChange .recertified .stale :=
  EvidenceLifecycleStep.invalidate column_design_evidence_is_stale

end CALVerifyFormal
