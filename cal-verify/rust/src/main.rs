use serde_json::{json, Value};
use sha2::{Digest, Sha256};
use std::collections::BTreeMap;
use std::io::{self, Read};

pub mod binary64_outward;

const SCHEMA_VERSION: &str = "cal-verify/1";

#[derive(Clone, Debug)]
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
fn is_exactly_symmetric(rows: &[BTreeMap<usize, f64>]) -> bool {
    rows.iter().enumerate().all(|(i, row)| {
        row.iter().all(|(j, value)| *value == rows[*j].get(&i).copied().unwrap_or(0.0))
    })
}
fn result(verdict: &str, reason: &str, evidence: Value) -> Value {
    json!({"verdict": verdict, "reason": reason, "evidence": evidence})
}
fn abstain() -> Value { result("ABSTAIN", "INVALID_OR_INCOMPLETE_EVIDENCE", json!({})) }
fn parse_csr(v: &Value) -> Option<Csr> {
    if !exact_keys(v, &["n", "indptr", "indices", "data"], &["n", "indptr", "indices", "data"]) { return None; }
    let n = usize::try_from(v.get("n")?.as_u64()?).ok()?;
    if n == 0 { return None; }
    let expected_indptr_len = n.checked_add(1)?;
    let indptr_v = v.get("indptr")?.as_array()?;
    let indices_v = v.get("indices")?.as_array()?;
    let data_v = v.get("data")?.as_array()?;
    let indptr: Vec<usize> = indptr_v.iter()
        .map(|x| usize::try_from(x.as_u64()?).ok())
        .collect::<Option<_>>()?;
    let indices: Vec<usize> = indices_v.iter()
        .map(|x| usize::try_from(x.as_u64()?).ok())
        .collect::<Option<_>>()?;
    let data: Vec<f64> = data_v.iter().map(|x| number(x)).collect::<Option<_>>()?;
    if indptr.len() != expected_indptr_len || indptr.first() != Some(&0) || indptr.last() != Some(&indices.len()) || indices.len() != data.len() { return None; }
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
    if !is_exactly_symmetric(&rows) {
        return result("FAIL", "MATRIX_NOT_SYMMETRIC", json!({}));
    }
    let mut lower = f64::INFINITY; let mut upper = f64::NEG_INFINITY; let mut norm_k: f64 = 0.0;
    for i in 0..m.n {
        let diag = rows[i].get(&i).copied().unwrap_or(0.0);
        let off: f64 = rows[i].iter().filter(|(j,_)| **j != i).map(|(_,v)| v.abs()).sum();
        lower = lower.min(diag - off); upper = upper.max(diag + off); norm_k = norm_k.max(diag.abs() + off);
    }
    if !(lower > 0.0 && upper.is_finite()) { return result("ABSTAIN", "GERSHGORIN_OUTWARD_ENCLOSURE_UNAVAILABLE", json!({})); }
    let Some(cert) = case.get("conditioning_certificate") else { return abstain(); };
    if !exact_keys(cert, &["kind", "matrix_sha256", "lambda_min_lower_bound", "lambda_max_upper_bound", "condition_number_upper_bound"], &["kind", "matrix_sha256", "lambda_min_lower_bound", "lambda_max_upper_bound", "condition_number_upper_bound"]) { return abstain(); }
    if cert.get("kind").and_then(Value::as_str) != Some("gershgorin-spd-v1") { return abstain(); }
    let md = matrix_digest(&m);
    if cert.get("matrix_sha256").and_then(Value::as_str) != Some(md.as_str()) { return result("FAIL", "CONDITION_CERTIFICATE_MATRIX_MISMATCH", json!({})); }
    let Some(cert_lower) = cert.get("lambda_min_lower_bound").and_then(number) else { return abstain(); };
    let Some(cert_upper) = cert.get("lambda_max_upper_bound").and_then(number) else { return abstain(); };
    let Some(cert_cond) = cert.get("condition_number_upper_bound").and_then(number) else { return abstain(); };
    if cert_lower <= 0.0 || cert_lower > lower || cert_upper < upper { return result("ABSTAIN", "NUMERICAL_PREDICATE_NOT_CERTIFIED", json!({})); }
    if cert_cond < cert_upper / cert_lower { return result("ABSTAIN", "NUMERICAL_PREDICATE_NOT_CERTIFIED", json!({})); }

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
    if backward > tol { return result("ABSTAIN", "NUMERICAL_PREDICATE_NOT_CERTIFIED", json!({})); }

    let Some(log) = case.get("refinement_log").and_then(Value::as_array) else { return abstain(); };
    if log.is_empty() { return abstain(); }
    let mut previous = f64::INFINITY; let mut last = 0.0;
    for (expected, record) in log.iter().enumerate() {
        if !exact_keys(record, &["iteration", "residual_inf"], &["iteration", "residual_inf"]) { return abstain(); }
        if record.get("iteration").and_then(Value::as_u64) != Some(expected as u64) { return abstain(); }
        let Some(current) = record.get("residual_inf").and_then(number) else { return abstain(); };
        if current < 0.0 { return abstain(); }
        if current > previous * (1.0 + slack) + 1e-30 { return result("ABSTAIN", "NUMERICAL_PREDICATE_NOT_CERTIFIED", json!({})); }
        previous = current; last = current;
    }
    if (last - residual_inf).abs() > 1e-14_f64.max(residual_inf * 1e-8) { return result("ABSTAIN", "NUMERICAL_PREDICATE_NOT_CERTIFIED", json!({})); }

    let Some(prov) = case.get("provenance") else { return abstain(); };
    if !exact_keys(prov, &["solver_id", "solver_version", "run_id", "source_revision", "input_sha256"], &["solver_id", "solver_version", "run_id", "source_revision", "input_sha256"]) { return abstain(); }
    for key in ["solver_id", "solver_version", "run_id", "source_revision"] { if !prov.get(key).map(nonempty).unwrap_or(false) { return abstain(); } }
    let Some(expected_digest) = input_digest(case, &m, &rhs, &u, tol, sym, slack) else { return abstain(); };
    if prov.get("input_sha256").and_then(Value::as_str) != Some(expected_digest.as_str()) { return result("FAIL", "PROVENANCE_INPUT_DIGEST_MISMATCH", json!({})); }
    return result("ABSTAIN", "GERSHGORIN_OUTWARD_ENCLOSURE_UNAVAILABLE", json!({}));
}

