use base64::engine::general_purpose::STANDARD;
use base64::Engine;
use ed25519_dalek::{Signature, VerifyingKey};
use serde::de::{self, MapAccess, SeqAccess, Visitor};
use serde::Deserialize;
use serde_json::{Map, Number, Value};
use std::collections::BTreeMap;
use std::fmt;

const MAX_BYTES: usize = 65_536;
const PROTOCOL: &str = "cal-attestation/1";
const SCHEMA: &str = "cal-attestation-envelope/1";
const PROFILE: &str = "cal-json-v1";

enum StrictValue {
    Null,
    Bool(bool),
    Number(Number),
    String(String),
    Array(Vec<StrictValue>),
    Object(BTreeMap<String, StrictValue>),
}

impl StrictValue {
    fn into_json(self) -> Value {
        match self {
            Self::Null => Value::Null,
            Self::Bool(v) => Value::Bool(v),
            Self::Number(v) => Value::Number(v),
            Self::String(v) => Value::String(v),
            Self::Array(v) => Value::Array(v.into_iter().map(Self::into_json).collect()),
            Self::Object(v) => {
                let mut map = Map::new();
                for (key, value) in v {
                    map.insert(key, value.into_json());
                }
                Value::Object(map)
            }
        }
    }
}

impl<'de> Deserialize<'de> for StrictValue {
    fn deserialize<D>(deserializer: D) -> Result<Self, D::Error>
    where
        D: serde::Deserializer<'de>,
    {
        struct StrictVisitor;

        impl<'de> Visitor<'de> for StrictVisitor {
            type Value = StrictValue;

            fn expecting(&self, formatter: &mut fmt::Formatter) -> fmt::Result {
                formatter.write_str("JSON without duplicate keys or floating-point numbers")
            }

            fn visit_unit<E>(self) -> Result<Self::Value, E> where E: de::Error {
                Ok(StrictValue::Null)
            }

            fn visit_none<E>(self) -> Result<Self::Value, E> where E: de::Error {
                Ok(StrictValue::Null)
            }

            fn visit_bool<E>(self, value: bool) -> Result<Self::Value, E> where E: de::Error {
                Ok(StrictValue::Bool(value))
            }

            fn visit_i64<E>(self, value: i64) -> Result<Self::Value, E> where E: de::Error {
                Ok(StrictValue::Number(Number::from(value)))
            }

            fn visit_u64<E>(self, value: u64) -> Result<Self::Value, E> where E: de::Error {
                Ok(StrictValue::Number(Number::from(value)))
            }

            fn visit_f64<E>(self, _value: f64) -> Result<Self::Value, E>
            where
                E: de::Error,
            {
                Err(E::custom("float_not_allowed"))
            }

            fn visit_str<E>(self, value: &str) -> Result<Self::Value, E>
            where
                E: de::Error,
            {
                Ok(StrictValue::String(value.to_owned()))
            }

            fn visit_string<E>(self, value: String) -> Result<Self::Value, E> where E: de::Error {
                Ok(StrictValue::String(value))
            }

            fn visit_seq<A>(self, mut seq: A) -> Result<Self::Value, A::Error>
            where
                A: SeqAccess<'de>,
            {
                let mut values = Vec::new();
                while let Some(value) = seq.next_element()? {
                    values.push(value);
                }
                Ok(StrictValue::Array(values))
            }

            fn visit_map<A>(self, mut map: A) -> Result<Self::Value, A::Error>
            where
                A: MapAccess<'de>,
            {
                let mut values = BTreeMap::new();
                while let Some((key, value)) = map.next_entry::<String, StrictValue>()? {
                    if values.contains_key(&key) {
                        return Err(de::Error::custom("duplicate_key"));
                    }
                    values.insert(key, value);
                }
                Ok(StrictValue::Object(values))
            }
        }

        deserializer.deserialize_any(StrictVisitor)
    }
}

fn exact_keys(value: &Value, expected: &[&str]) -> bool {
    let Some(object) = value.as_object() else { return false };
    object.len() == expected.len() && object.keys().all(|key| expected.contains(&key.as_str()))
}

fn nonempty_string(value: Option<&Value>) -> Option<&str> {
    value.and_then(Value::as_str).filter(|s| !s.is_empty() && s.trim() == *s)
}

