from __future__ import annotations

import pytest

from cal import (
    Ed25519Signer,
    ProviderPolicyCommand,
    ProviderPolicyCoordinator,
    ProviderPolicyReceipt,
    verify_provider_command,
    WitnessPolicy,
    WitnessPolicyStore,
    create_activation_ack,
    create_policy_transition,
)
from cal.policy_store import PolicyStoreRejected


def pins(signers):
    return {provider: {signer.key_id: signer.public_key_bytes}
            for provider, signer in signers.items()}


class FakeProviderAdapter:
    def __init__(self, signers, *, stage="ACTIVATED"):
        self.signers = signers
        self.stage = stage
        self.commands = {}

    def install_policy(self, command: ProviderPolicyCommand):
        self.commands[command.provider_id] = command
        return ProviderPolicyReceipt.create(
            command, self.stage, self.signers[command.provider_id]
        )

    def get_policy_receipt(self, command: ProviderPolicyCommand):
        if command.provider_id not in self.commands:
            return None
        return ProviderPolicyReceipt.create(
            command, self.stage, self.signers[command.provider_id]
        )


def setup_pending(path):
    old = {name: Ed25519Signer.generate() for name in ("a", "b", "c")}
    new = {name: Ed25519Signer.generate() for name in ("a", "b", "c")}
    policy0 = WitnessPolicy.create(
        epoch=0, providers={k: v.key_id for k, v in old.items()}, threshold=2
    )
    policy1 = WitnessPolicy.create(
        epoch=1, providers={k: v.key_id for k, v in new.items()},
        threshold=2, predecessor_digest=policy0.digest,
    )
    transition = create_policy_transition(
        policy0, policy1, old_signers=old, new_signers=new
    )
    store = WitnessPolicyStore(path)
    store.bootstrap(policy0, bootstrap=True)
    store.accept_transition(
        transition, trusted_old_keys=pins(old), trusted_new_keys=pins(new)
    )
    activation_id = store.start_activation()
    coordinator = ProviderPolicyCoordinator(store, trusted_provider_keys=pins(new))
    return store, old, new, policy0, policy1, activation_id, coordinator


def add_cal_ack_quorum(store, policy, signers, activation_id):
    for provider in ("a", "b"):
        store.record_activation_acknowledgement(
            create_activation_ack(activation_id, policy, provider, signers[provider]),
            trusted_provider_keys=pins(signers),
        )


def test_provider_commands_are_durable_stable_and_bound_to_policy(tmp_path):
    store, old, new, policy0, policy1, activation_id, coordinator = setup_pending(
        tmp_path / "provider.sqlite"
    )
    try:
        first = coordinator.issue_commands()
        second = coordinator.issue_commands()
        assert [c.command_digest for c in first] == [c.command_digest for c in second]
        assert all(c.activation_id == activation_id for c in first)
        assert all(c.policy_digest == policy1.digest for c in first)
        for command in first:
            assert verify_provider_command(
                command, previous_policy=policy0, provider_id=command.provider_id,
                trusted_old_keys=pins(old), trusted_new_keys=pins(new),
            ).digest == policy1.digest
        assert coordinator.status()["issued_commands"] == 3
        assert store.status()["provider_commands"] == 3
        store.close()
        with WitnessPolicyStore(tmp_path / "provider.sqlite") as reopened:
            assert reopened.status()["provider_commands"] == 3
            resumed = ProviderPolicyCoordinator(reopened, trusted_provider_keys=pins(new))
            assert [c.command_digest for c in resumed.issue_commands()] == [
                c.command_digest for c in first
            ]
    finally:
        store.close()