fn main() {
    let mut input = String::new();
    if io::stdin().read_to_string(&mut input).is_err() { println!("{}", json!({"verdict":"ABSTAIN","reason":"INVALID_OR_INCOMPLETE_EVIDENCE","evidence":{}})); return; }
    let output = match serde_json::from_str::<Value>(&input) { Ok(v) => verify(&v), Err(_) => abstain() };
    println!("{}", output);
}


#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn parse_csr_accepts_canonical_symmetric_matrix() {
        let value = json!({
            "n": 2,
            "indptr": [0, 2, 4],
            "indices": [0, 1, 0, 1],
            "data": [2.0, 0.5, 0.5, 3.0]
        });
        let parsed = parse_csr(&value).expect("canonical CSR should parse");
        assert_eq!(parsed.n, 2);
        assert_eq!(parsed.indptr, vec![0, 2, 4]);
        assert_eq!(parsed.indices, vec![0, 1, 0, 1]);
        assert_eq!(parsed.data, vec![2.0, 0.5, 0.5, 3.0]);
    }

    #[test]
    fn parse_csr_rejects_duplicate_and_unsorted_columns() {
        let duplicate = json!({
            "n": 2, "indptr": [0, 2, 2], "indices": [0, 0], "data": [1.0, 2.0]
        });
        let unsorted = json!({
            "n": 2, "indptr": [0, 2, 2], "indices": [1, 0], "data": [1.0, 2.0]
        });
        assert!(parse_csr(&duplicate).is_none());
        assert!(parse_csr(&unsorted).is_none());
    }

    #[test]
    fn parse_csr_rejects_non_json_nonfinite_number_tokens() {
        for token in ["NaN", "Infinity", "-Infinity", "1e400"] {
            let raw = format!(
                r#"{{"n":1,"indptr":[0,1],"indices":[0],"data":[{}]}}"#,
                token
            );
            assert!(serde_json::from_str::<Value>(&raw).is_err());
        }
        let null_value = json!({
            "n": 1, "indptr": [0, 1], "indices": [0], "data": [null]
        });
        assert!(parse_csr(&null_value).is_none());
    }

    #[test]
    fn matrix_encoding_preserves_signed_zero_and_u64_max() {
        let base = Csr {
            n: 1,
            indptr: vec![0, 1],
            indices: vec![0],
            data: vec![0.0],
        };
        let negative_zero = Csr {
            data: vec![-0.0],
            ..base.clone()
        };
        assert_ne!(matrix_bytes(&base), matrix_bytes(&negative_zero));
        assert_eq!(
            matrix_digest(&base),
            "8b6c6a6e89adddeb1537c068dd979d8aaeef8f593686c218be39d45f1699c357"
        );
        assert_eq!(
            matrix_digest(&negative_zero),
            "86fe9d7124eec9df7bfb3ca22eda3c6c1ccfd88ddedb5241389088130c9c8399"
        );
        assert_eq!(u64::MAX.to_le_bytes(), [0xff; 8]);
    }

    #[test]
    fn parse_csr_rejects_u64_dimension_overflow_without_panicking() {
        let matrix = json!({
            "n": u64::MAX, "indptr": [], "indices": [], "data": []
        });
        assert!(parse_csr(&matrix).is_none());
    }

    #[test]
    fn parse_csr_rejects_u64_index_overflow_or_out_of_range() {
        let matrix = json!({
            "n": 2, "indptr": [0, 1, 1], "indices": [u64::MAX], "data": [1.0]
        });
        assert!(parse_csr(&matrix).is_none());
    }

    #[test]
    fn sparse_symmetry_treats_missing_mirror_as_zero_and_requires_exact_match() {
        let mut rows: Vec<BTreeMap<usize, f64>> = vec![BTreeMap::new(); 2];
        rows[0].insert(0, 2.0);
        rows[0].insert(1, 0.5);
        rows[1].insert(1, 3.0);
        assert!(!is_exactly_symmetric(&rows));

        rows[1].insert(0, 0.5);
        assert!(is_exactly_symmetric(&rows));

        rows[1].insert(0, f64::from_bits(0.5f64.to_bits() + 1));
        assert!(!is_exactly_symmetric(&rows));
    }
}


#[cfg(test)]
mod outward_candidate;
