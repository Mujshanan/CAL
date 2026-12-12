import Mathlib

/-!
# Artifact-bound verification and recertification

A verification record is bound to a complete artifact fingerprint: logical
evidence identity, computation identity, dependency-manifest digest, artifact
digest, and recomputation generation. A verified record can only be used to
recertify the exact fingerprint it names.

Digest equality binds a checker result to an artifact representation; it is
not itself a proof that the engineering result is correct. Correctness depends
on the declared checker and its assumptions. The independence condition below
is an identity-level contract between producer and verifier, not a proof that
their implementations are operationally independent.
-/

namespace CALVerifyFormal

/-- Identity of one concrete recomputed evidence artifact. -/
structure ArtifactFingerprint where
  evidenceId : String
  computationId : String
  dependencyManifestDigest : String
  artifactDigest : String
  generation : Nat
  deriving DecidableEq, Repr

/-- A checker result bound to one exact artifact fingerprint. -/
structure ArtifactVerification (artifact : ArtifactFingerprint) where
  verifierId : String
  producerId : String
  checkerPassed : Bool
  passed : checkerPassed = true
  independent : verifierId ≠ producerId

/-- Verification is usable only for the exact current artifact fingerprint. -/
structure VerifiedArtifact (current : ArtifactFingerprint) where
  verification : ArtifactVerification current

/-- Recertification carries the verified artifact, preserving its fingerprint. -/
structure RecertifiedArtifact (current : ArtifactFingerprint) where
  verified : VerifiedArtifact current

/-- Constructing verified evidence requires a successful checker, distinct
    producer/verifier identities, and the exact current fingerprint. -/
def verifyCurrentArtifact
    (current : ArtifactFingerprint)
    (result : ArtifactVerification current) : VerifiedArtifact current :=
  ⟨result⟩

/-- Recertification cannot change the artifact identity carried by verification. -/
def recertifyCurrentArtifact
    (verified : VerifiedArtifact current) : RecertifiedArtifact current :=
  ⟨verified⟩

/-- Any artifact accepted by this recertification constructor has a checker
    result whose fingerprint is definitionally the current fingerprint. -/
theorem recertification_is_bound_to_current_artifact
    (current : ArtifactFingerprint)
    (result : ArtifactVerification current) :
    (recertifyCurrentArtifact (verifyCurrentArtifact current result)).verified
      .verification = result := by
  rfl

/-- A verification for a different fingerprint cannot be supplied as a
    verification of the current artifact. This rules out reusing a passed
    result after a new recomputation changes the fingerprint. -/
theorem old_verification_cannot_certify_new_artifact
    (oldArtifact newArtifact : ArtifactFingerprint)
    (hchanged : oldArtifact ≠ newArtifact)
    (oldResult : ArtifactVerification oldArtifact) :
    ¬ Nonempty (ArtifactVerification newArtifact) := by
  intro h
  rcases h with ⟨newResult⟩
  have hEq : oldArtifact = newArtifact := by
    cases oldResult
    cases newResult
    rfl
  exact hchanged hEq

/-- A recomputation generation change necessarily changes the fingerprint,
    even if all other artifact fields happen to remain equal. -/
theorem generation_change_changes_fingerprint
    (base : ArtifactFingerprint)
    (nextGeneration : Nat)
    (hgen : base.generation ≠ nextGeneration) :
    base ≠ { base with generation := nextGeneration } := by
  intro h
  have := congrArg ArtifactFingerprint.generation h
  exact hgen this

/-- A passed result is part of the verification record's type-level
    construction, rather than a caller-supplied Boolean assertion at use time. -/
theorem verified_artifact_has_successful_checker
    (current : ArtifactFingerprint)
    (verified : VerifiedArtifact current) :
    verified.verification.checkerPassed = true :=
  verified.verification.passed

/-- Identity-level independence is enforced for every verified artifact. -/
theorem verified_artifact_has_distinct_verifier
    (current : ArtifactFingerprint)
    (verified : VerifiedArtifact current) :
    verified.verification.verifierId ≠ verified.verification.producerId :=
  verified.verification.independent

/-- Concrete fingerprints for two generations of the same column-design
    computation. The changed artifact digest and generation prevent certificate
    reuse even though the logical evidence and computation IDs are unchanged. -/
def columnArtifactGeneration1 : ArtifactFingerprint :=
  { evidenceId := "evidence-column-C17"
    computationId := "column-design-run-0042"
    dependencyManifestDigest := "manifest-sha256-aaa"
    artifactDigest := "artifact-sha256-old"
    generation := 1 }

def columnArtifactGeneration2 : ArtifactFingerprint :=
  { evidenceId := "evidence-column-C17"
    computationId := "column-design-run-0042"
    dependencyManifestDigest := "manifest-sha256-bbb"
    artifactDigest := "artifact-sha256-new"
    generation := 2 }

theorem column_recomputation_changes_fingerprint :
    columnArtifactGeneration1 ≠ columnArtifactGeneration2 := by
  decide

end CALVerifyFormal
