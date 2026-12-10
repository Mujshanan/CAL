"""Execute a real DVC stage, then verify its lock-file handoff through CAL."""
from __future__ import annotations

import argparse
import hashlib
import json
import platform
import shutil
import subprocess
from pathlib import Path
from typing import Any

from ruamel.yaml import YAML

from cal import (
    ArtifactAttestation, AuthorizationGrant, AuthorizationService, CALEngine,
    CandidateManifest, EvidenceLedger, EvidenceReference, EvidenceValidityEvaluator,
    RegistryExecutor, TaskSpec, VersionManifest, scan_python_imports,
)
from examples.ml_dvc_cal_009.adapter import summarize_dataset
from examples.ml_dvc_cal_009.verifier import DVCVerifier

HERE = Path(__file__).resolve().parent
PROJECT_TEMPLATE = HERE / "dvc_project"


def _run_dvc_repro(project: Path) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        ["dvc", "repro"], cwd=project, check=False, capture_output=True, text=True
    )
    if result.returncode:
        raise RuntimeError(
            "DVC repro failed.\nSTDOUT:\n"
            + result.stdout + "\nSTDERR:\n" + result.stderr
        )
    return result


def _candidate_manifest(project: Path) -> CandidateManifest:
    """Bind the DVC stage and CAL controls to a statically scanned candidate."""
    pipeline = YAML(typ="safe").load(
        (project / "dvc.yaml").read_text(encoding="utf-8")
    )
    stage = pipeline.get("stages", {}).get("prepare", {})
    declared_dependencies = stage.get("deps", [])
    scan = scan_python_imports(project, ["prepare.py"])
    additional_files = {
        "data:raw.csv": project / "raw.csv",
        "pipeline:dvc.yaml": project / "dvc.yaml",
        "pipeline:dvc.lock": project / "dvc.lock",
        "pipeline:dvc-config": project / ".dvc" / "config",
        "output:dataset.csv": project / "dataset.csv",
        "cal:adapter.py": HERE / "adapter.py",
        "cal:verifier.py": HERE / "verifier.py",
        "cal:policy.json": HERE / "policy.json",
        "cal:configuration.json": HERE / "configuration.json",
        "cal:contracts.py": HERE.parents[1] / "src" / "cal" / "contracts.py",
        "cal:candidate.py": HERE.parents[1] / "src" / "cal" / "candidate.py",
        "cal:dependency_scan.py": HERE.parents[1] / "src" / "cal" / "dependency_scan.py",
        "cal:evidence_validity.py": HERE.parents[1] / "src" / "cal" / "evidence_validity.py",
        "cal:engine.py": HERE.parents[1] / "src" / "cal" / "engine.py",
        "cal:ledger.py": HERE.parents[1] / "src" / "cal" / "ledger.py",
        "cal:attestation.py": HERE.parents[1] / "src" / "cal" / "attestation.py",
        "cal:governance.py": HERE.parents[1] / "src" / "cal" / "governance.py",
        "cal:pyproject.toml": HERE.parents[1] / "pyproject.toml",
    }
    manifest = CandidateManifest.from_dependency_scan(
        project,
        scan,
        declared_dependencies,
        additional_files=additional_files,
        scope="dvc-prepare-stage-and-cal-verification",
        scope_attested=True,
    )
    components = dict(manifest.components)
    dvc_version = subprocess.run(
        ["dvc", "--version"], check=True, capture_output=True, text=True
    ).stdout.strip()
    components["environment:python"] = hashlib.sha256(
        platform.python_version().encode("utf-8")
    ).hexdigest()
    components["environment:dvc"] = hashlib.sha256(
        dvc_version.encode("utf-8")
    ).hexdigest()
    components["environment:platform"] = hashlib.sha256(
        platform.platform().encode("utf-8")
    ).hexdigest()
    return CandidateManifest(
        components,
        dependency_closure_complete=manifest.dependency_closure_complete,
        scope=manifest.scope,
    )


def _candidate_evidence(candidate: CandidateManifest) -> EvidenceReference:
    return EvidenceReference(
        candidate_id=candidate.candidate_id,
        dependency_keys=tuple(sorted(candidate.components)),
        dependency_closure_complete=candidate.dependency_closure_complete,
    )


