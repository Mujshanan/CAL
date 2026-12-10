# CAL interface and compatibility policy 0.1

**Status:** proposed

## Versioning

- Package releases use semantic versioning once the first supported release is declared.
- Protocols and serialized contracts carry explicit schema/protocol versions independent of package version.
- Patch releases must preserve documented behavior and serialized compatibility.
- Minor releases may add backward-compatible fields or capabilities; consumers must tolerate documented additive changes.
- Breaking contract or behavior changes require a major version or a separately versioned protocol.

## Public API rules

1. Publish supported imports and serialized schemas in documentation.
2. Do not make consumers depend on private module paths.
3. Do not silently reinterpret existing fields, verdicts or authorization scopes.
4. Unknown required semantics must fail closed; optional additive metadata may be ignored only where the schema explicitly permits it.
5. Persisted evidence must remain verifiable across supported upgrades or have an explicit migration/verification path.
6. Adapters must declare the CAL interface versions they support.

## Current compatibility facts

- Tessera's existing integration documents a source pin to MovingSpace commit `466d234358b5191636ee3a7625cbd2ec0891e88b` (historical CAL 0.10.0 package) and uses the `cal.external_assurance` sidecar API.
- The later CAL 0.19.0 baseline at `87e64cb7e8f894528a3edb905e3d922a93c4bec6` does not contain that module, according to the source audit.
- CAL-020 external-admission design is recorded at `cc6a2f8456109fc1d3e294c78b744b8ef5dccf57`; it is a design artifact, not a verified implementation.
- Therefore the historical Tessera pin must not be replaced with 0.19.0 or a new CAL release until a compatibility adapter and end-to-end integration tests pass.

## Release gate

A CAL release requires: a reviewed API inventory; package and protocol version declaration; supported Python matrix; unit and adversarial tests; evidence replay/closure tests; dependency and licence review; changelog; reproducible build/install check; and consumer integration tests for each declared supported interface.
