"""Helper intentionally omitted from the DVC stage dependency list."""
from pathlib import Path


def read_source(path: Path) -> bytes:
    return path.read_bytes()
