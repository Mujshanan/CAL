from __future__ import annotations

import json
import sqlite3
import threading
from urllib.error import HTTPError, URLError
from urllib.request import urlopen
from dataclasses import replace
from wsgiref.simple_server import make_server

import pytest

from cal import (
    Ed25519Signer,
    ProviderPolicyCommand,
    WitnessPolicy,
    create_policy_transition,
)
from cal.policy_store import PolicyStoreRejected
from cal.provider_service import (
    HTTPProviderPolicyAdapter,
    ProviderPolicyStateStore,
    ProviderPolicyWSGIApp,
)


def pins(signers):
    return {
        provider: {signer.key_id: signer.public_key_bytes}
        for provider, signer in signers.items()
    }


def setup_provider(tmp_path, provider_id="a"):
    old = {name: Ed25519Signer.generate() for name in ("a", "b", "c")}
    new = {name: Ed25519Signer.generate() for name in ("a", "b", "c")}
    policy0 = WitnessPolicy.create(
        epoch=0, providers={name: signer.key_id for name, signer in old.items()},
        threshold=2,
    )
    policy1 = WitnessPolicy.create(
        epoch=1, providers={name: signer.key_id for name, signer in new.items()},
        threshold=2, predecessor_digest=policy0.digest,
    )
    transition = create_policy_transition(
        policy0, policy1, old_signers=old, new_signers=new
    )
    command = ProviderPolicyCommand(
        activation_id="activation-cal018-001",
        epoch=policy1.epoch,
        policy_digest=policy1.digest,
        predecessor_digest=policy0.digest,
        provider_id=provider_id,
        key_id=new[provider_id].key_id,
        policy_payload=policy1.payload(),
        transition=transition.to_dict(),
    )
    store = ProviderPolicyStateStore(
        tmp_path / f"provider-{provider_id}.sqlite",
        provider_id=provider_id,
        signer=new[provider_id],
        initial_policy=policy0,
        trusted_old_keys=pins(old),
        trusted_new_keys=pins(new),
    )
    return store, command, policy0, policy1, old, new


def test_received_command_survives_restart_and_resumes_activation(tmp_path):
    store, command, _, policy1, old, new = setup_provider(tmp_path)
    received = store.receive(command)
    assert received.stage == "RECEIVED"
    assert store.status()["active_epoch"] == 0
    assert store.get_receipt(command.activation_id, command.command_digest) == received

    restarted = ProviderPolicyStateStore(
        tmp_path / "provider-a.sqlite",
        provider_id="a",
        signer=new["a"],
        trusted_old_keys=pins(old),
        trusted_new_keys=pins(new),
    )
    assert restarted.get_receipt(command.activation_id, command.command_digest).stage == "RECEIVED"
    activated = restarted.activate(command)
    assert activated.stage == "ACTIVATED"
    assert restarted.status()["active_epoch"] == policy1.epoch
    assert restarted.activate(command) == activated


def test_install_is_idempotent_and_changed_payload_for_activation_is_rejected(tmp_path):
    store, command, _, policy1, _, _ = setup_provider(tmp_path)
    first = store.install(command)
    second = store.install(command)
    assert first == second
    assert first.stage == "ACTIVATED"
    assert store.status()["active_policy_digest"] == policy1.digest

    changed = replace(command, key_id="different-pinned-key")
    with pytest.raises(PolicyStoreRejected, match="different command digest"):
        store.receive(changed)


def test_stale_predecessor_and_wrong_provider_are_rejected(tmp_path):
    store, command, _, _, _, _ = setup_provider(tmp_path)
    wrong_provider = replace(command, provider_id="b")
    with pytest.raises(PolicyStoreRejected, match="different provider"):
        store.receive(wrong_provider)

    store.install(command)
    stale = replace(command, activation_id="activation-stale")
    with pytest.raises(PolicyStoreRejected, match="predecessor"):
        store.receive(stale)


