"""Differentially test the UTP-010 raw-byte parser in Python and Rust."""
from __future__ import annotations

import argparse
import base64
import json
import subprocess
import sys
from pathlib import Path

from utp010_raw_envelope import EnvelopeError, parse_raw_envelope
from utp010_signature import verify_ed25519

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--rust-binary", type=Path, required=True)
    args = parser.parse_args()
    catalogue = json.loads(
        (ROOT / "vectors" / "utp010_raw_envelope_golden.json").read_text(
            encoding="utf-8"
        )
    )
    failures: list[str] = []
    for vector in catalogue["vectors"]:
        raw = (
            vector["raw_text"].encode("utf-8")
            if "raw_text" in vector
            else base64.b64decode(vector["raw_b64"], validate=True)
        )
        expected = vector["expected"]
        try:
            parsed = parse_raw_envelope(raw)
            python_result = {
                "ok": True,
                "canonical_payload_b64": base64.b64encode(
                    parsed.canonical_payload
                ).decode("ascii"),
                "signature_b64": base64.b64encode(parsed.signature).decode("ascii"),
                "key_id": parsed.key_id,
            }
            if "trusted_public_key_b64" in vector:
                python_result["signature_valid"] = verify_ed25519(
                    parsed, vector["trusted_public_key_b64"]
                )
        except EnvelopeError as exc:
            python_result = {"ok": False, "reason_code": exc.reason_code}

        request_data = {"raw_b64": base64.b64encode(raw).decode("ascii")}
        if "trusted_public_key_b64" in vector:
            request_data["trusted_public_key_b64"] = vector["trusted_public_key_b64"]
        request = json.dumps(request_data, separators=(",", ":"))
        proc = subprocess.run(
            [str(args.rust_binary)],
            input=request,
            text=True,
            capture_output=True,
            check=False,
        )
        if proc.returncode:
            failures.append(f'{vector["id"]}: Rust exit {proc.returncode}: {proc.stderr}')
            continue
        try:
            rust_result = json.loads(proc.stdout)
        except json.JSONDecodeError as exc:
            failures.append(f'{vector["id"]}: invalid Rust JSON: {exc}')
            continue

        if not expected.get("ok", False):
            expected_result = expected
            if python_result != expected_result:
                failures.append(
                    f'{vector["id"]}: Python expected {expected_result}, got {python_result}'
                )
            if rust_result != expected_result:
                failures.append(
                    f'{vector["id"]}: Rust expected {expected_result}, got {rust_result}'
                )
        else:
            if not python_result.get("ok"):
                failures.append(f'{vector["id"]}: Python rejected valid vector: {python_result}')
            if not rust_result.get("ok"):
                failures.append(f'{vector["id"]}: Rust rejected valid vector: {rust_result}')
            if "signature_valid" in expected:
                if python_result.get("signature_valid") is not expected["signature_valid"]:
                    failures.append(f'{vector["id"]}: Python signature result mismatch: {python_result}')
                if rust_result.get("signature_valid") is not expected["signature_valid"]:
                    failures.append(f'{vector["id"]}: Rust signature result mismatch: {rust_result}')
            if python_result != rust_result:
                failures.append(
                    f'{vector["id"]}: Python/Rust output divergence '
                    f'{python_result} != {rust_result}'
                )

    if failures:
        print("\n".join(failures), file=sys.stderr)
        return 1
    print(
        "PASS: "
        f'{len(catalogue["vectors"])} UTP-010 raw-envelope vectors '
        "agree across Python and Rust"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
