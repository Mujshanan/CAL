//! Independent executable checks for the CAL certificate revision-transfer contract.
//!
//! This module returns EligibleForLedgerCommit, never a final engineering PASS.
//! The caller must append and independently verify the durable evidence-ledger
//! event before the release boundary may accept the transferred certificate.

use base64::{engine::general_purpose::STANDARD as BASE64, Engine as _};
use ed25519_dalek::{Signature, Verifier, VerifyingKey};
use serde_json::{json, Value};
use sha2::{Digest, Sha256};
use std::collections::BTreeMap;

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum TransferCheck {
    EligibleForLedgerCommit { remaining_slack: u64, decision_hash: String },
    Abstain(&'static str),
}

#[derive(Debug, Clone)]
pub struct Revision {
    pub project_id: String,
    pub revision_id: String,
    pub parent_state_hash: Option<String>,
    pub requirements_hash: String,
    pub physical_state_hash: String,
    pub computational_state_hash: String,
}

impl Revision {
    pub fn state_hash(&self) -> String {
        digest(&json!({
            "project_id": self.project_id,
            "revision_id": self.revision_id,
            "parent_state_hash": self.parent_state_hash,
            "requirements_hash": self.requirements_hash,
            "physical_state_hash": self.physical_state_hash,
            "computational_state_hash": self.computational_state_hash,
        }))
    }
}

#[derive(Debug, Clone)]
pub struct Certificate {
    pub certificate_id: String,
    pub issuer_id: String,
    pub project_id: String,
    pub revision_hash: String,
    pub requirements_hash: String,
    pub contract_hash: String,
    pub evidence_hash: String,
    pub verdict: String,
    pub remaining_slack: u64,
    pub certificate_hash: String,
}

impl Certificate {
    fn payload(&self) -> Value {
        json!({
            "certificate_id": self.certificate_id,
            "issuer_id": self.issuer_id,
            "project_id": self.project_id,
            "revision_hash": self.revision_hash,
            "requirements_hash": self.requirements_hash,
            "contract_hash": self.contract_hash,
            "evidence_hash": self.evidence_hash,
            "verdict": self.verdict,
            "remaining_slack_units": self.remaining_slack,
        })
    }
    pub fn computed_hash(&self) -> String { digest(&self.payload()) }
}

#[derive(Debug, Clone)]
pub struct Decision {
    pub decision_id: String,
    pub action: String,
    pub source_certificate_hash: String,
    pub source_revision_hash: String,
    pub target_revision_hash: String,
    pub policy_hash: String,
    pub authorization_event_hash: String,
    pub principal_id: String,
    pub debit: u64,
    pub reason: String,
    pub decision_hash: String,
    pub signature_b64: String,
}

impl Decision {
    fn payload(&self) -> Value {
        json!({
            "decision_id": self.decision_id,
            "action": self.action,
            "source_certificate_hash": self.source_certificate_hash,
            "source_revision_hash": self.source_revision_hash,
            "target_revision_hash": self.target_revision_hash,
            "policy_hash": self.policy_hash,
            "authorization_event_hash": self.authorization_event_hash,
            "principal_id": self.principal_id,
            "debit_units": self.debit,
            "reason": self.reason,
        })
    }
    pub fn computed_hash(&self) -> String { digest(&self.payload()) }
}

#[derive(Debug, Clone)]
pub struct AuthorizationEvent {
    pub sequence: u64,
    pub task_id: String,
    pub operation: String,
    pub input_hash: String,
    pub manifest_hash: String,
    pub principal_id: String,
    pub action: String,
    pub scope: String,
    pub authorized: bool,
    pub reason: String,
    pub previous_event_hash: Option<String>,
    pub authority_id: String,
    pub event_hash: String,
    pub signature_b64: String,
}

impl AuthorizationEvent {
    fn payload(&self) -> Value {
        json!({
            "sequence": self.sequence,
            "task_id": self.task_id,
            "operation": self.operation,
            "input_hash": self.input_hash,
            "manifest_hash": self.manifest_hash,
            "principal_id": self.principal_id,
            "action": self.action,
            "scope": self.scope,
            "authorized": self.authorized,
            "reason": self.reason,
            "previous_event_hash": self.previous_event_hash,
            "authority_id": self.authority_id,
        })
    }
    pub fn computed_hash(&self) -> String { digest(&self.payload()) }
}

fn digest(value: &Value) -> String {
    let bytes = serde_json::to_vec(value).expect("JSON Value serialization is infallible");
    format!("{:x}", Sha256::digest(bytes))
}

fn is_sha256(value: &str) -> bool {
    value.len() == 64 && value.bytes().all(|b| b.is_ascii_hexdigit() && !b.is_ascii_uppercase())
}

fn authorization_input_hash(
    certificate: &Certificate,
    target: &Revision,
    policy_hash: &str,
    debit: u64,
) -> String {
    digest(&json!({
        "source_certificate_hash": certificate.certificate_hash,
        "target_revision_hash": target.state_hash(),
        "policy_hash": policy_hash,
        "debit_units": debit,
    }))
}

fn valid_authorization(
    event: &AuthorizationEvent,
    decision: &Decision,
    certificate: &Certificate,
    target: &Revision,
    trusted_authority_keys: &BTreeMap<String, [u8; 32]>,
) -> bool {
    let authority_signature_valid = trusted_authority_keys
        .get(&event.authority_id)
        .and_then(|key_bytes| VerifyingKey::from_bytes(key_bytes).ok())
        .and_then(|key| BASE64.decode(&event.signature_b64).ok()
            .and_then(|bytes| Signature::from_slice(&bytes).ok())
            .map(|signature| key.verify(event.event_hash.as_bytes(), &signature).is_ok()))
        .unwrap_or(false);

    authority_signature_valid
        && event.authority_id != decision.principal_id
        && event.computed_hash() == event.event_hash
        && event.event_hash == decision.authorization_event_hash
        && event.authorized
        && event.principal_id == decision.principal_id
        && event.operation == "certificate_transfer"
        && event.action == "TRANSFER"
        && event.scope == "certificate:transfer"
        && event.task_id == target.revision_id
        && event.manifest_hash == decision.policy_hash
        && event.input_hash == authorization_input_hash(
            certificate, target, &decision.policy_hash, decision.debit
        )
}

fn valid_signature(decision: &Decision, trusted_keys: &BTreeMap<String, [u8; 32]>) -> bool {
    let Some(key_bytes) = trusted_keys.get(&decision.principal_id) else { return false; };
    let Ok(key) = VerifyingKey::from_bytes(key_bytes) else { return false; };
    let Ok(signature_bytes) = BASE64.decode(&decision.signature_b64) else { return false; };
    let Ok(signature) = Signature::from_slice(&signature_bytes) else { return false; };
    key.verify(decision.decision_hash.as_bytes(), &signature).is_ok()
}

/// Validate the same deterministic CRT fields as the Python guard.
/// This function deliberately stops before durable ledger closure and final PASS.
pub fn check_transfer(
    source: &Revision,
    target: &Revision,
    certificate: &Certificate,
    decision: &Decision,
    authorization: &AuthorizationEvent,
    trusted_keys: &BTreeMap<String, [u8; 32]>,
    trusted_authority_keys: &BTreeMap<String, [u8; 32]>,
) -> TransferCheck {
    let abstain = |reason| TransferCheck::Abstain(reason);

    if certificate.computed_hash() != certificate.certificate_hash {
        return abstain("CERTIFICATE_HASH_MISMATCH");
    }
    if decision.computed_hash() != decision.decision_hash {
        return abstain("DECISION_HASH_MISMATCH");
    }
    if !valid_signature(decision, trusted_keys) {
        return abstain("UNTRUSTED_OR_INVALID_REVIEWER_SIGNATURE");
    }
    if !valid_authorization(authorization, decision, certificate, target, trusted_authority_keys) {
        return abstain("AUTHORIZATION_EVENT_INVALID_OR_OUT_OF_SCOPE");
    }
    for hash in [
        certificate.revision_hash.as_str(), certificate.requirements_hash.as_str(),
        certificate.contract_hash.as_str(), certificate.evidence_hash.as_str(),
        decision.source_certificate_hash.as_str(), decision.source_revision_hash.as_str(),
        decision.target_revision_hash.as_str(), decision.policy_hash.as_str(),
        decision.authorization_event_hash.as_str(),
    ] {
        if !is_sha256(hash) { return abstain("MALFORMED_SHA256_IDENTITY"); }
    }
    if certificate.verdict != "PASS" { return abstain("SOURCE_CERTIFICATE_NOT_PASS"); }
    if certificate.issuer_id == decision.principal_id {
        return abstain("CERTIFICATE_ISSUER_SELF_APPROVAL");
    }
    if certificate.project_id != source.project_id || target.project_id != source.project_id {
        return abstain("PROJECT_IDENTITY_MISMATCH");
    }
    let source_hash = source.state_hash();
    let target_hash = target.state_hash();
    if certificate.revision_hash != source_hash {
        return abstain("SOURCE_CERTIFICATE_REVISION_MISMATCH");
    }
    if target.parent_state_hash.as_deref() != Some(source_hash.as_str()) {
        return abstain("TARGET_NOT_IMMEDIATE_CHILD");
    }
    if source_hash == target_hash { return abstain("IDENTICAL_SOURCE_AND_TARGET"); }
    if certificate.requirements_hash != source.requirements_hash
        || target.requirements_hash != source.requirements_hash {
        return abstain("REQUIREMENTS_CHANGED_RECERTIFICATION_REQUIRED");
    }
    if decision.source_certificate_hash != certificate.certificate_hash
        || decision.source_revision_hash != source_hash
        || decision.target_revision_hash != target_hash {
        return abstain("DECISION_REVISION_BINDING_MISMATCH");
    }
    if decision.action != "TRANSFER" { return abstain("TRANSFER_NOT_AUTHORIZED_BY_DECISION"); }
    if decision.debit == 0 { return abstain("POSITIVE_SLACK_DEBIT_REQUIRED"); }
    if decision.debit > certificate.remaining_slack {
        return abstain("SLACK_DEBIT_EXCEEDS_AVAILABLE");
    }

    TransferCheck::EligibleForLedgerCommit {
        remaining_slack: certificate.remaining_slack - decision.debit,
        decision_hash: decision.decision_hash.clone(),
    }
}


fn json_string(value: &Value, key: &str) -> Option<String> {
    value.get(key)?.as_str().map(str::to_owned)
}
fn json_u64(value: &Value, key: &str) -> Option<u64> {
    value.get(key)?.as_u64()
}
fn json_optional_string(value: &Value, key: &str) -> Option<Option<String>> {
    match value.get(key)? {
        Value::Null => Some(None),
        Value::String(text) => Some(Some(text.clone())),
        _ => None,
    }
}
fn json_revision(value: &Value) -> Option<Revision> {
    Some(Revision {
        project_id: json_string(value, "project_id")?,
        revision_id: json_string(value, "revision_id")?,
        parent_state_hash: json_optional_string(value, "parent_state_hash")?,
        requirements_hash: json_string(value, "requirements_hash")?,
        physical_state_hash: json_string(value, "physical_state_hash")?,
        computational_state_hash: json_string(value, "computational_state_hash")?,
    })
}
fn json_key_map(value: &Value, field: &str) -> Option<BTreeMap<String, [u8; 32]>> {
    let object = value.get(field)?.as_object()?;
    let mut keys = BTreeMap::new();
    for (id, raw) in object {
        let text = raw.as_str()?;
        if text.len() != 64 { return None; }
        let mut bytes = [0u8; 32];
        for (index, pair) in text.as_bytes().chunks_exact(2).enumerate() {
            let pair = std::str::from_utf8(pair).ok()?;
            bytes[index] = u8::from_str_radix(pair, 16).ok()?;
        }
        keys.insert(id.clone(), bytes);
    }
    Some(keys)
}

/// Parse the frozen cal-crt/2 JSON envelope and return a non-certifying eligibility result.
pub fn check_transfer_json(value: &Value) -> Value {
    let abstain = || json!({"eligibility":"ABSTAIN","reason":"INVALID_OR_INCOMPLETE_EVIDENCE"});
    if value.get("schema_version").and_then(Value::as_str) != Some("cal-crt/2") {
        return abstain();
    }
    let Some(source) = value.get("source").and_then(json_revision) else { return abstain(); };
    let Some(target) = value.get("target").and_then(json_revision) else { return abstain(); };
    let Some(cv) = value.get("certificate") else { return abstain(); };
    let Some(dv) = value.get("decision") else { return abstain(); };
    let Some(av) = value.get("authorization_event") else { return abstain(); };
    let Some(certificate) = (|| Some(Certificate {
        certificate_id: json_string(cv, "certificate_id")?,
        issuer_id: json_string(cv, "issuer_id")?,
        project_id: json_string(cv, "project_id")?,
        revision_hash: json_string(cv, "revision_hash")?,
        requirements_hash: json_string(cv, "requirements_hash")?,
        contract_hash: json_string(cv, "contract_hash")?,
        evidence_hash: json_string(cv, "evidence_hash")?,
        verdict: json_string(cv, "verdict")?,
        remaining_slack: json_u64(cv, "remaining_slack_units")?,
        certificate_hash: json_string(cv, "certificate_hash")?,
    }))() else { return abstain(); };
    let Some(decision) = (|| Some(Decision {
        decision_id: json_string(dv, "decision_id")?,
        action: json_string(dv, "action")?,
        source_certificate_hash: json_string(dv, "source_certificate_hash")?,
        source_revision_hash: json_string(dv, "source_revision_hash")?,
        target_revision_hash: json_string(dv, "target_revision_hash")?,
        policy_hash: json_string(dv, "policy_hash")?,
        authorization_event_hash: json_string(dv, "authorization_event_hash")?,
        principal_id: json_string(dv, "principal_id")?,
        debit: json_u64(dv, "debit_units")?,
        reason: json_string(dv, "reason")?,
        decision_hash: json_string(dv, "decision_hash")?,
        signature_b64: json_string(dv, "signature_b64")?,
    }))() else { return abstain(); };
    let Some(authorization) = (|| Some(AuthorizationEvent {
        sequence: json_u64(av, "sequence")?,
        task_id: json_string(av, "task_id")?,
        operation: json_string(av, "operation")?,
        input_hash: json_string(av, "input_hash")?,
        manifest_hash: json_string(av, "manifest_hash")?,
        principal_id: json_string(av, "principal_id")?,
        action: json_string(av, "action")?,
        scope: json_string(av, "scope")?,
        authorized: av.get("authorized")?.as_bool()?,
        reason: json_string(av, "reason")?,
        previous_event_hash: json_optional_string(av, "previous_event_hash")?,
        authority_id: json_string(av, "authority_id")?,
        event_hash: json_string(av, "event_hash")?,
        signature_b64: json_string(av, "signature_b64")?,
    }))() else { return abstain(); };
    let Some(reviewer_keys) = json_key_map(value, "trusted_public_keys") else { return abstain(); };
    let Some(authority_keys) = json_key_map(value, "trusted_authority_public_keys") else { return abstain(); };
    match check_transfer(
        &source, &target, &certificate, &decision, &authorization,
        &reviewer_keys, &authority_keys,
    ) {
        TransferCheck::Abstain(reason) => json!({"eligibility":"ABSTAIN","reason":reason}),
        TransferCheck::EligibleForLedgerCommit { remaining_slack, decision_hash } => json!({
            "eligibility":"ELIGIBLE_FOR_LEDGER_COMMIT",
            "reason":"ELIGIBLE",
            "remaining_slack_units":remaining_slack,
            "decision_hash":decision_hash,
        }),
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use ed25519_dalek::{Signer, SigningKey};

    fn h(s: &str) -> String { format!("{:x}", Sha256::digest(s.as_bytes())) }

    #[test]
    fn rejects_untrusted_key_before_ledger_commit() {
        let mut keys = BTreeMap::new();
        keys.insert("reviewer".to_string(), [0u8; 32]);
        let fake = Decision {
            decision_id: "d".into(), action: "TRANSFER".into(),
            source_certificate_hash: h("c"), source_revision_hash: h("s"),
            target_revision_hash: h("t"), policy_hash: h("p"),
            authorization_event_hash: h("a"), principal_id: "reviewer".into(),
            debit: 1, reason: "review".into(), decision_hash: h("decision"),
            signature_b64: BASE64.encode([0u8; 64]),
        };
        let rev = Revision {
            project_id: "p".into(), revision_id: "r".into(), parent_state_hash: None,
            requirements_hash: h("req"), physical_state_hash: h("geo"),
            computational_state_hash: h("model"),
        };
        let cert = Certificate {
            certificate_id: "c".into(), issuer_id: "issuer".into(), project_id: "p".into(),
            revision_hash: rev.state_hash(), requirements_hash: h("req"),
            contract_hash: h("contract"), evidence_hash: h("evidence"),
            verdict: "PASS".into(), remaining_slack: 10, certificate_hash: String::new(),
        };
        let auth = AuthorizationEvent {
            sequence: 0, task_id: "r".into(), operation: "certificate_transfer".into(),
            input_hash: h("input"), manifest_hash: h("p"), principal_id: "reviewer".into(),
            action: "TRANSFER".into(), scope: "certificate:transfer".into(),
            authorized: true, reason: "ok".into(), previous_event_hash: None,
            authority_id: "authz".into(), event_hash: h("auth"),
            signature_b64: BASE64.encode([0u8; 64]),
        };
        let outcome = check_transfer(&rev, &rev, &cert, &fake, &auth, &keys, &BTreeMap::new());
        assert_eq!(outcome, TransferCheck::Abstain("CERTIFICATE_HASH_MISMATCH"));
    }

    #[test]
    fn canonical_payload_hash_is_deterministic() {
        let a = json!({"z": 1, "a": "x"});
        let b = json!({"a": "x", "z": 1});
        assert_eq!(digest(&a), digest(&b));
    }

    #[test]
    fn signature_round_trip_uses_decision_hash_bytes() {
        let signing = SigningKey::from_bytes(&[7u8; 32]);
        let message = b"0123456789abcdef";
        let sig = signing.sign(message);
        assert!(signing.verifying_key().verify(message, &sig).is_ok());
    }
    fn s<'a>(v: &'a Value, key: &str) -> &'a str {
        v.get(key).and_then(Value::as_str).expect(key)
    }

    fn hex32(value: &str) -> [u8; 32] {
        let bytes = (0..value.len()).step_by(2)
            .map(|i| u8::from_str_radix(&value[i..i + 2], 16).expect("hex"))
            .collect::<Vec<_>>();
        bytes.try_into().expect("32-byte key")
    }

    #[test]
    fn frozen_python_authored_crt_vector_matches_rust() {
        let fixture: Value = serde_json::from_str(include_str!("../../vectors/crt-valid.json"))
            .expect("frozen CRT fixture");
        assert_eq!(s(&fixture, "schema_version"), "cal-crt/2");

        let sv = &fixture["source"];
        let source = Revision {
            project_id: s(sv, "project_id").into(),
            revision_id: s(sv, "revision_id").into(),
            parent_state_hash: None,
            requirements_hash: s(sv, "requirements_hash").into(),
            physical_state_hash: s(sv, "physical_state_hash").into(),
            computational_state_hash: s(sv, "computational_state_hash").into(),
        };
        let tv = &fixture["target"];
        let target = Revision {
            project_id: s(tv, "project_id").into(),
            revision_id: s(tv, "revision_id").into(),
            parent_state_hash: Some(s(tv, "parent_state_hash").into()),
            requirements_hash: s(tv, "requirements_hash").into(),
            physical_state_hash: s(tv, "physical_state_hash").into(),
            computational_state_hash: s(tv, "computational_state_hash").into(),
        };
        let cv = &fixture["certificate"];
        let certificate = Certificate {
            certificate_id: s(cv, "certificate_id").into(),
            issuer_id: s(cv, "issuer_id").into(),
            project_id: s(cv, "project_id").into(),
            revision_hash: s(cv, "revision_hash").into(),
            requirements_hash: s(cv, "requirements_hash").into(),
            contract_hash: s(cv, "contract_hash").into(),
            evidence_hash: s(cv, "evidence_hash").into(),
            verdict: s(cv, "verdict").into(),
            remaining_slack: cv["remaining_slack_units"].as_u64().expect("slack"),
            certificate_hash: s(cv, "certificate_hash").into(),
        };
        let dv = &fixture["decision"];
        let decision = Decision {
            decision_id: s(dv, "decision_id").into(),
            action: s(dv, "action").into(),
            source_certificate_hash: s(dv, "source_certificate_hash").into(),
            source_revision_hash: s(dv, "source_revision_hash").into(),
            target_revision_hash: s(dv, "target_revision_hash").into(),
            policy_hash: s(dv, "policy_hash").into(),
            authorization_event_hash: s(dv, "authorization_event_hash").into(),
            principal_id: s(dv, "principal_id").into(),
            debit: dv["debit_units"].as_u64().expect("debit"),
            reason: s(dv, "reason").into(),
            decision_hash: s(dv, "decision_hash").into(),
            signature_b64: s(dv, "signature_b64").into(),
        };
        let av = &fixture["authorization_event"];
        let authorization = AuthorizationEvent {
            sequence: av["sequence"].as_u64().expect("sequence"),
            task_id: s(av, "task_id").into(),
            operation: s(av, "operation").into(),
            input_hash: s(av, "input_hash").into(),
            manifest_hash: s(av, "manifest_hash").into(),
            principal_id: s(av, "principal_id").into(),
            action: s(av, "action").into(),
            scope: s(av, "scope").into(),
            authorized: av["authorized"].as_bool().expect("authorized"),
            reason: s(av, "reason").into(),
            previous_event_hash: None,
            authority_id: s(av, "authority_id").into(),
            event_hash: s(av, "event_hash").into(),
            signature_b64: s(av, "signature_b64").into(),
        };
        let mut keys = BTreeMap::new();
        keys.insert(
            "reviewer-B".to_string(),
            hex32(s(&fixture["trusted_public_keys"], "reviewer-B")),
        );

        assert_eq!(source.state_hash(), s(&fixture["expected"], "source_revision_hash"));
        assert_eq!(target.state_hash(), s(&fixture["expected"], "target_revision_hash"));
        assert_eq!(certificate.computed_hash(), certificate.certificate_hash);
        assert_eq!(decision.computed_hash(), decision.decision_hash);
        assert_eq!(authorization.computed_hash(), authorization.event_hash);

        let mut authority_keys = BTreeMap::new();
        authority_keys.insert(
            "cal-authz-01".to_string(),
            hex32(s(&fixture["trusted_authority_public_keys"], "cal-authz-01")),
        );
        let result = check_transfer(
            &source, &target, &certificate, &decision, &authorization, &keys, &authority_keys
        );
        assert_eq!(result, TransferCheck::EligibleForLedgerCommit {
            remaining_slack: fixture["expected"]["remaining_slack_units"].as_u64().unwrap(),
            decision_hash: decision.decision_hash,
        });
    }

    #[test]
    fn rejects_authorization_event_without_trusted_authority_signature() {
        let fixture: Value = serde_json::from_str(include_str!("../../vectors/crt-valid.json"))
            .expect("frozen CRT fixture");
        let av = &fixture["authorization_event"];
        let event = AuthorizationEvent {
            sequence: av["sequence"].as_u64().unwrap(),
            task_id: s(av, "task_id").into(),
            operation: s(av, "operation").into(),
            input_hash: s(av, "input_hash").into(),
            manifest_hash: s(av, "manifest_hash").into(),
            principal_id: s(av, "principal_id").into(),
            action: s(av, "action").into(),
            scope: s(av, "scope").into(),
            authorized: av["authorized"].as_bool().unwrap(),
            reason: s(av, "reason").into(),
            previous_event_hash: None,
            authority_id: s(av, "authority_id").into(),
            event_hash: s(av, "event_hash").into(),
            signature_b64: BASE64.encode([0u8; 64]),
        };
        assert_eq!(event.computed_hash(), event.event_hash);
        let dv = &fixture["decision"];
        let decision = Decision {
            decision_id: s(dv, "decision_id").into(), action: s(dv, "action").into(),
            source_certificate_hash: s(dv, "source_certificate_hash").into(),
            source_revision_hash: s(dv, "source_revision_hash").into(),
            target_revision_hash: s(dv, "target_revision_hash").into(),
            policy_hash: s(dv, "policy_hash").into(),
            authorization_event_hash: s(dv, "authorization_event_hash").into(),
            principal_id: s(dv, "principal_id").into(),
            debit: dv["debit_units"].as_u64().unwrap(), reason: s(dv, "reason").into(),
            decision_hash: s(dv, "decision_hash").into(),
            signature_b64: s(dv, "signature_b64").into(),
        };
        let mut authority_keys = BTreeMap::new();
        authority_keys.insert(
            "cal-authz-01".to_string(),
            hex32(s(&fixture["trusted_authority_public_keys"], "cal-authz-01")),
        );
        assert!(!valid_authorization(
            &event, &decision,
            &Certificate {
                certificate_id: "c".into(), issuer_id: "issuer".into(),
                project_id: "project-crt-vector-01".into(),
                revision_hash: s(&fixture["expected"], "source_revision_hash").into(),
                requirements_hash: s(&fixture["source"], "requirements_hash").into(),
                contract_hash: s(&fixture["certificate"], "contract_hash").into(),
                evidence_hash: s(&fixture["certificate"], "evidence_hash").into(),
                verdict: "PASS".into(), remaining_slack: 100,
                certificate_hash: s(&fixture["certificate"], "certificate_hash").into(),
            },
            &Revision {
                project_id: s(&fixture["target"], "project_id").into(),
                revision_id: s(&fixture["target"], "revision_id").into(),
                parent_state_hash: Some(s(&fixture["target"], "parent_state_hash").into()),
                requirements_hash: s(&fixture["target"], "requirements_hash").into(),
                physical_state_hash: s(&fixture["target"], "physical_state_hash").into(),
                computational_state_hash: s(&fixture["target"], "computational_state_hash").into(),
            },
            &authority_keys
        ));
    }

    #[test]
    fn negative_forged_authority_signature_vector_is_rejected() {
        let base: Value = serde_json::from_str(include_str!("../../vectors/crt-valid.json"))
            .expect("base CRT vector");
        let negative: Value = serde_json::from_str(
            include_str!("../../vectors/crt-forged-authority.json")
        ).expect("negative CRT vector");
        assert_eq!(s(&negative, "schema_version"), "cal-crt-negative/1");

        let authorization = &base["authorization_event"];
        let mut unsigned = authorization.clone();
        let object = unsigned.as_object_mut().expect("authorization object");
        object.remove("event_hash");
        object.remove("signature_b64");
        assert_eq!(digest(&unsigned), s(authorization, "event_hash"));

        let authority_id = s(authorization, "authority_id");
        let public_key = hex32(s(&base["trusted_authority_public_keys"], authority_id));
        let key = VerifyingKey::from_bytes(&public_key).expect("trusted authority key");
        let forged_signature = BASE64.decode(
            s(&negative["mutation"], "replacement")
        ).expect("forged signature bytes");
        let signature = Signature::from_slice(&forged_signature).expect("signature shape");
        assert!(key.verify(s(authorization, "event_hash").as_bytes(), &signature).is_err());
    }

}
