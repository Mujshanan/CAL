import pytest

from cal import Ed25519Signer
from cal.witness_policy import (
    PolicyRejected,
    WitnessPolicy,
    create_policy_transition,
    verify_policy_transition,
)


def pins(signers):
    return {provider: {signer.key_id: signer.public_key_bytes}
            for provider, signer in signers.items()}


def test_policy_epoch_requires_old_authorization_and_new_acceptance_quorums():
    old_signers = {name: Ed25519Signer.generate() for name in ("a", "b", "c")}
    old = WitnessPolicy.create(
        epoch=0, providers={name: signer.key_id for name, signer in old_signers.items()},
        threshold=2,
    )
    new_signers = {name: Ed25519Signer.generate() for name in ("b", "c", "d")}
    new = WitnessPolicy.create(
        epoch=1, providers={name: signer.key_id for name, signer in new_signers.items()},
        threshold=2, predecessor_digest=old.digest,
    )
    transition = create_policy_transition(
        old, new,
        old_signers={"a": old_signers["a"], "b": old_signers["b"]},
        new_signers={"b": new_signers["b"], "c": new_signers["c"]},
    )
    portable = transition.to_bytes()
    restored_transition = type(transition).from_bytes(portable)
    assert restored_transition.to_bytes() == portable
    accepted = verify_policy_transition(
        restored_transition, previous=old,
        trusted_old_keys=pins(old_signers), trusted_new_keys=pins(new_signers),
    )
    assert accepted.digest == new.digest
    assert accepted.epoch == 1


def test_policy_transition_rejects_missing_old_quorum():
    old_signers = {name: Ed25519Signer.generate() for name in ("a", "b", "c")}
    old = WitnessPolicy.create(
        epoch=0, providers={name: signer.key_id for name, signer in old_signers.items()},
        threshold=2,
    )
    new_signers = {name: Ed25519Signer.generate() for name in ("x", "y", "z")}
    new = WitnessPolicy.create(
        epoch=1, providers={name: signer.key_id for name, signer in new_signers.items()},
        threshold=2, predecessor_digest=old.digest,
    )
    transition = create_policy_transition(
        old, new, old_signers={"a": old_signers["a"]},
        new_signers={"x": new_signers["x"], "y": new_signers["y"]},
    )
    with pytest.raises(PolicyRejected, match="old policy authorization quorum"):
        verify_policy_transition(
            transition, previous=old,
            trusted_old_keys=pins(old_signers), trusted_new_keys=pins(new_signers),
        )


def test_policy_transition_rejects_missing_new_acceptance_quorum():
    old_signers = {name: Ed25519Signer.generate() for name in ("a", "b", "c")}
    old = WitnessPolicy.create(
        epoch=0, providers={name: signer.key_id for name, signer in old_signers.items()},
        threshold=2,
    )
    new_signers = {name: Ed25519Signer.generate() for name in ("x", "y", "z")}
    new = WitnessPolicy.create(
        epoch=1, providers={name: signer.key_id for name, signer in new_signers.items()},
        threshold=2, predecessor_digest=old.digest,
    )
    transition = create_policy_transition(
        old, new, old_signers={"a": old_signers["a"], "b": old_signers["b"]},
        new_signers={"x": new_signers["x"]},
    )
    with pytest.raises(PolicyRejected, match="new policy acceptance quorum"):
        verify_policy_transition(
            transition, previous=old,
            trusted_old_keys=pins(old_signers), trusted_new_keys=pins(new_signers),
        )


def test_policy_epoch_skip_fork_and_threshold_invalidity_rejected():
    signers = {name: Ed25519Signer.generate() for name in ("a", "b", "c")}
    genesis = WitnessPolicy.create(
        epoch=0, providers={name: signer.key_id for name, signer in signers.items()},
        threshold=2,
    )
    with pytest.raises(ValueError, match="threshold"):
        WitnessPolicy.create(epoch=1, providers=genesis.providers, threshold=4,
                             predecessor_digest=genesis.digest)
    with pytest.raises(PolicyRejected, match="extend exactly the previous epoch"):
        next_policy = WitnessPolicy.create(
            epoch=2, providers=genesis.providers, threshold=2,
            predecessor_digest=genesis.digest,
        )
        transition = create_policy_transition(
            genesis, next_policy, old_signers=signers, new_signers=signers
        )
        verify_policy_transition(
            transition, previous=genesis,
            trusted_old_keys=pins(signers), trusted_new_keys=pins(signers),
        )


def test_policy_transition_serialization_rejects_noncanonical_or_tampered_digest():
    from cal.contracts import canonical_json

    signer = {name: Ed25519Signer.generate() for name in ("a", "b", "c")}
    policy = WitnessPolicy.create(
        epoch=0, providers={name: key.key_id for name, key in signer.items()},
        threshold=2,
    )
    next_policy = WitnessPolicy.create(
        epoch=1, providers=policy.providers, threshold=2,
        predecessor_digest=policy.digest,
    )
    transition = create_policy_transition(
        policy, next_policy, old_signers=signer, new_signers=signer
    )
    data = transition.to_dict()
    data["policy_digest"] = "0" * 64
    with pytest.raises(PolicyRejected, match="digest mismatch"):
        type(transition).from_bytes(canonical_json(data))
    with pytest.raises(PolicyRejected, match="canonical JSON"):
        type(transition).from_bytes(transition.to_bytes().decode() + " ")
