import Mathlib

/-!
# CAL identity preservation

This module formalizes a minimal identity contract for engineering objects.
Representations may change their payload without changing the identity of the
engineering object they represent.

The theorem is conditional on the registry's injectivity invariant. This file
does not prove that an external IFC importer or database maintains that
invariant; those are separate implementation obligations.
-/

namespace CALVerifyFormal

/-- A registry assigns an identity to every engineering object. -/
structure IdentityRegistry (Object Identity : Type*) where
  identify : Object → Identity
  identify_injective : Function.Injective identify

/-- Equal registered identities imply that the underlying objects are equal. -/
theorem object_eq_of_same_identity
    {Object Identity : Type*}
    (registry : IdentityRegistry Object Identity)
    {x y : Object}
    (h : registry.identify x = registry.identify y) :
    x = y :=
  registry.identify_injective h

/-- A representation belongs to one engineering object and carries
    representation-specific data. -/
structure EngineeringRepresentation (Object Data : Type*) where
  owner : Object
  payload : Data

/-- Replace representation data while retaining the engineering owner. -/
def replaceRepresentationPayload
    {Object Data : Type*}
    (representation : EngineeringRepresentation Object Data)
    (newPayload : Data) :
    EngineeringRepresentation Object Data :=
  { representation with payload := newPayload }

/-- Updating representation data does not change its owning object. -/
theorem representation_owner_preserved
    {Object Data : Type*}
    (representation : EngineeringRepresentation Object Data)
    (newPayload : Data) :
    (replaceRepresentationPayload representation newPayload).owner =
      representation.owner :=
  rfl

/-- Two representations with the same registered identity have the same
    engineering owner, assuming the registry is injective. -/
theorem same_registered_owner
    {Object Identity Data₁ Data₂ : Type*}
    (registry : IdentityRegistry Object Identity)
    (r₁ : EngineeringRepresentation Object Data₁)
    (r₂ : EngineeringRepresentation Object Data₂)
    (h : registry.identify r₁.owner = registry.identify r₂.owner) :
    r₁.owner = r₂.owner :=
  object_eq_of_same_identity registry h

end CALVerifyFormal
