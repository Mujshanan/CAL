"""Independent verifier for DVC lock metadata and CAL dataset claims."""
from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path
from typing import Any

from cal import TaskSpec, Verdict, VerificationResult


def _hash(path: Path, algorithm: str) -> str:
    digest = hashlib.new(algorithm)
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


class DVCVerifier:
    verifier_id = "example.dvc-lock-independent-verifier/0.1"

    def verify(self, task: TaskSpec, output: dict[str, Any]) -> VerificationResult:
        try:
            project = Path(task.inputs["dvc_project"]).resolve()
            stage = str(task.inputs["stage"])
            output_rel = str(task.inputs["output_rel"])
            dependency_rel = str(task.inputs["dependency_rel"])
            lock = json.loads((project / "dvc.lock").read_text(encoding="utf-8"))
            pipeline = json.loads((project / "dvc.yaml").read_text(encoding="utf-8"))
            stage_lock = lock["stages"][stage]
            stage_config = pipeline["stages"][stage]
            locked_out = next(item for item in stage_lock["outs"] if item["path"] == output_rel)
            locked_dep = next(item for item in stage_lock["deps"] if item["path"] == dependency_rel)
            data_path = project / output_rel
            dep_path = project / dependency_rel
            actual_md5 = _hash(data_path, "md5")
            actual_sha256 = _hash(data_path, "sha256")
            actual_lock_sha256 = _hash(project / "dvc.lock", "sha256")
            actual_dep_md5 = _hash(dep_path, "md5")
            with data_path.open(newline="", encoding="utf-8") as stream:
                rows = list(csv.DictReader(stream))
            counts: dict[str, int] = {}
            for row in rows:
                label = str(int(row["label"]))
                counts[label] = counts.get(label, 0) + 1
        except (KeyError, OSError, ValueError, TypeError, StopIteration, json.JSONDecodeError):
            return VerificationResult(
                verdict=Verdict.FAIL,
                verifier_id=self.verifier_id,
                reason="DVC metadata or materialized dataset is missing or malformed.",
                evidence={},
            )

        checks = {
            "pipeline_declares_output": output_rel in stage_config.get("outs", []),
            "pipeline_declares_dependency": dependency_rel in stage_config.get("deps", []),
            "dvc_output_md5_matches": actual_md5 == locked_out.get("md5") == output.get("dvc_md5"),
            "dvc_dependency_md5_matches": actual_dep_md5 == locked_dep.get("md5") == output.get("dependency_md5"),
            "output_size_matches": data_path.stat().st_size == locked_out.get("size") == output.get("size"),
            "sha256_matches": actual_sha256 == output.get("sha256"),
            "lock_sha256_matches": actual_lock_sha256 == output.get("lock_sha256"),
            "row_count_matches": len(rows) == output.get("row_count") == 4,
            "class_counts_match": counts == output.get("class_counts") == {"-1": 2, "1": 2},
        }
        passed = all(checks.values())
        return VerificationResult(
            verdict=Verdict.PASS if passed else Verdict.FAIL,
            verifier_id=self.verifier_id,
            reason=(
                "DVC lock metadata, materialized dataset digests, and independently recomputed "
                "dataset summary agree."
                if passed
                else "DVC lock, dataset digest, or independently recomputed summary mismatch."
            ),
            evidence={**checks, "row_count": len(rows), "class_counts": counts},
        )
