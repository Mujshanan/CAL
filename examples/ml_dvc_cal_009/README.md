# CAL Experiment 009: DVC execution and candidate-bound evidence

This experiment executes a real DVC stage and then evaluates whether verification evidence is reusable for the exact declared candidate.

- DVC repro executes the prepare stage from dvc.yaml.
- The stage declares raw.csv and prepare.py as dependencies; the generated lock records their hashes.
- A CAL adapter checks declared dependencies and the materialized output against dvc.lock.
- A separate verifier re-reads the pipeline, lock, dependency files, output bytes, and dataset summary.
- CAL creates a CandidateManifest binding the stage source, data, pipeline, lock, output, CAL adapter/verifier/policy/configuration, relevant CAL core files, and Python/DVC runtime versions.
- EvidenceReference binds the prior verification to the complete component inventory for this named assurance scope.
- EvidenceValidityEvaluator returns VALID only when the supplied previous candidate matches the evidence, the assurance scope is unchanged, dependency closure is explicitly declared complete, and every dependency digest is unchanged. Changed components or newly declared dependencies are STALE; missing or incomplete information is UNKNOWN.
- CAL records authorization, adapter execution, verification, and run closure.

## Run

Install the optional DVC integration dependency and development tools:

    python -m pip install -e ".[dev,dvc]"
    python -m examples.ml_dvc_cal_009.run_demo --output-dir cal-dvc-run
    pytest tests/test_ml_dvc_cal_009.py tests/test_candidate_evidence_validity.py

Tests include DVC cache invalidation when prepare.py changes and a separate CAL assertion that the previous evidence becomes STALE after that change.

## Boundary and limitations

CandidateManifest hashes the component inventory supplied by its caller. It cannot prove that the caller discovered every relevant dependency. In this experiment, `dependency_closure_complete=True` is an explicit assertion for the named, bounded assurance scope; it is not proof of total process, operating-system, native-library, remote-service, or dynamic-import closure. Unknown or incomplete inventories must remain UNKNOWN rather than be reused.

This is a small DVC integration, not a replacement for DVC's cache, remote storage, scheduler, or experiment management. It does not prove scientific validity, remote-cache trust, or general model quality. The verifier is separately implemented from the adapter but shares DVC's pipeline and lock formats; it is not a formal proof of DVC correctness. Hashes establish byte identity, not authenticity or correctness.

The evidence-validity evaluator is a deterministic comparison primitive, not a dependency-discovery engine. Its decisions are only as complete as the manifests and dependency scope supplied by the host application.
