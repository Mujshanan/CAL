use cal_verdict_core::{resolve_verdict, CheckOutcome, CheckStatus, Verdict};
use serde::Deserialize;

#[derive(Deserialize)]
struct Fixture {
    name: String,
    required_checks: Vec<String>,
    outcomes: Vec<FixtureOutcome>,
    expected: String,
}

#[derive(Deserialize)]
struct FixtureOutcome {
    check: String,
    status: String,
}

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
    let raw = include_str!("../fixtures/verdict_cases.json");
    let fixtures: Vec<Fixture> = serde_json::from_str(raw).expect("valid fixture corpus");

    for fixture in fixtures {
        let required: Vec<&str> = fixture.required_checks.iter().map(String::as_str).collect();
        let outcomes: Vec<CheckOutcome<'_>> = fixture
            .outcomes
            .iter()
            .map(|item| CheckOutcome {
                check_id: item.check.as_str(),
                status: status(&item.status),
            })
            .collect();

        let actual = resolve_verdict(&required, &outcomes);
        assert_eq!(
            actual,
            verdict(&fixture.expected),
            "fixture failed: {}",
            fixture.name
        );
    }
}
