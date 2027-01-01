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
  admissibleSubspace : Submodule ℚ (ambient → ℚ)
  observationMatrix : Matrix observed ambient ℚ
  domainMetric : Matrix ambient ambient ℚ
  targetMetric : Matrix observed observed ℚ
  domainGram : Matrix coords coords ℚ
  observationGram : Matrix coords coords ℚ
  domain_metric_symmetric :
    domainMetric.transpose = domainMetric
  target_metric_symmetric :
    targetMetric.transpose = targetMetric
  target_metric_posdef :
    ∀ x : observed → ℝ, x ≠ 0 →
      0 < dotProduct x
        (Matrix.mulVec (rationalMatrixToReal targetMetric) x)
  basis_left_inverse :
    basisLeftInverse * basisMatrix = 1
  basis_columns_admissible :
    ∀ c : coords → ℚ, Matrix.mulVec basisMatrix c ∈ admissibleSubspace
  basis_spans_admissible :
    ∀ x : ambient → ℚ, x ∈ admissibleSubspace →
      ∃ c : coords → ℚ, Matrix.mulVec basisMatrix c = x
  domain_metric_posdef :
    ∀ x : ambient → ℝ, x ≠ 0 →
      0 < dotProduct x
        (Matrix.mulVec (rationalMatrixToReal domainMetric) x)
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

/-- Every synthesized vector belongs to the declared admissible subspace. -/
theorem synthesize_mem_admissible (c : coords → ℚ) :
    cert.synthesize c ∈ cert.admissibleSubspace :=
  cert.basis_columns_admissible c

/-- The synthesis map spans the entire declared admissible subspace. -/
theorem synthesize_spans_admissible (x : ambient → ℚ)
    (hx : x ∈ cert.admissibleSubspace) :
    ∃ c : coords → ℚ, cert.synthesize c = x := by
  obtain ⟨c, hc⟩ := cert.basis_spans_admissible x hx
  exact ⟨c, by simpa [synthesize] using hc⟩

/-- The basis-synthesis matrix is injective; its columns are independent. -/
theorem synthesize_injective :
    Function.Injective cert.synthesize := by
  intro x y hxy
  have h := congrArg (Matrix.mulVec cert.basisLeftInverse) hxy
  rw [left_inverse_recovers, left_inverse_recovers] at h
  exact h

/-- The real-cast left inverse recovers every real coordinate vector. -/
theorem left_inverse_recovers_real (c : coords → ℝ) :
    Matrix.mulVec (rationalMatrixToReal cert.basisLeftInverse)
      (Matrix.mulVec (rationalMatrixToReal cert.basisMatrix) c) = c := by
  have hLI :
      rationalMatrixToReal cert.basisLeftInverse *
        rationalMatrixToReal cert.basisMatrix = 1 := by
    rw [← rationalMatrixToReal_mul, cert.basis_left_inverse]
    ext i j
    simp [rationalMatrixToReal, Matrix.one_apply]
  calc
    Matrix.mulVec (rationalMatrixToReal cert.basisLeftInverse)
        (Matrix.mulVec (rationalMatrixToReal cert.basisMatrix) c)
        = Matrix.mulVec
            (rationalMatrixToReal cert.basisLeftInverse *
              rationalMatrixToReal cert.basisMatrix) c := by
                rw [Matrix.mulVec_mulVec]
    _ = Matrix.mulVec (1 : Matrix coords coords ℝ) c := by rw [hLI]
    _ = c := by simp

/-- The real-cast basis synthesis matrix has independent columns. -/
theorem synthesize_real_injective :
    Function.Injective
      (fun c : coords → ℝ =>
        Matrix.mulVec (rationalMatrixToReal cert.basisMatrix) c) := by
  intro x y hxy
  have hleft := congrArg
    (Matrix.mulVec (rationalMatrixToReal cert.basisLeftInverse)) hxy
  rw [left_inverse_recovers_real, left_inverse_recovers_real] at hleft
  exact hleft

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
  exact (Matrix.dotProduct_transpose_mulVec
    (rationalMatrixToReal cert.basisMatrix) c
    (Matrix.mulVec (rationalMatrixToReal cert.domainMetric)
      (Matrix.mulVec (rationalMatrixToReal cert.basisMatrix) c))).trans
      (dotProduct_comm _ _)

