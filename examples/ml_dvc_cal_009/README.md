# CAL Experiment 009: DVC execution and candidate-bound evidence

This experiment executes a real DVC stage, verifies its lock-file handoff through CAL, and probes evidence validity across dependency changes.

## Pipeline and candidate identity

- DVC repro executes the prepare stage from dvc.yaml.
- The stage declares raw.csv and prepare.py as dependencies; the generated lock records their hashes.
- prepare.py imports helper.py. **helper.py is intentionally omitted from dvc.yaml deps in this experiment** to create a controlled negative test of incomplete DVC dependency declarations.
- The CAL candidate manifest includes helper.py, in addition to stage source, data, pipeline, lock, output, CAL adapter/verifier/policy/configuration, relevant CAL core files, and Python/DVC/platform runtime identity.
- A CAL adapter checks declared DVC dependencies and materialized output against dvc.lock. A separate verifier re-reads the pipeline, lock, dependency files, output bytes, and dataset summary.
- EvidenceReference binds prior verification to the candidate component inventory. EvidenceValidityEvaluator returns VALID only when the supplied previous candidate matches the evidence, the assurance scope is unchanged, dependency closure is explicitly declared complete, and every dependency digest is unchanged. Changed components or newly declared dependencies are STALE; missing or incomplete information is UNKNOWN.
- CAL records authorization, candidate identity, evidence validity, adapter execution, verification, and run closure.

## Dependency-change benchmark

The tests distinguish DVC cache behavior from CAL evidence validity:

| Change | DVC behavior under this fixture | CAL candidate-evidence behavior |
|---|---|---|
| Declared stage source (prepare.py) | Cache invalidation and stage rerun | Prior evidence becomes STALE |
| Imported but undeclared helper (helper.py) | May reuse cached output; helper is absent from dvc.lock deps | Prior evidence becomes STALE because helper is in the candidate manifest |
| Imported helper declared in deps | DVC detects its digest change and reruns the stage | Prior evidence becomes STALE because helper and resulting lock/output identity changed |
| Raw dataset | Declared DVC dependency; DVC can detect its digest change | Prior evidence becomes STALE |
| Pipeline definition | DVC pipeline input | Prior evidence becomes STALE |
| Python/DVC environment marker | Not part of this fixture's DVC stage dependency list | Prior evidence becomes STALE when the candidate environment digest changes |
| CAL verifier, policy, configuration | Outside the DVC stage dependency list | Prior evidence becomes STALE when the corresponding candidate digest changes |

The two helper tests are paired controls. In the incomplete configuration, the test changes helper.py without changing dvc.yaml, reruns dvc repro, checks that the cached output was reused, and confirms that CAL refuses to treat the incomplete prior evidence as reusable (UNKNOWN). In the complete configuration, it adds helper.py to deps, creates a fresh lock, changes helper.py, and verifies that DVC reruns the stage and CAL reports STALE. The mutation matrix separately exercises the evaluator for stage source, helper, data, pipeline, environment, verifier, policy, and configuration component keys. It is a controlled unit-level digest mutation matrix, not a claim that every row was run as a separate end-to-end DVC pipeline.

**Operational correction:** a real pipeline should declare helper.py (and every other relevant imported dependency) in the DVC stage's deps, then regenerate dvc.lock. The complete-dependency test demonstrates that DVC then invalidates its cache when helper.py changes. The intentionally incomplete configuration exists only to expose the difference between DVC's declared dependency graph and CAL's caller-supplied candidate inventory.

## Run

Install the optional DVC integration dependency and development tools:

    python -m pip install -e ".[dev,dvc]"
    python -m examples.ml_dvc_cal_009.run_demo --output-dir cal-dvc-run
    pytest tests/test_ml_dvc_cal_009.py tests/test_candidate_evidence_validity.py

## Boundary and limitations

CandidateManifest hashes the component inventory supplied by its caller. It cannot prove that the caller discovered every relevant dependency. In this experiment, the Python AST scanner discovers local imports from the declared prepare.py entrypoint and compares them with DVC stage deps. CandidateManifest marks dependency_closure_complete=True only when the scan resolves, all discovered local files are declared, and the caller attests to the bounded scope. The default fixture deliberately omits helper.py from DVC deps, so the demo candidate remains incomplete and evidence validity is UNKNOWN. This is not proof of total process, operating-system, native-library, remote-service, data-file, or dynamic-import closure.

The experiment now performs bounded static discovery of local Python imports. It can discover helper.py from prepare.py and detect that DVC omitted it. The scanner does not infer data access, native extensions, import hooks, computed paths, network services, or modules loaded outside the entrypoint closure. The caller must still attest to the named scope; that attestation is not a universal completeness guarantee.

This is a small DVC integration, not a replacement for DVC's cache, remote storage, scheduler, or experiment management. It does not prove scientific validity, remote-cache trust, or general model quality. The verifier is separately implemented from the adapter but shares DVC's pipeline and lock formats; it is not a formal proof of DVC correctness. Hashes establish byte identity, not authenticity or correctness.
