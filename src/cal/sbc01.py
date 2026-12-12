"""SBC-01: scope-bound sensitivity evidence evaluation."""
from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal
from enum import Enum
from typing import Mapping

from .contracts import Verdict, content_hash
from .verdict import CheckStatus, resolve_verdict

_DIGEST_RE = re.compile(r"^[0-9a-f]{64}$")


@dataclass(frozen=True, slots=True)
class Digest:
    value: str

    def __post_init__(self) -> None:
        if not isinstance(self.value, str) or not _DIGEST_RE.fullmatch(self.value):
            raise ValueError("digest must be 64 lowercase hexadecimal characters")


class _TypedRef:
    DOMAIN: str

    def __init__(self, digest: Digest) -> None:
        if not isinstance(digest, Digest):
            raise TypeError("digest must be a Digest")
        object.__setattr__(self, "digest", digest)

    def __setattr__(self, name: str, value: object) -> None:
        raise AttributeError("typed digest references are immutable")

    @classmethod
    def from_value(cls, value: object):
        return cls(Digest(content_hash({
            "cal_identity_domain": cls.DOMAIN,
            "schema": "cal.sbc01.identity/1",
            "value": value,
        })))

    def __eq__(self, other: object) -> bool:
        return type(self) is type(other) and self.digest == other.digest

    def __hash__(self) -> int:
        return hash((type(self), self.digest))


class StateRef(_TypedRef):
    DOMAIN = "engineering-state"


class TransitionRef(_TypedRef):
    DOMAIN = "engineering-transition"


class ParameterDomainRef(_TypedRef):
    DOMAIN = "parameter-domain"


class FESpaceRef(_TypedRef):
    DOMAIN = "finite-element-space"


class AssumptionsRef(_TypedRef):
    DOMAIN = "mathematical-assumptions"


class TheoremRef(_TypedRef):
    DOMAIN = "sensitivity-theorem"


class BoundRef(_TypedRef):
    DOMAIN = "sensitivity-bound"


@dataclass(frozen=True, slots=True)
class TransitionContext:
    current_state: StateRef
    proposed_source_state: StateRef
    proposed_target_state: StateRef
    transition: TransitionRef
    parameter_domain: ParameterDomainRef
    fe_space: FESpaceRef
    assumptions: AssumptionsRef

    def __post_init__(self) -> None:
        expected = (
            (self.current_state, StateRef),
            (self.proposed_source_state, StateRef),
            (self.proposed_target_state, StateRef),
            (self.transition, TransitionRef),
            (self.parameter_domain, ParameterDomainRef),
            (self.fe_space, FESpaceRef),
            (self.assumptions, AssumptionsRef),
        )
        if any(not isinstance(value, kind) for value, kind in expected):
            raise TypeError("transition context contains an incorrectly typed identity")


@dataclass(frozen=True, slots=True)
class SensitivityCertificateScope:
    source_state: StateRef
    target_state: StateRef
    transition: TransitionRef
    parameter_domain: ParameterDomainRef
    fe_space: FESpaceRef
    assumptions: AssumptionsRef
    theorem: TheoremRef
    bound: BoundRef
    evidence_version: int = 1

    def __post_init__(self) -> None:
        expected = (
            (self.source_state, StateRef),
            (self.target_state, StateRef),
            (self.transition, TransitionRef),
            (self.parameter_domain, ParameterDomainRef),
            (self.fe_space, FESpaceRef),
            (self.assumptions, AssumptionsRef),
            (self.theorem, TheoremRef),
            (self.bound, BoundRef),
        )
        if any(not isinstance(value, kind) for value, kind in expected):
            raise TypeError("certificate scope contains an incorrectly typed identity")
        if type(self.evidence_version) is not int or self.evidence_version < 1:
            raise ValueError("evidence_version must be a positive integer")


