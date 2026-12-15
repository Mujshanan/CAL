//! CAL-CJSON-1 canonical JSON and SHA-256 core.

use serde_json::Value;
use sha2::{Digest, Sha256};
use std::collections::BTreeMap;
use unicode_normalization::UnicodeNormalization;

fn encode(value: &Value, out: &mut String) -> Result<(), String> {
    match value {
        Value::Null => out.push_str("null"),
        Value::Bool(true) => out.push_str("true"),
        Value::Bool(false) => out.push_str("false"),
        Value::Number(number) => {
            if let Some(signed) = number.as_i64() {
                out.push_str(&signed.to_string());
            } else if let Some(unsigned) = number.as_u64() {
                out.push_str(&unsigned.to_string());
            } else {
                return Err("CAL-CJSON-1 rejects floating-point JSON numbers".into());
            }
        }
        Value::String(text) => {
            let normalized: String = text.nfc().collect();
            out.push_str(&serde_json::to_string(&normalized).map_err(|e| e.to_string())?);
        }
        Value::Array(items) => {
            out.push('[');
            for (index, item) in items.iter().enumerate() {
                if index > 0 { out.push(','); }
                encode(item, out)?;
            }
            out.push(']');
        }
        Value::Object(object) => {
            let mut normalized: BTreeMap<String, &Value> = BTreeMap::new();
            for (key, item) in object {
                let normalized_key: String = key.nfc().collect();
                if normalized.contains_key(&normalized_key) {
                    return Err("object keys collide after Unicode NFC normalization".into());
                }
                normalized.insert(normalized_key, item);
            }
            out.push('{');
            for (index, (key, item)) in normalized.iter().enumerate() {
                if index > 0 { out.push(','); }
                out.push_str(&serde_json::to_string(key).map_err(|e| e.to_string())?);
                out.push(':');
                encode(item, out)?;
            }
            out.push('}');
        }
    }
    Ok(())
}

/// Return CAL-CJSON-1 UTF-8 bytes for a JSON value.
pub fn canonical_json_bytes(value: &Value) -> Result<Vec<u8>, String> {
    let mut output = String::new();
    encode(value, &mut output)?;
    Ok(output.into_bytes())
}

/// Hash a JSON value using CAL-CJSON-1 followed by SHA-256.
pub fn sha256_digest(value: &Value) -> Result<String, String> {
    let bytes = canonical_json_bytes(value)?;
    let digest = Sha256::digest(bytes);
    Ok(format!("{:x}", digest))
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::Value;

    #[test]
    fn shared_python_rust_golden_vectors() {
        let fixtures: Value = serde_json::from_str(include_str!("../../../fixtures/canonical_golden_vectors.json")).unwrap();
        for fixture in fixtures.as_array().unwrap() {
            let value = &fixture["value"];
            let expected_canonical = fixture["canonical"].as_str().unwrap();
            let expected_digest = fixture["sha256"].as_str().unwrap();
            assert_eq!(String::from_utf8(canonical_json_bytes(value).unwrap()).unwrap(), expected_canonical);
            assert_eq!(sha256_digest(value).unwrap(), expected_digest);
        }
    }

    #[test]
    fn rejects_binary_float() {
        let value: Value = serde_json::from_str(r#"{"x":0.1}"#).unwrap();
        assert!(canonical_json_bytes(&value).is_err());
    }

    #[test]
    fn rejects_integer_outside_interoperable_range() {
        let too_large: Value = serde_json::from_str(r#"{"n":18446744073709551616}"#).unwrap();
        let too_small: Value = serde_json::from_str(r#"{"n":-9223372036854775809}"#).unwrap();
        assert!(canonical_json_bytes(&too_large).is_err());
        assert!(canonical_json_bytes(&too_small).is_err());
    }

    #[test]
    fn rejects_nfc_key_collision() {
        let value: Value = serde_json::from_str(r#"{"é":1,"e\u0301":2}"#).unwrap();
        assert!(canonical_json_bytes(&value).is_err());
    }

    #[test]
    fn normalizes_unicode_values() {
        let composed: Value = serde_json::from_str(r#"{"label":"é"}"#).unwrap();
        let decomposed: Value = serde_json::from_str(r#"{"label":"e\u0301"}"#).unwrap();
        assert_eq!(canonical_json_bytes(&composed).unwrap(), canonical_json_bytes(&decomposed).unwrap());
    }
}
