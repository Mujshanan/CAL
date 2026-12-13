"""Bounded, fail-closed agent execution policy for CAL.

Agents propose and orchestrate only. This module owns retry/budget enforcement,
deterministic outcome reduction, pre-stamp validation, and evidence-bound records.
It does not authenticate principals, approve engineering designs, or replace the EoR.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
import hashlib
import json
import math
import re
from typing import Any, Callable, Mapping, Protocol


_SHA256 = re.compile(r"^[0-9a-f]{64}$")


class RunMode(StrEnum):
    SHADOW = "shadow"
    CERTIFIED_PILOT = "certified_pilot"


class Verdict(StrEnum):
    PASS = "PASS"
    FAIL = "FAIL"
    ABSTAIN = "ABSTAIN"


class ArtifactStatus(StrEnum):
    SHADOW_ONLY = "SHADOW_ONLY"
    DRAFT_UNVERIFIED = "DRAFT_UNVERIFIED"
    CERTIFIED = "CERTIFIED"


class ProfessionalApproval(StrEnum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"


class AgentRole(StrEnum):
    ORCHESTRATOR = "orchestrator"
    PROPOSER = "proposer"
    RUNNER_GATE = "runner_gate"
    TRIAGE_PACKAGER = "triage_packager"


class AgentOperation(StrEnum):
    LOAD_PINNED_CONFIGURATION = "load_pinned_configuration"
    INVOKE_RUNNER = "invoke_runner"
    QUEUE_TRIAGE = "queue_triage"
    EMIT_CANDIDATE = "emit_candidate"
    WRITE_MANIFEST = "write_manifest"
    STAMP_ARTIFACT = "stamp_artifact"
    CHANGE_SCOPE = "change_scope"
    CHANGE_LIMIT_TAU = "change_limit_tau"
    CHANGE_TEMPLATE_VERSION = "change_template_version"
    CHANGE_GATE_ORDER = "change_gate_order"
    CHANGE_VERDICT = "change_verdict"
    CHANGE_ENCLOSURE = "change_enclosure"
    PACKAGE_REVIEW = "package_review"


_ROLE_ALLOWLIST: dict[AgentRole, frozenset[AgentOperation]] = {
    AgentRole.ORCHESTRATOR: frozenset({
        AgentOperation.LOAD_PINNED_CONFIGURATION,
        AgentOperation.INVOKE_RUNNER,
        AgentOperation.QUEUE_TRIAGE,
    }),
    AgentRole.PROPOSER: frozenset({AgentOperation.EMIT_CANDIDATE}),
    AgentRole.RUNNER_GATE: frozenset({
        AgentOperation.WRITE_MANIFEST,
        AgentOperation.STAMP_ARTIFACT,
    }),
    AgentRole.TRIAGE_PACKAGER: frozenset({AgentOperation.PACKAGE_REVIEW}),
}


def role_allows(role: AgentRole, operation: AgentOperation) -> bool:
    """Explicit allow-list; unknown roles/operations are denied."""
    return (
        isinstance(role, AgentRole)
        and isinstance(operation, AgentOperation)
        and operation in _ROLE_ALLOWLIST[role]
    )


def require_role_permission(role: AgentRole, operation: AgentOperation) -> None:
    if not role_allows(role, operation):
        raise PermissionError(f"ROLE_OPERATION_DENIED:{role}:{operation}")


def canonical_json(value: Any) -> str:
    """Stable project-local JSON encoding; not a claim of RFC 8785 JCS."""
    def validate(item: Any, path: str = "value") -> None:
        if item is None or isinstance(item, (str, bool, int)):
            return
        if isinstance(item, float):
            if not math.isfinite(item):
                raise ValueError(f"NONFINITE_JSON_NUMBER:{path}")
            return
        if isinstance(item, (list, tuple)):
            for index, child in enumerate(item):
                validate(child, f"{path}[{index}]")
            return
        if isinstance(item, Mapping):
            for key, child in item.items():
                if not isinstance(key, str):
                    raise TypeError(f"NON_STRING_JSON_KEY:{path}")
                validate(child, f"{path}.{key}")
            return
        raise TypeError(f"UNSUPPORTED_JSON_TYPE:{path}:{type(item).__name__}")

    validate(value)
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"),
        ensure_ascii=False, allow_nan=False,
    )


def sha256_json(value: Any) -> str:
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


@dataclass(frozen=True, slots=True)
class PinnedExecutionConfig:
    run_id: str
    template_id: str
    template_version: str
    preset_id: str
    run_mode: RunMode
    limit_tau: float
    max_splits: int
    max_probes: int
    max_local: int
    max_agent_retries: int = 1

    def __post_init__(self) -> None:
        for name in ("run_id", "template_id", "template_version", "preset_id"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name.upper()}_REQUIRED")
        if not isinstance(self.run_mode, RunMode):
            raise TypeError("RUN_MODE_INVALID")
        if isinstance(self.limit_tau, bool) or not isinstance(self.limit_tau, (int, float)):
            raise TypeError("LIMIT_TAU_INVALID")
        if not math.isfinite(self.limit_tau) or self.limit_tau <= 0:
            raise ValueError("LIMIT_TAU_MUST_BE_POSITIVE_FINITE")
        for name in ("max_splits", "max_probes", "max_local"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise ValueError(f"{name.upper()}_MUST_BE_POSITIVE_INTEGER")
        if (
            isinstance(self.max_agent_retries, bool)
            or not isinstance(self.max_agent_retries, int)
            or self.max_agent_retries < 0
            or self.max_agent_retries > 1
        ):
            raise ValueError("MAX_AGENT_RETRIES_MUST_BE_ZERO_OR_ONE")


@dataclass(slots=True)
class BudgetLedger:
    config: PinnedExecutionConfig
    splits_used: int = 0
    probes_used: int = 0
    local_used: int = 0
    budget_violation: bool = False

    def _consume(self, field_name: str, maximum: int) -> bool:
        used = getattr(self, field_name)
        if used >= maximum:
            self.budget_violation = True
            return False
        setattr(self, field_name, used + 1)
        return True

    def consume_split(self) -> bool:
        return self._consume("splits_used", self.config.max_splits)

    def consume_probe(self) -> bool:
        return self._consume("probes_used", self.config.max_probes)

    def consume_local(self) -> bool:
        return self._consume("local_used", self.config.max_local)

    @property
    def exhausted(self) -> bool:
        """True only after an operation attempted to exceed a configured cap."""
        return self.budget_violation

    @property
    def snapshot(self) -> dict[str, int]:
        return {
            "splits_used": self.splits_used,
            "max_splits": self.config.max_splits,
            "probes_used": self.probes_used,
            "max_probes": self.config.max_probes,
            "local_used": self.local_used,
            "max_local": self.config.max_local,
            "budget_violation": int(self.budget_violation),
        }


class TransientIOError(Exception):
    """An explicitly classified transient I/O failure eligible for one retry."""


class RunnerTimeoutError(Exception):
    """A runner timeout eligible for one retry while budget remains."""


class MalformedProposalError(Exception):
    """Malformed proposer output; eligible for one bounded proposer retry."""


class DeterministicEngineeringError(Exception):
    """A deterministic engineering error; never retry."""


@dataclass(frozen=True, slots=True)
class CandidateProposal:
    candidate_id: str
    params: Mapping[str, float]
    box_radii: Mapping[str, float]
    confidence: float

    def validate(self) -> None:
        if not isinstance(self.candidate_id, str) or not self.candidate_id.strip():
            raise MalformedProposalError("CANDIDATE_ID_REQUIRED")
        if not isinstance(self.params, Mapping) or not self.params:
            raise MalformedProposalError("CANDIDATE_PARAMS_REQUIRED")
        if not isinstance(self.box_radii, Mapping) or not self.box_radii:
            raise MalformedProposalError("CANDIDATE_BOX_RADII_REQUIRED")
        if set(self.params) != set(self.box_radii):
            raise MalformedProposalError("CANDIDATE_BOX_AXES_MISMATCH")
        for name, values, nonnegative in (
            ("params", self.params, False),
            ("box_radii", self.box_radii, True),
        ):
            for key, value in values.items():
                if not isinstance(key, str) or not key:
                    raise MalformedProposalError(f"{name.upper()}_KEY_INVALID")
                if isinstance(value, bool) or not isinstance(value, (int, float)):
                    raise MalformedProposalError(f"{name.upper()}_VALUE_INVALID")
                if not math.isfinite(value) or (nonnegative and value < 0):
                    raise MalformedProposalError(f"{name.upper()}_VALUE_NONFINITE_OR_NEGATIVE")
        if (
            isinstance(self.confidence, bool)
            or not isinstance(self.confidence, (int, float))
            or not math.isfinite(self.confidence)
            or not 0 <= self.confidence <= 1
        ):
            raise MalformedProposalError("CANDIDATE_CONFIDENCE_INVALID")


@dataclass(frozen=True, slots=True)
class DeterministicEvidence:
    code_ok: bool
    center_dcr: float
    slack: float
    resolved: bool
    reason_codes: tuple[str, ...]
    evidence: Mapping[str, Any]

    def validate(self) -> None:
        if not isinstance(self.code_ok, bool) or not isinstance(self.resolved, bool):
            raise ValueError("RUNNER_BOOLEAN_FIELDS_INVALID")
        for name, value in (("center_dcr", self.center_dcr), ("slack", self.slack)):
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError(f"RUNNER_{name.upper()}_INVALID")
            if not math.isfinite(value) or value < 0:
                raise ValueError(f"RUNNER_{name.upper()}_NONFINITE_OR_NEGATIVE")
        if not isinstance(self.reason_codes, tuple) or any(
            not isinstance(code, str) or not code.strip() for code in self.reason_codes
        ):
            raise ValueError("RUNNER_REASON_CODES_INVALID")
        if not isinstance(self.evidence, Mapping):
            raise ValueError("RUNNER_EVIDENCE_MUST_BE_MAPPING")
        # Also rejects NaN, infinity, unsupported objects, and non-string keys.
        canonical_json(dict(self.evidence))


class Proposer(Protocol):
    def __call__(self) -> CandidateProposal: ...


class Runner(Protocol):
    def __call__(
        self, candidate: CandidateProposal, consume_split: Callable[[], bool]
    ) -> DeterministicEvidence: ...


@dataclass(frozen=True, slots=True)
class ExecutionDecision:
    run_id: str
    candidate_id: str
    verdict: Verdict
    worst_case_dcr: float | None
    reason_codes: tuple[str, ...]
    evidence_sha256: str | None
    budget: Mapping[str, int]
    retries_used: int


def combine_verdicts(verdicts: tuple[Verdict, ...] | list[Verdict]) -> Verdict:
    """ABSTAIN dominates FAIL, which dominates PASS."""
    if any(not isinstance(verdict, Verdict) for verdict in verdicts):
        raise TypeError("VERDICT_COLLECTION_CONTAINS_INVALID_VALUE")
    if not verdicts:
        return Verdict.ABSTAIN
    if any(v is Verdict.ABSTAIN for v in verdicts):
        return Verdict.ABSTAIN
    if any(v is Verdict.FAIL for v in verdicts):
        return Verdict.FAIL
    return Verdict.PASS


class AgentExecutionController:
    """Enforce pinned configuration, role boundaries, budgets, and bounded retries."""

    def __init__(self, config: PinnedExecutionConfig):
        self.config = config
        self.budgets = BudgetLedger(config)

    def _abstain(
        self, candidate_id: str, reason: str, retries: int
    ) -> ExecutionDecision:
        return ExecutionDecision(
            run_id=self.config.run_id,
            candidate_id=candidate_id or "UNKNOWN_CANDIDATE",
            verdict=Verdict.ABSTAIN,
            worst_case_dcr=None,
            reason_codes=(reason,),
            evidence_sha256=None,
            budget=self.budgets.snapshot,
            retries_used=retries,
        )

    def execute_one(
        self,
        proposer: Proposer,
        runner: Runner,
        *,
        min_confidence: float = 0.0,
    ) -> ExecutionDecision:
        require_role_permission(AgentRole.ORCHESTRATOR, AgentOperation.LOAD_PINNED_CONFIGURATION)
        require_role_permission(AgentRole.ORCHESTRATOR, AgentOperation.INVOKE_RUNNER)
        require_role_permission(AgentRole.PROPOSER, AgentOperation.EMIT_CANDIDATE)
        require_role_permission(AgentRole.RUNNER_GATE, AgentOperation.STAMP_ARTIFACT)

        if not callable(proposer) or not callable(runner):
            return self._abstain("UNKNOWN_CANDIDATE", "INVALID_AGENT_CALLBACK", 0)
        if (
            isinstance(min_confidence, bool)
            or not isinstance(min_confidence, (int, float))
            or not math.isfinite(min_confidence)
            or not 0 <= min_confidence <= 1
        ):
            return self._abstain("UNKNOWN_CANDIDATE", "INVALID_MIN_CONFIDENCE", 0)

        retries = 0
        candidate: CandidateProposal | None = None
        while True:
            try:
                proposed = proposer()
                if not isinstance(proposed, CandidateProposal):
                    raise MalformedProposalError("PROPOSER_OUTPUT_TYPE_INVALID")
                proposed.validate()
                candidate = proposed
                if candidate.confidence < min_confidence:
                    return self._abstain(candidate.candidate_id, "LOW_CONFIDENCE", retries)
                break
            except MalformedProposalError as exc:
                if retries < self.config.max_agent_retries and self.budgets.probes_used < self.config.max_probes:
                    retries += 1
                    continue
                return self._abstain("UNKNOWN_CANDIDATE", str(exc) or "MALFORMED_PROPOSAL", retries)
            except (TransientIOError, RunnerTimeoutError) as exc:
                if retries < self.config.max_agent_retries and self.budgets.probes_used < self.config.max_probes:
                    retries += 1
                    continue
                return self._abstain("UNKNOWN_CANDIDATE", type(exc).__name__.upper(), retries)
            except DeterministicEngineeringError as exc:
                return ExecutionDecision(
                    self.config.run_id, "UNKNOWN_CANDIDATE", Verdict.FAIL, None,
                    ("DETERMINISTIC_ENGINEERING_ERROR", type(exc).__name__),
                    None, self.budgets.snapshot, retries,
                )
            except Exception as exc:  # noqa: BLE001 - unclassified agent errors fail closed
                return self._abstain(
                    "UNKNOWN_CANDIDATE", f"PROPOSER_ERROR:{type(exc).__name__}", retries
                )

        # A probe/local unit is consumed for each deterministic runner attempt.
        # A failed attempt may be retried once, but every retry consumes fresh budget.
        while True:
            if not self.budgets.consume_probe() or not self.budgets.consume_local():
                return self._abstain(candidate.candidate_id, "BUDGET_EXHAUSTED", retries)
            try:
                result = runner(candidate, self.budgets.consume_split)
            except (TransientIOError, RunnerTimeoutError) as exc:
                if (
                    retries < self.config.max_agent_retries
                    and self.budgets.probes_used < self.config.max_probes
                    and self.budgets.local_used < self.config.max_local
                ):
                    retries += 1
                    continue
                return self._abstain(candidate.candidate_id, type(exc).__name__.upper(), retries)
            except DeterministicEngineeringError as exc:
                return ExecutionDecision(
                    self.config.run_id, candidate.candidate_id, Verdict.FAIL, None,
                    ("DETERMINISTIC_ENGINEERING_ERROR", type(exc).__name__),
                    None, self.budgets.snapshot, retries,
                )
            except Exception as exc:  # noqa: BLE001 - unclassified runner errors fail closed
                return self._abstain(
                    candidate.candidate_id, f"RUNNER_ERROR:{type(exc).__name__}", retries
                )
            break

        if self.budgets.exhausted:
            return self._abstain(candidate.candidate_id, "BUDGET_EXHAUSTED", retries)

        if not isinstance(result, DeterministicEvidence):
            return self._abstain(candidate.candidate_id, "RUNNER_OUTPUT_TYPE_INVALID", retries)
        try:
            result.validate()
        except (TypeError, ValueError) as exc:
            return self._abstain(candidate.candidate_id, f"INVALID_RUNNER_EVIDENCE:{exc}", retries)

        worst_case = float(result.center_dcr) + float(result.slack)
        if not math.isfinite(worst_case):
            return self._abstain(candidate.candidate_id, "NONFINITE_ENCLOSURE", retries)
        if not result.resolved:
            verdict = Verdict.ABSTAIN
            reasons = result.reason_codes or ("UNRESOLVED_ENGINEERING_CHECK",)
        elif not result.code_ok or worst_case > self.config.limit_tau:
            verdict = Verdict.FAIL
            reasons = result.reason_codes or (
                "DETERMINISTIC_CHECK_FAILED" if not result.code_ok else "ENCLOSURE_LIMIT_EXCEEDED",
            )
        else:
            verdict = Verdict.PASS
            reasons = result.reason_codes
        return ExecutionDecision(
            run_id=self.config.run_id,
            candidate_id=candidate.candidate_id,
            verdict=verdict,
            worst_case_dcr=worst_case,
            reason_codes=tuple(reasons),
            evidence_sha256=sha256_json(dict(result.evidence)),
            budget=self.budgets.snapshot,
            retries_used=retries,
        )



@dataclass(frozen=True, slots=True)
class StampedArtifactRecord:
    run_id: str
    template_id: str
    template_version: str
    preset_id: str
    run_mode: RunMode
    verdict: Verdict
    artifact_status: ArtifactStatus
    eligible_for_retrain: bool
    reason_codes: tuple[str, ...]
    manifest_sha256: str
    evidence_sha256: str
    professional_approval: ProfessionalApproval = ProfessionalApproval.PENDING


def stamp_artifact_status(
    run_mode: RunMode,
    verdict: Verdict,
    *,
    template_approved: bool,
    evidence_valid: bool,
) -> ArtifactStatus:
    if run_mode is RunMode.SHADOW:
        return ArtifactStatus.SHADOW_ONLY
    if (
        run_mode is RunMode.CERTIFIED_PILOT
        and verdict is Verdict.PASS
        and template_approved
        and evidence_valid
    ):
        return ArtifactStatus.CERTIFIED
    return ArtifactStatus.DRAFT_UNVERIFIED


def create_stamped_record(
    config: PinnedExecutionConfig,
    decision: ExecutionDecision,
    *,
    template_approved: bool,
    human_audited: bool = False,
) -> StampedArtifactRecord:
    if decision.run_id != config.run_id:
        raise ValueError("DECISION_RUN_ID_MISMATCH")
    if not isinstance(decision.verdict, Verdict):
        raise ValueError("DECISION_VERDICT_INVALID")
    if not isinstance(decision.candidate_id, str) or not decision.candidate_id.strip():
        raise ValueError("DECISION_CANDIDATE_ID_REQUIRED")
    if not isinstance(decision.reason_codes, tuple) or any(
        not isinstance(code, str) or not code.strip() for code in decision.reason_codes
    ):
        raise ValueError("DECISION_REASON_CODES_INVALID")
    if decision.verdict in {Verdict.FAIL, Verdict.ABSTAIN} and not decision.reason_codes:
        raise ValueError("NONPASS_DECISION_REQUIRES_REASON_CODE")
    if decision.worst_case_dcr is not None and (
        isinstance(decision.worst_case_dcr, bool)
        or not isinstance(decision.worst_case_dcr, (int, float))
        or not math.isfinite(decision.worst_case_dcr)
        or decision.worst_case_dcr < 0
    ):
        raise ValueError("DECISION_ENCLOSURE_INVALID")
    if decision.verdict is Verdict.PASS and (
        decision.worst_case_dcr is None or decision.worst_case_dcr > config.limit_tau
    ):
        raise ValueError("PASS_ENCLOSURE_DOES_NOT_SATISFY_PINNED_LIMIT")
    if not isinstance(decision.budget, Mapping):
        raise ValueError("DECISION_BUDGET_INVALID")
    expected_budget = {
        "max_splits": config.max_splits,
        "max_probes": config.max_probes,
        "max_local": config.max_local,
    }
    for field_name, expected in expected_budget.items():
        if decision.budget.get(field_name) != expected:
            raise ValueError(f"DECISION_BUDGET_CONFIG_MISMATCH:{field_name}")
        used_name = field_name.replace("max_", "") + "_used"
        used = decision.budget.get(used_name)
        if isinstance(used, bool) or not isinstance(used, int) or not 0 <= used <= expected:
            raise ValueError(f"DECISION_BUDGET_COUNTER_INVALID:{used_name}")
    if decision.budget.get("budget_violation") not in (0, 1):
        raise ValueError("DECISION_BUDGET_VIOLATION_FLAG_INVALID")
    if decision.budget.get("budget_violation") == 1 and decision.verdict is not Verdict.ABSTAIN:
        raise ValueError("BUDGET_VIOLATION_MUST_ABSTAIN")
    if not isinstance(template_approved, bool) or not isinstance(human_audited, bool):
        raise TypeError("STAMP_FLAGS_MUST_BE_BOOLEAN")
    if decision.verdict is Verdict.PASS and not _SHA256.fullmatch(decision.evidence_sha256 or ""):
        raise ValueError("PASS_REQUIRES_VALID_EVIDENCE_SHA256")
    if decision.verdict is not Verdict.PASS and decision.evidence_sha256 is not None:
        if not _SHA256.fullmatch(decision.evidence_sha256):
            raise ValueError("EVIDENCE_SHA256_INVALID")
    eligible = decision.verdict is Verdict.PASS and human_audited
    evidence_hash = decision.evidence_sha256 or sha256_json({
        "run_id": config.run_id, "candidate_id": decision.candidate_id,
        "verdict": decision.verdict.value, "reason_codes": list(decision.reason_codes),
    })
    payload = {
        "schema": "cal.agent_execution_record.v1",
        "run_id": config.run_id,
        "template_id": config.template_id,
        "template_version": config.template_version,
        "preset_id": config.preset_id,
        "run_mode": config.run_mode.value,
        "verdict": decision.verdict.value,
        "artifact_status": stamp_artifact_status(
            config.run_mode, decision.verdict,
            template_approved=template_approved,
            evidence_valid=bool(_SHA256.fullmatch(evidence_hash)),
        ).value,
        "eligible_for_retrain": eligible,
        "reason_codes": list(decision.reason_codes),
        "evidence_sha256": evidence_hash,
        "budget": dict(decision.budget),
        "worst_case_dcr": decision.worst_case_dcr,
        "candidate_id": decision.candidate_id,
    }
    record = StampedArtifactRecord(
        run_id=config.run_id,
        template_id=config.template_id,
        template_version=config.template_version,
        preset_id=config.preset_id,
        run_mode=config.run_mode,
        verdict=decision.verdict,
        artifact_status=ArtifactStatus(payload["artifact_status"]),
        eligible_for_retrain=eligible,
        reason_codes=tuple(decision.reason_codes),
        manifest_sha256=sha256_json(payload),
        evidence_sha256=evidence_hash,
    )
    validate_pre_stamp(record, manifest_payload=payload)
    return record



@dataclass(frozen=True, slots=True)
class QuarantinedRecord:
    """Separate fail-closed record for malformed input that cannot be pre-stamped."""

    run_id: str | None
    template_id: str | None
    template_version: str | None
    preset_id: str | None
    verdict: Verdict
    artifact_status: ArtifactStatus
    eligible_for_retrain: bool
    reason_codes: tuple[str, ...]
    source_manifest_sha256: str | None
    quarantine_sha256: str


def quarantine_invalid_record(
    raw_record: Mapping[str, Any], *, reason_code: str
) -> QuarantinedRecord:
    """Quarantine malformed input without pretending its original manifest is valid.

    The quarantine digest is computed over the observed safe identity fields and
    validation reason. The source manifest is retained only if it is syntactically
    a SHA-256 digest; it is never represented as verified.
    """
    if not isinstance(raw_record, Mapping):
        raw_record = {"unparseable_record_type": type(raw_record).__name__}
    if not isinstance(reason_code, str) or not reason_code.strip():
        raise ValueError("QUARANTINE_REASON_REQUIRED")

    def identity(name: str) -> str | None:
        value = raw_record.get(name)
        return value if isinstance(value, str) and value.strip() else None

    source_manifest = raw_record.get("manifest_sha256")
    if not isinstance(source_manifest, str) or not _SHA256.fullmatch(source_manifest):
        source_manifest = None
    try:
        observed_hash = sha256_json(dict(raw_record))
    except (TypeError, ValueError):
        observed_hash = None
    payload = {
        "schema": "cal.quarantined_agent_record.v1",
        "run_id": identity("run_id"),
        "template_id": identity("template_id"),
        "template_version": identity("template_version"),
        "preset_id": identity("preset_id"),
        "verdict": Verdict.ABSTAIN.value,
        "artifact_status": ArtifactStatus.DRAFT_UNVERIFIED.value,
        "eligible_for_retrain": False,
        "reason_codes": [reason_code],
        "source_manifest_sha256": source_manifest,
        "observed_record_sha256": observed_hash,
    }
    return QuarantinedRecord(
        run_id=payload["run_id"],
        template_id=payload["template_id"],
        template_version=payload["template_version"],
        preset_id=payload["preset_id"],
        verdict=Verdict.ABSTAIN,
        artifact_status=ArtifactStatus.DRAFT_UNVERIFIED,
        eligible_for_retrain=False,
        reason_codes=(reason_code,),
        source_manifest_sha256=source_manifest,
        quarantine_sha256=sha256_json(payload),
    )


def validate_pre_stamp(
    record: StampedArtifactRecord, *, manifest_payload: Mapping[str, Any]
) -> None:
    """Raise on any pre-stamp invariant violation or manifest mismatch."""
    required = (
        record.run_id, record.template_id, record.template_version, record.preset_id,
        record.manifest_sha256, record.evidence_sha256,
    )
    if any(not isinstance(value, str) or not value.strip() for value in required):
        raise ValueError("PRESTAMP_REQUIRED_FIELD_MISSING")
    if not isinstance(record.run_mode, RunMode):
        raise ValueError("PRESTAMP_RUN_MODE_INVALID")
    if not isinstance(record.verdict, Verdict):
        raise ValueError("PRESTAMP_VERDICT_INVALID")
    if not isinstance(record.artifact_status, ArtifactStatus):
        raise ValueError("PRESTAMP_ARTIFACT_STATUS_INVALID")
    if not isinstance(record.eligible_for_retrain, bool):
        raise ValueError("PRESTAMP_RETRAIN_FLAG_INVALID")
    if not isinstance(record.professional_approval, ProfessionalApproval):
        raise ValueError("PRESTAMP_PROFESSIONAL_APPROVAL_INVALID")
    if not isinstance(record.reason_codes, tuple) or any(
        not isinstance(code, str) or not code.strip() for code in record.reason_codes
    ):
        raise ValueError("PRESTAMP_REASON_CODES_INVALID")
    if not _SHA256.fullmatch(record.manifest_sha256):
        raise ValueError("PRESTAMP_MANIFEST_SHA256_INVALID")
    if not _SHA256.fullmatch(record.evidence_sha256):
        raise ValueError("PRESTAMP_EVIDENCE_SHA256_INVALID")
    if record.run_mode is RunMode.SHADOW and record.artifact_status is not ArtifactStatus.SHADOW_ONLY:
        raise ValueError("SHADOW_STATUS_INVARIANT_VIOLATION")
    if record.run_mode is RunMode.CERTIFIED_PILOT and record.verdict in {Verdict.ABSTAIN, Verdict.FAIL}:
        if record.artifact_status is not ArtifactStatus.DRAFT_UNVERIFIED:
            raise ValueError("NONPASS_PILOT_STATUS_INVARIANT_VIOLATION")
    if record.artifact_status is ArtifactStatus.CERTIFIED and not (
        record.run_mode is RunMode.CERTIFIED_PILOT and record.verdict is Verdict.PASS
    ):
        raise ValueError("INVALID_CERTIFIED_STAMP")
    if record.verdict is Verdict.ABSTAIN and record.eligible_for_retrain:
        raise ValueError("ABSTAIN_RETRAINING_CONTAMINATION")
    if record.verdict is not Verdict.PASS and record.eligible_for_retrain:
        raise ValueError("NONPASS_RETRAINING_CONTAMINATION")
    expected = sha256_json(dict(manifest_payload))
    if expected != record.manifest_sha256:
        raise ValueError("PRESTAMP_MANIFEST_HASH_MISMATCH")
    for field_name in (
        "run_id", "template_id", "template_version", "preset_id", "evidence_sha256",
    ):
        if manifest_payload.get(field_name) != getattr(record, field_name):
            raise ValueError(f"PRESTAMP_MANIFEST_BINDING_MISMATCH:{field_name}")
    if manifest_payload.get("run_mode") != record.run_mode.value:
        raise ValueError("PRESTAMP_MANIFEST_BINDING_MISMATCH:run_mode")
    if manifest_payload.get("verdict") != record.verdict.value:
        raise ValueError("PRESTAMP_MANIFEST_BINDING_MISMATCH:verdict")
    if manifest_payload.get("artifact_status") != record.artifact_status.value:
        raise ValueError("PRESTAMP_MANIFEST_BINDING_MISMATCH:artifact_status")
    if manifest_payload.get("eligible_for_retrain") is not record.eligible_for_retrain:
        raise ValueError("PRESTAMP_MANIFEST_BINDING_MISMATCH:eligible_for_retrain")
    if manifest_payload.get("reason_codes") != list(record.reason_codes):
        raise ValueError("PRESTAMP_MANIFEST_BINDING_MISMATCH:reason_codes")


__all__ = [
    "AgentExecutionController", "AgentOperation", "AgentRole", "ArtifactStatus",
    "BudgetLedger", "CandidateProposal", "DeterministicEngineeringError",
    "DeterministicEvidence", "ExecutionDecision", "MalformedProposalError",
    "PinnedExecutionConfig", "ProfessionalApproval", "RunMode", "RunnerTimeoutError",
    "QuarantinedRecord", "StampedArtifactRecord", "TransientIOError", "Verdict", "canonical_json",
    "combine_verdicts", "create_stamped_record", "require_role_permission",
    "role_allows", "sha256_json", "stamp_artifact_status", "validate_pre_stamp",
    "quarantine_invalid_record",
]
