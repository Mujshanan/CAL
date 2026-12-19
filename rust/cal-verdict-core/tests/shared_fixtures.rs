use cal_verdict_core::{resolve_verdict, CheckId, CheckOutcome, CheckStatus, Verdict};
use std::collections::BTreeMap;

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

fn intern<'a>(token: &'a str, ids: &mut BTreeMap<&'a str, CheckId>) -> CheckId {
    if let Some(id) = ids.get(token) {
        return *id;
    }
    let id = CheckId(ids.len() as u16);
    ids.insert(token, id);
    id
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

        let required_tokens: Vec<&str> = if required_field.is_empty() {
            Vec::new()
        } else {
            required_field.split(',').collect()
        };
        let outcome_tokens: Vec<(&str, &str)> = if outcomes_field.is_empty() {
            Vec::new()
        } else {
            outcomes_field
                .split(';')
                .map(|entry| entry.split_once('=').expect("check=status"))
                .collect()
        };

        // The fixture adapter interns external strings; the translated kernel
        // sees only copyable numeric identifiers and never borrows strings.
        let mut ids = BTreeMap::new();
        let required: Vec<CheckId> = required_tokens
            .iter()
            .map(|token| intern(token, &mut ids))
            .collect();
        let outcomes: Vec<CheckOutcome> = outcome_tokens
            .iter()
            .map(|(check_id, token)| CheckOutcome {
                check_id: intern(check_id, &mut ids),
                status: status(token),
            })
            .collect();

        assert_eq!(
            resolve_verdict(&required, &outcomes),
            verdict(expected_field),
            "fixture failed: {name}"
        );
    }
}
