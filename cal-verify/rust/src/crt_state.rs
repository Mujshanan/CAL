//! Pure deterministic CRT single-use transition; persistence remains a caller duty.
use crate::crt::TransferCheck;
use serde_json::json;
use sha2::{Digest, Sha256};
use std::collections::BTreeSet;
const ZERO_HASH: &str = "0000000000000000000000000000000000000000000000000000000000000000";
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct LedgerState { pub consumed_certificates:BTreeSet<String>, pub consumed_decisions:BTreeSet<String>, pub sequence:u64, pub last_event_hash:String }
impl Default for LedgerState {
 fn default()->Self { Self{consumed_certificates:BTreeSet::new(),consumed_decisions:BTreeSet::new(),sequence:0,last_event_hash:ZERO_HASH.to_string()} }
}
#[derive(Debug,Clone,PartialEq,Eq)]
pub struct CommitReceipt { pub sequence:u64,pub certificate_hash:String,pub decision_hash:String,pub debit_units:u64,pub remaining_slack_units:u64,pub previous_event_hash:String,pub event_hash:String }
#[derive(Debug,Clone,PartialEq,Eq)]
pub enum TransitionError { TransferNotEligible,EligibilityDecisionBindingMismatch,MalformedSha256Identity,InvalidLedgerState,CertificateAlreadyConsumed,DecisionAlreadyConsumed,PositiveSlackDebitRequired,SlackDebitExceedsAvailable,EligibilitySlackBindingMismatch }
fn valid_hash(v:&str)->bool { v.len()==64 && v.bytes().all(|b|b.is_ascii_hexdigit()&&!b.is_ascii_uppercase()) }
fn event_hash(seq:u64,cert:&str,decision:&str,debit:u64,remaining:u64,previous:&str)->String {
 let value=json!({"sequence":seq,"certificate_hash":cert,"decision_hash":decision,"debit_units":debit,"remaining_slack_units":remaining,"previous_event_hash":previous});
 format!("{:x}",Sha256::digest(serde_json::to_vec(&value).expect("JSON serialization")))
}
pub fn commit_transfer_once(state:&LedgerState,eligibility:&TransferCheck,certificate_hash:&str,decision_hash:&str,debit_units:u64,available_slack_units:u64)->Result<(LedgerState,CommitReceipt),TransitionError>{
 let (eligible_remaining,eligible_decision)=match eligibility { TransferCheck::EligibleForLedgerCommit{remaining_slack,decision_hash}=>(*remaining_slack,decision_hash.as_str()),TransferCheck::Abstain(_)=>return Err(TransitionError::TransferNotEligible) };
 if eligible_decision!=decision_hash{return Err(TransitionError::EligibilityDecisionBindingMismatch);}
 if !valid_hash(certificate_hash)||!valid_hash(decision_hash){return Err(TransitionError::MalformedSha256Identity);}
 if !valid_hash(&state.last_event_hash){return Err(TransitionError::InvalidLedgerState);}
 if state.consumed_certificates.contains(certificate_hash){return Err(TransitionError::CertificateAlreadyConsumed);}
 if state.consumed_decisions.contains(decision_hash){return Err(TransitionError::DecisionAlreadyConsumed);}
 if debit_units==0{return Err(TransitionError::PositiveSlackDebitRequired);}
 if debit_units>available_slack_units{return Err(TransitionError::SlackDebitExceedsAvailable);}
 let remaining=available_slack_units-debit_units;
 if eligible_remaining!=remaining{return Err(TransitionError::EligibilitySlackBindingMismatch);}
 let sequence=state.sequence.checked_add(1).ok_or(TransitionError::InvalidLedgerState)?;
 let previous=state.last_event_hash.clone();
 let digest=event_hash(sequence,certificate_hash,decision_hash,debit_units,remaining,&previous);
 let mut next=state.clone();
 next.consumed_certificates.insert(certificate_hash.to_string());
 next.consumed_decisions.insert(decision_hash.to_string());
 next.sequence=sequence; next.last_event_hash=digest.clone();
 let receipt=CommitReceipt{sequence,certificate_hash:certificate_hash.into(),decision_hash:decision_hash.into(),debit_units,remaining_slack_units:remaining,previous_event_hash:previous,event_hash:digest};
 Ok((next,receipt))
}
#[cfg(test)]
mod tests {
 use super::*; use crate::crt::TransferCheck; use serde_json::Value;
 #[test] fn shared_state_fixtures_match_transition_results(){
  let f:Value=serde_json::from_str(include_str!("../../vectors/crt-state-v1.json")).expect("shared CRT state fixtures");
  assert_eq!(f["schema_version"],"cal-crt-state/1");
  for case in f["cases"].as_array().unwrap(){
   let i=&case["initial_state"];
   let state=LedgerState{consumed_certificates:i["consumed_certificates"].as_array().unwrap().iter().map(|v|v.as_str().unwrap().to_string()).collect(),consumed_decisions:i["consumed_decisions"].as_array().unwrap().iter().map(|v|v.as_str().unwrap().to_string()).collect(),sequence:i["sequence"].as_u64().unwrap(),last_event_hash:i["last_event_hash"].as_str().unwrap().to_string()};
   let a=&case["input"];let e=&a["eligibility"];
   let eligibility=if e["eligibility"]=="ELIGIBLE_FOR_LEDGER_COMMIT"{TransferCheck::EligibleForLedgerCommit{remaining_slack:e["remaining_slack_units"].as_u64().unwrap(),decision_hash:e["decision_hash"].as_str().unwrap().to_string()}}else{TransferCheck::Abstain("FIXTURE_INELIGIBLE")};
   let result=commit_transfer_once(&state,&eligibility,a["certificate_hash"].as_str().unwrap(),a["decision_hash"].as_str().unwrap(),a["debit_units"].as_u64().unwrap(),a["available_slack_units"].as_u64().unwrap());
   let expected=&case["expected"];
   if expected["status"]=="COMMITTED"{let(next,r)=result.expect("commit");assert_eq!(r.sequence,expected["sequence"].as_u64().unwrap());assert_eq!(r.remaining_slack_units,expected["remaining_slack_units"].as_u64().unwrap());assert_eq!(r.event_hash,expected["event_hash"].as_str().unwrap());assert!(next.consumed_certificates.contains(&r.certificate_hash));assert!(next.consumed_decisions.contains(&r.decision_hash));}
   else{let err=result.expect_err("reject");let reason=match err{TransitionError::TransferNotEligible=>"TRANSFER_NOT_ELIGIBLE",TransitionError::EligibilityDecisionBindingMismatch=>"ELIGIBILITY_DECISION_BINDING_MISMATCH",TransitionError::MalformedSha256Identity=>"MALFORMED_SHA256_IDENTITY",TransitionError::InvalidLedgerState=>"INVALID_LEDGER_STATE",TransitionError::CertificateAlreadyConsumed=>"CERTIFICATE_ALREADY_CONSUMED",TransitionError::DecisionAlreadyConsumed=>"DECISION_ALREADY_CONSUMED",TransitionError::PositiveSlackDebitRequired=>"POSITIVE_SLACK_DEBIT_REQUIRED",TransitionError::SlackDebitExceedsAvailable=>"SLACK_DEBIT_EXCEEDS_AVAILABLE",TransitionError::EligibilitySlackBindingMismatch=>"ELIGIBILITY_SLACK_BINDING_MISMATCH"};assert_eq!(reason,expected["reason"].as_str().unwrap(),"{}",case["id"]);}
  }
 }
}
