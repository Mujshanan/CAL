# CAL interface and compatibility policy 0.1

**Status:** proposed policy for the standalone extraction; supported public API inventory is still a release gate.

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

- Tessera's existing integration uses the historical CAL 0.10.0 `cal.external_assurance` sidecar API from MovingSpace commit `466d234358b5191636ee3a7625cbd2ec0891e88b`.
- The selected CAL 0.19.0 source snapshot at `87e64cb7e8f894528a3edb905e3d922a93c4bec6` does not contain that module.
- The standalone extraction branch retains the 0.10.0 sidecar module as a separate compatibility surface. It adds a read-only `AuthorizationService.grants` property for the Tessera adapter.
- A direct CAL protocol regression and the current Tessera CAL integration tests pass against the CAL PR head. This validates the tested adapter surface but does not make CAL 0.19.0 a drop-in replacement for all 0.10.0 APIs.
- CAL-020 external-admission design is recorded at MovingSpace commit `cc6a2f8456109fc1d3e294c78b744b8ef5dccf57`; it remains a design artifact, not a verified implementation.
- Tessera's dependency pin and source remain unchanged. Any migration must be a separate, explicitly reviewed Tessera change.

## Release gate

A CAL release requires: a reviewed API inventory; package and protocol version declaration; supported Python matrix; unit and adversarial tests; evidence replay/closure tests; dependency and licence review; changelog; reproducible build/install check; and consumer integration tests for each declared supported interface.
