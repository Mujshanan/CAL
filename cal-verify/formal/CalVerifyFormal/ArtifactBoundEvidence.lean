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

/-- A checker result bound to a fingerprint and a specific producer. -/
structure ArtifactVerification where
  fingerprint : ArtifactFingerprint
  verifierId : String
  producerId : String
  checkerPassed : Bool
  passed : checkerPassed = true
  independent : verifierId ≠ producerId

/-- Verification is usable only for the exact current artifact fingerprint. -/
structure VerifiedArtifact (current : ArtifactFingerprint) where
  verification : ArtifactVerification
  fingerprintMatches : verification.fingerprint = current

/-- Recertification carries the verified artifact, preserving its fingerprint. -/
structure RecertifiedArtifact (current : ArtifactFingerprint) where
  verified : VerifiedArtifact current

/-- Constructing verified evidence requires a successful checker,
    distinct producer/verifier identities, and exact fingerprint equality. -/
def verifyCurrentArtifact
    (current : ArtifactFingerprint)
    (result : ArtifactVerification)
    (hmatch : result.fingerprint = current) : VerifiedArtifact current :=
  ⟨result, hmatch⟩

/-- Recertification cannot change the artifact identity carried by verification. -/
def recertifyCurrentArtifact
    (verified : VerifiedArtifact current) : RecertifiedArtifact current :=
  ⟨verified⟩

/-- Any artifact accepted by this recertification constructor has a checker
    result whose fingerprint is exactly the current fingerprint. -/
theorem recertification_is_bound_to_current_artifact
    (current : ArtifactFingerprint)
    (result : ArtifactVerification)
    (hmatch : result.fingerprint = current) :
    (recertifyCurrentArtifact (verifyCurrentArtifact current result hmatch))
      .verified.fingerprintMatches = hmatch := by
  rfl

/-- A verification result bound to an old fingerprint cannot be reused to
    construct a verified record for a distinct new fingerprint. -/
theorem old_verification_cannot_certify_new_artifact
    (oldArtifact newArtifact : ArtifactFingerprint)
    (hchanged : oldArtifact ≠ newArtifact)
    (oldResult : ArtifactVerification)
    (hold : oldResult.fingerprint = oldArtifact) :
    ¬ Nonempty (VerifiedArtifact newArtifact) := by
  intro hverified
  rcases hverified with ⟨verified⟩
  exact hchanged (hold.symm.trans verified.fingerprintMatches)

/-- A recomputation generation change necessarily changes the fingerprint,
    even if all other artifact fields happen to remain equal. -/
theorem generation_change_changes_fingerprint
    (base : ArtifactFingerprint)
    (nextGeneration : Nat)
    (hgen : base.generation ≠ nextGeneration) :
    base ≠ { base with generation := nextGeneration } := by
  intro h
  have hEq := congrArg ArtifactFingerprint.generation h
  exact hgen hEq

/-- A verified artifact necessarily carries a successful checker result. -/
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
    computation. The changed artifact digest and generation prevent reuse. -/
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

/-- Independent successful checker result for the first column artifact. -/
def columnGeneration1Verification : ArtifactVerification :=
  { fingerprint := columnArtifactGeneration1
    verifierId := "independent-checker-v1"
    producerId := "solver-runner-v1"
    checkerPassed := true
    passed := rfl
    independent := by decide }

/-- The first artifact can be verified and recertified with its matching
    checker result. -/
def columnGeneration1Verified :
    VerifiedArtifact columnArtifactGeneration1 :=
  verifyCurrentArtifact columnArtifactGeneration1
    columnGeneration1Verification rfl

def columnGeneration1Recertified :
    RecertifiedArtifact columnArtifactGeneration1 :=
  recertifyCurrentArtifact columnGeneration1Verified

/-- The passed result for generation 1 cannot certify generation 2. -/
theorem old_column_check_cannot_certify_recomputed_column :
    ¬ Nonempty (VerifiedArtifact columnArtifactGeneration2) :=
  old_verification_cannot_certify_new_artifact
    columnArtifactGeneration1 columnArtifactGeneration2
    column_recomputation_changes_fingerprint
    columnGeneration1Verification rfl

end CALVerifyFormal
