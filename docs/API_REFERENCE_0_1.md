# CAL Public API Inventory 0.1

**Package:** `cal-certified-automation-loop`  
**Current package version:** `0.19.0`  
**Python:** `>=3.11`  
**Status:** inventory of the names exported by `cal.__init__` on the extraction branch. This is a review aid, not yet a stability guarantee.

## Import contract

The supported top-level import surface proposed for the first standalone release is the names listed below, imported from `cal`. The legacy consumer protocol remains available from the explicit module path `cal.external_assurance`.

Internal helpers beginning with an underscore, private module attributes, SQLite table layouts, and implementation-specific serialization details are not public contracts.

## 1. Core task and verification contracts

- `TaskSpec`, `ExecutionResult`, `ExecutionStatus`, `VerificationResult`, `RunRecord`, `Verdict`
- `content_hash`
- `CALEngine`, `RegistryExecutor`, `Verifier`, `IncompleteRun`

## 2. Authorization and governance

- `VersionManifest`
- `AuthorizationGrant`, `AuthorizationEvent`, `AuthorizationDenied`, `AuthorizationService`
- `AuthorizationService.grants` — read-only mapping snapshot; modifying the returned mapping does not mutate the service.
- `AuthorizationService.events` — immutable tuple view of the current event history.
- `AuthorizationService.restore_events(events)` — restores history into an empty service only after validating sequence, linkage, and event hashes.
- `OverrideAction`, `OverrideEvent`, `OverrideOutcome`, `OverrideController`

## 3. Evidence and artifact/runtime attestation

- `EvidenceLedger`, `LedgerEvent`, `LedgerVerification`, `RunClosureVerification`, `ProcessClosureVerification`
- `ArtifactAttestation`, `ArtifactDigest`, `ArtifactVerification`
- `RuntimeAttestation`, `RuntimeFileMeasurement`, `RuntimeVerification`

## 4. Lifecycle and supervised execution

- `TaskState`, `TaskLifecycle`, `LifecycleEvent`, `InvalidTransition`
- `AdapterCapabilities`, `RetryPolicy`
- `BundleFile`, `ExecutionBundle`, `StagedBundle`, `ExecutionReceipt`, `SupervisedProcessRunner`

## 5. Checkpointing, anchoring, and recovery

- `Ed25519Signer`, `LedgerCheckpoint`, `KeyRotationRecord`, `AnchorReceipt`, `AnchorProvider`
- `EvidenceExport`, `EvidenceExportVerification`
- `verify_checkpoint`, `verify_anchor_receipt`, `publish_checkpoint`, `append_key_rotation`
- `AnchorStore`, `AnchorHTTPClient`, `AnchorRejected`, `AnchorUnavailable`, `RollbackDetected`
- `EvidenceRecoveryResult`, `serve_anchor_store`, `verify_recovery_export`, `restore_evidence_export`

## 6. Multi-provider witnessing and policy

- `WitnessBundle`, `WitnessVerification`, `CheckpointProgression`, `WitnessRejected`
- `verify_witness_bundle`, `verify_checkpoint_progression`
- `MultiAnchorHTTPClient`, `MultiProviderEvidenceRecoveryResult`
- `verify_multi_provider_recovery_export`, `restore_multi_provider_evidence_export`
- `WitnessPolicy`, `PolicyTransition`, `PolicyRejected`
- `create_policy_transition`, `verify_policy_transition`
- `WitnessPolicyStore`, `PolicyStoreRejected`, `ActivationAcknowledgement`, `create_activation_ack`
- `ProviderPolicyCommand`, `ProviderPolicyReceipt`, `ProviderPolicyAdapter`, `ProviderPolicyCoordinator`
- `verify_provider_command`, `verify_provider_receipt`
- `ProviderPolicyStateStore`, `ProviderPolicyWSGIApp`, `HTTPProviderPolicyAdapter`
- `ProviderBackupManifest`, `ProviderBackupRejected`
- `create_provider_backup`, `verify_provider_backup`, `restore_provider_backup`

## 7. Legacy external-assurance protocol

Import explicitly from `cal.external_assurance`:

- `ExternalVerifier`
- `ExternalAssuranceService`
- `descriptors_attestation_hash`
- `serve_stdio`

Protocol identifier: `cal.external-assurance/1`. The original CAL 0.10.0 regression module is retained. This adapter is a tested compatibility surface; it does not imply that every historical 0.10.0 API or persisted data format is supported.

## 8. Contract validation and value ownership

- `ExecutionResult.status` must be an `ExecutionStatus`; output must be JSON-compatible and is detached from caller-owned mappings.
- `VerificationResult.verdict` must be a `Verdict`; evidence must be JSON-compatible and is detached at construction.
- `RunRecord` validates its execution/verification object types and SHA-256 identity fields.
- These checks prevent plain strings or subsequently mutated caller mappings from silently changing the meaning of an immutable-looking result record.

## 9. Versioning and compatibility limits

- `cal.__version__` reports the package version.
- Package version and serialized protocol/schema versions are distinct.
- The current extraction branch has not yet declared a stable public API. Names listed here are the candidate initial public surface and may be revised before a first release.
- The API inventory must be reviewed against tests and consumer use before release.
- Consumers must not rely on private attributes or direct database access.
- Any future breaking public API or persisted-format change requires a major version or an explicitly versioned protocol/migration path.

## 10. Not included in the public contract

- Internal modules and underscore-prefixed helpers.
- Database schema, SQL statements, lock timing, and local filesystem layout.
- Internal provider implementation details beyond documented protocol contracts.
- Guarantees of independent provider trust, immutability/WORM storage, or correctness of the computation being attested.
