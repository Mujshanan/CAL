import Mathlib

/-!
# CAL-CRT-001 — Certificate revision-transfer contract

This module proves the discrete transition invariants for a one-hop certificate
transfer. It does not prove SHA-256, Ed25519, authorization-service correctness,
ledger durability, or engineering-model validity. Those are executable / host
assurance obligations and are deliberately not represented as Lean theorems.
-/

namespace CalVerifyFormal.CRT

/-- Immutable identity of one engineering revision. -/
structure Revision where
  projectId : String
  revisionId : String
  parentStateHash : Option String
  stateHash : String
  requirementsHash : String
  deriving DecidableEq

/-- A reusable certificate carries its source state and remaining discrete slack. -/
structure Certificate where
  projectId : String
  revisionHash : String
  requirementsHash : String
  issuerId : String
  isPass : Bool
  remainingSlack : Nat

/-- The signed decision fields after cryptographic verification by the executable boundary. -/
structure Decision where
  sourceCertificateHash : String
  sourceRevisionHash : String
  targetRevisionHash : String
  reviewerId : String
  authorityId : String
  actionTransfer : Bool
  debit : Nat

/-- Preconditions for a certificate transfer. Cryptographic and durable-evidence
checks are intentionally external assumptions, not hidden in this predicate. -/
def TransferEligible
    (source target : Revision)
    (cert : Certificate)
    (decision : Decision)
    (certificateHash : String) : Prop :=
  cert.isPass = true ∧
  cert.projectId = source.projectId ∧
  target.projectId = source.projectId ∧
  cert.revisionHash = source.stateHash ∧
  target.parentStateHash = some source.stateHash ∧
  cert.requirementsHash = source.requirementsHash ∧
  target.requirementsHash = source.requirementsHash ∧
  decision.sourceCertificateHash = certificateHash ∧
  decision.sourceRevisionHash = source.stateHash ∧
  decision.targetRevisionHash = target.stateHash ∧
  decision.reviewerId ≠ cert.issuerId ∧
  decision.authorityId ≠ decision.reviewerId ∧
  decision.actionTransfer = true ∧
  0 < decision.debit ∧
  decision.debit ≤ cert.remainingSlack

/-- The resulting certificate state after a validated transfer. -/
def transferredRemainingSlack (cert : Certificate) (decision : Decision) : Nat :=
  cert.remainingSlack - decision.debit

/-- A transfer cannot increase available slack. -/
theorem transfer_slack_nonincreasing
    (cert : Certificate) (decision : Decision)
    (hDebit : decision.debit ≤ cert.remainingSlack) :
    transferredRemainingSlack cert decision ≤ cert.remainingSlack := by
  exact Nat.sub_le _ _

/-- A positive debit strictly decreases the remaining slack. -/
theorem transfer_slack_strictly_decreases
    (cert : Certificate) (decision : Decision)
    (hPositive : 0 < decision.debit)
    (hWithin : decision.debit ≤ cert.remainingSlack) :
    transferredRemainingSlack cert decision < cert.remainingSlack := by
  dsimp [transferredRemainingSlack]
  omega

/-- Exact accounting identity: before = debit + after. -/
theorem transfer_slack_conservation
    (cert : Certificate) (decision : Decision)
    (hWithin : decision.debit ≤ cert.remainingSlack) :
    cert.remainingSlack =
      decision.debit + transferredRemainingSlack cert decision := by
  dsimp [transferredRemainingSlack]
  omega

/-- Eligibility implies one-hop lineage, unchanged requirements, and separation
of certificate issuer from transfer reviewer. -/
theorem eligible_transfer_invariants
    (source target : Revision)
    (cert : Certificate)
    (decision : Decision)
    (certificateHash : String)
    (h : TransferEligible source target cert decision certificateHash) :
    target.parentStateHash = some source.stateHash ∧
    target.requirementsHash = source.requirementsHash ∧
    decision.authorityId ≠ decision.reviewerId ∧
    decision.reviewerId ≠ cert.issuerId ∧
    0 < decision.debit ∧
    decision.debit ≤ cert.remainingSlack := by
  rcases h with ⟨_hPass, _hCertProject, _hTargetProject, _hCertSource,
    hParent, _hCertReq, hTargetReq, _hCertHash, _hSourceHash, _hTargetHash,
    hReviewer, hAuthorityReviewer, _hAction, hPositive, hWithin⟩
  exact ⟨hParent, hTargetReq, hAuthorityReviewer, hReviewer, hPositive, hWithin⟩


/-- The verified ledger's single-use state, abstracted from its durable storage. -/
structure LedgerState where
  consumedCertificateHashes : Finset String
  consumedDecisionHashes : Finset String

/-- Consume a certificate and CRT decision atomically. A prior use of either
identity rejects the transition. The durable implementation must refine this
transition with an atomic append-once operation. -/
def consumeTransfer
    (state : LedgerState)
    (certificateHash decisionHash : String) : Option LedgerState :=
  if certificateHash ∈ state.consumedCertificateHashes then none
  else if decisionHash ∈ state.consumedDecisionHashes then none
  else
    some {
      consumedCertificateHashes := insert certificateHash state.consumedCertificateHashes
      consumedDecisionHashes := insert decisionHash state.consumedDecisionHashes
    }

/-- A certificate identity already present in the ledger cannot be consumed again. -/
theorem consumeTransfer_rejects_certificate_replay
    (state : LedgerState) (certificateHash decisionHash : String)
    (hUsed : certificateHash ∈ state.consumedCertificateHashes) :
    consumeTransfer state certificateHash decisionHash = none := by
  simp [consumeTransfer, hUsed]

/-- A decision identity already present in the ledger cannot be replayed. -/
theorem consumeTransfer_rejects_decision_replay
    (state : LedgerState) (certificateHash decisionHash : String)
    (hUsed : decisionHash ∈ state.consumedDecisionHashes) :
    consumeTransfer state certificateHash decisionHash = none := by
  simp [consumeTransfer, hUsed]

/-- A successful atomic consumption records both identities as spent. -/
theorem consumeTransfer_records_both
    (state : LedgerState) (certificateHash decisionHash : String)
    (next : LedgerState)
    (h : consumeTransfer state certificateHash decisionHash = some next) :
    certificateHash ∈ next.consumedCertificateHashes ∧
    decisionHash ∈ next.consumedDecisionHashes := by
  unfold consumeTransfer at h
  split at h
  · contradiction
  · split at h
    · contradiction
    · injection h with hNext
      subst next
      simp


end CalVerifyFormal.CRT
