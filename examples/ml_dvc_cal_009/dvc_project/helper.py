"""Imported transformation deliberately omitted from the DVC stage deps for Exp 009."""


def transform_dataset(data: bytes) -> bytes:
    """Baseline identity transform; tests mutate this undeclared dependency."""
    return data
