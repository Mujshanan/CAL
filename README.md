# CAL
Certified Automation Loop — assurance engine for bounded, fail-closed ML and agent contracts.

## Agent execution runtime v1

The `cal.agent_execution` package provides:
- explicit agent role/operation allow-lists;
- immutable pinned run, template, preset, threshold, and budget configuration;
- split/probe/local resource accounting;
- at most one retry for transient I/O, runner timeout, or malformed proposer output;
- no retry for deterministic engineering errors or terminal FAIL/ABSTAIN;
- finite-value validation and deterministic worst-case enclosure checks;
- ABSTAIN > FAIL > PASS verdict precedence;
- pre-stamp invariants and canonical SHA-256 manifest binding;
- ABSTAIN/FAIL retraining isolation;
- separate computational artifact status and EoR professional approval state.

### Artifact-status precedence

The source contract's statements that every SHADOW row is `SHADOW_ONLY` and
every ABSTAIN/FAIL row is `DRAFT_UNVERIFIED` conflict when status is a single
field. The runtime gives the mode-specific rule precedence:
- `shadow`: every artifact is `SHADOW_ONLY`; verdict and reason codes still route to triage.
- `certified_pilot`: ABSTAIN/FAIL are `DRAFT_UNVERIFIED`; only an approved-template
  PASS with a well-formed evidence digest can become `CERTIFIED`.

`CERTIFIED` means computational compliance with the pinned gate and recorded evidence.
It is not EoR approval, site approval, or permission to issue controlled documents.
The professional approval state remains independently `PENDING`, `APPROVED`, or `REJECTED`.

### Trust boundary

This module enforces runtime policy and binds canonical payloads with SHA-256.
It does not authenticate agent identities, independently prove solver correctness,
validate the engineering adequacy of enclosure bounds, or replace the EoR.
Those responsibilities remain with host identity services, independent verifiers,
GHRS–SCALE's validated mathematical contracts, and the EoR.

## Development

```bash
python -m pip install -e ".[dev]"
python -m pytest
```

The runtime package has no third-party runtime dependencies.
