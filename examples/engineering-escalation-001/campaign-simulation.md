# ESC-001 campaign simulation

This fixture exercises campaign-level bookkeeping around the generic CAL
escalation contract. It is deliberately a host-side integration test, not a
structural engineering solver or a structural-policy implementation.

## Interrupted run

The simulation records four events in one run:

1. Candidate C-001: exact PASS, but near-limit and held for engineer review.
2. Candidate C-002: GHRS_RESET, successfully re-anchored only after review; it
   remains unresolved in this fixture because no recovery approval is supplied.
3. Candidate C-003: candidate-level FAIL; the rest of the campaign is not
   automatically stopped.
4. Run scope: solver/evaluation budget reached; pause the batch.

The host-owned campaign summary records three evaluated candidates, two
unevaluated candidates, one exact PASS, one exact FAIL, and two unresolved
candidates. Its status is INCOMPLETE. The zero-exact-PASS campaign rule is not
emitted: an interrupted sweep cannot establish that the feasible set is empty.

## Completed sweep with zero exact PASS candidates

A separate test represents a normally completed sweep in which all planned
candidates were evaluated and none passed exact reference evaluation. Only
then does the host emit the run-scope ESC-FAIL-BOUNDS hard stop.

## Boundary

CAL validates and records the event contract and ledger integrity. The host
owns candidate enumeration, completion state, solver budget, exact-versus-
screened classification, structural checks, and the partial-results manifest.
This fixture does not claim to prove that those host facts are physically true.