def test_receipts_are_signed_command_bound_and_retry_idempotent(tmp_path):
    store, _, new, _, policy1, activation_id, coordinator = setup_pending(
        tmp_path / "receipts.sqlite"
    )
    try:
        commands = coordinator.issue_commands()
        command = commands[0]
        received = ProviderPolicyReceipt.create(command, "RECEIVED", new[command.provider_id])
        assert coordinator.record_receipt(received) == 0
        assert coordinator.record_receipt(received) == 0
        activated = ProviderPolicyReceipt.create(command, "ACTIVATED", new[command.provider_id])
        assert coordinator.record_receipt(activated) == 1
        assert coordinator.status() == {
            "issued_commands": 3, "received_receipts": 1,
            "activated_receipts": 1, "threshold": 2,
        }
        assert store.status()["active_epoch"] == 0
    finally:
        store.close()


def test_provider_quorum_and_cal_ack_quorum_both_required_for_finalization(tmp_path):
    store, _, new, _, policy1, activation_id, coordinator = setup_pending(
        tmp_path / "finalize.sqlite"
    )
    try:
        adapter = FakeProviderAdapter(new)
        coordinator.deliver(adapter)
        add_cal_ack_quorum(store, policy1, new, activation_id)
        assert coordinator.status()["activated_receipts"] == 3
        active = coordinator.finalize(activation_id)
        assert active.digest == policy1.digest
        assert store.status()["active_epoch"] == 1
    finally:
        store.close()


def test_partial_provider_activation_does_not_activate_policy(tmp_path):
    store, _, new, _, policy1, activation_id, coordinator = setup_pending(
        tmp_path / "partial.sqlite"
    )
    try:
        coordinator.issue_commands()
        commands = coordinator.issue_commands()
        for command in commands[:1]:
            coordinator.record_receipt(
                ProviderPolicyReceipt.create(command, "ACTIVATED", new[command.provider_id])
            )
        add_cal_ack_quorum(store, policy1, new, activation_id)
        with pytest.raises(PolicyStoreRejected, match="matching provider activation"):
            coordinator.finalize(activation_id)
        assert store.get_active_policy().epoch == 0
    finally:
        store.close()


def test_reconciliation_handles_delayed_receipt_and_restart(tmp_path):
    path = tmp_path / "reconcile.sqlite"
    store, _, new, _, _, _, coordinator = setup_pending(path)
    try:
        adapter = FakeProviderAdapter(new)
        commands = coordinator.issue_commands()
        # Two providers respond; the third is unavailable and remains unknown/pending.
        adapter.commands = {command.provider_id: command for command in commands[:2]}
        status = coordinator.reconcile(adapter)
        assert status["activated_receipts"] == 2
        assert status["issued_commands"] == 3
        exported = store.export_history()
        store.close()
        with WitnessPolicyStore(path) as reopened:
            resumed = ProviderPolicyCoordinator(reopened, trusted_provider_keys=pins(new))
            assert resumed.status()["activated_receipts"] == 2
            assert reopened.export_history() == exported
    except (PolicyStoreRejected, OSError, TimeoutError):
        store.close()
        raise
    else:
        # The context manager above owns the reopened connection.
        pass


def test_wrong_provider_key_and_stale_command_receipt_are_rejected(tmp_path):
    store, _, new, _, _, _, coordinator = setup_pending(tmp_path / "reject.sqlite")
    try:
        commands = coordinator.issue_commands()
        command = commands[0]
        wrong = Ed25519Signer.generate()
        with pytest.raises(PolicyStoreRejected, match="signer does not match"):
            ProviderPolicyReceipt.create(command, "ACTIVATED", wrong)
        receipt = ProviderPolicyReceipt.create(command, "ACTIVATED", new[command.provider_id])
        stale = ProviderPolicyReceipt(
            "stale-activation", receipt.epoch, receipt.policy_digest,
            receipt.command_digest, receipt.provider_id, receipt.key_id,
            receipt.stage, receipt.signature,
        )
        with pytest.raises(PolicyStoreRejected):
            coordinator.record_receipt(stale)
    finally:
        store.close()


