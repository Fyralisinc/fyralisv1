"""Citation metadata shares current document/compartment authorization without bodies."""

from datetime import UTC, datetime

from fyralis.connectors import normalize_document
from fyralis.foundation import EvidenceId, SourceInstanceId, TenantId
from tests.support.retrieval_document_retrieval import (
    _entitlement,
    _ledger,
    _occurrence,
    _principal,
)


def test_source_locators_match_full_reads_and_recover_after_current_revocation(
    connection_factory, monkeypatch
):
    tenant = TenantId("citation-metadata")
    ledger = _ledger(connection_factory, tenant)
    reader = _principal(tenant, "reader")
    inserted = ledger.append_document_revision(
        normalize_document(_occurrence(tenant, _entitlement("reader"))), "metadata-document"
    )
    ids = tuple(item.evidence_id for item in inserted.inserted_evidence)
    expected = {
        item.evidence_id: item.candidate.source_locator for item in inserted.inserted_evidence
    }

    def same_metadata():
        full = {
            item.evidence_id: item.candidate.source_locator
            for item in ledger.get_many(tenant, ids, reader)
        }
        with monkeypatch.context() as guarded:

            def no_body(*args, **kwargs):
                raise AssertionError("Citation metadata must not materialize source bodies")

            guarded.setattr("fyralis.evidence.postgres._row_to_evidence", no_body)
            assert ledger.source_locators(tenant, ids, reader) == full
        return full

    assert same_metadata() == expected
    ledger.append_document_entitlement(
        tenant,
        SourceInstanceId("knowledge-docs"),
        "annual-plan",
        _entitlement("other-reader", observed_at=datetime(2026, 8, 13, tzinfo=UTC)),
        "metadata-revoke",
    )
    assert same_metadata() == {}
    ledger.append_document_entitlement(
        tenant,
        SourceInstanceId("knowledge-docs"),
        "annual-plan",
        _entitlement("reader", observed_at=datetime(2026, 8, 14, tzinfo=UTC)),
        "metadata-restore",
    )
    assert same_metadata() == expected
    # ID-only and locator reads must retain ordinary compartment checks as well
    # as the document's current entitlement. Only this disposable fixture is changed.
    with connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['private'] "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (str(tenant), str(ids[0])),
        )
    without_private = {eid: locator for eid, locator in expected.items() if eid != ids[0]}
    assert same_metadata() == without_private
    with connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments='{}' "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (str(tenant), str(ids[0])),
        )
    assert same_metadata() == expected
    assert ledger.source_locators(tenant, (ids[0], EvidenceId("missing")), reader) == {
        ids[0]: expected[ids[0]]
    }
    assert ledger.source_locators(TenantId("other"), ids, reader) == {}
    assert ledger.source_locators(tenant, (), reader) == {}


def test_non_document_metadata_follows_current_authority(
    connection_factory, evidence_ledger, tenant
):
    from tests.evidence.conftest import candidate, source_descriptor

    evidence_ledger.register_source(source_descriptor(tenant, "plant"))
    receipt = evidence_ledger.append(candidate(tenant, "plant", "weigh-in", "r1", order=1), "load")
    eid = receipt.evidence.evidence_id
    reader = _principal(tenant, "reader")

    def check(expected):
        full = {
            item.evidence_id: item.candidate.source_locator
            for item in evidence_ledger.get_many(tenant, (eid,), reader)
        }
        assert (eid in full) is expected
        assert evidence_ledger.visible_ids(tenant, (eid,), reader) == frozenset(full)
        assert evidence_ledger.source_locators(tenant, (eid,), reader) == full

    check(True)
    with connection_factory() as connection:
        connection.execute(
            "INSERT INTO evidence.evidence_authorization_heads "
            "(tenant_id,evidence_id,authorized,required_compartments,authority_snapshot,updated_at) "
            "VALUES (%s,%s,false,'{}','{}',now())",
            (tenant, eid),
        )
    check(False)
    with connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.evidence_authorization_heads SET authorized=true, "
            "principal_id=%s, principal_policy_version=%s,principal_digest=repeat('0',64) "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (reader.principal_id, reader.policy_version, tenant, eid),
        )
    check(True)