def test_http_adapter_installs_and_polls_signed_receipt_with_auth(tmp_path):
    store, command, _, _, _, _ = setup_provider(tmp_path)
    app = ProviderPolicyWSGIApp(
        store,
        authorize=lambda environ: environ.get("HTTP_AUTHORIZATION") == "Bearer test-token",
    )
    server = make_server("127.0.0.1", 0, app)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        adapter = HTTPProviderPolicyAdapter(
            f"http://127.0.0.1:{server.server_port}",
            timeout=2.0,
            headers={"Authorization": "Bearer test-token"},
        )
        receipt = adapter.install_policy(command)
        assert receipt.stage == "ACTIVATED"
        polled = adapter.get_policy_receipt(command)
        assert polled == receipt
    finally:
        server.shutdown()
        thread.join(timeout=2.0)
        server.server_close()


def test_http_adapter_reconciles_received_stage_after_interrupted_activation(tmp_path):
    store, command, _, _, _, _ = setup_provider(tmp_path)
    received = store.receive(command)
    app = ProviderPolicyWSGIApp(store)
    server = make_server("127.0.0.1", 0, app)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        adapter = HTTPProviderPolicyAdapter(
            f"http://127.0.0.1:{server.server_port}", timeout=2.0
        )
        assert adapter.get_policy_receipt(command) == received
        activated = adapter.install_policy(command)
        assert activated.stage == "ACTIVATED"
        assert adapter.get_policy_receipt(command) == activated
    finally:
        server.shutdown()
        thread.join(timeout=2.0)
        server.server_close()


def test_provider_database_policy_tampering_is_detected(tmp_path):
    store, _, _, _, _, _ = setup_provider(tmp_path)
    database = tmp_path / "provider-a.sqlite"
    with sqlite3.connect(database) as connection:
        connection.execute(
            "UPDATE provider_state SET policy_digest = ? WHERE singleton = 1",
            ("0" * 64,),
        )
    with pytest.raises(PolicyStoreRejected, match="digest"):
        store.status()


def test_http_reference_endpoint_requires_auth_when_configured(tmp_path):
    store, command, _, _, _, _ = setup_provider(tmp_path)
    app = ProviderPolicyWSGIApp(
        store, authorize=lambda environ: environ.get("HTTP_AUTHORIZATION") == "Bearer required"
    )
    server = make_server("127.0.0.1", 0, app)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        adapter = HTTPProviderPolicyAdapter(
            f"http://127.0.0.1:{server.server_port}", timeout=2.0
        )
        with pytest.raises(HTTPError) as error:
            adapter.install_policy(command)
        assert error.value.code == 401
        assert store.status()["active_epoch"] == 0
    finally:
        server.shutdown()
        thread.join(timeout=2.0)
        server.server_close()



def test_invalid_dual_quorum_proof_is_rejected_before_receipt(tmp_path):
    store, command, policy0, policy1, old, new = setup_provider(tmp_path)
    partial = create_policy_transition(
        policy0, policy1, old_signers={"a": old["a"]}, new_signers={"a": new["a"]}
    )
    invalid = replace(command, transition=partial.to_dict())
    with pytest.raises(PolicyStoreRejected):
        store.receive(invalid)
    assert store.status()["active_epoch"] == 0
    assert store.get_receipt(command.activation_id, invalid.command_digest) is None


def test_lost_http_response_after_commit_is_reconciled_by_same_command(tmp_path):
    store, command, _, policy1, _, _ = setup_provider(tmp_path)
    app = ProviderPolicyWSGIApp(store)
    server = make_server("127.0.0.1", 0, app)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    def lose_response_after_provider_commit(request, timeout):
        with urlopen(request, timeout=timeout) as response:
            response.read()
        raise URLError("simulated response loss after provider commit")

    try:
        interrupted = HTTPProviderPolicyAdapter(
            f"http://127.0.0.1:{server.server_port}",
            timeout=2.0,
            opener=lose_response_after_provider_commit,
        )
        with pytest.raises(URLError):
            interrupted.install_policy(command)
        assert store.status()["active_epoch"] == policy1.epoch

        recovered = HTTPProviderPolicyAdapter(
            f"http://127.0.0.1:{server.server_port}", timeout=2.0
        )
        receipt = recovered.get_policy_receipt(command)
        assert receipt is not None and receipt.stage == "ACTIVATED"
        assert recovered.install_policy(command) == receipt
    finally:
        server.shutdown()
        thread.join(timeout=2.0)
        server.server_close()