def test_exported_history_cryptographically_verifies_provider_receipts(tmp_path):
    store, old, new, policy0, policy1, _, coordinator = setup_pending(
        tmp_path / "history.sqlite"
    )
    try:
        adapter = FakeProviderAdapter(new)
        coordinator.deliver(adapter)
        exported = store.export_history()
        verified = WitnessPolicyStore.verify_history(
            exported,
            trusted_genesis_policy=policy0,
            trusted_provider_keys_by_digest={
                policy0.digest: pins(old),
                policy1.digest: pins(new),
            },
        )
        assert verified["valid"]
        assert verified["pending_provider_activated_receipts"] == 3
        recovered_path = tmp_path / "provider-history-recovered.sqlite"
        restored = WitnessPolicyStore.restore_history(
            recovered_path, exported,
            trusted_genesis_policy=policy0,
            trusted_provider_keys_by_digest={
                policy0.digest: pins(old), policy1.digest: pins(new)
            },
        )
        assert restored["provider_activated_receipts"] == 3
        with WitnessPolicyStore(recovered_path) as recovered:
            assert recovered.export_history() == exported
        tampered = exported.replace(b'"stage":"ACTIVATED"', b'"stage":"RECEIVED"', 1)
        with pytest.raises(PolicyStoreRejected):
            WitnessPolicyStore.verify_history(
                tampered,
                trusted_genesis_policy=policy0,
                trusted_provider_keys_by_digest={
                    policy0.digest: pins(old), policy1.digest: pins(new)
                },
            )
    finally:
        store.close()


def test_network_failure_does_not_mark_provider_activated(tmp_path):
    store, _, new, _, _, _, coordinator = setup_pending(tmp_path / "outage.sqlite")
    class OutageAdapter:
        def install_policy(self, command):
            raise TimeoutError("provider response timed out")
        def get_policy_receipt(self, command):
            return None
    try:
        with pytest.raises(TimeoutError):
            coordinator.deliver(OutageAdapter())
        status = coordinator.status()
        assert status["issued_commands"] == 3
        assert status["activated_receipts"] == 0
        assert store.status()["active_epoch"] == 0
        assert coordinator.reconcile(OutageAdapter())["activated_receipts"] == 0
    finally:
        store.close()



def test_lost_install_response_is_reconciled_by_polling_same_command(tmp_path):
    store, _, new, _, _, _, coordinator = setup_pending(tmp_path / "lost-response.sqlite")

    class LostResponseAdapter:
        def __init__(self):
            self.commands = {}

        def install_policy(self, command):
            self.commands[command.provider_id] = command
            # The provider installs the policy, but the response is lost in transit.
            raise TimeoutError("response lost after provider activation")

        def get_policy_receipt(self, command):
            if command.provider_id not in self.commands:
                return None
            return ProviderPolicyReceipt.create(
                command, "ACTIVATED", new[command.provider_id]
            )

    adapter = LostResponseAdapter()
    try:
        with pytest.raises(TimeoutError):
            coordinator.deliver(adapter)
        assert coordinator.status()["issued_commands"] == 3
        assert coordinator.status()["activated_receipts"] == 0
        reconciled = coordinator.reconcile(adapter)
        assert reconciled["issued_commands"] == 3
        assert reconciled["activated_receipts"] == 1
        assert store.status()["active_epoch"] == 0
    finally:
        store.close()


def test_finalization_requires_same_providers_for_both_quorums(tmp_path):
    store, _, new, _, policy1, activation_id, coordinator = setup_pending(
        tmp_path / "joint-quorum.sqlite"
    )
    try:
        commands = coordinator.issue_commands()
        for command in commands[:2]:
            coordinator.record_receipt(
                ProviderPolicyReceipt.create(command, "ACTIVATED", new[command.provider_id])
            )
        # CAL acknowledgement quorum b+c overlaps the activated set a+b by only one.
        for provider in ("b", "c"):
            store.record_activation_acknowledgement(
                create_activation_ack(activation_id, policy1, provider, new[provider]),
                trusted_provider_keys=pins(new),
            )
        with pytest.raises(PolicyStoreRejected, match="matching provider activation"):
            coordinator.finalize(activation_id)
        assert store.get_active_policy().epoch == 0
    finally:
        store.close()