fn is_sha256(value: &str) -> bool {
    value.len() == 64
        && value
            .bytes()
            .all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b))
}

fn hex4(bytes: &[u8]) -> Option<u16> {
    if bytes.len() < 4 { return None; }
    let mut value = 0u16;
    for byte in &bytes[..4] {
        let digit = match byte {
            b'0'..=b'9' => (byte - b'0') as u16,
            b'a'..=b'f' => (byte - b'a' + 10) as u16,
            b'A'..=b'F' => (byte - b'A' + 10) as u16,
            _ => return None,
        };
        value = value * 16 + digit;
    }
    Some(value)
}

fn has_unpaired_surrogate_escape(text: &str) -> bool {
    let bytes = text.as_bytes();
    let mut index = 0usize;
    let mut in_string = false;
    while index < bytes.len() {
        if !in_string {
            if bytes[index] == b'"' { in_string = true; }
            index += 1;
            continue;
        }
        match bytes[index] {
            b'"' => { in_string = false; index += 1; }
            b'\\' => {
                if index + 1 >= bytes.len() { return false; }
                if bytes[index + 1] == b'u' && index + 6 <= bytes.len() {
                    let Some(code) = hex4(&bytes[index + 2..index + 6]) else {
                        index += 2;
                        continue;
                    };
                    if (0xd800..=0xdbff).contains(&code) {
                        if index + 12 <= bytes.len() && bytes[index + 6] == b'\\' && bytes[index + 7] == b'u' {
                            if let Some(next) = hex4(&bytes[index + 8..index + 12]) {
                                if (0xdc00..=0xdfff).contains(&next) { index += 12; continue; }
                            }
                        }
                        return true;
                    }
                    if (0xdc00..=0xdfff).contains(&code) { return true; }
                    index += 6;
                } else { index += 2; }
            }
            _ => index += 1,
        }
    }
    false
}
fn parse_error(raw: &[u8]) -> Result<(Vec<u8>, Vec<u8>, String), String> {
    if raw.is_empty() || raw.len() > MAX_BYTES {
        return Err("parse.size_invalid".into());
    }
    if raw.starts_with(&[0xef, 0xbb, 0xbf]) {
        return Err("parse.bom_forbidden".into());
    }
    let text = std::str::from_utf8(raw).map_err(|_| "parse.invalid_utf8".to_string())?;
    if has_unpaired_surrogate_escape(text) {
        return Err("parse.invalid_unicode_scalar".into());
    }
    let mut deserializer = serde_json::Deserializer::from_str(text);
    let strict = StrictValue::deserialize(&mut deserializer).map_err(|error| {
        let message = error.to_string();
        if message.contains("duplicate_key") {
            "parse.duplicate_key".to_string()
        } else if message.contains("float_not_allowed") {
            "parse.float_not_allowed".to_string()
        } else if message.contains("surrogate") {
            "parse.invalid_unicode_scalar".to_string()
        } else {
            "parse.malformed_json".to_string()
        }
    })?;
    deserializer.end().map_err(|_| "parse.malformed_json".to_string())?;
    let document = strict.into_json();
    if !exact_keys(&document, &["payload", "signature"]) {
        return Err("parse.envelope_fields".into());
    }
    let payload = document.get("payload").ok_or("parse.envelope_fields")?;
    let payload_fields = [
        "protocol_version",
        "schema_version",
        "canonicalization_profile",
        "issuer",
        "audience",
        "project_id",
        "revision_id",
        "model_digest",
        "input_digest",
        "dependency_digests",
        "claim_id",
        "verdict",
        "signer_id",
        "key_id",
        "nonce",
    ];
    if !exact_keys(payload, &payload_fields) {
        return Err("parse.payload_fields".into());
    }
    for field in payload_fields.iter().filter(|f| **f != "dependency_digests") {
        nonempty_string(payload.get(*field)).ok_or("parse.payload_field_type")?;
    }
    if payload.get("protocol_version").and_then(Value::as_str) != Some(PROTOCOL) {
        return Err("parse.protocol_unsupported".into());
    }
    if payload.get("schema_version").and_then(Value::as_str) != Some(SCHEMA) {
        return Err("parse.schema_unsupported".into());
    }
    if payload.get("canonicalization_profile").and_then(Value::as_str) != Some(PROFILE) {
        return Err("parse.canonicalization_unsupported".into());
    }
    if !matches!(payload.get("verdict").and_then(Value::as_str), Some("PASS" | "FAIL" | "ABSTAIN")) {
        return Err("parse.verdict_invalid".into());
    }
    for field in ["model_digest", "input_digest"] {
        let digest = payload.get(field).and_then(Value::as_str).ok_or("parse.digest_invalid")?;
        if !is_sha256(digest) {
            return Err("parse.digest_invalid".into());
        }
    }
    let dependencies = payload
        .get("dependency_digests")
        .and_then(Value::as_array)
        .ok_or("parse.dependencies_invalid")?;
    let mut previous: Option<&str> = None;
    for dependency in dependencies {
        let digest = dependency.as_str().ok_or("parse.dependencies_invalid")?;
        if !is_sha256(digest) {
            return Err("parse.dependencies_invalid".into());
        }
        if previous.is_some_and(|p| p >= digest) {
            return Err("parse.dependencies_not_canonical".into());
        }
        previous = Some(digest);
    }

    let signature = document.get("signature").ok_or("parse.signature_fields")?;
    if !exact_keys(signature, &["algorithm", "key_id", "value"]) {
        return Err("parse.signature_fields".into());
    }
    if signature.get("algorithm").and_then(Value::as_str) != Some("Ed25519") {
        return Err("parse.signature_algorithm_unsupported".into());
    }
    let key_id = nonempty_string(signature.get("key_id")).ok_or("parse.signature_key_id")?;
    let encoded = nonempty_string(signature.get("value")).ok_or("parse.signature_value")?;
    if payload.get("key_id").and_then(Value::as_str) != Some(key_id) {
        return Err("parse.signature_key_mismatch".into());
    }
    let signature_bytes = STANDARD.decode(encoded).map_err(|_| "parse.signature_encoding")?;
    if signature_bytes.len() != 64 {
        return Err("parse.signature_length".into());
    }
    let canonical = serde_json::to_vec(payload).map_err(|_| "parse.canonicalization_failed")?;
    Ok((canonical, signature_bytes, key_id.to_string()))
}

