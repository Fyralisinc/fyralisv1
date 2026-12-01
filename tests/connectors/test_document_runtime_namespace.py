"""Real document receipts/checkpoints; no company connector or model calls."""

import hashlib
import json
from datetime import timedelta

import pytest

from fyralis.connectors.document_runtime import (
    DocumentConnectorRunner,
    DocumentEntitlementUpdate,
    DocumentPollPage,
    PostgresDocumentCheckpoints,
    SyntheticDocumentConnector,
    _command_id,
)
from fyralis.connectors.documents import normalize_document
from fyralis.evidence import DocumentCommandConflict, EvidenceLedger
from fyralis.foundation import FrozenClock, SourceInstanceId
from tests.connectors.test_document_runtime import FailCheckpointOnce, _ledger, _occurrence


def legacy_id(kind, document, change):
    raw = json.dumps([kind, document, change], ensure_ascii=False, separators=(",", ":"))
    return f"document-{kind}-{hashlib.sha256(raw.encode()).hexdigest()[:32]}"


def test_two_source_namespaces_legacy_replay_conflicts_and_checkpoint_recovery(
    connection_factory, tenant, instant
):
    ledger = _ledger(connection_factory, tenant, instant)
    first = _occurrence(tenant)
    second = first.model_copy(update={"source_instance_id": SourceInstanceId("second-docs")})
    # Register the second source using the public contract, independently of source-local keys.
    from fyralis.evidence import RevisionCapability, SourceDescriptor

    ledger.register_source(
        SourceDescriptor(
            tenant_id=tenant,
            source_instance_id=second.source_instance_id,
            descriptor_version=1,
            source_type="synthetic-documents",
            semantic_role="second plant",
            authority_notes="Provider-disabled native fixture",
            freshness_notes="sealed fixture",
            revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        )
    )
    old_revision_id = legacy_id("revision", first.document_key, first.revision_key)
    normalized = normalize_document(first)
    old_revision = ledger.append_document_revision(normalized, old_revision_id)
    entitlement = first.entitlement.model_copy(
        update={
            "allowed_principal_ids": ("reader", "engineer"),
            "observed_at": first.entitlement.observed_at + timedelta(minutes=1),
        }
    )
    old_entitlement_id = legacy_id("entitlement", first.document_key, "acl-1")
    old_entitlement = ledger.append_document_entitlement(
        tenant, first.source_instance_id, first.document_key, entitlement, old_entitlement_id
    )
    later_entitlement = entitlement.model_copy(
        update={
            "allowed_principal_ids": ("reader",),
            "observed_at": entitlement.observed_at + timedelta(minutes=1),
        }
    )
    later = ledger.append_document_entitlement(
        tenant, first.source_instance_id, first.document_key, later_entitlement, "later-revocation"
    )
    with connection_factory() as conn:
        old_rows = [
            conn.execute(
                f"SELECT to_jsonb(r) FROM evidence.{table} r WHERE tenant_id=%s AND command_id=%s",
                (str(tenant), command),
            ).fetchone()[0]
            for table, command in (
                ("document_ingest_receipts", old_revision_id),
                ("document_entitlement_receipts", old_entitlement_id),
            )
        ]
    assert ledger.append_document_revision(normalized, old_revision_id) == old_revision
    assert (
        ledger.append_document_entitlement(
            tenant, first.source_instance_id, first.document_key, entitlement, old_entitlement_id
        )
        == old_entitlement
    )
    with pytest.raises(DocumentCommandConflict):
        ledger.append_document_revision(
            normalize_document(
                first.model_copy(
                    update={
                        "title": "Different immutable payload",
                    }
                )
            ),
            old_revision_id,
        )
    with pytest.raises(DocumentCommandConflict):
        ledger.append_document_entitlement(
            tenant,
            first.source_instance_id,
            first.document_key,
            entitlement.model_copy(update={"allowed_principal_ids": ("different",)}),
            old_entitlement_id,
        )

    pages = []
    for occurrence in (first, second):
        pages.append(
            DocumentPollPage(
                occurrences=(occurrence,),
                entitlement_updates=(
                    DocumentEntitlementUpdate(
                        tenant_id=tenant,
                        source_instance_id=occurrence.source_instance_id,
                        document_key=occurrence.document_key,
                        change_key="acl-1",
                        entitlement=entitlement,
                    ),
                ),
                next_cursor="done",
            )
        )
    checkpoints = FailCheckpointOnce(connection_factory, instant)
    changed_update = (
        pages[0]
        .entitlement_updates[0]
        .model_copy(
            update={
                "entitlement": entitlement.model_copy(
                    update={"allowed_principal_ids": ("different",)}
                ),
            }
        )
    )
    bad_page = pages[0].model_copy(update={"entitlement_updates": (changed_update,)})
    with pytest.raises(DocumentCommandConflict):
        DocumentConnectorRunner(
            SyntheticDocumentConnector(first.source_instance_id, {None: bad_page}),
            ledger,
            PostgresDocumentCheckpoints(connection_factory, clock=FrozenClock(instant)),
        ).sync_once(tenant)
    new_entitlement_id = _command_id(
        "entitlement", first.source_instance_id, first.document_key, "acl-1"
    )

    class AliasFault:
        def hit(self, point):
            if point == "after_document_entitlement_receipt":
                raise OSError("controlled alias publication failure")

    with pytest.raises(OSError, match="alias publication"):
        EvidenceLedger(
            connection_factory, clock=FrozenClock(instant), fault_injector=AliasFault()
        ).append_document_entitlement(
            tenant,
            first.source_instance_id,
            first.document_key,
            entitlement,
            new_entitlement_id,
            legacy_command_id=old_entitlement_id,
        )
    with connection_factory() as conn:
        assert (
            conn.execute(
                "SELECT 1 FROM evidence.document_entitlement_receipts WHERE tenant_id=%s "
                "AND command_id=%s",
                (str(tenant), new_entitlement_id),
            ).fetchone()
            is None
        )
    runner = DocumentConnectorRunner(
        SyntheticDocumentConnector(first.source_instance_id, {None: pages[0]}), ledger, checkpoints
    )
    with pytest.raises(RuntimeError, match="post-commit checkpoint"):
        runner.sync_once(tenant)
    assert checkpoints.get(tenant, first.source_instance_id).cursor is None
    assert runner.sync_once(tenant).end_cursor == "done"
    assert (
        DocumentConnectorRunner(
            SyntheticDocumentConnector(second.source_instance_id, {None: pages[1]}),
            ledger,
            PostgresDocumentCheckpoints(connection_factory, clock=FrozenClock(instant)),
        )
        .sync_once(tenant)
        .end_cursor
        == "done"
    )
    for kind, change in (("revision", "r1"), ("entitlement", "acl-1")):
        a = _command_id(kind, first.source_instance_id, first.document_key, change)
        b = _command_id(kind, second.source_instance_id, second.document_key, change)
        assert a != b and a != legacy_id(kind, first.document_key, change)
    with connection_factory() as conn:
        assert conn.execute(
            "SELECT entitlement_version FROM evidence.document_heads WHERE tenant_id=%s "
            "AND source_instance_id=%s AND document_key=%s",
            (str(tenant), str(first.source_instance_id), first.document_key),
        ).fetchone() == (later.entitlement_version,)
        assert conn.execute(
            "SELECT entitlement_version FROM evidence.document_entitlement_receipts "
            "WHERE tenant_id=%s AND command_id=%s",
            (str(tenant), new_entitlement_id),
        ).fetchone() == (old_entitlement.entitlement_version,)
        assert conn.execute("SELECT count(*) FROM evidence.items").fetchone() == (2,)
        assert conn.execute("SELECT count(*) FROM evidence.document_revisions").fetchone() == (2,)
        for (table, command), expected in zip(
            (
                ("document_ingest_receipts", old_revision_id),
                ("document_entitlement_receipts", old_entitlement_id),
            ),
            old_rows,
            strict=True,
        ):
            assert (
                conn.execute(
                    f"SELECT to_jsonb(r) FROM evidence.{table} r "
                    "WHERE tenant_id=%s AND command_id=%s",
                    (str(tenant), command),
                ).fetchone()[0]
                == expected
            )
    # New command identity still rejects changed payload, after a successful retry/publication.
    changed_page = pages[1].model_copy(
        update={"occurrences": (second.model_copy(update={"title": "Changed after publication"}),)}
    )
    with pytest.raises(DocumentCommandConflict):
        DocumentConnectorRunner(
            SyntheticDocumentConnector(second.source_instance_id, {"done": changed_page}),
            ledger,
            PostgresDocumentCheckpoints(connection_factory, clock=FrozenClock(instant)),
        ).sync_once(tenant)


