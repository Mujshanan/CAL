"""Run UTP-007 admission vectors through Python and Rust."""
from __future__ import annotations
import argparse, json, subprocess, sys
from pathlib import Path
from utp007_admission import evaluate

ROOT=Path(__file__).resolve().parents[1]

def main() -> int:
    p=argparse.ArgumentParser()
    p.add_argument("--rust-binary",type=Path,required=True)
    args=p.parse_args()
    cat=json.loads((ROOT/"vectors"/"utp007_attestation_golden.json").read_text(encoding="utf-8"))
    failures=[]
    for v in cat["vectors"]:
        expected=v["expected"]
        py=evaluate(v["input"])
        req=json.dumps({"input":v["input"]},separators=(",",":"))
        proc=subprocess.run([str(args.rust_binary)],input=req,text=True,capture_output=True,check=False)
        if proc.returncode:
            failures.append(f'{v["id"]}: Rust exit {proc.returncode}: {proc.stderr}')
            continue
        try: rust=json.loads(proc.stdout)
        except json.JSONDecodeError as exc:
            failures.append(f'{v["id"]}: invalid Rust JSON: {exc}')
            continue
        if py!=expected: failures.append(f'{v["id"]}: Python expected {expected}, got {py}')
        if rust!=expected: failures.append(f'{v["id"]}: Rust expected {expected}, got {rust}')
        if py!=rust: failures.append(f'{v["id"]}: Python/Rust divergence {py} != {rust}')
    if failures:
        print("\n".join(failures),file=sys.stderr); return 1
    print(f'PASS: {len(cat["vectors"])} UTP-007 admission vectors agree across Python and Rust')
    return 0

if __name__=="__main__":
    raise SystemExit(main())
