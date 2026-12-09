"""Independent verifier for DVC lock metadata and CAL dataset claims."""
from __future__ import annotations
import csv
import hashlib
from pathlib import Path
from typing import Any
from ruamel.yaml import YAML, YAMLError
from cal import TaskSpec, Verdict, VerificationResult

def _load_yaml(path: Path) -> dict[str, Any]:
    return YAML(typ="safe").load(path.read_text(encoding="utf-8"))

def _hash(path: Path, algorithm: str) -> str:
    digest = hashlib.new(algorithm)
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()

class DVCVerifier:
    verifier_id = "example.dvc-lock-independent-verifier/0.3"

    def verify(self, task: TaskSpec, output: dict[str, Any]) -> VerificationResult:
        try:
            project = Path(task.inputs["dvc_project"]).resolve()
            stage = str(task.inputs["stage"])
            output_rel = str(task.inputs["output_rel"])
            dependency_rel = str(task.inputs["dependency_rel"])
            lock = _load_yaml(project / "dvc.lock")
            pipeline = _load_yaml(project / "dvc.yaml")
            stage_lock = lock["stages"][stage]
            stage_config = pipeline["stages"][stage]
            locked_out = next(item for item in stage_lock["outs"] if item["path"] == output_rel)
            locked_deps = {item["path"]: item for item in stage_lock["deps"]}
            data_path = project / output_rel
            actual_md5 = _hash(data_path, "md5")
            actual_sha256 = _hash(data_path, "sha256")
            actual_lock_sha256 = _hash(project / "dvc.lock", "sha256")
            actual_dependency_hashes = {
                rel: _hash(project / rel, "md5") for rel in stage_config.get("deps", [])
            }
            with data_path.open(newline="", encoding="utf-8") as stream:
                rows = list(csv.DictReader(stream))
            counts: dict[str, int] = {}
            for row in rows:
                label = str(int(row["label"]))
                counts[label] = counts.get(label, 0) + 1
        except (KeyError, OSError, ValueError, TypeError, StopIteration, YAMLError):
            return VerificationResult(
                verdict=Verdict.FAIL, verifier_id=self.verifier_id,
                reason="DVC metadata or materialized dataset is missing or malformed.", evidence={},
            )
        declared_deps = stage_config.get("deps", [])
        checks = {
            "pipeline_declares_output": output_rel in stage_config.get("outs", []),
            "pipeline_declares_requested_dependency": dependency_rel in declared_deps,
            "lock_dependency_set_matches_pipeline": set(locked_deps) == set(declared_deps),
            "all_dependency_hashes_match_lock": (
                set(actual_dependency_hashes) == set(locked_deps)
                and all(actual_dependency_hashes[path] == locked_deps[path].get("md5") for path in declared_deps if path in locked_deps)
            ),
            "adapter_dependency_hashes_match": actual_dependency_hashes == output.get("dependency_hashes"),
            "dvc_output_md5_matches": actual_md5 == locked_out.get("md5") == output.get("dvc_md5"),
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
                "DVC pipeline dependencies, lock metadata, materialized data, and dataset summary agree."
                if passed else "DVC pipeline, lock, dependency, dataset digest, or summary mismatch."
            ),
            evidence={**checks, "row_count": len(rows), "class_counts": counts},
        )
