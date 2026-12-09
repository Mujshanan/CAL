# Candidate-bound evidence (CAL-010)

This module adds a small, domain-independent identity and evidence-reuse decision
primitive to CAL.

## Candidate identity

A `CandidateManifest` records stable identities for the components that can affect
a result, for example:

- source code commit or source-tree digest;
- dataset digest/version;
- configuration digest;
- environment or dependency-lock digest;
- runner/solver identity;
- verifier identity;
- policy identity.

Component values are caller-supplied identifiers. CAL does not discover imports,
hash directories, inspect environments, or prove that the declared dependency set
is complete. Use content digests or stable immutable identifiers rather than paths.

## Evidence validity

`EvidenceValidityEvaluator` compares the candidate associated with prior evidence
to a current candidate:

- `VALID`: every required identity matches and both manifests declare complete
  dependency closure;
- `STALE`: at least one required component identity changed;
- `UNKNOWN`: required identity is missing, no requirements are available, or
  dependency closure is not confirmed complete.

Only `VALID` decisions set `reusable=True`. STALE and UNKNOWN fail closed.

## Example

```python
from cal import CandidateManifest, EvidenceValidityEvaluator

previous = CandidateManifest(
    components={
        "source": "git:abc123",
        "dataset": "sha256:dataset-digest",
        "configuration": "sha256:config-digest",
        "environment": "sha256:lockfile-digest",
        "verifier": "verifier:1.0",
        "policy": "policy:2026-12",
    }
)

current = CandidateManifest(
    components={
        "source": "git:def456",
        "dataset": "sha256:dataset-digest",
        "configuration": "sha256:config-digest",
        "environment": "sha256:lockfile-digest",
        "verifier": "verifier:1.0",
        "policy": "policy:2026-12",
    }
)

decision = EvidenceValidityEvaluator().evaluate(previous, current)
assert decision.status.value == "STALE"
assert not decision.reusable
```

## Scope and limitations

This is an identity-comparison primitive, not a dependency scanner, provenance
authority, cryptographic signature verifier, or proof that a candidate is correct.
A caller can submit incomplete or dishonest component identities. The evaluator
can only reason over the manifest it receives. CAL must integrate trusted adapters
and explicit completeness policies before making stronger claims.

The digest uses CAL's deterministic Python JSON encoding; it is not claimed to be
an implementation of RFC 8785 JSON Canonicalization Scheme.