/-- Positive definiteness of the declared ambient metric and the
basis left-inverse imply positive definiteness of the assembled domain Gram. -/
theorem domain_gram_posdef (c : coords → ℝ) (hc : c ≠ 0) :
    0 < dotProduct c
      (Matrix.mulVec (rationalMatrixToReal cert.domainGram) c) := by
  rw [domain_gram_quadratic]
  have hB : Matrix.mulVec (rationalMatrixToReal cert.basisMatrix) c ≠ 0 := by
    intro hzero
    have hrec := cert.left_inverse_recovers_real c
    rw [hzero] at hrec
    exact hc (by simpa using hrec.symm)
  exact cert.domain_metric_posdef
    (Matrix.mulVec (rationalMatrixToReal cert.basisMatrix) c) hB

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
        (Matrix.mulVec (rationalMatrixToReal cert.observationMatrix).transpose
          (Matrix.mulVec (rationalMatrixToReal cert.targetMetric)
            (Matrix.mulVec (rationalMatrixToReal cert.observationMatrix)
              (Matrix.mulVec (rationalMatrixToReal cert.basisMatrix) c))))
        (Matrix.mulVec (rationalMatrixToReal cert.basisMatrix) c) := by
          exact Matrix.dotProduct_transpose_mulVec
            (rationalMatrixToReal cert.basisMatrix) c _
    _ =
      dotProduct
        (Matrix.mulVec (rationalMatrixToReal cert.basisMatrix) c)
        (Matrix.mulVec (rationalMatrixToReal cert.observationMatrix).transpose
          (Matrix.mulVec (rationalMatrixToReal cert.targetMetric)
            (Matrix.mulVec (rationalMatrixToReal cert.observationMatrix)
              (Matrix.mulVec (rationalMatrixToReal cert.basisMatrix) c)))) := by
          exact dotProduct_comm _ _
    _ =
      dotProduct
        (Matrix.mulVec (rationalMatrixToReal cert.targetMetric)
          (Matrix.mulVec (rationalMatrixToReal cert.observationMatrix)
            (Matrix.mulVec (rationalMatrixToReal cert.basisMatrix) c)))
        (Matrix.mulVec (rationalMatrixToReal cert.observationMatrix)
          (Matrix.mulVec (rationalMatrixToReal cert.basisMatrix) c)) := by
          exact Matrix.dotProduct_transpose_mulVec
            (rationalMatrixToReal cert.observationMatrix)
            (Matrix.mulVec (rationalMatrixToReal cert.basisMatrix) c) _
    _ =
      dotProduct
        (Matrix.mulVec (rationalMatrixToReal cert.observationMatrix)
          (Matrix.mulVec (rationalMatrixToReal cert.basisMatrix) c))
        (Matrix.mulVec (rationalMatrixToReal cert.targetMetric)
          (Matrix.mulVec (rationalMatrixToReal cert.observationMatrix)
            (Matrix.mulVec (rationalMatrixToReal cert.basisMatrix) c))) := by
          exact dotProduct_comm _ _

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

/-- A positive coverage margin and a positive-definite domain Gram
force positive definiteness of the assembled observation Gram on all
nonzero admissible coordinate vectors. -/
theorem observation_gram_posdef (c : coords → ℝ) (hc : c ≠ 0) :
    0 < dotProduct c
      (Matrix.mulVec
        (rationalMatrixToReal cert.provenance.observationGram) c) := by
  have hk : 0 < (cert.coverage.kappa : ℝ) := by
    exact_mod_cast cert.coverage.positive_kappa
  have hm := cert.provenance.domain_gram_posdef c hc
  have hprod := mul_pos hk hm
  exact lt_of_lt_of_le hprod (cert.coverage_bound_of_basis_assembly c)

/-- The rational coverage margin is strictly positive in the real model. -/
theorem positive_coverage_margin :
    0 < (cert.coverage.kappa : ℝ) := by
  exact_mod_cast cert.positive_kappa

end RationalBasisCoverageGramCertificate

end CalVerifyFormal
