"""Production and literal-loopback origins share the same narrow page/data-source contract."""

import pytest
from pydantic import SecretStr

from fyralis.app.source_activation_notion import NotionActivationBindingProviderV1
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceSecretReferenceV1,
)
from fyralis.connectors.http import SourceHttpClient, SourceHttpLimitsV1, SourceRuntimeCredentialV1
from fyralis.connectors.notion.governed import (
    NotionProviderFreeAcquisitionConfigV1,
    NotionProviderFreeDataSourceConfigV1,
)
from fyralis.connectors.notion.managed_acquisition import ManagedNotionResourceClientV2
from fyralis.connectors.notion.managed_types import managed_notion_authority_v2
from fyralis.connectors.notion.types import NotionRuntimeCredentialV1
from fyralis.connectors.runtime import InMemoryRawBroker, InMemoryRawObjectStore
from tests.app.test_source_activation_notion import NOW, Authorities, State
from tests.connectors.test_notion_data_source_acquisition import _authority as table_authority
from tests.connectors.test_notion_governed_acquisition import _authority as page_authority
from tests.connectors.test_notion_managed_acquisition import _config


def configure(family, origin):
    if family == "pages":
        return NotionProviderFreeAcquisitionConfigV1(
            authority=page_authority(),
            base_url=origin,
            notion_version="2022-06-28",
            http_limits=SourceHttpLimitsV1(),
        )
    return NotionProviderFreeDataSourceConfigV1(
        authority=table_authority(),
        base_url=origin,
        notion_version="2025-09-03",
        http_limits=SourceHttpLimitsV1(),
    )


@pytest.mark.parametrize("family", ["pages", "data_sources"])
@pytest.mark.parametrize(
    "origin",
    [
        "https://api.notion.com",
        "https://api.notion.com/",
        "http://127.0.0.1:43123",
        "http://[::1]:43123",
    ],
)
def test_exact_production_or_literal_loopback_origin_is_accepted(family, origin):
    assert configure(family, origin).base_url == origin.rstrip("/")


@pytest.mark.parametrize("family", ["pages", "data_sources"])
@pytest.mark.parametrize(
    "origin",
    [
        "https://other.invalid",
        "https://api.notion.com.evil.invalid",
        "http://192.0.2.1:43123",
        "http://localhost:43123",
        "https://api.notion.com:444",
        "https://api.notion.com:443",
        "https://user@api.notion.com",
        "https://user:synthetic@api.notion.com",
        "https://api.notion.com/v1",
        "https://api.notion.com?query=x",
        "https://api.notion.com#fragment",
        "http://api.notion.com",
        "http://127.0.0.1",
        "http://127.0.0.1:43123/path",
        "http://user@127.0.0.1:43123",
        "http://127.0.0.1:43123?query=x",
    ],
)
def test_other_origin_forms_remain_rejected(family, origin):
    with pytest.raises(ValueError):
        configure(family, origin)


def test_data_source_only_managed_router_and_actual_binding_construct_on_production_without_network(
    monkeypatch,
):
    def forbidden(*_args, **_kwargs):
        raise AssertionError("construction attempted a provider request")

    monkeypatch.setattr(SourceHttpClient, "get", forbidden)
    monkeypatch.setattr(SourceHttpClient, "post_json", forbidden)
    config = _config("https://api.notion.com").model_copy(update={"selected_pages": ()})
    authority = managed_notion_authority_v2(config)
    router = ManagedNotionResourceClientV2(
        config,
        NotionRuntimeCredentialV1(secret=SecretStr("synthetic")),
        current_authority=lambda: authority,
    )
    router.assert_current_authority()
    assert router._pages is None and router._tables is not None
    lifecycle = SourceConnectionLifecycleV1(
        connector_installation_id=config.connector_installation_id,
        installation_generation=config.installation_generation,
        canary_item_limit=10,
    )
    generation = config.installation_generation
    lifecycle.record_authorization_ready(
        installation_generation=generation,
        secret_reference=SourceSecretReferenceV1(secret_id="secret://synthetic/notion/token"),
    )
    lifecycle.record_authority_verified(
        installation_generation=generation, authority_reference=config.expected_workspace_identity
    )
    lifecycle.record_scope_selected(installation_generation=generation, scope_ids=config.scope_ids)
    lifecycle.record_bounded_canary_passed(installation_generation=generation, item_count=1)
    lifecycle.record_ready(installation_generation=generation)
    lifecycle.activate(installation_generation=generation)
    state, authorities = State(), Authorities()
    issued = []
    provider = NotionActivationBindingProviderV1(
        state=state,
        authorities=authorities,
        record_ingestion_authorization=lambda **values: issued.append(values),
        load_enabled=lambda: config,
        load_lifecycle=lambda _: lifecycle,
        resolve_credential=lambda: SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
        credential_reference="secret://synthetic/notion/token",
        objects=InMemoryRawObjectStore(),
        broker=InMemoryRawBroker(),
        owner_id="production-construction",
        now=lambda: NOW,
    )
    first, second = provider(), provider()
    assert len(first) == len(second) == 1 and first[0].runner is second[0].runner
    assert authorities.values == [authority] and len(issued) == 1
    assert {resource.resource_id for resource in state.resources} == {
        "data_source/data-source-atlas/schema",
        "data_source/data-source-atlas/query",
    }
    assert len(state.installations) == 1 and state.installations[0].max_concurrent_leases == 1


@pytest.mark.parametrize("family", ["pages", "data_sources", "mixed"])
def test_managed_resource_families_construct_on_production_without_a_loopback_override(
    monkeypatch, family
):
    def forbidden(*_args, **_kwargs):
        raise AssertionError("construction attempted a provider request")

    monkeypatch.setattr(SourceHttpClient, "get", forbidden)
    monkeypatch.setattr(SourceHttpClient, "post_json", forbidden)
    config = _config("https://api.notion.com")
    if family == "pages":
        config = config.model_copy(update={"selected_data_sources": ()})
    elif family == "data_sources":
        config = config.model_copy(update={"selected_pages": ()})
    authority = managed_notion_authority_v2(config)
    client = ManagedNotionResourceClientV2(
        config,
        NotionRuntimeCredentialV1(secret=SecretStr("synthetic")),
        current_authority=lambda: authority,
    )
    client.assert_current_authority()
    assert (client._pages is not None) == (family in {"pages", "mixed"})
    assert (client._tables is not None) == (family in {"data_sources", "mixed"})
