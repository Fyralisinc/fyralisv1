"""Configured Notion HTTP signal custody; subscription bootstrap remains separate."""

from __future__ import annotations

from collections.abc import Callable

from pydantic import SecretStr

from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceConnectionStateV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_notion_control_event import (
    custody_notion_installation_hint_v1,
    custody_notion_source_control_v1,
)
from fyralis.app.webhook_ingress import WebhookIngressRequestV1, WebhookIngressResponseV1
from fyralis.connectors.notion.events import Authority, VerifiedNotionInstallationHintV1
from fyralis.connectors.notion.managed_types import (
    ManagedNotionAuthorityV2,
    managed_notion_scope_ids_v2,
)
from fyralis.connectors.runtime import RawObjectReceiptV3, RawObjectStore


class NotionWebhookCustodyHandlerV1:
    """Acknowledge sealed hints after native wake under the current reviewed generation.

    The authority loader must load the protected approved artifact pair in the trusted
    tenant. Latest generation and native lifecycle are independently checked here.
    The configured reconciliation callback only wakes reviewed collectors. No provider
    call, transport publication, refresh or lifecycle mutation is performed here.
    Without that callback this low-level component preserves strict scoped audit custody.
    """

    def __init__(
        self,
        *,
        tenant_id: str,
        load_current_authority: Callable[[], Authority],
        load_lifecycle: Callable[[Authority], SourceConnectionLifecycleV1 | None],
        latest_generation: Callable[[str], int],
        source_secret_reference: SourceSecretReferenceV1,
        resolve_verification_token: Callable[[], SecretStr],
        expected_workspace_id: str,
        expected_integration_id: str,
        expected_subscription_id: str,
        objects: RawObjectStore,
        current_page_data_source: Callable[[str], str | None] | None = None,
        reconcile: Callable[
            [Authority, VerifiedNotionInstallationHintV1, RawObjectReceiptV3], object
        ]
        | None = None,
    ) -> None:
        if not tenant_id.strip():
            raise ValueError("Notion webhook requires trusted tenant identity")
        self._tenant_id = tenant_id
        self._load_authority = load_current_authority
        self._load_lifecycle = load_lifecycle
        self._latest_generation = latest_generation
        self._source_secret_reference = source_secret_reference
        self._resolve_token = resolve_verification_token
        self._workspace_id = expected_workspace_id
        self._integration_id = expected_integration_id
        self._subscription_id = expected_subscription_id
        self._objects = objects
        self._parent = current_page_data_source
        self._reconcile = reconcile

    def __call__(self, request: WebhookIngressRequestV1) -> WebhookIngressResponseV1:
        signatures = [v for k, v in request.headers.items() if k.casefold() == "x-notion-signature"]
        if len(signatures) != 1:
            raise ValueError("Notion webhook requires one signature")
        authority = self._load_authority()
        token = self._resolve_token()

        def current() -> Authority:
            selected = self._load_authority()
            lifecycle = self._load_lifecycle(selected)
            scope = (
                managed_notion_scope_ids_v2(selected)
                if isinstance(selected, ManagedNotionAuthorityV2)
                else tuple(sorted(page.page_id for page in selected.selected_pages))
            )
            if (
                selected.tenant_id != self._tenant_id
                or not selected.enabled
                or self._latest_generation(selected.connector_installation_id)
                != selected.installation_generation
                or lifecycle is None
                or lifecycle.snapshot.connector_installation_id
                != selected.connector_installation_id
                or lifecycle.snapshot.installation_generation != selected.installation_generation
                or lifecycle.snapshot.state
                not in {SourceConnectionStateV1.ACTIVE, SourceConnectionStateV1.HEALTHY}
                or lifecycle.snapshot.authority_reference != selected.workspace_id
                or lifecycle.snapshot.selected_scope_ids != scope
                or lifecycle.snapshot.secret_reference != self._source_secret_reference
            ):
                raise ValueError("Notion webhook current native authority is unavailable")
            return selected

        if self._reconcile is None:
            custody_notion_source_control_v1(
                authority,
                body=request.body,
                signature=signatures[0],
                verification_token=token,
                expected_workspace_id=self._workspace_id,
                expected_integration_id=self._integration_id,
                expected_subscription_id=self._subscription_id,
                current_authority=current,
                objects=self._objects,
                current_page_data_source=self._parent,
            )
        else:
            hint, receipt = custody_notion_installation_hint_v1(
                authority,
                body=request.body,
                signature=signatures[0],
                verification_token=token,
                expected_workspace_id=self._workspace_id,
                expected_integration_id=self._integration_id,
                expected_subscription_id=self._subscription_id,
                current_authority=current,
                objects=self._objects,
            )
            if self._resolve_token() != token or current() != authority:
                raise ValueError("Notion webhook authority changed before reconciliation")
            self._reconcile(authority, hint, receipt)
        # Subscription signing-token replacement while custody was in progress also denies ack.
        if self._resolve_token() != token or current() != authority:
            raise ValueError("Notion webhook authority changed after custody")
        return WebhookIngressResponseV1(status=200, headers={}, body=b"")
