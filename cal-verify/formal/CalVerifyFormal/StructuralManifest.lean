import Mathlib
import CalVerifyFormal.DependencyCompleteness

/-!
# Typed structural-analysis dependency manifests

The input categories here are the minimum typed vocabulary for structural
analysis provenance. Each key identifies a category, engineering object or
configuration item, and revision. The manifest contract still depends on the
runtime read-set being soundly captured by the adapter or execution boundary.
-/

namespace CALVerifyFormal

/-- Categories of inputs that can affect a structural analysis or design run. -/
inductive StructuralInputKind
  | geometry
  | topology
  | material
  | memberSection
  | reinforcement
  | boundaryCondition
  | load
  | loadCombination
  | designCode
  | solverConfiguration
  | numericalTolerance
  | softwareVersion
  | adapterVersion
  | externalData
  deriving DecidableEq, Repr

/-- A revision-specific key for one structural input object or setting. -/
structure StructuralInputKey where
  kind : StructuralInputKind
  objectId : String
  revision : Nat
  deriving DecidableEq, Repr

/-- A structural-analysis manifest binds the computation to its observed
    runtime reads and its declared dependency keys. -/
structure StructuralAnalysisManifest where
  computationId : String
  reads : Set StructuralInputKey
  declared : Set StructuralInputKey

/-- Structural dependency completeness for one analysis manifest. -/
def StructuralManifestComplete
    (manifest : StructuralAnalysisManifest) : Prop :=
  manifest.reads ⊆ manifest.declared

/-- A structurally typed input read by the analysis must be in the manifest. -/
theorem structural_read_is_declared
    (manifest : StructuralAnalysisManifest)
    (hcomplete : StructuralManifestComplete manifest)
    {key : StructuralInputKey}
    (hread : key ∈ manifest.reads) :
    key ∈ manifest.declared :=
  hcomplete hread

/-- If the declared manifest is enlarged, completeness is preserved. -/
theorem structural_manifest_mono
    (manifest : StructuralAnalysisManifest)
    (hcomplete : StructuralManifestComplete manifest)
    (larger : Set StructuralInputKey)
    (hsuperset : manifest.declared ⊆ larger) :
    manifest.reads ⊆ larger :=
  fun key hread => hsuperset (hcomplete hread)

/-- Concrete adversarial case: the analysis reads revision 2 of a column
    section, but the manifest contains no section dependency. The manifest
    cannot be complete. -/
def adversarialColumnSection : StructuralInputKey :=
  { kind := .memberSection, objectId := "column-C17", revision := 2 }

def adversarialManifest : StructuralAnalysisManifest :=
  { computationId := "column-design-run-0042"
    reads := {adversarialColumnSection}
    declared := ∅ }

theorem omitted_column_section_is_incomplete :
    ¬ StructuralManifestComplete adversarialManifest := by
  intro hcomplete
  have hdeclared :
      adversarialColumnSection ∈ adversarialManifest.declared :=
    hcomplete (by simp [adversarialManifest, adversarialColumnSection])
  simp [adversarialManifest] at hdeclared

end CALVerifyFormal
