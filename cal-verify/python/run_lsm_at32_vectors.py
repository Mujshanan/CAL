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
    p = argparse.ArgumentParser()
    p.add_argument("--rust-binary", type=Path, required=True)
    args = p.parse_args()
    fixtures = json.loads((ROOT / "vectors/lsm_at32a_golden.json").read_text(encoding="utf-8"))["fixtures"]
    failures = []
    for f in fixtures:
        request = {"contract": f["contract"], "input": f["input"]}
        want = f["expected"]
        py = evaluate(f["contract"], f["input"])
        proc = subprocess.run([str(args.rust_binary)], input=json.dumps(request, separators=(",", ":")),
                              text=True, capture_output=True, check=False)
        if proc.returncode:
            failures.append(f'{f["id"]}: Rust exit {proc.returncode}: {proc.stderr}')
            continue
        try:
            rust = json.loads(proc.stdout)
        except json.JSONDecodeError as exc:
            failures.append(f'{f["id"]}: invalid Rust JSON: {exc}')
            continue
        expected = want if "action" in want else {"verdict": want["verdict"], "reason": want["reason"]}
        if py != expected: failures.append(f'{f["id"]}: Python expected {expected}, got {py}')
        if rust != expected: failures.append(f'{f["id"]}: Rust expected {expected}, got {rust}')
        if py != rust: failures.append(f'{f["id"]}: Python/Rust divergence: {py} != {rust}')
    if failures:
        print("\n".join(failures), file=sys.stderr)
        return 1
    print(f"PASS: {len(fixtures)} LSM/AT-32 fixtures agree across Python and Rust")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
