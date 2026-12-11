"""Saved Focus reauthorization checks every input without rehydrating all source bodies."""

from datetime import UTC, datetime

import pytest

from fyralis.connectors import normalize_document
from fyralis.foundation import EvidenceId, SourceInstanceId, TenantId
from tests.goals.test_question_receipts import prepared
from tests.support.retrieval_document_retrieval import (
    _entitlement,
    _ledger,
    _occurrence,
    _principal,
)


def test_saved_read_authorizes_complete_ids_without_full_content_hydration(
    connection_factory, monkeypatch
):
    app, provider, request = prepared(connection_factory)
    released = app.answering.ask_with_receipt(request)
    ids = released.receipt.evidence_ids
    expected = frozenset(
        item.evidence_id
        for item in app.evidence.get_many(request.tenant_id, ids, request.principal)
    )
    assert (
        app.evidence.visible_ids(request.tenant_id, ids, request.principal)
        == expected
        == frozenset(ids)
    )
    calls = len(provider.requests)

    def no_full_source_read(*_args, **_kwargs):
        raise AssertionError("A saved reauthorization only needs IDs for complete support access")

    monkeypatch.setattr(app.evidence, "get_many", no_full_source_read)
    original_visible = app.evidence.visible_ids
    checks = []

    def track_visible(tenant, evidence_ids, principal):
        checks.extend(evidence_ids)
        return original_visible(tenant, evidence_ids, principal)

    monkeypatch.setattr(app.evidence, "visible_ids", track_visible)
    with app.answering.authorization_boundary():
        app.answering.reauthorize_feedback(
            request.model_copy(update={"context_evidence_ids": (ids[0],)})
        )
        app.answering.reauthorize(request.principal, released)
    assert sorted(checks) == sorted(ids)

    checks.clear()
    app.answering.reauthorize_saved(request.principal, released)
    assert sorted(checks) == sorted(ids)
    assert len(provider.requests) == calls


def test_uncited_permission_failure_then_restore_completes_same_saved_read(connection_factory):
    app, provider, request = prepared(connection_factory)
    released = app.answering.ask_with_receipt(request)
    cited = {
        citation.evidence_id
        for segment in released.answer.segments
        for citation in segment.citations
    }
    uncited = next(eid for eid in released.receipt.evidence_ids if eid not in cited)
    calls = len(provider.requests)
    with connection_factory() as connection:
        original = connection.execute(
            "SELECT access_compartments FROM evidence.items WHERE tenant_id=%s AND evidence_id=%s",
            (str(request.tenant_id), str(uncited)),
        ).fetchone()[0]
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['private'] "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (str(request.tenant_id), str(uncited)),
        )
    assert uncited not in app.evidence.visible_ids(
        request.tenant_id, released.receipt.evidence_ids, request.principal
    )
    with pytest.raises(
        Exception, match=r"inaccessible|visible|authorized|authorization|changed|cannot"
    ):
        app.answering.reauthorize(request.principal, released)
    with connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=%s "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (original, str(request.tenant_id), str(uncited)),
        )
    app.answering.reauthorize(request.principal, released)
    assert len(provider.requests) == calls


