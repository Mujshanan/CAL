"""Cross-language runner for the LSM/AT-32 conformance catalogue."""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

from lsm_at32 import evaluate

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--rust-binary", type=Path, required=True)
    args = parser.parse_args()
    fixtures = json.loads(
        (ROOT / "vectors/lsm_at32a_golden.json").read_text(encoding="utf-8")
    )["fixtures"]
    failures = []

    for fixture in fixtures:
        request = {"contract": fixture["contract"], "input": fixture["input"]}
        want = fixture["expected"]
        python_result = evaluate(fixture["contract"], fixture["input"])
        proc = subprocess.run(
            [str(args.rust_binary)],
            input=json.dumps(request, separators=(",", ":")),
            text=True,
            capture_output=True,
            check=False,
        )
        if proc.returncode:
            failures.append(
                f'{fixture["id"]}: Rust exit {proc.returncode}: {proc.stderr}'
            )
            continue

        try:
            rust_result = json.loads(proc.stdout)
        except json.JSONDecodeError as exc:
            failures.append(f'{fixture["id"]}: invalid Rust JSON: {exc}')
            continue

        expected = (
            want
            if "action" in want
            else {"verdict": want["verdict"], "reason": want["reason"]}
        )
        if python_result != expected:
            failures.append(
                f'{fixture["id"]}: Python expected {expected}, got {python_result}'
            )
        if rust_result != expected:
            failures.append(
                f'{fixture["id"]}: Rust expected {expected}, got {rust_result}'
            )
        if python_result != rust_result:
            failures.append(
                f'{fixture["id"]}: Python/Rust divergence: '
                f'{python_result} != {rust_result}'
            )

    if failures:
        print("\n".join(failures), file=sys.stderr)
        return 1

    print(f"PASS: {len(fixtures)} LSM/AT-32 fixtures agree across Python and Rust")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
