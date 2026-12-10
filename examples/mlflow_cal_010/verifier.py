"""Independent checks of MLflow run metadata and candidate artifact binding."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from mlflow.tracking import MlflowClient

from cal import CandidateManifest


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify_run(
    client: MlflowClient,
    run_id: str,
    *,
    candidate_id: str,
    expected_params: dict[str, str],
    expected_metrics: dict[str, float],
) -> dict[str, bool]:
    run = client.get_run(run_id)
    checks = {
        "run_finished": run.info.status == "FINISHED",
        "candidate_tag_matches": run.data.tags.get("cal.candidate_id") == candidate_id,
        "candidate_scope_tag_present": bool(run.data.tags.get("cal.candidate_scope")),
        "dependency_closure_tag_true": run.data.tags.get("cal.dependency_closure_complete") == "true",
        "params_match": all(str(run.data.params.get(key)) == str(value) for key, value in expected_params.items()),
        "metrics_match": all(
            abs(float(run.data.metrics.get(key, float("nan"))) - value) <= 1e-12
            for key, value in expected_metrics.items()
        ),
    }
    manifest_path = Path(client.download_artifacts(run_id, "candidate_manifest.json"))
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    components = manifest.get("components", {})
    reconstructed = CandidateManifest(
        components,
        dependency_closure_complete=manifest.get("dependency_closure_complete") is True,
        scope=str(manifest.get("scope", "")),
    )
    checks["manifest_candidate_id_matches"] = manifest.get("candidate_id") == candidate_id
    checks["manifest_identity_recomputes"] = reconstructed.candidate_id == candidate_id
    checks["manifest_component_inventory_nonempty"] = bool(components)

    for artifact_name, component_key in (
        ("model.json", "model:model.json"),
        ("metrics.json", "evaluation:metrics.json"),
    ):
        artifact_path = Path(client.download_artifacts(run_id, artifact_name))
        checks[f"{component_key}_artifact_digest_matches"] = (
            component_key in components and _sha256(artifact_path) == components[component_key]
        )
    return checks
