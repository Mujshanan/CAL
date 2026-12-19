import base64
import json
from pathlib import Path

from utp010_raw_envelope import EnvelopeError, parse_raw_envelope
from utp010_signature import verify_ed25519

ROOT = Path(__file__).resolve().parents[1]


def test_utp010_shared_raw_envelope_vectors():
    catalogue = json.loads(
        (ROOT / "vectors" / "utp010_raw_envelope_golden.json").read_text(
            encoding="utf-8"
        )
    )
    assert catalogue["schema"] == "cal-utp010-raw-envelope-v1"
    assert len(catalogue["vectors"]) >= 10
    for vector in catalogue["vectors"]:
        raw = (
            vector["raw_text"].encode("utf-8")
            if "raw_text" in vector
            else base64.b64decode(vector["raw_b64"], validate=True)
        )
        expected = vector["expected"]
        try:
            parsed = parse_raw_envelope(raw)
            actual = {
                "ok": True,
                "canonical_payload_b64": base64.b64encode(
                    parsed.canonical_payload
                ).decode("ascii"),
                "signature_b64": base64.b64encode(parsed.signature).decode("ascii"),
                "key_id": parsed.key_id,
            }
        except EnvelopeError as exc:
            actual = {"ok": False, "reason_code": exc.reason_code}
        if expected.get("ok"):
            assert actual.get("ok") is True, vector["id"]
            if "signature_valid" in expected:
                assert verify_ed25519(
                    parsed, vector["trusted_public_key_b64"]
                ) is expected["signature_valid"], vector["id"]
        else:
            assert actual == expected, vector["id"]
