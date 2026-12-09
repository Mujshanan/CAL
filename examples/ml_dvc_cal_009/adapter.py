"""Read DVC stage metadata and bind materialized inputs and outputs to a CAL task."""
from __future__ import annotations
import hashlib
from pathlib import Path
from typing import Any
from ruamel.yaml import YAML

def _load_yaml(path: Path) -> dict[str, Any]:
    return YAML(typ="safe").load(path.read_text(encoding="utf-8"))

def _digest(path: Path, algorithm: str) -> str:
    digest = hashlib.new(algorithm)
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()

def inspect_dvc_output(inputs: dict[str, Any]) -> dict[str, Any]:
    project = Path(inputs["dvc_project"]).resolve()
    stage_name = str(inputs["stage"])
    output_rel = str(inputs["output_rel"])
    dependency_rel = str(inputs["dependency_rel"])
    pipeline = _load_yaml(project / "dvc.yaml")
    lock = _load_yaml(project / "dvc.lock")
    stage_config = pipeline["stages"][stage_name]
    stage_lock = lock["stages"][stage_name]
    if output_rel not in stage_config.get("outs", []):
        raise ValueError("requested output is not declared by dvc.yaml")
    declared_deps = stage_config.get("deps", [])
    if dependency_rel not in declared_deps:
        raise ValueError("requested dependency is not declared by dvc.yaml")
    locked_deps = {item["path"]: item for item in stage_lock.get("deps", [])}
    if set(declared_deps) != set(locked_deps):
        raise ValueError("DVC lock dependencies do not match dvc.yaml")
    dependency_hashes = {}
    for rel_path in declared_deps:
        actual = _digest(project / rel_path, "md5")
        if actual != locked_deps[rel_path].get("md5"):
            raise ValueError(f"materialized dependency {rel_path} does not match dvc.lock MD5")
        dependency_hashes[rel_path] = actual
    locked_output = next((item for item in stage_lock.get("outs", []) if item.get("path") == output_rel), None)
    if locked_output is None:
        raise ValueError("DVC lock is missing the requested output")
    output_path = project / output_rel
    output_md5 = _digest(output_path, "md5")
    if output_md5 != locked_output.get("md5"):
        raise ValueError("materialized output does not match dvc.lock MD5")
    if output_path.stat().st_size != int(locked_output.get("size", -1)):
        raise ValueError("materialized output size does not match dvc.lock")
    return {
        "stage": stage_name, "output_rel": output_rel, "dependency_rel": dependency_rel,
        "dependency_hashes": dependency_hashes, "dvc_md5": output_md5,
        "sha256": _digest(output_path, "sha256"),
        "lock_sha256": _digest(project / "dvc.lock", "sha256"),
        "size": output_path.stat().st_size,
    }

def summarize_dataset(inputs: dict[str, Any]) -> dict[str, Any]:
    import csv
    metadata = inspect_dvc_output(inputs)
    dataset_path = Path(inputs["dvc_project"]).resolve() / str(inputs["output_rel"])
    with dataset_path.open(newline="", encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    class_counts: dict[str, int] = {}
    for row in rows:
        label = str(int(row["label"]))
        class_counts[label] = class_counts.get(label, 0) + 1
    return {**metadata, "row_count": len(rows), "class_counts": class_counts}