fn main() {
    use std::io::{self, Read};
    let mut request = String::new();
    if io::stdin().read_to_string(&mut request).is_err() {
        println!(r#"{{"ok":false,"reason_code":"input.read_failed"}}"#);
        return;
    }
    let parsed: Value = match serde_json::from_str(&request) {
        Ok(value) => value,
        Err(_) => {
            println!(r#"{{"ok":false,"reason_code":"input.request_invalid"}}"#);
            return;
        }
    };
    let raw_b64 = match parsed.get("raw_b64").and_then(Value::as_str) {
        Some(value) => value,
        None => {
            println!(r#"{{"ok":false,"reason_code":"input.raw_b64_missing"}}"#);
            return;
        }
    };
    let raw = match STANDARD.decode(raw_b64) {
        Ok(bytes) => bytes,
        Err(_) => {
            println!(r#"{{"ok":false,"reason_code":"input.raw_b64_invalid"}}"#);
            return;
        }
    };
    match parse_error(&raw) {
        Ok((canonical, signature, key_id)) => {
            let mut output = serde_json::json!({
                "ok": true,
                "canonical_payload_b64": STANDARD.encode(&canonical),
                "signature_b64": STANDARD.encode(&signature),
                "key_id": key_id
            });
            if let Some(public_key_b64) = parsed.get("trusted_public_key_b64").and_then(Value::as_str) {
                let verification = STANDARD
                    .decode(public_key_b64)
                    .ok()
                    .filter(|bytes| bytes.len() == 32)
                    .and_then(|bytes| {
                        let key_bytes: [u8; 32] = bytes.try_into().ok()?;
                        let key = VerifyingKey::from_bytes(&key_bytes).ok()?;
                        let sig = Signature::from_slice(&signature).ok()?;
                        Some(key.verify_strict(&canonical, &sig).is_ok())
                    });
                output["signature_valid"] = verification
                    .map(Value::Bool)
                    .unwrap_or(Value::Null);
            }
            println!("{}", output);
        }
        Err(reason_code) => println!("{}", serde_json::json!({"ok": false, "reason_code": reason_code})),
    }
}
