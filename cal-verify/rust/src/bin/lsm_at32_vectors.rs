use serde_json::{json, Value};
use std::io::{self, Read};

fn num(v: Option<&Value>) -> Option<f64> {
    let v = v?;
    if v.is_boolean() { return None; }
    v.as_f64().filter(|x| x.is_finite())
}
fn truth(v: Option<&Value>) -> bool { v == Some(&Value::Bool(true)) }
fn result(v: &str, r: &str) -> Value { json!({"verdict":v,"reason":r}) }
fn eval(contract: &str, x: &Value) -> Value {
    match contract {
        "LSM-001-A" => {
            if x.get("dt") != x.get("dt_attested") { return result("FAIL","timestep_mismatch"); }
            let r=x.get("residual"); let t=num(x.get("threshold"));
            if r.is_none() || r == Some(&Value::Null) { return result("ABSTAIN","no_transport_residual"); }
            let Some(rv)=num(r) else { return result("FAIL","invalid_residual_domain"); };
            let Some(tv)=t else { return result("FAIL","invalid_residual_domain"); };
            if rv < 0.0 || tv < 0.0 { return result("FAIL","invalid_residual_domain"); }
            if rv > tv { result("FAIL","transport_residual_above_threshold") } else { result("PASS","ok") }
        },
        "LSM-002-A" => {
            let (Some(f),Some(fs),Some(m))=(num(x.get("f_max")),num(x.get("fs")),num(x.get("margin"))) else { return result("FAIL","invalid_sampling_domain"); };
            if f<=0.0 || fs<=0.0 || m<0.0 { return result("FAIL","invalid_sampling_domain"); }
            if fs <= 2.0*f*(1.0+m) { return result("FAIL","sampling_condition_violated"); }
            if !truth(x.get("filter_evidence")) { return result("ABSTAIN","no_anti_alias_evidence"); }
            match x.get("window").and_then(Value::as_str) {
                Some("hann") | Some("rectangular") => (),
                _ => return result("FAIL","undeclared_or_unsupported_window"),
            }
            let (Some(r),Some(t))=(num(x.get("leakage_ratio")),num(x.get("leakage_threshold"))) else { return result("ABSTAIN","leakage_metric_undefined"); };
            if r<0.0 || t<=0.0 { return result("ABSTAIN","leakage_metric_undefined"); }
            if r<t { result("FAIL","leakage_below_threshold") } else { result("PASS","ok") }
        },
        "LSM-003-A" => {
            if let (Some(mu),Some(lo),Some(hi))=(num(x.get("mu")),num(x.get("mu_min")),num(x.get("mu_max"))) {
                if mu<lo || mu>hi { return result("ABSTAIN","mu_out_of_declared_range"); }
            }
            if truth(x.get("independent_bound_violation")) { return result("FAIL","residual_bound_violated"); }
            if !truth(x.get("grid_declared")) { return result("FAIL","verification_grid_undeclared"); }
            if x.get("est_residual").is_none() || x.get("est_residual")==Some(&Value::Null) { return result("ABSTAIN","no_certified_residual_estimator"); }
            let (Some(r),Some(t))=(num(x.get("est_residual")),num(x.get("threshold"))) else { return result("FAIL","invalid_estimator_domain"); };
            if r<0.0 || t<0.0 { return result("FAIL","invalid_estimator_domain"); }
            if r>t { return result("FAIL","residual_bound_violated"); }
            if x.get("coverage_mode").and_then(Value::as_str)==Some("continuous") && (x.get("coverage_certificate").is_none() || x.get("coverage_certificate")==Some(&Value::Null)) {
                return result("ABSTAIN","continuous_coverage_unproved");
            }
            result("PASS","ok")
        },
        "AT-32-A" => {
            if x.get("store_identity_matches")==Some(&Value::Bool(false)) { return result("FAIL","store.store_identity_mismatch"); }
            if x.get("schema_matches")==Some(&Value::Bool(false)) { return result("FAIL","store.schema_fingerprint_mismatch"); }
            if x.get("topology_matches")==Some(&Value::Bool(false)) { return result("FAIL","store.topology_mismatch"); }
            if x.get("signer_known")==Some(&Value::Bool(false)) { return result("ABSTAIN","signer.unknown_signer"); }
            if x.get("contract_authorized")==Some(&Value::Bool(false)) { return result("FAIL","signer.unauthorized_contract"); }
            if x.get("signature_valid")==Some(&Value::Bool(false)) { return result("FAIL","signer.bad_signature"); }
            match x.get("issued_at_status").and_then(Value::as_str) {
                Some("stale") => return result("FAIL","replay.stale_attestation"),
                Some("future") => return result("FAIL","replay.future_attestation"),
                _ => (),
            }
            if x.get("nonce_store_available")==Some(&Value::Bool(false)) { return result("ABSTAIN","replay.nonce_store_unavailable"); }
            if x.get("nonce_initial").and_then(Value::as_str)==Some("consumed") { return result("FAIL","replay.nonce_already_consumed"); }
            if x.get("mrsc_available")==Some(&Value::Bool(false)) { return result("ABSTAIN","store.mrsc_not_deployed"); }
            result("PASS","ok")
        },
        "CAL-CRT" => {
            match x.get("gate").and_then(Value::as_str) {
                Some("FAIL") => return result("REJECT","gate_fail"),
                Some("PASS") => (),
                _ => return result("HOLD","gate_not_pass"),
            }
            let network = x.get("network_unchanged_at_commit").or_else(|| x.get("network_unchanged"));
            if network==Some(&Value::Bool(false)) { return result("HOLD","network_changed_at_commit"); }
            let score=num(x.get("cal_score")).unwrap_or(0.0);
            let threshold=num(x.get("cal_threshold")).unwrap_or(1.0);
            if score<threshold { return result("HOLD","cal_below_threshold"); }
            result("FREEZE","ok")
        },
        "REUSE" => {
            if x.get("at32_admission").and_then(Value::as_str)!=Some("PASS") { return json!({"action":"RUN_AT32_ADMISSION"}); }
            if x.get("key_cached")==x.get("key_current") { json!({"action":"REUSE_CERTIFICATE_VERDICT"}) }
            else { json!({"action":"CACHE_MISS_FULL_REVERIFY"}) }
        },
        _ => json!({"error":"unsupported_contract"})
    }
}
fn main() {
    let mut input=String::new();
    io::stdin().read_to_string(&mut input).expect("read stdin");
    let v:Value=serde_json::from_str(&input).expect("valid JSON input");
    let contract=v.get("contract").and_then(Value::as_str).unwrap_or("");
    let payload=v.get("input").unwrap_or(&Value::Null);
    println!("{}",eval(contract,payload));
}
