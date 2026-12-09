# CAL Experiment 009 / 010: DVC execution and dependency-change benchmark

Experiment 009 executes a real DVC stage and evaluates whether verification evidence is reusable for the exact declared candidate. Experiment 010 adds a dependency-change adversarial benchmark.

## Baseline DVC/CAL integration

- DVC repro executes the prepare stage from dvc.yaml.
- The DVC stage declares raw.csv and prepare.py as dependencies; the generated lock records their hashes.
- The prepare stage imports helper.py, but helper.py is deliberately omitted from dvc.yaml deps.
- A CAL CandidateManifest includes helper.py as a component in the named assurance scope, in addition to stage source, data, pipeline, lock, output, CAL adapter/verifier/policy/configuration, relevant CAL core files, and Python/DVC runtime versions.
- A CAL adapter checks declared DVC dependencies and the materialized output against dvc.lock.
- A separate verifier re-reads the pipeline, lock, dependency files, output bytes, and dataset summary.
- EvidenceValidityEvaluator returns VALID only when the supplied previous candidate matches the evidence, the assurance scope is unchanged, dependency closure is explicitly declared complete, and every dependency digest is unchanged. Changed components or newly declared dependencies are STALE; missing or incomplete information is UNKNOWN.

## Experiment 010: undeclared imported helper

The adversarial test performs this sequence:

1. Run dvc repro and record the generated lock and output.
2. Change helper.py without changing prepare.py, raw.csv, or dvc.yaml.
3. Run dvc repro again.
4. Check whether DVC reruns the stage or reuses the existing output.
5. Build a new CAL candidate manifest and compare it with the previous evidence.

Expected distinction: because helper.py is not declared in the DVC stage dependency list, DVC may treat the stage as unchanged and reuse its output. CAL detects the changed helper only because the host's candidate inventory explicitly includes helper.py, and marks the old evidence STALE. This is evidence that a caller-maintained manifest can catch a declared-scope change missed by a narrower DVC dependency declaration; it is not automatic dependency discovery.

A separate parameterized test changes each of these candidate components independently: training source, imported helper, dataset, pipeline/configuration, environment marker, verifier, and policy. Each changed digest must make prior evidence STALE.

## Run

Install the optional DVC integration dependency and development tools:

    python -m pip install -e ".[dev,dvc]"
    python -m examples.ml_dvc_cal_009.run_demo --output-dir cal-dvc-run
    pytest tests/test_ml_dvc_cal_009.py tests/test_candidate_evidence_validity.py tests/test_dependency_change_benchmark_010.py

## Boundary and limitations

CandidateManifest hashes the component inventory supplied by its caller. It cannot prove that the caller discovered every relevant dependency. In this experiment, dependency_closure_complete=True is an explicit assertion for the named, bounded assurance scope; it is not proof of total process, operating-system, native-library, remote-service, or dynamic-import closure. Unknown or incomplete inventories must remain UNKNOWN rather than be reused.

DVC is not being characterized as defective: it tracks the dependencies declared by the pipeline. The experiment demonstrates the consequence of an incomplete DVC dependency declaration. CAL's detection also depends on the host explicitly adding helper.py to its candidate inventory; if omitted there too, CAL cannot detect it.

This is a small DVC integration, not a replacement for DVC's cache, remote storage, scheduler, or experiment management. It does not prove scientific validity, remote-cache trust, or general model quality. The verifier is separately implemented from the adapter but shares DVC's pipeline and lock formats; it is not a formal proof of DVC correctness. Hashes establish byte identity, not authenticity or correctness.

The evidence-validity evaluator is a deterministic comparison primitive, not a dependency-discovery engine. Its decisions are only as complete as the manifests and dependency scope supplied by the host application.
