use serde_json::Value;
use sha2::{Digest, Sha256};
use std::collections::{BTreeMap, BTreeSet};

const FIXTURES: &str = include_str!("../../cpc-struct/v0.1.0/fixtures.json");
const SCHEMA: &str = include_str!("../../cpc-struct/v0.1.0/schema.json");
const MANIFEST: &str = include_str!("../../cpc-struct/v0.1.0/SHA256SUMS.json");

fn parse(text: &str) -> Value {
    serde_json::from_str(text).expect("shared CPC-STRUCT JSON must parse")
}

#[test]
fn shared_fixture_collection_has_12_matched_pairs() {
    let root = parse(FIXTURES);
    assert_eq!(root["fixture_schema"], "cpc-struct/0.1.0");
    let cases = root["cases"].as_array().expect("cases array");
    assert_eq!(cases.len(), 24);
    let mut ids = BTreeSet::new();
    let mut pairs: BTreeMap<String, Vec<&Value>> = BTreeMap::new();
    let mut negative = 0;
    let mut positive = 0;
    for case in cases {
        let id = case["id"].as_str().expect("case id");
        assert!(ids.insert(id.to_owned()), "duplicate fixture id: {id}");
        pairs.entry(case["pair_id"].as_str().expect("pair id").to_owned()).or_default().push(case);
        match case["polarity"].as_str().expect("polarity") {
            "negative" => negative += 1,
            "positive" => positive += 1,
            other => panic!("unknown polarity: {other}"),
        }
    }
    assert_eq!(negative, 12);
    assert_eq!(positive, 12);
    assert_eq!(pairs.len(), 12);
    for pair in pairs.values() {
        assert_eq!(pair.len(), 2);
        let polarities: BTreeSet<&str> = pair.iter().map(|item| item["polarity"].as_str().unwrap()).collect();
        assert_eq!(polarities, BTreeSet::from(["negative", "positive"]));
        assert_eq!(pair[0]["obligation"], pair[1]["obligation"]);
    }
}

#[test]
fn verdict_lifecycle_oracles_are_fail_closed() {
    let root = parse(FIXTURES);
    for case in root["cases"].as_array().unwrap() {
        let expected = &case["expected"];
        let verdict = expected["verdict"].as_str().unwrap();
        let lifecycle = expected["lifecycle"].as_str().unwrap();
        match case["polarity"].as_str().unwrap() {
            "positive" => {
                assert_eq!(verdict, "PASS");
                assert!(["INHERIT", "TRANSFORM"].contains(&lifecycle));
            }
            "negative" => {
                assert!(["FAIL", "ABSTAIN"].contains(&verdict));
                assert!(["WITHDRAW", "REVERIFY"].contains(&lifecycle));
            }
            _ => panic!("unknown polarity"),
        }
        assert!(!expected["reason"].as_str().unwrap().is_empty());
    }
}

#[test]
fn fixture_and_schema_match_sha256_manifest() {
    let manifest = parse(MANIFEST);
    let files = manifest["files"].as_object().unwrap();
    let fixture_hash = format!("{:x}", Sha256::digest(FIXTURES.as_bytes()));
    let schema_hash = format!("{:x}", Sha256::digest(SCHEMA.as_bytes()));
    assert_eq!(files["fixtures.json"].as_str().unwrap(), fixture_hash);
    assert_eq!(files["schema.json"].as_str().unwrap(), schema_hash);
    assert_eq!(parse(SCHEMA)["$schema"], "https://json-schema.org/draft/2020-12/schema");
}
