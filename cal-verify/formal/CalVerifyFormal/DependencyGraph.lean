import Mathlib

/-!
# CAL dependency graph and invalidation closure

This module formalizes reachability in a directed dependency graph and proves
that the affected-node set is closed under downstream reachability.

The theorem is graph-theoretic. It does not establish that a production
workflow has declared every real computational dependency; that is the
separate dependency-completeness obligation.
-/

namespace CALVerifyFormal

/-- A directed dependency graph over a type of workflow nodes. -/
structure DirectedGraph (Node : Type*) where
  edge : Node → Node → Prop

namespace DirectedGraph

variable {Node : Type*} (G : DirectedGraph Node)

/-- Reflexive-transitive reachability along dependency edges. -/
def Reachable (a b : Node) : Prop :=
  Relation.ReflTransGen G.edge a b

/-- Every node is reachable from itself without traversing an edge. -/
theorem reachable_refl (a : Node) : G.Reachable a a :=
  Relation.ReflTransGen.refl

/-- A direct dependency edge is a reachability path. -/
theorem reachable_of_edge {a b : Node} (h : G.edge a b) :
    G.Reachable a b :=
  Relation.ReflTransGen.single h

/-- Reachability is transitive: dependency paths can be concatenated. -/
theorem reachable_trans {a b c : Node}
    (hab : G.Reachable a b) (hbc : G.Reachable b c) :
    G.Reachable a c :=
  Relation.ReflTransGen.trans hab hbc

/-- Nodes affected by a set of changed inputs are all downstream-reachable
    from at least one changed input. -/
def Affected (changed : Set Node) : Set Node :=
  {n | ∃ x, x ∈ changed ∧ G.Reachable x n}

/-- Every changed input is itself affected. -/
theorem changed_subset_affected (changed : Set Node) :
    changed ⊆ G.Affected changed := by
  intro x hx
  exact ⟨x, hx, G.reachable_refl x⟩

/-- Invalidation is closed under downstream reachability. If a node is
    affected, every node reachable from it is affected as well. -/
theorem affected_closed_under_reachability
    (changed : Set Node) {u v : Node}
    (hu : u ∈ G.Affected changed)
    (huv : G.Reachable u v) :
    v ∈ G.Affected changed := by
  rcases hu with ⟨x, hx, hxu⟩
  exact ⟨x, hx, G.reachable_trans hxu huv⟩

end DirectedGraph
end CALVerifyFormal
