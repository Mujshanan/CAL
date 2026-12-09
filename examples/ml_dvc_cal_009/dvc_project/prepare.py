"""Minimal deterministic DVC stage with an intentionally undeclared helper import."""
from pathlib import Path

from helper import read_source

HERE = Path(__file__).resolve().parent


def prepare_dataset() -> Path:
    source = HERE / "raw.csv"
    destination = HERE / "dataset.csv"
    destination.write_bytes(read_source(source))
    return destination


if __name__ == "__main__":
    print(prepare_dataset())
