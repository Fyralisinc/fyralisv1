"""Prevent helper metadata SQL from drifting from selected native table/key changes."""

import json
from pathlib import Path

import pytest

from fyralis.connectors.sap_b1.database_metadata_v3 import (
    metadata_query_for_resource_v3,
    validate_selected_metadata_v3,
)
from fyralis.connectors.sap_b1.resource_catalog import RESOURCE_CATALOG
from fyralis.connectors.sap_b1.types import SapB1Failure
from tests.connectors.sap_b1_expanded_fixtures import selected_metadata_v3

ROOT = Path(__file__).resolve().parents[2]
EMBEDDED = json.loads((ROOT / "services/sap-b1-di-helper/expanded_metadata_v3.json").read_text())


@pytest.mark.parametrize("resource", RESOURCE_CATALOG)
@pytest.mark.parametrize("engine", ["sqlserver", "hana"])
def test_helper_embedded_metadata_matches_current_selected_columns_and_primary_keys(
    resource, engine
):
    sql, parameters = metadata_query_for_resource_v3(resource, engine, "COMPANY", sdk_text=True)
    assert parameters == ()
    assert EMBEDDED[resource][engine].replace("{schema}", "COMPANY") == sql
    rows = selected_metadata_v3(resource, engine)
    validate_selected_metadata_v3(resource, engine, rows)
    with pytest.raises(SapB1Failure):
        validate_selected_metadata_v3(resource, engine, rows[:-1])
    changed = (*rows[0][:7], False, False)
    with pytest.raises(SapB1Failure):
        validate_selected_metadata_v3(resource, engine, (changed, *rows[1:]))
