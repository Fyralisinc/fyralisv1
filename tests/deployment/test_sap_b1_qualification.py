"""Prevent repeated migration handoff failures before native topology creation."""

from pathlib import Path

import pytest

from scripts.qualify_sap_b1 import preflight


def test_sap_preflight_checks_current_inventory_and_hash_lock():
    assert len(preflight()["migration_set_digest"]) == 64


def test_sap_preflight_rejects_unlisted_migration_before_infrastructure(tmp_path):
    (tmp_path / "migrations").mkdir()
    (tmp_path / "migrations/manifest.json").write_text(
        '{"components":[{"name":"one","migrations":["one/001.sql"]}]}'
    )
    (tmp_path / "migrations/one").mkdir()
    (tmp_path / "migrations/one/001.sql").write_text("SELECT 1;")
    (tmp_path / "migrations/one/002.sql").write_text("SELECT 2;")
    with pytest.raises(ValueError, match="inventory mismatch"):
        preflight(Path(tmp_path))


def test_native_setup_resource_has_explicit_live_lane():
    from fyralis.connectors.runtime import AcquisitionLaneV1, AcquisitionResourceV1

    resource = AcquisitionResourceV1(
        tenant_id="sap_fixture_tenant",
        source_instance_id="sap_b1:FIXTURE_ALPHA",
        connector_installation_id="sap-fixture",
        installation_generation=1,
        resource_id="Items",
        lane=AcquisitionLaneV1.LIVE,
    )
    assert resource.lane == AcquisitionLaneV1.LIVE