@dataclass(frozen=True, slots=True)
class SensitivityEvidence:
    scope: SensitivityCertificateScope
    sensitivity_error_bound: Decimal
    nonlinear_remainder_bound: Decimal

    def __post_init__(self) -> None:
        if not isinstance(self.scope, SensitivityCertificateScope):
            raise TypeError("scope must be a SensitivityCertificateScope")
        if not isinstance(self.sensitivity_error_bound, Decimal):
            raise TypeError("sensitivity_error_bound must be Decimal")
        if not isinstance(self.nonlinear_remainder_bound, Decimal):
            raise TypeError("nonlinear_remainder_bound must be Decimal")

    @property
    def certificate_hash(self) -> str:
        """Bind scope, evidence version and numerical claims into one envelope."""
        scope = self.scope
        return content_hash({
            "schema": "cal.sbc01.certificate/1",
            "scope": {
                "source_state": scope.source_state.digest.value,
                "target_state": scope.target_state.digest.value,
                "transition": scope.transition.digest.value,
                "parameter_domain": scope.parameter_domain.digest.value,
                "fe_space": scope.fe_space.digest.value,
                "assumptions": scope.assumptions.digest.value,
                "theorem": scope.theorem.digest.value,
                "bound": scope.bound.digest.value,
                "evidence_version": scope.evidence_version,
            },
            "sensitivity_error_bound": str(self.sensitivity_error_bound),
            "nonlinear_remainder_bound": str(self.nonlinear_remainder_bound),
        })


class ValidationResult(str, Enum):
    VALID = "VALID"
    INVALID = "INVALID"
    UNAVAILABLE = "UNAVAILABLE"


@dataclass(frozen=True, slots=True)
class EvidenceValidation:
    astt_transition: ValidationResult
    theorem_artifact: ValidationResult
    bound_artifact: ValidationResult
    provenance: ValidationResult
    validated_source_state: StateRef | None = None
    validated_target_state: StateRef | None = None
    validated_transition: TransitionRef | None = None
    validated_theorem: TheoremRef | None = None
    validated_bound: BoundRef | None = None
    provenance_certificate_hash: str | None = None

    def __post_init__(self) -> None:
        statuses = (
            self.astt_transition, self.theorem_artifact,
            self.bound_artifact, self.provenance,
        )
        if any(not isinstance(value, ValidationResult) for value in statuses):
            raise TypeError("validation statuses must be ValidationResult values")
        bindings = (
            (self.validated_source_state, StateRef),
            (self.validated_target_state, StateRef),
            (self.validated_transition, TransitionRef),
            (self.validated_theorem, TheoremRef),
            (self.validated_bound, BoundRef),
        )
        if any(value is not None and not isinstance(value, kind) for value, kind in bindings):
            raise TypeError("validation contains an incorrectly typed identity binding")
        digest = self.provenance_certificate_hash
        if digest is not None and (
            not isinstance(digest, str) or not _DIGEST_RE.fullmatch(digest)
        ):
            raise ValueError("provenance_certificate_hash must be a SHA-256 digest")


class CheckName(str, Enum):
    CURRENT_STATE = "current_state"
    SOURCE_STATE = "source_state"
    TARGET_STATE = "target_state"
    TRANSITION = "transition"
    PARAMETER_DOMAIN = "parameter_domain"
    FE_SPACE = "fe_space"
    ASSUMPTIONS = "assumptions"
    ASTT_TRANSITION = "astt_transition"
    ASTT_SOURCE_BINDING = "astt_source_binding"
    ASTT_TARGET_BINDING = "astt_target_binding"
    ASTT_TRANSITION_BINDING = "astt_transition_binding"
    THEOREM_ARTIFACT = "theorem_artifact"
    THEOREM_BINDING = "theorem_binding"
    BOUND_ARTIFACT = "bound_artifact"
    BOUND_BINDING = "bound_binding"
    PROVENANCE = "provenance"
    PROVENANCE_BINDING = "provenance_binding"
    SENSITIVITY_ERROR = "sensitivity_error"
    PREDICTION_MARGIN = "prediction_margin"


REQUIRED_CHECKS = frozenset(CheckName)


