import Mathlib
import CalVerifyFormal.RationalCoverageGram

/-!
# Rational basis and Gram provenance for the coverage certificate

This layer records the exact coordinate origin of the matrices used by the
rational coverage-Gram certificate. A basis-synthesis matrix B maps
admissible coordinates to ambient coordinates; a submitted left inverse
certifies that its columns are linearly independent. The domain and
observation Gram matrices are required to equal the exact matrix assemblies

  M = Bᵀ D B,
  G = Bᵀ Aᵀ E A B.

The file proves the corresponding coordinate quadratic identities and binds
the resulting matrices to an accepted rational PSD certificate.

Trust boundary: these are proof-carrying exact rational payloads. This does
not parse external bytes, establish that B spans the application's intended
admissible subspace, prove metric positivity, or validate the physical/model
meaning of A, D, and E. Those obligations remain upstream.
-/

namespace CalVerifyFormal

/-- Exact rational provenance for a finite-dimensional coordinate model.

The basisMatrix synthesizes ambient coordinates from admissible coordinates.
The basisLeftInverse is an exact full-column-rank witness. The
observationMatrix maps ambient coordinates to observation coordinates.
The domainMetric and targetMetric are the declared metric matrices in those
coordinates. The final two fields require the supplied Gram matrices to be
exactly the corresponding basis/model assemblies. -/
structure RationalBasisGramProvenance
    (ambient coords observed : Type*)
    [Fintype ambient] [Fintype coords] [Fintype observed]
    [DecidableEq ambient] [DecidableEq coords] [DecidableEq observed] where
  basisMatrix : Matrix ambient coords ℚ
  basisLeftInverse : Matrix coords ambient ℚ
  observationMatrix : Matrix observed ambient ℚ
  domainMetric : Matrix ambient ambient ℚ
  targetMetric : Matrix observed observed ℚ
  domainGram : Matrix coords coords ℚ
  observationGram : Matrix coords coords ℚ
  basis_left_inverse :
    basisLeftInverse * basisMatrix = 1
  domain_gram_assembly :
    domainGram = basisMatrix.transpose * (domainMetric * basisMatrix)
  observation_gram_assembly :
    observationGram =
      basisMatrix.transpose *
        (observationMatrix.transpose *
          (targetMetric * (observationMatrix * basisMatrix)))

namespace RationalBasisGramProvenance

variable
    {ambient coords observed : Type*}
    [Fintype ambient] [Fintype coords] [Fintype observed]
    [DecidableEq ambient] [DecidableEq coords] [DecidableEq observed]
    (cert : RationalBasisGramProvenance ambient coords observed)

/-- Ambient coordinates synthesized from admissible coordinates. -/
def synthesize (c : coords → ℚ) : ambient → ℚ :=
  Matrix.mulVec cert.basisMatrix c

/-- The submitted left inverse recovers every admissible coordinate vector. -/
theorem left_inverse_recovers (c : coords → ℚ) :
    Matrix.mulVec cert.basisLeftInverse (cert.synthesize c) = c := by
  calc
    Matrix.mulVec cert.basisLeftInverse (cert.synthesize c)
        = Matrix.mulVec (cert.basisLeftInverse * cert.basisMatrix) c := by
            rw [synthesize, Matrix.mulVec_mulVec]
    _ = Matrix.mulVec (1 : Matrix coords coords ℚ) c := by
          rw [cert.basis_left_inverse]
    _ = c := by simp

/-- The basis-synthesis matrix is injective; its columns are independent. -/
theorem synthesize_injective :
    Function.Injective cert.synthesize := by
  intro x y hxy
  have h := congrArg (Matrix.mulVec cert.basisLeftInverse) hxy
  rw [left_inverse_recovers, left_inverse_recovers] at h
  exact h

/-- The real domain Gram matrix equals the exact model assembly Bᵀ D B. -/
theorem domain_gram_cast_eq :
    rationalMatrixToReal cert.domainGram =
      (rationalMatrixToReal cert.basisMatrix).transpose *
        (rationalMatrixToReal cert.domainMetric *
          rationalMatrixToReal cert.basisMatrix) := by
  rw [cert.domain_gram_assembly]
  simp only [rationalMatrixToReal_mul, rationalMatrixToReal_transpose]

/-- The real observation Gram matrix equals the exact model assembly
Bᵀ Aᵀ E A B. -/
theorem observation_gram_cast_eq :
    rationalMatrixToReal cert.observationGram =
      (rationalMatrixToReal cert.basisMatrix).transpose *
        ((rationalMatrixToReal cert.observationMatrix).transpose *
          (rationalMatrixToReal cert.targetMetric *
            (rationalMatrixToReal cert.observationMatrix *
              rationalMatrixToReal cert.basisMatrix))) := by
  rw [cert.observation_gram_assembly]
  simp only [rationalMatrixToReal_mul, rationalMatrixToReal_transpose]

