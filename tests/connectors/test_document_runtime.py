import hashlib
from collections.abc import Callable
from datetime import UTC, datetime

import pytest
from psycopg import Connection

from fyralis.connectors import (
    DocumentConnectorRunner,
    DocumentPollPage,
    PostgresDocumentCheckpoints,
    SyntheticDocumentConnector,
)
from fyralis.evidence import (
    DocumentBlock,
    DocumentBlockKind,
    DocumentEntitlement,
    DocumentOccurrence,
    EntitlementCapability,
    EvidenceLedger,
    RevisionCapability,
    SourceDescriptor,
)
from fyralis.foundation import (
    AccessLabel,
    FrozenClock,
    PrincipalContext,
    PrincipalId,
    SourceInstanceId,
    TenantId,
)


class FailCheckpointOnce(PostgresDocumentCheckpoints):
    def __init__(
        self,
        connection_factory: Callable[[], Connection[tuple[object, ...]]],
        instant: datetime,
    ) -> None:
        super().__init__(connection_factory, clock=FrozenClock(instant))
        self.failed = False

    def complete(self, *args: object, **kwargs: object) -> None:
        if not self.failed:
            self.failed = True
            raise RuntimeError("injected post-commit checkpoint failure")
        super().complete(*args, **kwargs)  # type: ignore[arg-type]


def _occurrence(tenant: TenantId) -> DocumentOccurrence:
    return DocumentOccurrence(
        tenant_id=tenant,
        source_instance_id=SourceInstanceId("runtime-docs"),
        document_key="handbook",
        revision_key="r1",
        revision_order=1,
        title="Company Handbook",
        source_locator="https://docs.example/handbook",
        mime_type="application/vnd.example.document",
        source_updated_at=datetime(2026, 8, 12, tzinfo=UTC),
        access=AccessLabel(tenant_id=tenant),
        entitlement=DocumentEntitlement(
            capability=EntitlementCapability.FINE_GRAINED,
            allowed_principal_ids=("reader",),
            observed_at=datetime(2026, 8, 12, tzinfo=UTC),
        ),
        raw_content_digest=hashlib.sha256(b"handbook-r1").hexdigest(),
        blocks=(
            DocumentBlock(
                kind=DocumentBlockKind.HEADING,
                text="Time Off",
                heading_level=1,
                native_block_id="time-off-heading",
            ),
            DocumentBlock(
                kind=DocumentBlockKind.PARAGRAPH,
                text="Employees receive twenty five days of annual leave.",
                native_block_id="time-off-body",
            ),
        ),
    )


def _ledger(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    tenant: TenantId,
    instant: datetime,
) -> EvidenceLedger:
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    ledger.register_source(
        SourceDescriptor(
            tenant_id=tenant,
            source_instance_id=SourceInstanceId("runtime-docs"),
            descriptor_version=1,
            source_type="synthetic-documents",
            semantic_role="company knowledge base",
            authority_notes="provider-free connector fixture",
            freshness_notes="cursor-addressed page",
            revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        )
    )
    return ledger


def test_connector_checkpoint_advances_only_after_receipt_and_replay_is_idempotent(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    tenant: TenantId,
    instant: datetime,
) -> None:
    ledger = _ledger(connection_factory, tenant, instant)
    connector = SyntheticDocumentConnector(
        SourceInstanceId("runtime-docs"),
        {
            None: DocumentPollPage(
                occurrences=(_occurrence(tenant),),
                next_cursor="cursor-1",
            )
        },
    )
    checkpoints = FailCheckpointOnce(connection_factory, instant)
    runner = DocumentConnectorRunner(connector, ledger, checkpoints)

    with pytest.raises(RuntimeError, match="post-commit checkpoint failure"):
        runner.sync_once(tenant)
    assert checkpoints.get(tenant, SourceInstanceId("runtime-docs")).cursor is None

    result = runner.sync_once(tenant)
    assert result.end_cursor == "cursor-1"
    assert checkpoints.get(tenant, SourceInstanceId("runtime-docs")).cursor == "cursor-1"
    manifest = ledger.document_manifest(
        tenant,
        SourceInstanceId("runtime-docs"),
        "handbook",
        PrincipalContext(
            tenant_id=tenant,
            principal_id=PrincipalId("reader"),
            policy_version=1,
        ),
    )
    assert manifest is not None
    assert len(manifest.sections) == 1
