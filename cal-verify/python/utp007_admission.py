"""Deterministic reduced admission-gate evaluator for UTP-007 vectors.

Not a cryptographic verifier, parser, trust registry, or durable nonce store.
It evaluates normalized gate facts supplied by a trusted adapter.
"""
from __future__ import annotations
from typing import Any

def evaluate(x: dict[str, Any]) -> dict[str, str]:
    parse_state = x.get("parse_state")
    if parse_state == "unavailable":
        return {"decision":"ABSTAIN","reason_code":"parse.unavailable"}
    if parse_state == "malformed":
        return {"decision":"REJECT","reason_code":"parse.malformed"}
    if parse_state == "ambiguous":
        return {"decision":"REJECT","reason_code":"parse.ambiguous"}
    if parse_state != "valid":
        return {"decision":"ABSTAIN","reason_code":"parse.state_unknown"}

    for key, reason in (("protocol_match","protocol.mismatch"),("schema_match","schema.mismatch"),
                        ("project_match","revision.project_mismatch"),("revision_match","revision.mismatch"),
                        ("dependency_match","dependency.mismatch"),("claim_allowed","claim.out_of_scope")):
        if x.get(key) is False:
            return {"decision":"REJECT","reason_code":reason}
        if x.get(key) is not True:
            return {"decision":"ABSTAIN","reason_code":reason.replace("mismatch","unknown").replace("out_of_scope","scope_unknown")}

    signer = x.get("signer_status")
    if signer == "revoked":
        return {"decision":"REJECT","reason_code":"signer.revoked"}
    if signer == "untrusted":
        return {"decision":"REJECT","reason_code":"signer.untrusted"}
    if signer != "trusted":
        return {"decision":"ABSTAIN","reason_code":"signer.unavailable"}

    if x.get("canonical_payload_valid") is False:
        return {"decision":"REJECT","reason_code":"payload.noncanonical"}
    if x.get("canonical_payload_valid") is not True:
        return {"decision":"ABSTAIN","reason_code":"payload.unverified"}

    signature_state = x.get("signature_state")
    if signature_state == "unavailable":
        return {"decision":"ABSTAIN","reason_code":"signature.unavailable"}
    if x.get("signature_valid") is False:
        return {"decision":"REJECT","reason_code":"signature.invalid"}
    if signature_state != "valid" or x.get("signature_valid") is not True:
        return {"decision":"ABSTAIN","reason_code":"signature.unverified"}

    nonce = x.get("nonce_state")
    if nonce == "replayed":
        return {"decision":"REJECT","reason_code":"nonce.replayed"}
    if nonce != "fresh":
        return {"decision":"ABSTAIN","reason_code":"nonce.store_unavailable"}

    if x.get("verdict") != "PASS":
        return {"decision":"REJECT","reason_code":"verdict.nonpass"}
    return {"decision":"ACCEPT","reason_code":"ok"}