def test_unavailable_http_provider_remains_an_error(tmp_path):
    _, command, _, _, _, _ = setup_provider(tmp_path)

    def unavailable(request, timeout):
        raise URLError("provider unavailable")

    adapter = HTTPProviderPolicyAdapter(
        "http://127.0.0.1:1", timeout=0.2, opener=unavailable
    )
    with pytest.raises(URLError, match="provider unavailable"):
        adapter.install_policy(command)



def test_provider_receipt_database_tampering_is_detected(tmp_path):
    store, command, _, _, _, _ = setup_provider(tmp_path)
    store.receive(command)
    database = tmp_path / "provider-a.sqlite"
    with sqlite3.connect(database) as connection:
        row = connection.execute(
            "SELECT receipt_json FROM provider_commands WHERE activation_id = ?",
            (command.activation_id,),
        ).fetchone()
        receipt = json.loads(row[0])
        receipt["signature"] = "tampered-signature"
        connection.execute(
            "UPDATE provider_commands SET receipt_json = ? WHERE activation_id = ?",
            (json.dumps(receipt, separators=(",", ":")), command.activation_id),
        )
    with pytest.raises(PolicyStoreRejected):
        store.get_receipt(command.activation_id, command.command_digest)



def test_provider_receipt_history_survives_policy_key_rotation(tmp_path):
    store, command1, policy0, policy1, old, new = setup_provider(tmp_path)
    store.install(command1)

    next_signers = {name: Ed25519Signer.generate() for name in ("a", "b", "c")}
    policy2 = WitnessPolicy.create(
        epoch=2,
        providers={name: signer.key_id for name, signer in next_signers.items()},
        threshold=2,
        predecessor_digest=policy1.digest,
    )
    transition2 = create_policy_transition(
        policy1, policy2, old_signers=new, new_signers=next_signers
    )
    command2 = ProviderPolicyCommand(
        activation_id="activation-cal018-002",
        epoch=policy2.epoch,
        policy_digest=policy2.digest,
        predecessor_digest=policy1.digest,
        provider_id="a",
        key_id=next_signers["a"].key_id,
        policy_payload=policy2.payload(),
        transition=transition2.to_dict(),
    )

    restarted = ProviderPolicyStateStore(
        tmp_path / "provider-a.sqlite",
        provider_id="a",
        signer=next_signers["a"],
        trusted_old_keys=pins(new),
        trusted_new_keys=pins(next_signers),
        trusted_provider_keys_by_digest={
            policy0.digest: pins(old),
            policy1.digest: pins(new),
            policy2.digest: pins(next_signers),
        },
    )
    receipt2 = restarted.install(command2)
    assert receipt2.stage == "ACTIVATED"
    assert restarted.status()["active_epoch"] == 2
    assert restarted.get_receipt(command1.activation_id, command1.command_digest).stage == "ACTIVATED"


@pytest.mark.parametrize("timeout", [0.0, -1.0, float("nan"), float("inf"), float("-inf")])
def test_provider_state_store_rejects_non_finite_or_non_positive_timeout(tmp_path, timeout):
    with pytest.raises(ValueError, match="finite positive"):
        ProviderPolicyStateStore(
            tmp_path / "provider.sqlite",
            provider_id="a",
            signer=Ed25519Signer.generate(),
            trusted_old_keys={},
            trusted_new_keys={},
            timeout=timeout,
        )


@pytest.mark.parametrize("timeout", [0.0, -1.0, float("nan"), float("inf"), float("-inf")])
def test_http_provider_adapter_rejects_non_finite_or_non_positive_timeout(timeout):
    with pytest.raises(ValueError, match="finite positive"):
        HTTPProviderPolicyAdapter("https://provider.example", timeout=timeout)
