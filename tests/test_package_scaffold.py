from cal import __version__
from cal.external_assurance import ExternalAssuranceService, PROTOCOL


def test_package_version_is_declared() -> None:
    assert __version__ == "0.19.0"


def test_legacy_external_assurance_import_is_available() -> None:
    assert PROTOCOL == "cal.external-assurance/1"
    assert ExternalAssuranceService.__name__ == "ExternalAssuranceService"
