"""Minimal deterministic DVC stage: materialize prepared CSV from raw data."""
from pathlib import Path

from helper import transform_dataset

HERE = Path(__file__).resolve().parent


def prepare_dataset() -> Path:
    source = HERE / "raw.csv"
    destination = HERE / "dataset.csv"
    destination.write_bytes(transform_dataset(source.read_bytes()))
    return destination


if __name__ == "__main__":
    print(prepare_dataset())
