# CAL — Certified Automation Loop

**Status:** extraction foundation; implementation migration pending  
**Version line:** 0.1 development baseline

CAL is a domain-independent assurance kernel for governed automated execution. It provides contracts and mechanisms for authorization, execution lifecycle control, independent verification, evidence recording, artifact provenance, checkpoints and recovery.

CAL does **not** own the domain computation. Structural analysis belongs to Tessera; moving-space and sensitivity mathematics belong to MovingSpace. Other applications may integrate through versioned CAL interfaces.

## Current state

This repository is being established as the canonical home for CAL. The first change is intentionally a foundation and migration plan, not a bulk code import.

- The existing CAL implementation was developed on feature branches in [MovingSpace](https://github.com/Mujshanan/MovingSpace).
- Tessera currently has a structural integration that pins an older CAL implementation commit.
- The implementation, tests and design history must be migrated and validated before this repository claims a usable release.
- No stable public API or production certification is claimed at this stage.

## Repository map

- `src/cal/` — CAL package (foundation only until implementation migration).
- `tests/` — CAL-owned tests.
- `docs/architecture/` — architecture and ownership decisions.
- `docs/migration/` — source inventory, provenance and migration gates.
- `.github/workflows/` — continuous integration.

## Principles

1. Domain-independent core; domain-specific verifiers remain with their applications or separately versioned plugins.
2. Fail closed: missing authorization, evidence or verification cannot produce PASS.
3. Separate execution from independent verification.
4. Bind decisions to immutable identities, versions and content-addressed evidence.
5. Preserve human authority for consequential engineering and operational approval.
6. Make trust limitations explicit: hashes and hash chains are tamper-evident mechanisms, not proof of correctness, WORM storage or protection against privileged rewriting.
7. Keep optional remote witnessing and recovery capabilities separate from the minimal core.

## Development

Python 3.11+.

```bash
python -m pip install -e ".[dev]"
python -m pytest
```

The initial CI only checks package import and test infrastructure. It does not validate the historical CAL implementation, which has not yet been migrated.

## Governance

See:
- [Architecture and ownership](docs/architecture/BOUNDARIES_0_1.md)
- [Extraction and provenance manifest](docs/migration/EXTRACTION_MANIFEST_0_1.md)
- [Compatibility policy](docs/architecture/COMPATIBILITY_POLICY_0_1.md)
- [ADR-0001: standalone repository](docs/architecture/adr/0001-standalone-repository.md)

**Licence:** pending an explicit owner decision. Do not redistribute this repository or derived package under an assumed licence until a licence is selected and added.
