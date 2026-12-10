"""Independent checks of MLflow run metadata and candidate artifact binding."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from mlflow.tracking import MlflowClient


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
        "params_match": all(str(run.data.params.get(key)) == str(value) for key, value in expected_params.items()),
        "metrics_match": all(abs(float(run.data.metrics.get(key, float("nan"))) - value) <= 1e-12 for key, value in expected_metrics.items()),
    }
    manifest_path = Path(client.download_artifacts(run_id, "candidate_manifest.json"))
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    checks["manifest_candidate_id_matches"] = manifest.get("candidate_id") == candidate_id
    checks["manifest_component_inventory_nonempty"] = bool(manifest.get("components"))
    return checks
