from cal import __version__


def test_package_version_is_declared() -> None:
    assert __version__ == "0.19.0"
