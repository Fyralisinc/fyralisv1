from dataclasses import FrozenInstanceError

import pytest

from fyralis.app.source_connection_catalog import (
    SOURCE_CONNECTION_CATALOG,
    SourceAuthorizationOwnership,
    SourceConnectionCatalogEntry,
    SourceSetupMode,
    validate_source_connection_catalog,
)


def test_catalog_covers_every_implemented_source_family_once() -> None:
    assert [entry.source_key for entry in SOURCE_CONNECTION_CATALOG] == [
        "slack",
        "notion",
        "jira",
        "github",
        "google_workspace",
        "fireflies",
        "grafana",
        "telegram",
        "discord",
        "signal",
        "hibob",
        "ashby",
        "aws",
        "figma",
        "miro",
    ]
    assert len({entry.display_name for entry in SOURCE_CONNECTION_CATALOG}) == len(
        SOURCE_CONNECTION_CATALOG
    )


def test_catalog_uses_the_four_honest_setup_modes() -> None:
    modes = {entry.setup_mode for entry in SOURCE_CONNECTION_CATALOG}
    assert modes == set(SourceSetupMode)

    by_key = {entry.source_key: entry for entry in SOURCE_CONNECTION_CATALOG}
    assert by_key["google_workspace"].setup_mode is SourceSetupMode.ENTERPRISE_DELEGATION
    assert by_key["telegram"].setup_mode is SourceSetupMode.DEVICE_AUTHORIZATION
    assert by_key["signal"].setup_mode is SourceSetupMode.DEVICE_AUTHORIZATION
    assert by_key["jira"].setup_mode is SourceSetupMode.OAUTH_OR_APP_INSTALL
    assert by_key["discord"].setup_mode is SourceSetupMode.OAUTH_OR_APP_INSTALL
    assert by_key["aws"].setup_mode is SourceSetupMode.MACHINE_CREDENTIAL
    assert by_key["figma"].setup_mode is SourceSetupMode.MACHINE_CREDENTIAL
    assert by_key["miro"].setup_mode is SourceSetupMode.OAUTH_OR_APP_INSTALL


def test_entries_expose_operator_requirements_without_mutable_state() -> None:
    for entry in SOURCE_CONNECTION_CATALOG:
        assert entry.operator_prerequisites
        assert all(prerequisite.strip() for prerequisite in entry.operator_prerequisites)
        assert entry.resource_selection_required is True
        assert type(entry.provider_admin_required) is bool
        assert entry.official_documentation_url.startswith("https://")
        assert isinstance(entry.authorization_ownership, SourceAuthorizationOwnership)

    with pytest.raises(FrozenInstanceError):
        SOURCE_CONNECTION_CATALOG[0].display_name = "Changed"  # type: ignore[misc]

    by_key = {entry.source_key: entry for entry in SOURCE_CONNECTION_CATALOG}
    assert (
        by_key["signal"].authorization_ownership
        is SourceAuthorizationOwnership.EXTERNALLY_UNSUPPORTED
    )
    assert (
        by_key["discord"].authorization_ownership is SourceAuthorizationOwnership.CUSTOMER_OWNED_APP
    )


def test_catalog_validation_rejects_duplicate_keys_and_display_names() -> None:
    first = SOURCE_CONNECTION_CATALOG[0]
    duplicate_key = SourceConnectionCatalogEntry(
        source_key=first.source_key,
        display_name="Another Slack",
        setup_mode=first.setup_mode,
        authorization_ownership=first.authorization_ownership,
        official_documentation_url=first.official_documentation_url,
        operator_prerequisites=first.operator_prerequisites,
        provider_admin_required=first.provider_admin_required,
        resource_selection_required=first.resource_selection_required,
    )
    with pytest.raises(ValueError, match="duplicate source keys"):
        validate_source_connection_catalog((first, duplicate_key))

    duplicate_name = SourceConnectionCatalogEntry(
        source_key="another_slack",
        display_name=first.display_name,
        setup_mode=first.setup_mode,
        authorization_ownership=first.authorization_ownership,
        official_documentation_url=first.official_documentation_url,
        operator_prerequisites=first.operator_prerequisites,
        provider_admin_required=first.provider_admin_required,
        resource_selection_required=first.resource_selection_required,
    )
    with pytest.raises(ValueError, match="duplicate display names"):
        validate_source_connection_catalog((first, duplicate_name))
