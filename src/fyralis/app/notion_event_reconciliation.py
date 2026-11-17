"""Signed installation hints wake existing collectors; REST alone supplies parent/content truth."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime

from fyralis.app.notion_installation_authority import notion_authority_digest_v1
from fyralis.connectors.notion.events import Authority, VerifiedNotionInstallationHintV1
from fyralis.connectors.notion.governed import (
    notion_acquisition_installation_v1,
    notion_selected_page_resources_v1,
)
from fyralis.connectors.notion.managed_acquisition import (
    managed_notion_acquisition_installation_v2,
    managed_notion_selected_resources_v2,
)
from fyralis.connectors.notion.managed_types import ManagedNotionAuthorityV2
from fyralis.connectors.notion.types import canonical_notion_object_id
from fyralis.connectors.runtime import (
    AcquisitionStateConflict,
    PostgresAcquisitionState,
    RawCustodyReceiptV3,
    RawObjectReceiptV3,
)


class NotionEventReconcilerV1:
    """No row grants, canonical writer, event queue, provider client or cursor changes.

    COMPLETE collector observations coalesce already-observed signals. A wake is
    durable before acknowledgement; retries can safely finish a partial handoff.
    Existing registered children retain their native cadence and request ceilings.
    """

    def __init__(
        self,
        state: PostgresAcquisitionState,
        *,
        credential_reference: str,
        current_authority: Callable[[], Authority],
        clock: Callable[[], datetime],
    ):
        self._state = state
        self._credential_reference = credential_reference
        self._current = current_authority
        self._clock = clock

    def __call__(
        self,
        authority: Authority,
        hint: VerifiedNotionInstallationHintV1,
        custody: RawObjectReceiptV3,
    ) -> tuple[str, ...]:
        if (
            type(hint) is not VerifiedNotionInstallationHintV1
            or hint.entity_authorized
            or hint.canonical_eligible
            or hint.installation_generation != authority.installation_generation
            or hint.workspace_id != canonical_notion_object_id(authority.workspace_id)
            or self._current() != authority
            or not authority.enabled
        ):
            raise ValueError("Notion reconciliation hint differs from current installation")
        # Custody is produced by the closed authenticated handler; receipt validation
        # precedes this callback. No event body or payload parent reaches this owner.
        if not isinstance(custody, RawObjectReceiptV3):
            raise ValueError("Notion reconciliation requires sealed audit custody")
        digest = notion_authority_digest_v1(authority)
        if isinstance(authority, ManagedNotionAuthorityV2):
            installation = managed_notion_acquisition_installation_v2(
                authority, authority_digest=digest, credential_reference=self._credential_reference
            )
            resources = managed_notion_selected_resources_v2(installation, authority)
        else:
            installation = notion_acquisition_installation_v1(
                authority, authority_digest=digest, credential_reference=self._credential_reference
            )
            resources = notion_selected_page_resources_v1(installation, authority=authority)
        selected_page = hint.entity_type == "page" and any(
            page.page_id == hint.entity_id for page in authority.selected_pages
        )
        targets = tuple(
            resource
            for resource in resources
            if (
                resource.resource_id == f"page/{hint.entity_id}/metadata"
                or (
                    resource.resource_id.endswith("/query")
                    and (
                        (hint.entity_type == "page" and not selected_page)
                        or resource.resource_id == f"data_source/{hint.entity_id}/query"
                    )
                )
            )
        )
        changed = []
        for resource in targets:
            if self._current() != authority:
                raise ValueError("Notion reconciliation authority changed before wake")
            try:
                cycle = self._state.completed_cycle_attempts(installation, resource)
            except AcquisitionStateConflict as error:
                if str(error) != "resource has no complete cycle":
                    raise
                cycle = ()
            if cycle and all(
                isinstance(attempt.receipt, RawCustodyReceiptV3)
                and attempt.receipt.captured_at >= hint.timestamp
                for attempt in cycle
            ):
                continue
            if self._state.wake_resource(installation, resource, now=self._clock()):
                changed.append(resource.resource_id)
        if self._current() != authority:
            raise ValueError("Notion reconciliation authority changed after wake")
        return tuple(changed)
