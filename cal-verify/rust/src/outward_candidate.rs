//! Shared-fixture tests for the production binary64 enclosure primitives.

#[cfg(test)]
mod tests {
    use crate::binary64_outward::{
        add_down, add_up, div_down, div_up, mul_down, mul_up, sub_down,
    };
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
    #[test]
    fn gershgorin_row_matches_shared_fixture() {
        let fixture: Value = serde_json::from_str(include_str!(
            "../../vectors/gershgorin-row-vectors.json"
        ))
        .expect("Gershgorin row fixture must be valid JSON");
        assert_eq!(fixture["schema"].as_str(), Some("cal-gershgorin-row-v1"));
        for case in fixture["cases"].as_array().expect("cases") {
            let id = case["id"].as_str().expect("case id");
            let diagonal_bits = u64::from_str_radix(
                case["diagonal_bits"].as_str().expect("diagonal_bits"), 16
            ).expect("diagonal_bits hex");
            let diagonal = f64::from_bits(diagonal_bits);
            let off_diagonal = case["off_diagonal_bits"].as_array().expect("off_diagonal_bits")
                .iter().map(|value| {
                    let bits = u64::from_str_radix(value.as_str().expect("off-diagonal bits"), 16)
                        .expect("off-diagonal hex");
                    f64::from_bits(bits)
                }).collect::<Vec<_>>();
            let actual = crate::binary64_outward::gershgorin_row(diagonal, &off_diagonal);
            let expected = match (&case["lower_bits"], &case["upper_bits"]) {
                (Value::String(lower), Value::String(upper)) => Some((
                    u64::from_str_radix(lower, 16).expect("lower hex"),
                    u64::from_str_radix(upper, 16).expect("upper hex"),
                )),
                (Value::Null, Value::Null) => None,
                _ => panic!("invalid expected endpoints for {id}"),
            };
            assert_eq!(actual.map(|(lo, hi)| (lo.to_bits(), hi.to_bits())), expected, "{id}");
        }
    }

    #[test]
    fn global_gershgorin_and_condition_match_shared_fixture() {
        let fixture: Value = serde_json::from_str(include_str!(
            "../../vectors/gershgorin-global-vectors.json"
        ))
        .expect("global Gershgorin fixture must be valid JSON");
        assert_eq!(fixture["schema"].as_str(), Some("cal-gershgorin-global-v1"));
        for case in fixture["cases"].as_array().expect("cases") {
            let id = case["id"].as_str().expect("case id");
            let rows = case["rows"].as_array().expect("rows").iter().map(|row| {
                let diagonal_bits = u64::from_str_radix(
                    row["diagonal_bits"].as_str().expect("diagonal bits"), 16
                ).expect("diagonal bits hex");
                let off_diagonal = row["off_diagonal_bits"].as_array().expect("off diagonal")
                    .iter().map(|value| {
                        let bits = u64::from_str_radix(value.as_str().expect("off-diagonal bits"), 16)
                            .expect("off-diagonal bits hex");
                        f64::from_bits(bits)
                    }).collect::<Vec<_>>();
                (f64::from_bits(diagonal_bits), off_diagonal)
            }).collect::<Vec<_>>();
            let actual = crate::binary64_outward::gershgorin_global(&rows);
            let expected = match (&case["lower_bits"], &case["upper_bits"]) {
                (Value::String(lower), Value::String(upper)) => Some((
                    u64::from_str_radix(lower, 16).expect("lower bits hex"),
                    u64::from_str_radix(upper, 16).expect("upper bits hex"),
                )),
                (Value::Null, Value::Null) => None,
                _ => panic!("invalid global endpoints for {id}"),
            };
            assert_eq!(actual.map(|(lo, hi)| (lo.to_bits(), hi.to_bits())), expected, "{id}");
            let actual_condition = actual.and_then(|(lo, hi)| {
                crate::binary64_outward::condition_number_upper(lo, hi)
            });
            let expected_condition = match &case["condition_upper_bits"] {
                Value::String(value) => Some(
                    u64::from_str_radix(value, 16).expect("condition bits hex")
                ),
                Value::Null => None,
                _ => panic!("invalid condition endpoint for {id}"),
            };
            assert_eq!(actual_condition.map(f64::to_bits), expected_condition, "{id}");
        }
    }


    #[test]
    fn interval_primitive_bits_match_shared_fixture() {
        let fixture: Value = serde_json::from_str(include_str!(
            "../../vectors/binary64-interval-primitive-vectors.json"
        ))
        .expect("interval primitive fixture must be valid JSON");
        assert_eq!(
            fixture["schema"].as_str(),
            Some("cal-binary64-interval-primitive-v1")
        );
        for case in fixture["cases"].as_array().expect("cases") {
            let id = case["id"].as_str().expect("case id");
            let operation = case["op"].as_str().expect("operation");
            let a = f64::from_bits(u64::from_str_radix(
                case["a_bits"].as_str().expect("a_bits"), 16
            ).expect("a_bits hex"));
            let b = f64::from_bits(u64::from_str_radix(
                case["b_bits"].as_str().expect("b_bits"), 16
            ).expect("b_bits hex"));
            let actual = match operation {
                "add_down" => add_down(a, b),
                "mul_down" => mul_down(a, b),
                "mul_up" => mul_up(a, b),
                "div_down" => div_down(a, b),
                _ => panic!("unsupported interval operation: {operation}"),
            };
            let expected = match &case["expected_bits"] {
                Value::String(value) => Some(
                    u64::from_str_radix(value, 16).expect("expected bits hex")
                ),
                Value::Null => None,
                _ => panic!("invalid expected bits for {id}"),
            };
            assert_eq!(actual.map(f64::to_bits), expected, "{id}");
        }
    }


}
