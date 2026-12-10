"""Explicit expanded profile admission and active source composition without credentials."""

import json

import pytest

from fyralis.app.sap_b1_runtime import _approved_configuration
from fyralis.app.sap_b1_source_composition import authority_digest, parse_config
from fyralis.connectors.sap_b1.resource_catalog import RESOURCE_CATALOG
from tests.connectors.sap_b1_expanded_fixtures import expanded_config, expanded_profile
from tests.support.sap_b1_native import installation


@pytest.mark.parametrize("method", ["database", "di_api"])
def test_explicit_v3_full_catalog_public_config_and_no_version_fallback(tmp_path, method):
    configs = tuple(expanded_config(method, resource) for resource in RESOURCE_CATALOG)
    current = installation().model_copy(
        update={
            "authority_digest": authority_digest(configs[0]),
            "credential_reference": configs[0].credential_ref,
        }
    )
    path = tmp_path / "approved.json"
    path.write_text(
        json.dumps(
            {
                "installation": current.model_dump(mode="json"),
                "configs": [config.model_dump(mode="json") for config in configs],
            }
        )
    )
    approved, loaded = _approved_configuration(str(path))
    assert approved == current and loaded == configs
    assert {config.resource for config in loaded} == set(RESOURCE_CATALOG)
    assert len({authority_digest(config) for config in loaded}) == 1
    assert parse_config(configs[0].model_dump(mode="json")) == configs[0]
    for version in ["sap-b1-database-config-v2", "sap-b1-di-api-config-v2", "unknown"]:
        value = expanded_profile(method)
        value["schema_version"] = version
        with pytest.raises(ValueError):
            parse_config(value)
    altered = configs[0].model_copy(update={"stable_extract_id": "fixture:other-extract"})
    assert authority_digest(altered) != authority_digest(configs[0])


def test_expanded_cutover_admits_exact_profiles_and_rejects_mixed_versions():
    from fyralis.app.sap_b1_cutover import _configs
    from fyralis.connectors.sap_b1.real_types import REAL_CONFIG_ADAPTER
    from tests.connectors.test_sap_b1_real_contracts import profile

    configs = tuple(expanded_config(resource=resource) for resource in RESOURCE_CATALOG)
    assert _configs(configs) == configs
    with pytest.raises(ValueError):
        _configs((configs[0], configs[0]))
    with pytest.raises(ValueError):
        _configs((configs[1], REAL_CONFIG_ADAPTER.validate_python(profile())))
