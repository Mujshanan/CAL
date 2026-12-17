//! Shared adversarial vectors for CAL-CRT-001 Python/Rust parity.
use crate::crt::{check_transfer,AuthorizationEvent,Certificate,Decision,Revision,TransferCheck};
use serde_json::Value;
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
 match check(&candidate){TransferCheck::Abstain(reason)=>assert_eq!(reason,case["expected_reason"].as_str().unwrap(),"{}",case["id"]),other=>panic!("{} unexpectedly returned {other:?}",case["id"])}}
}