class ReasonCode(str, Enum):
    STALE_SOURCE_STATE = "STALE_SOURCE_STATE"
    SOURCE_STATE_MISMATCH = "SOURCE_STATE_MISMATCH"
    TARGET_STATE_MISMATCH = "TARGET_STATE_MISMATCH"
    TRANSITION_MISMATCH = "TRANSITION_MISMATCH"
    PARAMETER_DOMAIN_MISMATCH = "PARAMETER_DOMAIN_MISMATCH"
    FE_SPACE_MISMATCH = "FE_SPACE_MISMATCH"
    ASSUMPTIONS_MISMATCH = "ASSUMPTIONS_MISMATCH"
    ASTT_REJECTED_TRANSITION = "ASTT_REJECTED_TRANSITION"
    THEOREM_ARTIFACT_INVALID = "THEOREM_ARTIFACT_INVALID"
    BOUND_ARTIFACT_INVALID = "BOUND_ARTIFACT_INVALID"
    PROVENANCE_INVALID = "PROVENANCE_INVALID"
    VALIDATION_BINDING_MISMATCH = "VALIDATION_BINDING_MISMATCH"
    MISSING_EVIDENCE = "MISSING_EVIDENCE"
    INVALID_NUMERICAL_EVIDENCE = "INVALID_NUMERICAL_EVIDENCE"
    SENSITIVITY_ERROR_TOO_LARGE = "SENSITIVITY_ERROR_TOO_LARGE"
    INSUFFICIENT_MARGIN = "INSUFFICIENT_MARGIN"


@dataclass(frozen=True, slots=True)
class CheckOutcome:
    status: CheckStatus
    reason: ReasonCode | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.status, CheckStatus):
            raise TypeError("status must be a CheckStatus")
        if self.reason is not None and not isinstance(self.reason, ReasonCode):
            raise TypeError("reason must be a ReasonCode")
        if self.status is CheckStatus.OK and self.reason is not None:
            raise ValueError("OK outcomes cannot carry a failure reason")
        if self.status is not CheckStatus.OK and self.reason is None:
            raise ValueError("non-OK outcomes require a reason")

    @classmethod
    def ok(cls) -> CheckOutcome:
        return cls(CheckStatus.OK)

    @classmethod
    def violated(cls, reason: ReasonCode) -> CheckOutcome:
        return cls(CheckStatus.VIOLATED, reason)

    @classmethod
    def indeterminate(cls, reason: ReasonCode) -> CheckOutcome:
        return cls(CheckStatus.INDETERMINATE, reason)


@dataclass(frozen=True, slots=True)
class SBCPremises:
    max_sensitivity_error: Decimal
    minimum_residual_margin: Decimal
    parameter_step_norm: Decimal

    def __post_init__(self) -> None:
        values = (
            self.max_sensitivity_error,
            self.minimum_residual_margin,
            self.parameter_step_norm,
        )
        if any(not isinstance(value, Decimal) or not value.is_finite() for value in values):
            raise ValueError("SBC premises must be finite Decimal values")
        if self.max_sensitivity_error <= 0:
            raise ValueError("max_sensitivity_error must be positive")
        if self.minimum_residual_margin < 0 or self.parameter_step_norm < 0:
            raise ValueError("minimum margin and parameter step norm must be non-negative")


def _identity_check(matches: bool, reason: ReasonCode) -> CheckOutcome:
    return CheckOutcome.ok() if matches else CheckOutcome.violated(reason)


def _validation_check(
    result: ValidationResult, invalid_reason: ReasonCode
) -> CheckOutcome:
    if result is ValidationResult.VALID:
        return CheckOutcome.ok()
    if result is ValidationResult.INVALID:
        return CheckOutcome.violated(invalid_reason)
    return CheckOutcome.indeterminate(ReasonCode.MISSING_EVIDENCE)


def _binding_check(actual: object | None, expected: object, reason: ReasonCode) -> CheckOutcome:
    if actual is None:
        return CheckOutcome.indeterminate(ReasonCode.MISSING_EVIDENCE)
    return _identity_check(actual == expected, reason)


def _valid_bound(value: Decimal) -> bool:
    return isinstance(value, Decimal) and value.is_finite() and value >= 0


