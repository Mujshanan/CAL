# ADR-0001: Establish CAL as a standalone repository

- **Status:** proposed for review
- **Date:** 2026-12-09
- **Decision scope:** repository ownership and project boundaries

## Context

CAL grew as a distinct assurance-kernel development stream inside MovingSpace and was integrated into Tessera through a pinned historical package revision. This created a mismatch between project identity, package ownership and consumer dependency management.

CAL's responsibilities—authorization, execution lifecycle, verification contracts, evidence provenance and recovery—are reusable across domains. Structural engineering and mathematical research are consumers/domains, not the natural owners of those generic mechanisms.

## Decision

Establish `Mujshanan/CAL` as the canonical repository for the domain-independent assurance kernel. Keep Tessera and MovingSpace as separate repositories with their existing domain ownership. Consumers integrate through versioned CAL interfaces.

## Consequences

Positive:
- Clear ownership and release responsibility.
- Independent CAL testing and versioning.
- Reduced coupling between engineering applications and mathematical research.
- Reusable assurance capabilities for other domains.

Costs and risks:
- Extraction requires careful provenance and branch reconciliation.
- Existing consumers may depend on historical interfaces.
- Licence and contributor attribution must be resolved.
- CAL's optional distributed-trust features require explicit threat models and operational documentation.

## Alternatives rejected

- Keeping CAL permanently inside MovingSpace: rejected because it couples a domain-independent assurance kernel to a mathematical research repository.
- Moving structural or PEDAT logic into CAL: rejected because those are domain-specific responsibilities.
- Replacing Tessera's dependency pin immediately: rejected because the historical sidecar API is not present in the later baseline.

## Revisit conditions

Revisit if CAL cannot maintain a coherent, independently tested API or if the extraction creates unacceptable maintenance overhead.
