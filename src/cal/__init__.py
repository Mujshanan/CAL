"""CAL: Certified Automation Loop — verification, lifecycle, and governance kernel."""
from .anchoring import (
    AnchorProvider, AnchorReceipt, Ed25519Signer, EvidenceExport,
    EvidenceExportVerification, KeyRotationRecord, LedgerCheckpoint,
    append_key_rotation, publish_checkpoint, verify_anchor_receipt, verify_checkpoint,
)
from .anchor_service import (
    AnchorHTTPClient, AnchorRejected, AnchorStore, AnchorUnavailable, EvidenceRecoveryResult,
    RollbackDetected, restore_evidence_export, serve_anchor_store, verify_recovery_export,
)
from .multi_anchor import (
    MultiAnchorHTTPClient, MultiProviderEvidenceRecoveryResult,
    restore_multi_provider_evidence_export, verify_multi_provider_recovery_export,
)
from .provider_policy import (
    ProviderPolicyAdapter, ProviderPolicyCommand, ProviderPolicyCoordinator,
    ProviderPolicyReceipt, verify_provider_command, verify_provider_receipt,
)
from .provider_backup import (
    ProviderBackupManifest, ProviderBackupRejected, create_provider_backup,
    restore_provider_backup, verify_provider_backup,
)
from .provider_service import (
    HTTPProviderPolicyAdapter, ProviderPolicyStateStore, ProviderPolicyWSGIApp,
)
from .policy_store import (
    ActivationAcknowledgement, PolicyStoreRejected, WitnessPolicyStore,
    create_activation_ack,
)
from .witness_policy import (
    PolicyRejected, PolicyTransition, WitnessPolicy,
    create_policy_transition, verify_policy_transition,
)
from .witnessing import (
    CheckpointProgression, WitnessBundle, WitnessRejected, WitnessVerification,
    verify_checkpoint_progression, verify_witness_bundle,
)
from .attestation import ArtifactAttestation, ArtifactDigest, ArtifactVerification
from .candidate import CandidateManifest
from .dependency_scan import (
    DependencyScanResult, DVCDependencyComparison, compare_dvc_dependencies,
    scan_python_imports,
)
from .evidence_validity import (
    EvidenceReference, EvidenceValidity, EvidenceValidityEvaluator, EvidenceValidityResult,
)
from .contracts import (
    ExecutionResult, ExecutionStatus, RunRecord, TaskSpec, Verdict,
    VerificationResult, content_hash,
)
from .engine import CALEngine, IncompleteRun, RegistryExecutor, Verifier
from .governance import (
    AuthorizationDenied, AuthorizationEvent, AuthorizationGrant, AuthorizationService,
    OverrideAction, OverrideController, OverrideEvent, OverrideOutcome, VersionManifest,
)
from .escalation import (
    EscalationEvent, EscalationTransition, EscalationValidation, HumanApproval,
    append_escalation_event, append_human_approval, validate_escalation_event,
    validate_escalation_transition, validate_escalation_recovery, validate_human_approval,
)
from .ledger import (
    EvidenceLedger, LedgerEvent, LedgerVerification, ProcessClosureVerification,
    RunClosureVerification,
)
from .runtime import RuntimeAttestation, RuntimeFileMeasurement, RuntimeVerification
from .supervisor import (
    BundleFile, ExecutionBundle, ExecutionReceipt, StagedBundle, SupervisedProcessRunner,
)
from .lifecycle import (
    AdapterCapabilities, InvalidTransition, LifecycleEvent, RetryPolicy, TaskLifecycle, TaskState,
)

__all__ = [
    "EscalationEvent", "EscalationTransition", "EscalationValidation", "HumanApproval",
    "append_escalation_event", "append_human_approval", "validate_escalation_event",
    "validate_escalation_transition", "validate_escalation_recovery", "validate_human_approval",
    "AdapterCapabilities", "AnchorHTTPClient", "AnchorRejected", "AnchorStore",
    "MultiAnchorHTTPClient", "MultiProviderEvidenceRecoveryResult",
    "restore_multi_provider_evidence_export", "verify_multi_provider_recovery_export",
    "ProviderPolicyAdapter", "ProviderPolicyCommand", "ProviderPolicyCoordinator",
    "ProviderPolicyReceipt", "verify_provider_command", "verify_provider_receipt",
    "HTTPProviderPolicyAdapter", "ProviderPolicyStateStore", "ProviderPolicyWSGIApp",
    "ProviderBackupManifest", "ProviderBackupRejected", "create_provider_backup",
    "restore_provider_backup", "verify_provider_backup",
    "ActivationAcknowledgement", "PolicyStoreRejected", "WitnessPolicyStore",
    "create_activation_ack", "PolicyRejected", "PolicyTransition", "WitnessPolicy",
    "create_policy_transition", "verify_policy_transition",
    "CheckpointProgression", "WitnessBundle", "WitnessRejected", "WitnessVerification",
    "verify_checkpoint_progression", "verify_witness_bundle",
    "AnchorUnavailable", "EvidenceRecoveryResult", "RollbackDetected", "restore_evidence_export",
    "serve_anchor_store", "verify_recovery_export", "AnchorProvider", "AnchorReceipt",
    "Ed25519Signer", "EvidenceExport", "EvidenceExportVerification", "KeyRotationRecord",
    "LedgerCheckpoint", "append_key_rotation", "publish_checkpoint", "verify_anchor_receipt",
    "verify_checkpoint", "ArtifactAttestation", "ArtifactDigest", "ArtifactVerification",
    "CandidateManifest", "DependencyScanResult", "DVCDependencyComparison",
    "compare_dvc_dependencies", "scan_python_imports", "EvidenceReference",
    "EvidenceValidity", "EvidenceValidityEvaluator",
    "EvidenceValidityResult", "AuthorizationDenied", "AuthorizationEvent", "AuthorizationGrant",
    "AuthorizationService", "BundleFile", "CALEngine", "ExecutionBundle", "ExecutionReceipt",
    "ExecutionResult", "ExecutionStatus", "EvidenceLedger", "IncompleteRun", "InvalidTransition",
    "LedgerEvent", "LedgerVerification", "ProcessClosureVerification", "LifecycleEvent",
    "OverrideAction", "OverrideController", "OverrideEvent", "OverrideOutcome", "RegistryExecutor",
    "RetryPolicy", "RunClosureVerification", "RunRecord", "RuntimeAttestation",
    "RuntimeFileMeasurement", "RuntimeVerification", "StagedBundle", "SupervisedProcessRunner",
    "TaskLifecycle", "TaskSpec", "TaskState", "Verdict", "VerificationResult", "VersionManifest",
    "Verifier", "content_hash",
]

__version__ = "0.19.0"
