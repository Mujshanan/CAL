//! Shared adversarial vectors for CAL-CRT-001 Python/Rust parity.
use crate::crt::{check_transfer,AuthorizationEvent,Certificate,Decision,Revision,TransferCheck};
use serde_json::Value;

use base64::{engine::general_purpose::STANDARD as BASE64, Engine as _};
use ed25519_dalek::{Signer, SigningKey};
use serde_json::{Map, json};
use sha2::{Digest, Sha256};
fn digest(value: &Value) -> String {
 format!("{:x}", Sha256::digest(serde_json::to_vec(value).expect("JSON serialization")))
}
const REVIEWER_SEED: [u8; 32] = [
 0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,
 16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31,
];
const AUTHORITY_SEED: [u8; 32] = [
 32,33,34,35,36,37,38,39,40,41,42,43,44,45,46,47,
 48,49,50,51,52,53,54,55,56,57,58,59,60,61,62,63,
];
fn hash_without(value: &Value, excluded: &[&str]) -> String {
 let mut object = value.as_object().expect("object").clone();
 for key in excluded { object.remove(*key); }
 digest(&Value::Object(object))
}
fn public_hex(seed: &[u8; 32]) -> String {
 SigningKey::from_bytes(seed).verifying_key().to_bytes()
  .iter().map(|b| format!("{b:02x}")).collect()
}
fn resign_candidate(candidate: &mut Value) {
 let certificate_hash = hash_without(&candidate["certificate"], &["certificate_hash"]);
 candidate["certificate"]["certificate_hash"] = Value::String(certificate_hash.clone());
 let target_hash = digest(&candidate["target"]);
 let policy_hash = s(&candidate["decision"], "policy_hash").to_string();
 let debit = candidate["decision"]["debit_units"].as_u64().expect("debit");
 candidate["decision"]["source_certificate_hash"] = Value::String(certificate_hash);
 candidate["decision"]["target_revision_hash"] = Value::String(target_hash.clone());
 candidate["authorization_event"]["input_hash"] = Value::String(digest(&json!({
  "source_certificate_hash": candidate["certificate"]["certificate_hash"],
  "target_revision_hash": target_hash,
  "policy_hash": policy_hash,
  "debit_units": debit,
 })));
 let auth_hash = hash_without(&candidate["authorization_event"], &["event_hash", "signature_b64"]);
 candidate["authorization_event"]["event_hash"] = Value::String(auth_hash.clone());
 candidate["decision"]["authorization_event_hash"] = Value::String(auth_hash.clone());
 let decision_hash = hash_without(&candidate["decision"], &["decision_hash", "signature_b64"]);
 candidate["decision"]["decision_hash"] = Value::String(decision_hash.clone());
 let reviewer = SigningKey::from_bytes(&REVIEWER_SEED);
 let authority = SigningKey::from_bytes(&AUTHORITY_SEED);
 candidate["decision"]["signature_b64"] = Value::String(
  BASE64.encode(reviewer.sign(decision_hash.as_bytes()).to_bytes())
 );
 candidate["authorization_event"]["signature_b64"] = Value::String(
  BASE64.encode(authority.sign(auth_hash.as_bytes()).to_bytes())
 );
 let mut reviewer_keys = Map::new();
 reviewer_keys.insert(
  s(&candidate["decision"], "principal_id").to_string(),
  Value::String(public_hex(&REVIEWER_SEED)),
 );
 candidate["trusted_public_keys"] = Value::Object(reviewer_keys);
 let mut authority_keys = Map::new();
 authority_keys.insert(
  s(&candidate["authorization_event"], "authority_id").to_string(),
  Value::String(public_hex(&AUTHORITY_SEED)),
 );
 candidate["trusted_authority_public_keys"] = Value::Object(authority_keys);
}
use std::collections::BTreeMap;
fn s<'a>(v:&'a Value,k:&str)->&'a str{v.get(k).and_then(Value::as_str).expect(k)}
fn hex32(v:&str)->[u8;32]{let b=(0..v.len()).step_by(2).map(|i|u8::from_str_radix(&v[i..i+2],16).expect("hex")).collect::<Vec<_>>();b.try_into().expect("32-byte key")}
fn set_path(root:&mut Value,path:&[Value],value:Value){let mut t=root;for k in &path[..path.len()-1]{t=t.get_mut(k.as_str().expect("key")).expect("path");}t.as_object_mut().expect("object").insert(path[path.len()-1].as_str().unwrap().to_string(),value);}
fn remove_path(root:&mut Value,path:&[Value]){let mut t=root;for k in &path[..path.len()-1]{t=t.get_mut(k.as_str().expect("key")).expect("path");}t.as_object_mut().expect("object").remove(path[path.len()-1].as_str().unwrap()).expect("remove");}
fn check(v:&Value)->TransferCheck{
 let sv=&v["source"];let source=Revision{project_id:s(sv,"project_id").into(),revision_id:s(sv,"revision_id").into(),parent_state_hash:sv["parent_state_hash"].as_str().map(str::to_string),requirements_hash:s(sv,"requirements_hash").into(),physical_state_hash:s(sv,"physical_state_hash").into(),computational_state_hash:s(sv,"computational_state_hash").into()};
 let tv=&v["target"];let target=Revision{project_id:s(tv,"project_id").into(),revision_id:s(tv,"revision_id").into(),parent_state_hash:tv["parent_state_hash"].as_str().map(str::to_string),requirements_hash:s(tv,"requirements_hash").into(),physical_state_hash:s(tv,"physical_state_hash").into(),computational_state_hash:s(tv,"computational_state_hash").into()};
 let cv=&v["certificate"];let cert=Certificate{certificate_id:s(cv,"certificate_id").into(),issuer_id:s(cv,"issuer_id").into(),project_id:s(cv,"project_id").into(),revision_hash:s(cv,"revision_hash").into(),requirements_hash:s(cv,"requirements_hash").into(),contract_hash:s(cv,"contract_hash").into(),evidence_hash:s(cv,"evidence_hash").into(),verdict:s(cv,"verdict").into(),remaining_slack:cv["remaining_slack_units"].as_u64().unwrap(),certificate_hash:s(cv,"certificate_hash").into()};
 let dv=&v["decision"];let decision=Decision{decision_id:s(dv,"decision_id").into(),action:s(dv,"action").into(),source_certificate_hash:s(dv,"source_certificate_hash").into(),source_revision_hash:s(dv,"source_revision_hash").into(),target_revision_hash:s(dv,"target_revision_hash").into(),policy_hash:s(dv,"policy_hash").into(),authorization_event_hash:s(dv,"authorization_event_hash").into(),principal_id:s(dv,"principal_id").into(),debit:dv["debit_units"].as_u64().unwrap(),reason:s(dv,"reason").into(),decision_hash:s(dv,"decision_hash").into(),signature_b64:s(dv,"signature_b64").into()};
 let av=&v["authorization_event"];let auth=AuthorizationEvent{sequence:av["sequence"].as_u64().unwrap(),task_id:s(av,"task_id").into(),operation:s(av,"operation").into(),input_hash:s(av,"input_hash").into(),manifest_hash:s(av,"manifest_hash").into(),principal_id:s(av,"principal_id").into(),action:s(av,"action").into(),scope:s(av,"scope").into(),authorized:av["authorized"].as_bool().unwrap(),reason:s(av,"reason").into(),previous_event_hash:av["previous_event_hash"].as_str().map(str::to_string),authority_id:s(av,"authority_id").into(),event_hash:s(av,"event_hash").into(),signature_b64:s(av,"signature_b64").into()};
 let mut reviewers=BTreeMap::new();if let Some(keys)=v["trusted_public_keys"].as_object(){for(id,val)in keys{reviewers.insert(id.clone(),hex32(val.as_str().unwrap()));}}
 let mut authorities=BTreeMap::new();if let Some(keys)=v["trusted_authority_public_keys"].as_object(){for(id,val)in keys{authorities.insert(id.clone(),hex32(val.as_str().unwrap()));}}
 check_transfer(&source,&target,&cert,&decision,&auth,&reviewers,&authorities)
}
#[test]fn shared_adversarial_catalogue_matches_expected_reason_codes(){
 let base:Value=serde_json::from_str(include_str!("../../vectors/crt-valid.json")).expect("base");
 let cat:Value=serde_json::from_str(include_str!("../../vectors/crt-transfer-catalogue.json")).expect("catalogue");
 assert_eq!(cat["schema_version"],"cal-crt-conformance/1");
 assert!(matches!(check(&base),TransferCheck::EligibleForLedgerCommit{remaining_slack:75,..}));
 for case in cat["cases"].as_array().unwrap(){let mut candidate=base.clone();for m in case["mutations"].as_array().unwrap(){let path=m["path"].as_array().unwrap();match m["op"].as_str().unwrap(){"set"=>set_path(&mut candidate,path,m["value"].clone()),"remove"=>remove_path(&mut candidate,path),other=>panic!("unknown mutation {other}")}}
 if case["resign"].as_bool().unwrap_or(false){resign_candidate(&mut candidate);}
 match check(&candidate){TransferCheck::Abstain(reason)=>assert_eq!(reason,case["expected_reason"].as_str().unwrap(),"{}",case["id"]),other=>panic!("{} unexpectedly returned {other:?}",case["id"])}}
}
