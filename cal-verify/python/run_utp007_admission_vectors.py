"""Run UTP-007 admission vectors through Python and Rust."""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

from utp007_admission import evaluate

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--rust-binary", type=Path, required=True)
    args = parser.parse_args()
    catalogue = json.loads(
        (ROOT / "vectors" / "utp007_attestation_golden.json").read_text(
            encoding="utf-8"
        )
    )
    failures = []

    for vector in catalogue["vectors"]:
        expected = vector["expected"]
        python_result = evaluate(vector["input"])
        request = json.dumps(
            {"input": vector["input"]}, separators=(",", ":")
        )
        proc = subprocess.run(
            [str(args.rust_binary)],
            input=request,
            text=True,
            capture_output=True,
            check=False,
        )
        if proc.returncode:
            failures.append(
                f'{vector["id"]}: Rust exit {proc.returncode}: {proc.stderr}'
            )
            continue

        try:
            rust_result = json.loads(proc.stdout)
        except json.JSONDecodeError as exc:
            failures.append(f'{vector["id"]}: invalid Rust JSON: {exc}')
            continue

        if python_result != expected:
            failures.append(
                f'{vector["id"]}: Python expected {expected}, got {python_result}'
            )
        if rust_result != expected:
            failures.append(
                f'{vector["id"]}: Rust expected {expected}, got {rust_result}'
            )
        if python_result != rust_result:
            failures.append(
                f'{vector["id"]}: Python/Rust divergence '
                f'{python_result} != {rust_result}'
            )

    if failures:
        print("\n".join(failures), file=sys.stderr)
        return 1

    print(
        "PASS: "
        f'{len(catalogue["vectors"])} UTP-007 admission vectors '
        "agree across Python and Rust"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
