# CAL Ownership and Licensing Gate

**Recorded:** 2026-12-09  
**Repository:** `Mujshanan/CAL`

## Contributor ownership statement

The repository owner has stated in this project conversation that no one else contributed to the CAL code, tests, or documentation in the historical MovingSpace development.

This is recorded as the owner's self-attestation for the extraction workflow. It is not an independent legal audit and does not establish ownership of third-party dependencies, copied snippets, generated assets, or materials originating outside the owner's work.

Before distributing the extracted package, the source should still be checked for:
- third-party code or copied snippets;
- dependency licences and notices;
- externally supplied documentation, examples, fixtures, and assets;
- any contribution or employment agreement that may affect ownership.

## Licence decision remains open

No licence is selected by this document. Do not infer a licence from the absence of a licence file or from the repository's visibility.

A licence must be chosen explicitly by the repository owner and then added consistently to the repository metadata and distribution artifacts.

### Decision options

- **MIT:** short and permissive; does not include an express patent licence.
- **Apache-2.0:** permissive and includes an express patent licence and patent-termination provisions; requires preserving notices and providing the licence text.
- **Other / proprietary:** possible, but requires a deliberate distribution and contribution policy.

## Extraction gate

- [x] Owner states there are no other contributors to the historical CAL work.
- [ ] Review source for third-party material and applicable notices.
- [ ] Select and approve the CAL licence.
- [ ] Add the approved licence and align `pyproject.toml`, package metadata, and release notices.
- [ ] Only then transfer implementation source and tests from the selected immutable source snapshot.

No historical implementation code was copied as part of recording this statement.
