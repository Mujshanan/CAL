mod crt;
mod crt_state;
#[cfg(test)] mod crt_conformance;

use serde_json::{json, Value};
use sha2::{Digest, Sha256};
use std::collections::BTreeMap;
use std::io::{self, Read};

const SCHEMA_VERSION: &str = "cal-verify/1";

#[derive(Debug)]
struct Csr {
    n: usize,
    indptr: Vec<usize>,
    indices: Vec<usize>,
    data: Vec<f64>,
}

fn number(v: &Value) -> Option<f64> {
    if v.is_boolean() { None } else { v.as_f64().filter(|x| x.is_finite()) }
}
fn nonempty(v: &Value) -> bool { v.as_str().map(|s| !s.trim().is_empty()).unwrap_or(false) }
fn exact_keys(v: &Value, required: &[&str], allowed: &[&str]) -> bool {
    let Some(obj) = v.as_object() else { return false; };
    required.iter().all(|k| obj.contains_key(*k)) && obj.keys().all(|k| allowed.contains(&k.as_str()))
}
fn result(verdict: &str, reason: &str, evidence: Value) -> Value {
    json!({"verdict": verdict, "reason": reason, "evidence": evidence})
}
fn abstain() -> Value { result("ABSTAIN", "INVALID_OR_INCOMPLETE_EVIDENCE", json!({})) }
fn parse_csr(v: &Value) -> Option<Csr> {
    if !exact_keys(v, &["n", "indptr", "indices", "data"], &["n", "indptr", "indices", "data"]) { return None; }
    let n = v.get("n")?.as_u64()? as usize;
    if n == 0 { return None; }
    let indptr_v = v.get("indptr")?.as_array()?;
    let indices_v = v.get("indices")?.as_array()?;
    let data_v = v.get("data")?.as_array()?;
    let indptr: Vec<usize> = indptr_v.iter().map(|x| x.as_u64().map(|y| y as usize)).collect::<Option<_>>()?;
    let indices: Vec<usize> = indices_v.iter().map(|x| x.as_u64().map(|y| y as usize)).collect::<Option<_>>()?;
    let data: Vec<f64> = data_v.iter().map(|x| number(x)).collect::<Option<_>>()?;
    if indptr.len() != n + 1 || indptr.first() != Some(&0) || indptr.last() != Some(&indices.len()) || indices.len() != data.len() { return None; }
    if indptr.windows(2).any(|w| w[0] > w[1]) { return None; }
    for row in 0..n {
        let cols = &indices[indptr[row]..indptr[row + 1]];
        if cols.iter().any(|c| *c >= n) || cols.windows(2).any(|w| w[0] >= w[1]) { return None; }
    }
    Some(Csr { n, indptr, indices, data })
}
fn put_u64(buf: &mut Vec<u8>, x: u64) { buf.extend_from_slice(&x.to_le_bytes()); }
fn put_f64(buf: &mut Vec<u8>, x: f64) { buf.extend_from_slice(&x.to_le_bytes()); }
fn matrix_bytes(m: &Csr) -> Vec<u8> {
    let mut b = b"cal-verify-matrix-v1\0".to_vec();
    put_u64(&mut b, m.n as u64); put_u64(&mut b, m.data.len() as u64);
    for x in &m.indptr { put_u64(&mut b, *x as u64); }
    for x in &m.indices { put_u64(&mut b, *x as u64); }
    for x in &m.data { put_f64(&mut b, *x); }
    b
}
fn hex_digest(bytes: &[u8]) -> String { format!("{:x}", Sha256::digest(bytes)) }
fn matrix_digest(m: &Csr) -> String { hex_digest(&matrix_bytes(m)) }
fn input_digest(case: &Value, m: &Csr, rhs: &[f64], u: &[f64], tol: f64, sym: f64, slack: f64) -> Option<String> {
    let log = case.get("refinement_log")?.as_array()?;
    let mut b = b"cal-verify-input-v1\0".to_vec();
    b.extend_from_slice(&matrix_bytes(m));
    put_u64(&mut b, rhs.len() as u64);
    for x in rhs.iter().chain(u.iter()) { put_f64(&mut b, *x); }
    put_f64(&mut b, tol); put_f64(&mut b, sym); put_f64(&mut b, slack);
    put_u64(&mut b, log.len() as u64);
    for item in log {
        let it = item.get("iteration")?.as_u64()?;
        let rv = number(item.get("residual_inf")?)?;
        put_u64(&mut b, it); put_f64(&mut b, rv);
    }
    Some(hex_digest(&b))
}
fn verify(case: &Value) -> Value {
    if !exact_keys(case, &["schema_version", "matrix", "rhs", "solution", "policy", "conditioning_certificate", "refinement_log", "provenance"], &["schema_version", "matrix", "rhs", "solution", "policy", "conditioning_certificate", "refinement_log", "provenance"]) { return abstain(); }
    if case.get("schema_version").and_then(Value::as_str) != Some(SCHEMA_VERSION) { return abstain(); }
    let Some(m) = case.get("matrix").and_then(parse_csr) else { return abstain(); };
    let Some(rhs_v) = case.get("rhs").and_then(Value::as_array) else { return abstain(); };
    let Some(u_v) = case.get("solution").and_then(Value::as_array) else { return abstain(); };
    let rhs_opt: Option<Vec<f64>> = rhs_v.iter().map(number).collect();
    let Some(rhs) = rhs_opt else { return abstain(); };
    let u_opt: Option<Vec<f64>> = u_v.iter().map(number).collect();
    let Some(u) = u_opt else { return abstain(); };
    if rhs.len() != m.n || u.len() != m.n { return abstain(); }
    let Some(policy) = case.get("policy") else { return abstain(); };
    if !exact_keys(policy, &["max_backward_error"], &["max_backward_error", "symmetry_tolerance", "refinement_monotonic_slack"]) { return abstain(); }
    let Some(tol) = policy.get("max_backward_error").and_then(number) else { return abstain(); };
    let sym = match policy.get("symmetry_tolerance") { Some(v) => match number(v) { Some(x) => x, None => return abstain() }, None => 1e-12 };
    let slack = match policy.get("refinement_monotonic_slack") { Some(v) => match number(v) { Some(x) => x, None => return abstain() }, None => 1e-12 };
    if !(0.0..=1.0).contains(&tol) || !(0.0..=1.0).contains(&sym) || !(0.0..=1.0).contains(&slack) { return abstain(); }

    let mut rows: Vec<BTreeMap<usize, f64>> = vec![BTreeMap::new(); m.n];
    for i in 0..m.n { for k in m.indptr[i]..m.indptr[i+1] { rows[i].insert(m.indices[k], m.data[k]); } }
    for i in 0..m.n { for (j, value) in &rows[i] {
        let mirror = rows[*j].get(&i).copied().unwrap_or(0.0);
        if (value - mirror).abs() > sym { return result("FAIL", "MATRIX_NOT_SYMMETRIC", json!({})); }
    }}
    let mut lower = f64::INFINITY; let mut upper = f64::NEG_INFINITY; let mut norm_k: f64 = 0.0;
    for i in 0..m.n {
        let diag = rows[i].get(&i).copied().unwrap_or(0.0);
        let off: f64 = rows[i].iter().filter(|(j,_)| **j != i).map(|(_,v)| v.abs()).sum();
        lower = lower.min(diag - off); upper = upper.max(diag + off); norm_k = norm_k.max(diag.abs() + off);
    }
    if !(lower > 0.0 && upper.is_finite()) { return result("ABSTAIN", "NO_SUPPORTED_GERSHGORIN_SPD_CERTIFICATE", json!({})); }
    let Some(cert) = case.get("conditioning_certificate") else { return abstain(); };
    if !exact_keys(cert, &["kind", "matrix_sha256", "lambda_min_lower_bound", "lambda_max_upper_bound", "condition_number_upper_bound"], &["kind", "matrix_sha256", "lambda_min_lower_bound", "lambda_max_upper_bound", "condition_number_upper_bound"]) { return abstain(); }
    if cert.get("kind").and_then(Value::as_str) != Some("gershgorin-spd-v1") { return abstain(); }
    let md = matrix_digest(&m);
    if cert.get("matrix_sha256").and_then(Value::as_str) != Some(md.as_str()) { return result("FAIL", "CONDITION_CERTIFICATE_MATRIX_MISMATCH", json!({})); }
    let Some(cert_lower) = cert.get("lambda_min_lower_bound").and_then(number) else { return abstain(); };
    let Some(cert_upper) = cert.get("lambda_max_upper_bound").and_then(number) else { return abstain(); };
    let Some(cert_cond) = cert.get("condition_number_upper_bound").and_then(number) else { return abstain(); };
    let rounding = 1e-12 * 1.0_f64.max(lower.abs()).max(upper.abs());
    let computed_cond = upper / lower;
    if cert_lower <= 0.0 || cert_lower > lower + rounding || cert_upper < upper - rounding { return result("FAIL", "CONDITION_CERTIFICATE_NOT_CONSERVATIVE", json!({})); }
    if cert_cond < cert_upper / cert_lower - 1e-12 { return result("FAIL", "CONDITION_NUMBER_BOUND_INVALID", json!({})); }

    let mut residual_inf: f64 = 0.0;
    for i in 0..m.n {
        let ku: f64 = rows[i].iter().map(|(j,v)| v * u[*j]).sum();
        residual_inf = residual_inf.max((ku - rhs[i]).abs());
    }
    let rhs_inf = rhs.iter().fold(0.0_f64, |a,x| a.max(x.abs()));
    let u_inf = u.iter().fold(0.0_f64, |a,x| a.max(x.abs()));
    let denom = norm_k * u_inf + rhs_inf;
    if !(residual_inf.is_finite() && rhs_inf.is_finite() && u_inf.is_finite() && norm_k.is_finite() && denom.is_finite()) { return result("ABSTAIN", "NONFINITE_COMPUTED_QUANTITY", json!({})); }
    let backward = if denom > 0.0 { residual_inf / denom } else if residual_inf == 0.0 { 0.0 } else { f64::INFINITY };
    if !backward.is_finite() { return result("ABSTAIN", "NONFINITE_COMPUTED_QUANTITY", json!({})); }
    if backward > tol { return result("FAIL", "BACKWARD_ERROR_EXCEEDS_POLICY", json!({"residual_inf":residual_inf,"backward_error":backward,"condition_number_upper_bound":cert_cond})); }

    let Some(log) = case.get("refinement_log").and_then(Value::as_array) else { return abstain(); };
    if log.is_empty() { return abstain(); }
    let mut previous = f64::INFINITY; let mut last = 0.0;
    for (expected, record) in log.iter().enumerate() {
        if !exact_keys(record, &["iteration", "residual_inf"], &["iteration", "residual_inf"]) { return abstain(); }
        if record.get("iteration").and_then(Value::as_u64) != Some(expected as u64) { return abstain(); }
        let Some(current) = record.get("residual_inf").and_then(number) else { return abstain(); };
        if current < 0.0 { return abstain(); }
        if current > previous * (1.0 + slack) + 1e-30 { return result("FAIL", "REFINEMENT_RESIDUAL_INCREASED", json!({})); }
        previous = current; last = current;
    }
    if (last - residual_inf).abs() > 1e-14_f64.max(residual_inf * 1e-8) { return result("FAIL", "REFINEMENT_FINAL_RESIDUAL_MISMATCH", json!({"computed_residual_inf":residual_inf,"logged_residual_inf":last})); }

    let Some(prov) = case.get("provenance") else { return abstain(); };
    if !exact_keys(prov, &["solver_id", "solver_version", "run_id", "source_revision", "input_sha256"], &["solver_id", "solver_version", "run_id", "source_revision", "input_sha256"]) { return abstain(); }
    for key in ["solver_id", "solver_version", "run_id", "source_revision"] { if !prov.get(key).map(nonempty).unwrap_or(false) { return abstain(); } }
    let Some(expected_digest) = input_digest(case, &m, &rhs, &u, tol, sym, slack) else { return abstain(); };
    if prov.get("input_sha256").and_then(Value::as_str) != Some(expected_digest.as_str()) { return result("FAIL", "PROVENANCE_INPUT_DIGEST_MISMATCH", json!({})); }
    result("PASS", "ALL_CHECKS_PASSED", json!({
        "matrix_sha256":md,"input_sha256":expected_digest,"residual_inf":residual_inf,
        "backward_error":backward,"gershgorin_lambda_min_lower":lower,
        "gershgorin_lambda_max_upper":upper,"computed_condition_number_upper_bound":computed_cond,
        "declared_condition_number_upper_bound":cert_cond
    }))
}

fn main() {
    let mut input = String::new();
    if io::stdin().read_to_string(&mut input).is_err() { println!("{}", json!({"verdict":"ABSTAIN","reason":"INVALID_OR_INCOMPLETE_EVIDENCE","evidence":{}})); return; }
    let output = match serde_json::from_str::<Value>(&input) {
        Ok(v) if v.get("schema_version").and_then(Value::as_str) == Some("cal-crt/2") => {
            crt::check_transfer_json(&v)
        }
        Ok(v) => verify(&v),
        Err(_) => abstain(),
    };
    println!("{}", output);
}