/-- The domain Gram quadratic form is the ambient domain-metric quadratic
form applied to the synthesized vector. -/
theorem domain_gram_quadratic (c : coords → ℝ) :
    dotProduct c
        (Matrix.mulVec (rationalMatrixToReal cert.domainGram) c) =
      dotProduct
        (Matrix.mulVec (rationalMatrixToReal cert.basisMatrix) c)
        (Matrix.mulVec (rationalMatrixToReal cert.domainMetric)
          (Matrix.mulVec (rationalMatrixToReal cert.basisMatrix) c)) := by
  rw [domain_gram_cast_eq]
  simp only [← Matrix.mulVec_mulVec]
  exact Matrix.dotProduct_transpose_mulVec
    (rationalMatrixToReal cert.basisMatrix) c
    (Matrix.mulVec (rationalMatrixToReal cert.domainMetric)
      (Matrix.mulVec (rationalMatrixToReal cert.basisMatrix) c))

/-- The observation Gram quadratic form is the target-metric quadratic
form of the exact observation-map image of the synthesized vector. -/
theorem observation_gram_quadratic (c : coords → ℝ) :
    dotProduct c
        (Matrix.mulVec (rationalMatrixToReal cert.observationGram) c) =
      dotProduct
        (Matrix.mulVec (rationalMatrixToReal cert.observationMatrix)
          (Matrix.mulVec (rationalMatrixToReal cert.basisMatrix) c))
        (Matrix.mulVec (rationalMatrixToReal cert.targetMetric)
          (Matrix.mulVec (rationalMatrixToReal cert.observationMatrix)
            (Matrix.mulVec (rationalMatrixToReal cert.basisMatrix) c))) := by
  rw [observation_gram_cast_eq]
  simp only [← Matrix.mulVec_mulVec]
  calc
    dotProduct c
        (Matrix.mulVec (rationalMatrixToReal cert.basisMatrix).transpose
          (Matrix.mulVec (rationalMatrixToReal cert.observationMatrix).transpose
            (Matrix.mulVec (rationalMatrixToReal cert.targetMetric)
              (Matrix.mulVec (rationalMatrixToReal cert.observationMatrix)
                (Matrix.mulVec (rationalMatrixToReal cert.basisMatrix) c))))) =
      dotProduct
        (Matrix.mulVec (rationalMatrixToReal cert.basisMatrix) c)
        (Matrix.mulVec (rationalMatrixToReal cert.observationMatrix).transpose
          (Matrix.mulVec (rationalMatrixToReal cert.targetMetric)
            (Matrix.mulVec (rationalMatrixToReal cert.observationMatrix)
              (Matrix.mulVec (rationalMatrixToReal cert.basisMatrix) c)))) := by
          exact Matrix.dotProduct_transpose_mulVec
            (rationalMatrixToReal cert.basisMatrix) c _
    _ =
      dotProduct
        (Matrix.mulVec (rationalMatrixToReal cert.observationMatrix)
          (Matrix.mulVec (rationalMatrixToReal cert.basisMatrix) c))
        (Matrix.mulVec (rationalMatrixToReal cert.targetMetric)
          (Matrix.mulVec (rationalMatrixToReal cert.observationMatrix)
            (Matrix.mulVec (rationalMatrixToReal cert.basisMatrix) c))) := by
          exact Matrix.dotProduct_transpose_mulVec
            (rationalMatrixToReal cert.observationMatrix)
            (Matrix.mulVec (rationalMatrixToReal cert.basisMatrix) c) _

end RationalBasisGramProvenance

/-- A coverage certificate whose Gram matrices are bound to an exact
rational basis/model assembly. The positive_kappa field prevents a
nonpositive candidate from being promoted to a positive coverage margin. -/
structure RationalBasisCoverageGramCertificate
    (ambient coords observed factor : Type*)
    [Fintype ambient] [Fintype coords] [Fintype observed] [Fintype factor]
    [DecidableEq ambient] [DecidableEq coords] [DecidableEq observed]
    [DecidableEq factor] where
  provenance :
    RationalBasisGramProvenance ambient coords observed
  coverage :
    RationalCoverageGramCertificate coords factor
  domain_gram_matches :
    coverage.domainGram = provenance.domainGram
  observation_gram_matches :
    coverage.observationGram = provenance.observationGram
  positive_kappa :
    0 < coverage.kappa

namespace RationalBasisCoverageGramCertificate

variable
    {ambient coords observed factor : Type*}
    [Fintype ambient] [Fintype coords] [Fintype observed] [Fintype factor]
    [DecidableEq ambient] [DecidableEq coords] [DecidableEq observed]
    [DecidableEq factor]
    (cert : RationalBasisCoverageGramCertificate ambient coords observed factor)

/-- The accepted PSD certificate proves coverage for the Gram matrices
assembled from the submitted basis, metrics, and observation map. -/
theorem coverage_bound_of_basis_assembly (c : coords → ℝ) :
    (cert.coverage.kappa : ℝ) *
        dotProduct c
          (Matrix.mulVec
            (rationalMatrixToReal cert.provenance.domainGram) c)
      ≤ dotProduct c
          (Matrix.mulVec
            (rationalMatrixToReal cert.provenance.observationGram) c) := by
  rw [← cert.domain_gram_matches, ← cert.observation_gram_matches]
  exact coverage_matrix_bound_of_rational_certificate cert.coverage c

/-- The rational coverage margin is strictly positive in the real model. -/
theorem positive_coverage_margin :
    0 < (cert.coverage.kappa : ℝ) := by
  exact_mod_cast cert.positive_kappa

end RationalBasisCoverageGramCertificate

end CalVerifyFormal
