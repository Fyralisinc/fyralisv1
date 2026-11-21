"""Server-owned service admission for an already reviewed Notion installation.

This authorizes the ingestion process only. It preserves reviewed classifications and does not
issue an employee grant, infer a provider ACL or broaden immutable document access labels.
"""

from datetime import datetime

from fyralis.app.notion_installation_authority import ConnectionFactory
from fyralis.app.notion_single_operator_authorization import (
    PostgresNotionSingleOperatorAuthorizationStore,
)
from fyralis.connectors.notion import NotionInstallationAuthorityV1, NotionInstallationConfigV1
from fyralis.connectors.notion.managed_types import (
    ManagedNotionAuthorityV2,
    ManagedNotionInstallationConfigV2,
    managed_notion_authority_v2,
)


class NotionIngestionServiceAuthorizationIssuerV1:
    def __init__(self, connect: ConnectionFactory) -> None:
        self._store = PostgresNotionSingleOperatorAuthorizationStore(connect)

    def issue(
        self,
        *,
        configuration: NotionInstallationConfigV1 | ManagedNotionInstallationConfigV2,
        authority: NotionInstallationAuthorityV1 | ManagedNotionAuthorityV2,
        observed_at: datetime,
    ) -> None:
        if isinstance(configuration, ManagedNotionInstallationConfigV2):
            if not configuration.enabled or managed_notion_authority_v2(configuration) != authority:
                raise PermissionError(
                    "Notion service policy does not match reviewed enabled configuration"
                )
            self._store.record_ingestion_service(authority, observed_at=observed_at)
            return
        if not isinstance(authority, NotionInstallationAuthorityV1):
            raise PermissionError(
                "Notion service policy authority version does not match configuration"
            )
        if (
            not configuration.enabled
            or not authority.enabled
            or (
                configuration.tenant_id,
                configuration.source_instance_id,
                configuration.connector_installation_id,
                configuration.installation_generation,
                configuration.expected_workspace_identity,
                configuration.selected_pages,
            )
            != (
                authority.tenant_id,
                authority.source_instance_id,
                authority.connector_installation_id,
                authority.installation_generation,
                authority.workspace_id,
                authority.selected_pages,
            )
        ):
            raise PermissionError(
                "Notion service policy does not match reviewed enabled configuration"
            )
        self._store.record_ingestion_service(authority, observed_at=observed_at)
