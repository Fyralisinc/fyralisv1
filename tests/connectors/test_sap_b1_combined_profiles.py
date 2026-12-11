"""Independent version inventories survive consolidation of transport catalogs."""

import pytest
from pydantic import ValidationError

from fyralis.connectors.sap_b1.mapping import WORKFLOWS_PROFILE_V1, native_record_key_v2
from fyralis.connectors.sap_b1.real_types import REAL_CONFIG_ADAPTER
from fyralis.connectors.sap_b1.resource_catalog import resource_record_key
from tests.connectors.sap_b1_expanded_fixtures import EXPANDED_RESOURCES, expanded_config
from tests.connectors.test_sap_b1_real_contracts import profile


@pytest.mark.parametrize("method", ["database", "di_api"])
def test_workflow_only_resource_stays_available_without_implicitly_expanding_v3(method):
    reader = "query_set_version" if method == "database" else "enumeration_version"
    config = REAL_CONFIG_ADAPTER.validate_python(
        {
            **profile(method, "InventoryPostings"),
            "profile_version": WORKFLOWS_PROFILE_V1,
            "projection_version": "sap-b1-workflows-core-v1",
            reader: "sap-b1-workflows-select-v1",
        }
    )
    assert config.resource == "InventoryPostings"
    assert native_record_key_v2(config.resource, config.profile_version) == "DocEntry"
    assert resource_record_key(config.resource, {"DocumentEntry": 9}) == "9"
    with pytest.raises(ValueError):
        resource_record_key(config.resource, {"DocEntry": 9})
    with pytest.raises(ValidationError):
        expanded_config(method, "InventoryPostings")
    assert len(EXPANDED_RESOURCES) == 34
    for resource in EXPANDED_RESOURCES:
        assert expanded_config(method, resource).resource == resource
