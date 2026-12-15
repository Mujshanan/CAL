"""JSON Schema instance validation helpers."""

from __future__ import annotations

from typing import Any

from jsonschema import Draft202012Validator


class ContractValidationError(ValueError):
    """Raised when an instance violates its versioned JSON Schema."""

    def __init__(self, errors: list[str]):
        self.errors = tuple(errors)
        super().__init__("; ".join(errors))


def validate_instance(instance: Any, schema: dict[str, Any]) -> tuple[str, ...]:
    """Return deterministic, path-qualified Draft 2020-12 validation errors."""
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema)
    errors = []
    for error in sorted(
        validator.iter_errors(instance),
        key=lambda item: (tuple(str(part) for part in item.absolute_path), item.message),
    ):
        path = "$" + "".join(
            f"[{part}]" if isinstance(part, int) else f".{part}"
            for part in error.absolute_path
        )
        errors.append(f"{path}: {error.message}")
    return tuple(errors)


def assert_valid_instance(instance: Any, schema: dict[str, Any]) -> None:
    errors = list(validate_instance(instance, schema))
    if errors:
        raise ContractValidationError(errors)
