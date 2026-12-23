//! Test-only candidate implementations for the proposed outward primitives.
//!
//! These functions are not called by the verifier. The shared fixture is
//! checked against an independent exact-rational oracle in Python; this Rust
//! test checks that the pinned Rust build produces identical endpoint bits.

fn next_up_finite(value: f64) -> Option<f64> {
    if !value.is_finite() {
        return None;
    }
    let endpoint = value.next_up();
    endpoint.is_finite().then_some(endpoint)
}

fn next_down_finite(value: f64) -> Option<f64> {
    if !value.is_finite() {
        return None;
    }
    let endpoint = value.next_down();
    endpoint.is_finite().then_some(endpoint)
}

fn add_up(a: f64, b: f64) -> Option<f64> {
    if !(a.is_finite() && b.is_finite()) {
        return None;
    }
    next_up_finite(a + b)
}

fn sub_down(a: f64, b: f64) -> Option<f64> {
    if !(a.is_finite() && b.is_finite()) {
        return None;
    }
    next_down_finite(a - b)
}

fn div_up(a: f64, b: f64) -> Option<f64> {
    if !(a.is_finite() && b.is_finite() && a >= 0.0 && b > 0.0) {
        return None;
    }
    next_up_finite(a / b)
}

#[cfg(test)]
mod tests {
    use super::{add_up, div_up, sub_down};
    use serde_json::Value;

    #[test]
    fn candidate_primitive_bits_match_shared_fixture() {
        let fixture: Value = serde_json::from_str(include_str!(
            "../../vectors/binary64-primitive-vectors.json"
        ))
        .expect("primitive fixture must be valid JSON");
        assert_eq!(
            fixture["schema"].as_str(),
            Some("cal-binary64-primitive-v1")
        );

        let cases = fixture["cases"]
            .as_array()
            .expect("primitive fixture must contain cases");
        for case in cases {
            let id = case["id"].as_str().expect("case id");
            let operation = case["op"].as_str().expect("operation");
            let a_bits = u64::from_str_radix(
                case["a_bits"].as_str().expect("a_bits"),
                16,
            )
            .expect("a_bits must be hexadecimal");
            let b_bits = u64::from_str_radix(
                case["b_bits"].as_str().expect("b_bits"),
                16,
            )
            .expect("b_bits must be hexadecimal");
            let a = f64::from_bits(a_bits);
            let b = f64::from_bits(b_bits);

            let actual = match operation {
                "add" => add_up(a, b),
                "sub" => sub_down(a, b),
                "div" => div_up(a, b),
                _ => panic!("unsupported operation in fixture: {operation}"),
            };
            let expected = match case.get("expected_bits") {
                Some(Value::String(value)) => Some(
                    u64::from_str_radix(value, 16)
                        .expect("expected_bits must be hexadecimal"),
                ),
                Some(Value::Null) => None,
                _ => panic!("expected_bits must be a hex string or null: {id}"),
            };
            assert_eq!(actual.map(f64::to_bits), expected, "{id}");
        }
    }
}
