"""Run frozen vectors against Python and Rust implementations."""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

from cal_verify import verify

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--rust-binary", type=Path, required=True)
    args = parser.parse_args()
    vectors = json.loads((ROOT / "vectors/vectors.json").read_text(encoding="utf-8"))
    expected = json.loads((ROOT / "vectors/expected.json").read_text(encoding="utf-8"))["expected"]
    cases = vectors["cases"]
    ids = [case["id"] for case in cases]
    if len(ids) != len(set(ids)) or set(ids) != set(expected):
        raise SystemExit("vector IDs must be unique and match expected.json exactly")
    failures = []
    for item in cases:
        case_id, payload = item["id"], item["input"]
        want = expected[case_id]
        py = verify(payload)
        rust_proc = subprocess.run(
            [str(args.rust_binary)], input=json.dumps(payload, separators=(",", ":")),
            text=True, capture_output=True, check=False,
        )
        if rust_proc.returncode != 0:
            failures.append(f"{case_id}: Rust exited {rust_proc.returncode}: {rust_proc.stderr}")
            continue
        try:
            rust = json.loads(rust_proc.stdout)
        except json.JSONDecodeError as exc:
            failures.append(f"{case_id}: Rust emitted invalid JSON: {exc}")
            continue
        for implementation, result in (("Python", py), ("Rust", rust)):
            observed = {"verdict": result.get("verdict"), "reason": result.get("reason")}
            if observed != want:
                failures.append(f"{case_id}: {implementation} expected {want}, got {observed}")
        if {"verdict": py["verdict"], "reason": py["reason"]} != {
            "verdict": rust.get("verdict"), "reason": rust.get("reason")
        }:
            failures.append(f"{case_id}: Python/Rust parity mismatch")
        if py["verdict"] != "ABSTAIN" and py["evidence"] != rust.get("evidence"):
            failures.append(f"{case_id}: Python/Rust evidence mismatch")
    if failures:
        print("\n".join(failures), file=sys.stderr)
        return 1
    print(f"PASS: {len(cases)} frozen vectors; Python, Rust and expected outcomes agree")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
