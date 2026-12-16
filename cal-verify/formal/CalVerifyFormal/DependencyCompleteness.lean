import Mathlib

/-!
# CAL dependency-completeness contract

This module formalizes the obligation that every input read by a computation
must be declared as one of its dependencies.

The propositions below are conditional on the `reads` relation accurately
representing runtime reads. Lean proves consequences of that contract; it does
not discover hidden reads in an external solver, plugin, IFC importer, or
unverified adapter. Runtime instrumentation, controlled access, or a verified
wrapper must establish that premise.
-/

namespace CALVerifyFormal

/-- A computation's observed/read inputs and its declared dependency inputs. -/
structure ComputationDependencyContract (Computation Input : Type*) where
  reads : Computation → Set Input
  declared : Computation → Set Input

/-- Dependency completeness: no input read by the computation is undeclared. -/
def DependencyComplete
    {Computation Input : Type*}
    (contract : ComputationDependencyContract Computation Input)
    (computation : Computation) : Prop :=
  contract.reads computation ⊆ contract.declared computation

/-- Every input read under a complete contract is declared. -/
theorem read_input_is_declared
    {Computation Input : Type*}
    (contract : ComputationDependencyContract Computation Input)
    (computation : Computation)
    (hcomplete : DependencyComplete contract computation)
    {input : Input}
    (hread : input ∈ contract.reads computation) :
    input ∈ contract.declared computation :=
  hcomplete hread

/-- Adding declared dependencies preserves completeness. -/
theorem complete_of_declared_superset
    {Computation Input : Type*}
    (contract : ComputationDependencyContract Computation Input)
    (computation : Computation)
    (hcomplete : DependencyComplete contract computation)
    (larger : Set Input)
    (hsuperset : contract.declared computation ⊆ larger) :
    contract.reads computation ⊆ larger :=
  fun input hread => hsuperset (hcomplete hread)

/-- Completeness is monotone when the declared dependency set is enlarged. -/
theorem dependency_complete_mono
    {Computation Input : Type*}
    (contract : ComputationDependencyContract Computation Input)
    (computation : Computation)
    (hcomplete : DependencyComplete contract computation)
    (larger : Set Input)
    (hsuperset : contract.declared computation ⊆ larger) :
    DependencyComplete
      { contract with declared := fun _ => larger } computation := by
  exact complete_of_declared_superset
    contract computation hcomplete larger hsuperset

/-- A declared dependency set that omits a read input cannot satisfy the
    completeness contract. This is the logical basis for fail-closed handling
    of incomplete dependency manifests. -/
theorem omitted_read_disproves_completeness
    {Computation Input : Type*}
    (contract : ComputationDependencyContract Computation Input)
    (computation : Computation)
    {input : Input}
    (hread : input ∈ contract.reads computation)
    (homitted : input ∉ contract.declared computation) :
    ¬ DependencyComplete contract computation := by
  intro hcomplete
  exact homitted (hcomplete hread)

end CALVerifyFormal
