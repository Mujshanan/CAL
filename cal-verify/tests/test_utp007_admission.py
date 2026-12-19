import json
from pathlib import Path
from utp007_admission import evaluate

ROOT = Path(__file__).resolve().parents[1]

def test_utp007_adversarial_vectors():
    catalogue=json.loads((ROOT/"vectors"/"utp007_attestation_golden.json").read_text(encoding="utf-8"))
    vectors=catalogue["vectors"]
    assert len(vectors)==24
    assert len({v["id"] for v in vectors})==len(vectors)
    for vector in vectors:
        assert evaluate(vector["input"])==vector["expected"], vector["id"]