def test_current_id_visibility_matches_content_read_through_entitlement_recovery(
    connection_factory,
):
    tenant = TenantId("saved-read-current-ids")
    ledger = _ledger(connection_factory, tenant)
    viewer = _principal(tenant, "reader")
    inserted = ledger.append_document_revision(
        normalize_document(_occurrence(tenant, _entitlement("reader"))), "ids-document"
    )
    ids = tuple(item.evidence_id for item in inserted.inserted_evidence)
    assert ids

    missing = EvidenceId("missing-evidence")
    requested = (*ids, missing, ids[0])

    def same_visibility():
        expected = frozenset(
            item.evidence_id for item in ledger.get_many(tenant, requested, viewer)
        )
        assert ledger.visible_ids(tenant, requested, viewer) == expected
        with connection_factory() as connection:

            def full_support(evidence_ids):
                return connection.execute(
                    "SELECT objects.identity_support_visible(%s,%s,%s,%s::text[])",
                    (tenant, list(evidence_ids), viewer.principal_id, []),
                ).fetchone()[0]

            assert full_support((*ids, ids[0])) is (expected == frozenset(ids))
            assert full_support(requested) is False
        return expected

    assert same_visibility() == frozenset(ids)

    ledger.append_document_entitlement(
        tenant,
        SourceInstanceId("knowledge-docs"),
        "annual-plan",
        _entitlement("other-reader", observed_at=datetime(2026, 8, 13, tzinfo=UTC)),
        "ids-revoke",
    )
    assert same_visibility() == frozenset()
    ledger.append_document_entitlement(
        tenant,
        SourceInstanceId("knowledge-docs"),
        "annual-plan",
        _entitlement("reader", observed_at=datetime(2026, 8, 14, tzinfo=UTC)),
        "ids-restore",
    )
    assert same_visibility() == frozenset(ids)

    # The batch should use document heads for ordinary evidence even as the list grows.
    # The full-content read above is the unchanged scalar reference.
    with connection_factory() as connection:
        connection.execute(
            """
            CREATE OR REPLACE FUNCTION evidence.current_document_evidence_visible(
                requested_tenant text, requested_evidence text,
                requested_principal text, requested_groups text[]
            ) RETURNS boolean LANGUAGE plpgsql STABLE AS $$
            BEGIN
                RAISE EXCEPTION 'ordinary evidence went through the scalar check';
            END
            $$
            """
        )
        assert (
            connection.execute(
                "SELECT objects.identity_support_visible(%s,%s,%s,%s::text[])",
                (tenant, list((*ids, ids[0])), viewer.principal_id, []),
            ).fetchone()[0]
            is True
        )
    assert ledger.visible_ids(tenant, requested, viewer) == frozenset(ids)


def test_persisted_ask_revocation_returns_expected_http_failure_then_recovers(connection_factory):
    import asyncio
    import json

    from fyralis.answering import QuestionReleaseReceipt
    from fyralis.product import ProductAskHttpApp

    app, provider, request = prepared(connection_factory)
    request = request.model_copy(update={"question_run_id": "product-ask:source-recovery"})
    store = app.answering.product_requests
    assert store is not None
    store.submit(request, "0" * 64, None)
    answer = store.run(app.answering, request.principal, str(request.question_run_id))
    assert answer is not None
    row = store.read(request.principal, str(request.question_run_id))
    assert row["status"] == "completed" and row["release_receipt"] is not None
    cited = {str(c.evidence_id) for s in answer.segments for c in s.citations}
    receipt = QuestionReleaseReceipt.model_validate_json(json.dumps(row["release_receipt"]))
    uncited = next(
        str(item.evidence_id)
        for item in receipt.inputs.exposure.evidence
        if str(item.evidence_id) not in cited
    )
    calls = len(provider.requests)
    http = ProductAskHttpApp(app.answering, authenticate=lambda _: request.principal)

    def read(events=False):
        sent = []

        async def send(message):
            sent.append(message)

        asyncio.run(
            http(
                {
                    "type": "http",
                    "method": "GET",
                    "path": "/ask/" + str(request.question_run_id) + ("/events" if events else ""),
                },
                None,
                send,
            )
        )
        body = sent[-1]["body"].decode()
        return sent[0]["status"], json.loads(body.removeprefix("data: ").strip())

    assert read()[1]["answer"] == answer.rendered_text
    with connection_factory() as c:
        original = c.execute(
            "SELECT access_compartments FROM evidence.items WHERE tenant_id=%s AND evidence_id=%s",
            (str(request.tenant_id), uncited),
        ).fetchone()[0]
        c.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['revoked'] "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (str(request.tenant_id), uncited),
        )
    assert read() == (422, {"error": "answer_unavailable"})
    assert read(events=True)[1] == {"status": "failed", "error": "answer_unavailable"}
    with connection_factory() as c:
        c.execute(
            "UPDATE evidence.items SET access_compartments=%s "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (original, str(request.tenant_id), uncited),
        )
    assert read()[1]["answer"] == answer.rendered_text
    assert len(provider.requests) == calls
