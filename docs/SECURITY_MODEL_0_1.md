# CAL Security Model and Threat Boundaries 0.1

**Status:** initial engineering threat-boundary note; not a completed production security assessment.  
**Applies to:** CAL 0.19.0 extraction candidate.

## 1. Security objective

CAL helps an application bind execution requests, declared inputs, software/artifact identities, verification results, authorization decisions, and evidence records. It is an assurance and evidence layer, not a general-purpose sandbox or proof system.

The core objective is to make inconsistencies detectable and to fail closed when required evidence is missing, malformed, inconsistent, untrusted, or unverifiable.

## 2. Trust assumptions

The current implementation assumes that the operator:
- protects signing private keys and bearer tokens outside the evidence database;
- independently provisions and retains trusted public-key pins, revocation state, and monotonic checkpoint/backup references;
- controls the host operating system, Python runtime, filesystem permissions, process identity, and executable search path;
- configures trusted artifact roots and verifier implementations correctly;
- identifies provider organizations and their keys accurately rather than treating distinct key IDs as proof of independent ownership;
- reviews consequential decisions and does not treat a CAL PASS as professional or domain-specific approval.

If an attacker controls the host as the same privileged user or root, they may alter the program, process, local database, trust configuration, or signing environment. CAL cannot defend against a fully compromised host.

## 3. Mechanisms and what they establish

| Mechanism | What it supports | What it does not establish |
|---|---|---|
| Canonical serialization and content hashes | Stable content identity and detection of changed serialized values | Truth, completeness, or physical correctness of the content |
| Hash-chained SQLite evidence ledger | Detection of many accidental or unauthorized edits when the chain is later verified | WORM storage, protection from privileged rewriting/reconstruction, or an external trust anchor |
| Ed25519 signatures | Authenticity/integrity relative to a trusted public key | That the key owner is honest, independent, uncompromised, or authorized for a particular real-world decision |
| External checkpoints and pinned provider receipts | Detection of rollback/fork relative to the independently retained provider/key/checkpoint state | Availability, provider independence, or correctness of the underlying computation |
| Multiple witnesses/providers | Cross-checking against multiple configured identities and receipts | Independent trust if providers share ownership, infrastructure, operators, keys, or incentives |
| Artifact/runtime measurements | Evidence of measured file/runtime identities at measurement time | Complete measurement of all dependencies, loaded code, kernel state, or behavior during execution |
| Read-only staged bundle and post-run verification | Detection of many changes to staged inputs before and after a run | A sandbox, immutable mount, race-free execution, or prevention of a malicious process modifying and restoring files during execution |
| Supervised subprocess runner | Explicit argv, no shell invocation, bounded captured output, timeout, and process-group termination attempts | OS-level isolation, network restrictions, resource quotas, privilege separation, or guaranteed termination of all descendants |

## 4. Network and provider boundaries

- `AnchorHTTPClient` requires an HTTPS origin, pins provider public keys, and uses a bounded request timeout.
- `HTTPProviderPolicyAdapter` currently accepts both HTTP and HTTPS and uses a configurable timeout. Plain HTTP provides no transport confidentiality or peer authentication. Use HTTPS with authenticated transport for production; reserve plain HTTP for isolated tests or trusted local networks.
- The provider policy adapter's HTTP headers are caller-supplied. Secret-bearing headers must be protected by the caller and must not be logged.
- Provider signatures must be checked against independently provisioned keys. A provider's own returned key or self-description must not silently become a trust anchor.
- Network endpoints, DNS, certificate trust, provider availability, rate limits, and response-size limits remain deployment concerns. The provider adapter caps response bodies at 64 KiB; callers should still apply network-level controls.

## 5. Local execution boundary

`SupervisedProcessRunner` launches an executable with `shell=False`, an explicit argv, a reduced default environment, and the staged bundle as its working directory. It hashes the resolved executable before launch and checks the staged bundle after execution.

This is process supervision, not a security sandbox:
- the child process runs with the caller's operating-system privileges;
- the child may access files and network resources available to that account;
- executable hashing and process launch are separate operations, so a privileged or concurrent local actor may create a time-of-check/time-of-use race;
- read-only file permissions are not a security boundary against the owning user or root;
- output capture limits stored output but do not constitute CPU, memory, disk, or network quotas.

Run untrusted workloads in an independently hardened OS/container/VM sandbox with least privilege, restricted filesystem/network access, resource quotas, and a pinned execution image. CAL does not provide that isolation itself.

## 6. Recovery and rollback assumptions

Evidence and provider backup restoration require externally retained trusted keys and checkpoint/manifest references. The reference must be stored separately from the backup being restored; otherwise an attacker able to replace both can present a self-consistent stale backup.

A valid signature or valid internal hash chain alone is not sufficient to establish freshness. Operators must maintain monotonic sequence/checkpoint state through an independent authority or independently controlled provider.

Restoration routines intentionally refuse to overwrite existing destination files. Operators should restore into a new path and validate the resulting evidence before making it active.

## 7. Residual risks requiring deployment review

1. Host/root compromise, malicious administrators, and stolen signing keys.
2. Incorrect trust-anchor provisioning, revocation, key rotation, or provider identity mapping.
3. Provider collusion, shared infrastructure, and correlated failure.
4. Denial of service, network interception where HTTP is used, DNS compromise, and unavailable providers.
5. Time-of-check/time-of-use races around local executables, artifact files, and filesystem state.
6. Incomplete runtime measurement, undeclared dependencies, dynamic libraries, environment effects, and kernel compromise.
7. Malicious or resource-exhausting child processes outside the guarantees of the supervisor.
8. SQLite database replacement, rollback, or privileged rewriting when external checkpoints are absent.
9. Application-specific verifier defects, incorrect requirements, or incorrect domain interpretation.
10. Supply-chain risk in Python dependencies, build tooling, CI actions, and downstream deployment.

## 8. Required production controls outside CAL

- Least-privilege service accounts and hardened execution isolation.
- HTTPS/mTLS or equivalent authenticated transport for remote provider operations.
- Independently managed signing keys, revocation, rotation, and offline recovery.
- Independently retained monotonic checkpoints and backup references.
- Network egress restrictions, DNS controls, timeouts, response-size limits, and monitoring.
- Dependency pinning, vulnerability monitoring, SBOM generation, and reproducible build/release controls.
- Independent review of verifier logic, threat model, operational procedures, and incident recovery.
- Domain-specific acceptance by the application owner and qualified human reviewers.

## 9. Current conclusion

The code provides useful integrity, authorization, supervision, signature, checkpoint, and recovery mechanisms with regression tests. It must not be described as a secure sandbox, immutable/WORM evidence store, independently trusted multi-party system by default, or proof that a computed result is correct.

This document is an initial threat-boundary statement. A production deployment requires a system-specific threat model and security review; this file does not claim either has been completed.
