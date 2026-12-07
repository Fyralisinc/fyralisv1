"""Local readiness must not execute a client, resolve credentials or connect."""

import hashlib
import os
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from fyralis.connectors.sap_b1.database_odbc import Odbc18Factory
from fyralis.connectors.sap_b1.types import SapB1Failure

from .test_sap_b1_database import db_config
from .test_sap_b1_database_hana import hana as hana
from .test_sap_b1_database_metadata_v2 import config_v2


def forbidden_import(_):
    raise AssertionError("readiness executed client import")


@pytest.mark.parametrize("version", [1, 2])
def test_odbc_local_pin_verification_is_nonexecuting_and_correctable(
    monkeypatch, tmp_path, version
):
    native, bridge = tmp_path / "native.so", tmp_path / "bridge.so"
    native.write_bytes(b"native")
    bridge.write_bytes(b"bridge")
    base = db_config() if version == 1 else config_v2()
    config = base.model_copy(
        update={
            "driver_profile": base.driver_profile.model_copy(
                update={"artifact_sha256": hashlib.sha256(native.read_bytes()).hexdigest()}
            )
        }
    )
    factory = Odbc18Factory(
        str(native),
        hashlib.sha256(bridge.read_bytes()).hexdigest(),
        config.tls.ca_ref,
        hashlib.sha256(Path("/etc/ssl/certs/ca-certificates.crt").read_bytes()).hexdigest(),
    )
    monkeypatch.setattr(
        "fyralis.connectors.sap_b1.database_odbc.find_spec",
        lambda _: SimpleNamespace(origin=str(bridge)),
    )
    monkeypatch.setattr(
        "fyralis.connectors.sap_b1.database_odbc.importlib.import_module", forbidden_import
    )
    monkeypatch.setenv("SSL_CERT_FILE", "/untouched")
    assert factory.verify_local_artifacts(config) is None
    assert os.environ["SSL_CERT_FILE"] == "/untouched"
    native.write_bytes(b"unapproved artifact")
    with pytest.raises(SapB1Failure, match="database_driver_profile_mismatch"):
        factory.verify_local_artifacts(config)
    native.write_bytes(b"native")
    assert factory.verify_local_artifacts(config) is None


@pytest.mark.parametrize("version", [1, 2])
def test_hana_local_pin_verification_does_not_load_sap_materials(hana, monkeypatch, version):
    config = (
        hana.config
        if version == 1
        else config_v2("Orders", "hana").model_copy(
            update={"driver_profile": hana.config.driver_profile, "tls": hana.config.tls}
        )
    )
    original_bytecode = sys.dont_write_bytecode
    with monkeypatch.context() as scoped:
        scoped.setattr(
            "fyralis.connectors.sap_b1.database_hana.importlib.import_module", forbidden_import
        )
        assert hana.factory.verify_local_artifacts(config) is None
        assert all(event[0] == "find_spec" for event in hana.trace)
        assert sys.dont_write_bytecode == original_bytecode
        original = hana.key.read_bytes()
        hana.key.write_bytes(b"unapproved artifact")
        with pytest.raises(SapB1Failure, match="database_driver_profile_mismatch"):
            hana.factory.verify_local_artifacts(config)
        hana.key.write_bytes(original)
        assert hana.factory.verify_local_artifacts(config) is None
    assert hana.factory(config, hana.credentials).identity() == (
        config.database,
        config.schema_name,
    )