def evaluate_sbc01(
    premises: SBCPremises,
    context: TransitionContext,
    evidence: SensitivityEvidence,
    validation: EvidenceValidation,
    *,
    available_margin: Decimal | None,
) -> dict[CheckName, CheckOutcome]:
    """Evaluate all mandatory checks; validators must be trusted adapters."""
    scope = evidence.scope
    outcomes = {
        CheckName.CURRENT_STATE: _identity_check(
            scope.source_state == context.current_state, ReasonCode.STALE_SOURCE_STATE
        ),
        CheckName.SOURCE_STATE: _identity_check(
            scope.source_state == context.proposed_source_state,
            ReasonCode.SOURCE_STATE_MISMATCH,
        ),
        CheckName.TARGET_STATE: _identity_check(
            scope.target_state == context.proposed_target_state,
            ReasonCode.TARGET_STATE_MISMATCH,
        ),
        CheckName.TRANSITION: _identity_check(
            scope.transition == context.transition, ReasonCode.TRANSITION_MISMATCH
        ),
        CheckName.PARAMETER_DOMAIN: _identity_check(
            scope.parameter_domain == context.parameter_domain,
            ReasonCode.PARAMETER_DOMAIN_MISMATCH,
        ),
        CheckName.FE_SPACE: _identity_check(
            scope.fe_space == context.fe_space, ReasonCode.FE_SPACE_MISMATCH
        ),
        CheckName.ASSUMPTIONS: _identity_check(
            scope.assumptions == context.assumptions, ReasonCode.ASSUMPTIONS_MISMATCH
        ),
        CheckName.ASTT_TRANSITION: _validation_check(
            validation.astt_transition, ReasonCode.ASTT_REJECTED_TRANSITION
        ),
        CheckName.ASTT_SOURCE_BINDING: _binding_check(
            validation.validated_source_state, scope.source_state,
            ReasonCode.VALIDATION_BINDING_MISMATCH,
        ),
        CheckName.ASTT_TARGET_BINDING: _binding_check(
            validation.validated_target_state, scope.target_state,
            ReasonCode.VALIDATION_BINDING_MISMATCH,
        ),
        CheckName.ASTT_TRANSITION_BINDING: _binding_check(
            validation.validated_transition, scope.transition,
            ReasonCode.VALIDATION_BINDING_MISMATCH,
        ),
        CheckName.THEOREM_ARTIFACT: _validation_check(
            validation.theorem_artifact, ReasonCode.THEOREM_ARTIFACT_INVALID
        ),
        CheckName.THEOREM_BINDING: _binding_check(
            validation.validated_theorem, scope.theorem,
            ReasonCode.VALIDATION_BINDING_MISMATCH,
        ),
        CheckName.BOUND_ARTIFACT: _validation_check(
            validation.bound_artifact, ReasonCode.BOUND_ARTIFACT_INVALID
        ),
        CheckName.BOUND_BINDING: _binding_check(
            validation.validated_bound, scope.bound,
            ReasonCode.VALIDATION_BINDING_MISMATCH,
        ),
        CheckName.PROVENANCE: _validation_check(
            validation.provenance, ReasonCode.PROVENANCE_INVALID
        ),
        CheckName.PROVENANCE_BINDING: _binding_check(
            validation.provenance_certificate_hash, evidence.certificate_hash,
            ReasonCode.VALIDATION_BINDING_MISMATCH,
        ),
    }

    error = evidence.sensitivity_error_bound
    if not _valid_bound(error):
        outcomes[CheckName.SENSITIVITY_ERROR] = CheckOutcome.indeterminate(
            ReasonCode.INVALID_NUMERICAL_EVIDENCE
        )
    elif error > premises.max_sensitivity_error:
        outcomes[CheckName.SENSITIVITY_ERROR] = CheckOutcome.violated(
            ReasonCode.SENSITIVITY_ERROR_TOO_LARGE
        )
    else:
        outcomes[CheckName.SENSITIVITY_ERROR] = CheckOutcome.ok()

    remainder = evidence.nonlinear_remainder_bound
    if (
        not _valid_bound(error)
        or not _valid_bound(remainder)
        or available_margin is None
        or not isinstance(available_margin, Decimal)
        or not available_margin.is_finite()
        or available_margin < 0
    ):
        reason = (
            ReasonCode.MISSING_EVIDENCE
            if available_margin is None
            else ReasonCode.INVALID_NUMERICAL_EVIDENCE
        )
        outcomes[CheckName.PREDICTION_MARGIN] = CheckOutcome.indeterminate(reason)
    else:
        uncertainty = premises.parameter_step_norm * error + remainder
        outcomes[CheckName.PREDICTION_MARGIN] = (
            CheckOutcome.ok()
            if available_margin - uncertainty >= premises.minimum_residual_margin
            else CheckOutcome.violated(ReasonCode.INSUFFICIENT_MARGIN)
        )
    return outcomes


def resolve_sbc01_verdict(
    outcomes: Mapping[CheckName, CheckOutcome],
) -> Verdict:
    """ABSTAIN > FAIL > PASS; missing or extra mandatory keys abstain."""
    return resolve_verdict(
        {name: outcome.status for name, outcome in outcomes.items()},
        REQUIRED_CHECKS,
    )
