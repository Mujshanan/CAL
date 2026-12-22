# CAL — Consolidation Contract

## Ownership
CAL owns independent admission, authorization, evidence integrity, verification decisions, abstention, and assurance lifecycle rules. It does not own solver calculations, Tessera workflow orchestration, geometric research, or application UI.

## Interfaces
- **Tessera:** consumes pinned CAL schemas and verification protocol; Tessera may submit evidence but cannot issue authoritative CAL verdicts.
- **MovingSpace:** remains an independent engineering/research implementation and evidence producer; it is not absorbed into CAL.
- **GHRS-SCALE:** supplies formal domain/enclosure contracts; CAL independently checks evidence against the declared contract.
- **Actus:** consumes versioned CAL interfaces for TRUSS-001 acceptance.
- **Structural-Certificate-Lifecycle:** research/theory counterpart for certificate persistence, withdrawal and restoration; no implicit authority over CAL runtime.

## Boundary rules
1. Pin schema/protocol versions and content hashes at consumers.
2. Keep producer and verifier implementations independent where required.
3. Bind every verdict to claim, scope, revision, policy, verifier and evidence identity.
4. Missing, stale, untrusted or unsupported evidence => ABSTAIN.
5. No repository may self-certify by echoing its own output.
6. Do not merge repository histories or duplicate CAL internals into consumers.

## Consolidation decisions
CAL remains a standalone source of truth for assurance contracts and runtime. MovingSpace remains separate. Actus is a vertical-slice consumer, not a monorepo.