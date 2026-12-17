use cal_verdict_core::{resolve_verdict, CheckOutcome, CheckStatus, Verdict};

fn status(token: &str) -> CheckStatus {
    match token {
        "OK" => CheckStatus::Ok,
        "VIOLATED" => CheckStatus::Violated,
        "INDETERMINATE" => CheckStatus::Indeterminate,
        _ => CheckStatus::Unknown,
    }
}

fn verdict(token: &str) -> Verdict {
    match token {
        "PASS" => Verdict::Pass,
        "FAIL" => Verdict::Fail,
        _ => Verdict::Abstain,
    }
}

#[test]
fn shared_language_neutral_fixture_corpus() {
    let raw = include_str!("../fixtures/verdict_cases.tsv");
    let mut lines = raw.lines();
    assert_eq!(
        lines.next(),
        Some("name\trequired_checks\toutcomes\texpected")
    );

    for line in lines.filter(|line| !line.is_empty()) {
        let mut fields = line.split('\t');
        let name = fields.next().expect("fixture name");
        let required_field = fields.next().expect("required checks");
        let outcomes_field = fields.next().expect("outcomes");
        let expected_field = fields.next().expect("expected verdict");
        assert!(fields.next().is_none(), "unexpected field in {name}");

        let required: Vec<&str> = if required_field.is_empty() {
            Vec::new()
        } else {
            required_field.split(',').collect()
        };

        let outcomes: Vec<CheckOutcome<'_>> = if outcomes_field.is_empty() {
            Vec::new()
        } else {
            outcomes_field
                .split(';')
                .map(|entry| {
                    let (check_id, token) = entry.split_once('=').expect("check=status");
                    CheckOutcome {
                        check_id,
                        status: status(token),
                    }
                })
                .collect()
        };

        assert_eq!(
            resolve_verdict(&required, &outcomes),
            verdict(expected_field),
            "fixture failed: {name}"
        );
    }
}