@pytest.mark.parametrize("failure", [RuntimeError, KeyboardInterrupt, SystemExit])
@pytest.mark.parametrize("receipt_fails", [False, True])
def test_document_failure_checkpoint_keeps_original_error(failure, receipt_fails, tenant):
    from fyralis.connectors.document_runtime import DocumentCheckpoint

    primary = failure("controlled source fetch interruption")
    noted = []

    class Checkpoints:
        def get(self, tenant, source):
            return DocumentCheckpoint(tenant_id=tenant, source_instance_id=source)

        def begin(self, *args, **kwargs):
            pass

        def fail(self, checkpoint, attempt, error):
            noted.append(error)
            if receipt_fails:
                raise OSError("controlled checkpoint sink failure")

    class Connector:
        source_instance_id = SourceInstanceId("fixture")

        def fetch(self, *args, **kwargs):
            raise primary

    class ForbiddenWriter:
        def __getattr__(self, name):
            raise AssertionError("Failed fetch must not write any document")

    with pytest.raises(failure) as raised:
        DocumentConnectorRunner(Connector(), ForbiddenWriter(), Checkpoints()).sync_once(tenant)
    assert raised.value is primary and noted == [failure.__name__]
    if receipt_fails:
        assert any("OSError" in note for note in primary.__notes__)
