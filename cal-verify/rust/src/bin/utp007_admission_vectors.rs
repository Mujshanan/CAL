use serde_json::{json, Value};
use std::io::{self, Read};

fn out(decision: &str, reason: &str) -> Value {
    json!({"decision":decision,"reason_code":reason})
}

fn evaluate(x: &Value) -> Value {
    let state=x.get("parse_state").and_then(Value::as_str).unwrap_or("");
    match state {
        "unavailable" => return out("ABSTAIN","parse.unavailable"),
        "malformed" => return out("REJECT","parse.malformed"),
        "ambiguous" => return out("REJECT","parse.ambiguous"),
        "valid" => (),
        _ => return out("ABSTAIN","parse.state_unknown"),
    }
    for (key, reason, unknown) in [
        ("protocol_match","protocol.mismatch","protocol.unknown"),
        ("schema_match","schema.mismatch","schema.unknown"),
        ("project_match","revision.project_mismatch","revision.project_unknown"),
        ("revision_match","revision.mismatch","revision.unknown"),
        ("dependency_match","dependency.mismatch","dependency.unknown"),
        ("claim_allowed","claim.out_of_scope","claim.scope_unknown"),
    ] {
        match x.get(key).and_then(Value::as_bool) {
            Some(false) => return out("REJECT",reason),
            Some(true) => (),
            None => return out("ABSTAIN",unknown),
        }
    }
    match x.get("signer_status").and_then(Value::as_str) {
        Some("revoked") => return out("REJECT","signer.revoked"),
        Some("untrusted") => return out("REJECT","signer.untrusted"),
        Some("trusted") => (),
        _ => return out("ABSTAIN","signer.unavailable"),
    }
    match x.get("canonical_payload_valid").and_then(Value::as_bool) {
        Some(false) => return out("REJECT","payload.noncanonical"),
        Some(true) => (),
        None => return out("ABSTAIN","payload.unverified"),
    }
    if x.get("signature_state").and_then(Value::as_str)==Some("unavailable") {
        return out("ABSTAIN","signature.unavailable");
    }
    match x.get("signature_valid").and_then(Value::as_bool) {
        Some(false) => return out("REJECT","signature.invalid"),
        Some(true) if x.get("signature_state").and_then(Value::as_str)==Some("valid") => (),
        _ => return out("ABSTAIN","signature.unverified"),
    }
    match x.get("nonce_state").and_then(Value::as_str) {
        Some("replayed") => return out("REJECT","nonce.replayed"),
        Some("fresh") => (),
        _ => return out("ABSTAIN","nonce.store_unavailable"),
    }
    if x.get("verdict").and_then(Value::as_str)!=Some("PASS") {
        return out("REJECT","verdict.nonpass");
    }
    out("ACCEPT","ok")
}

fn main() {
    let mut raw=String::new();
    io::stdin().read_to_string(&mut raw).expect("read stdin");
    let request:Value=serde_json::from_str(&raw).expect("valid JSON request");
    println!("{}",evaluate(request.get("input").unwrap_or(&Value::Null)));
}