def run_demo(output_dir: str | Path) -> dict[str, Any]:
    workspace = Path(output_dir).resolve()
    workspace.mkdir(parents=True, exist_ok=True)
    project = workspace / "dvc_project"
    if project.exists():
        shutil.rmtree(project)
    shutil.copytree(PROJECT_TEMPLATE, project)
    (project / "dvc.lock").unlink(missing_ok=True)
    _run_dvc_repro(project)
    candidate = _candidate_manifest(project)
    validity = EvidenceValidityEvaluator().evaluate(
        _candidate_evidence(candidate), candidate, candidate
    )
    inputs = {
        "dvc_project": str(project), "stage": "prepare",
        "output_rel": "dataset.csv", "dependency_rel": "raw.csv",
        "candidate_id": candidate.candidate_id,
        "candidate_scope": candidate.scope,
    }
    task = TaskSpec(task_id="ml-dvc-cal-009", operation="inspect_dvc_dataset", inputs=inputs)
    manifest = VersionManifest(
        contract_version="cal-0.19.0", task_version="dvc-cal-task-0.3",
        model_version="dataset-contract-0.1", software_version=f"python-{platform.python_version()}",
        policy_version="dvc-cal-policy-0.3", verifier_version="dvc-lock-independent-verifier-0.3",
    )
    authorization = AuthorizationService({
        "dvc-pipeline": AuthorizationGrant(
            principal_id="dvc-pipeline", operations=frozenset({"inspect_dvc_dataset"}),
            scopes=frozenset({"execute"}),
        )
    })
    authorization_event = authorization.require(
        task_id=task.task_id, operation=task.operation, input_hash=task.input_hash,
        manifest=manifest, principal_id="dvc-pipeline", action="execute", scope="execute",
    )
    attestation = ArtifactAttestation.create(manifest, {
        "solver": HERE / "adapter.py", "verifier": HERE / "verifier.py",
        "policy": HERE / "policy.json", "configuration": HERE / "configuration.json",
    })
    with EvidenceLedger(workspace / "cal-evidence.sqlite") as ledger:
        ledger.append(
            event_type="cal.candidate.manifested", aggregate_id=task.task_id,
            payload={
                "task_id": task.task_id, "input_hash": task.input_hash,
                "candidate_id": candidate.candidate_id, "scope": candidate.scope,
                "components": dict(candidate.components),
                "dependency_closure_complete": candidate.dependency_closure_complete,
            },
        )
        ledger.append(
            event_type="cal.evidence.validity", aggregate_id=task.task_id,
            payload={
                "task_id": task.task_id, "input_hash": task.input_hash,
                "evidence_candidate_id": _candidate_evidence(candidate).candidate_id,
                "candidate_id": candidate.candidate_id, "status": validity.status.value,
                "reasons": list(validity.reasons),
                "changed_dependencies": list(validity.changed_dependencies),
            },
        )
        engine = CALEngine(RegistryExecutor({"inspect_dvc_dataset": summarize_dataset}), ledger)
        record = engine.run(
            task, DVCVerifier(), version_manifest=manifest,
            authorization_event=authorization_event, artifact_attestation=attestation,
        )
        events = ledger.replay(aggregate_id=task.task_id)
        run_start = next(event for event in events if event.event_type == "cal.run.started")
        run_id = run_start.payload["run_id"]
        candidate_event = next(event for event in events if event.event_type == "cal.candidate.manifested")
        validity_event = next(event for event in events if event.event_type == "cal.evidence.validity")
        candidate_binding_valid = (
            candidate_event.payload.get("candidate_id") == candidate.candidate_id
            and candidate_event.payload.get("input_hash") == run_start.payload.get("input_hash")
            and validity_event.payload.get("candidate_id") == candidate.candidate_id
            and validity_event.payload.get("input_hash") == run_start.payload.get("input_hash")
        )
        summary = {
            "execution_status": record.execution.status.value,
            "verification_verdict": record.verification.verdict.value,
            "candidate_id": candidate.candidate_id,
            "candidate_component_count": len(candidate.components),
            "candidate_dependency_closure_complete": candidate.dependency_closure_complete,
            "candidate_binding_valid": candidate_binding_valid,
            "evidence_validity": validity.status.value,
            "evidence_validity_reasons": list(validity.reasons),
            "output": record.execution.output,
            "verification_evidence": record.verification.evidence,
            "ledger_valid": ledger.verify().valid,
            "run_closure_valid": ledger.verify_run_closure(run_id).valid,
            "incomplete_runs": len(engine.incomplete_runs()),
            "event_types": [event.event_type for event in events],
        }
    (workspace / "summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=Path("cal-dvc-run"))
    args = parser.parse_args()
    summary = run_demo(args.output_dir)
    print(json.dumps(summary, indent=2, sort_keys=True))
    if (
        summary["execution_status"] != "SUCCEEDED"
        or summary["verification_verdict"] != "PASS"
        or summary["candidate_dependency_closure_complete"] is not False
        or summary["evidence_validity"] != "UNKNOWN"
        or not summary["ledger_valid"] or not summary["run_closure_valid"]
        or summary["incomplete_runs"] != 0
    ):
        raise SystemExit("CAL DVC integration experiment did not satisfy all checks")


if __name__ == "__main__":
    main()
