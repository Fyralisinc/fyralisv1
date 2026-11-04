"""A small research question retains complete access provenance through native consumers."""

from dataclasses import replace
from datetime import UTC, datetime

import pytest

from fyralis.app.goal_gap_inquiries import _inquiry_openings, admit_inquiry_proposals
from fyralis.connectors import normalize_document
from fyralis.foundation import HandleKind, RunHandle, RunId, SystemClock
from fyralis.objects import IdentityService
from fyralis.retrieval import make_run_handle
from fyralis.semantic_loop import (
    GoalGapInquiryProposal,
    InvestigationStoreConflict,
    PostgresInvestigationStore,
)
from tests.goals.test_question_receipts import prepared
from tests.retrieval.conftest import bind_objects, commit_evidence, register_object
from tests.support.objects_identity_service import NewProject
from tests.support.retrieval_document_retrieval import _entitlement, _ledger, _occurrence


@pytest.mark.parametrize("revocation", ["source", "document", "object"])
def test_large_input_closure_admits_and_survives_native_access_correction(
    connection_factory, revocation, monkeypatch
):
    from fyralis_evaluation.goals import discovery

    monkeypatch.setattr(
        discovery,
        "DISCOVERY_CASE",
        replace(
            discovery.DISCOVERY_CASE,
            sources=(
                *discovery.DISCOVERY_CASE.sources,
                *(f"Atlas archive note {i} remains available." for i in range(10)),
            ),
        ),
    )
    app, model, request = prepared(connection_factory)
    viewer, tenant = request.principal, request.tenant_id
    extras = [
        register_object(app.objects, tenant, f"Unrelated {i}", f"input:{i}").object_id
        for i in range(10)
    ]
    identity_source = commit_evidence(
        app.evidence, tenant, source="uncited-identity", item="source", content="Start Lantern."
    )
    identity = IdentityService(connection_factory, app.evidence, app.objects, NewProject()).resolve(
        tenant, viewer, identity_source.evidence_id, "uncited-object"
    )
    extras.extend(identity.created_object_ids)
    documents = _ledger(connection_factory, tenant)
    added = documents.append_document_revision(
        normalize_document(_occurrence(tenant, _entitlement(str(viewer.principal_id)))), "input-doc"
    )
    document_ids = tuple(e.evidence_id for e in added.inserted_evidence)
    # Both declared connection inputs and retained Next inputs must survive flattening.
    request = request.model_copy(
        update={
            "context_evidence_ids": document_ids[:1],
            "context_object_ids": tuple(extras[-1:]),
        }
    )
    released = app.answering.ask_with_receipt(request)
    receipt = released.receipt
    assert len(receipt.evidence_ids) > 8
    assert identity_source.evidence_id not in receipt.evidence_ids
    atlas = next(
        app.objects.get(tenant, oid, viewer)
        for oid in receipt.object_ids
        if app.objects.get(tenant, oid, viewer).canonical_name == "Atlas"
    )
    source = released.answer.segments[0].citations[0]
    proposal = GoalGapInquiryProposal(
        question="When will Atlas receive its cobalt release certificate?",
        resolution_need="Issuer confirmation of the cobalt certificate date.",
        materiality="The certificate determines the next launch commitment.",
        basis_evidence=(source.handle,),
        focus_objects=(
            make_run_handle(
                tenant, receipt.request.snapshot, HandleKind.OBJECT, str(atlas.object_id)
            ),
        ),
        novelty_reason="No existing certificate Inquiry was issued.",
    )
    from fyralis.app.goal_feedback import release_inputs

    (flat,) = release_inputs(released)
    assert set(request.context_evidence_ids) <= set(flat.evidence_ids)
    assert set(request.context_object_ids) <= set(flat.object_ids)
    kwargs = dict(extra_evidence_ids=document_ids[1:], extra_object_ids=tuple(extras[:-1]))
    # Actionable binding feedback, explicit correction and native completion of the same request.
    wrong = proposal.model_copy(
        update={"basis_evidence": (RunHandle(kind=HandleKind.EVIDENCE, token="h_unissued"),)}
    )
    with pytest.raises(ValueError, match="choose sources issued"):
        _inquiry_openings(viewer, released, (wrong,), (), **kwargs)
    rejected = admit_inquiry_proposals(
        connection_factory,
        viewer,
        released,
        (wrong,),
        config=request.config,
        clock=SystemClock(),
        **kwargs,
    )
    assert rejected.status == "rejected"
    (opening,) = _inquiry_openings(viewer, released, (proposal,), (), **kwargs)
    admitted = admit_inquiry_proposals(
        connection_factory,
        viewer,
        released,
        (proposal,),
        config=request.config,
        clock=SystemClock(),
        **kwargs,
    )
    assert admitted.status == "admitted"
    (inquiry,) = admitted.questions
    assert len(opening.seed_evidence_ids) == len(opening.focus_object_ids) == 1
    assert len(opening.input_evidence_ids) > 8 and len(opening.input_object_ids) > 8
    with connection_factory() as conn:
        focus, inputs, objects = conn.execute(
            "SELECT focus_object_ids,input_evidence_ids,input_object_ids "
            "FROM semantic_runs.investigations WHERE investigation_id=%s",
            (inquiry.investigation_id,),
        ).fetchone()
        assert focus == [str(atlas.object_id)]
        assert set(inputs) == set(opening.input_evidence_ids)
        assert set(objects) == set(opening.input_object_ids)
        assert conn.execute(
            "SELECT count(*) FROM semantic_runs.investigation_seed_evidence"
        ).fetchone() == (1,)
        event = conn.execute(
            "SELECT evidence_ids,object_ids FROM semantic_runs.goal_gap_changes "
            "WHERE watch_keys @> %s::jsonb ORDER BY change_id DESC LIMIT 1",
            ('[{"kind":"investigation","key":"' + inquiry.investigation_id + '"}]',),
        ).fetchone()
        assert set(inputs) <= set(event[0]) and set(objects) <= set(event[1])

    # Authorization-only source lineage/focus must not cause unrelated activation.
    unrelated = commit_evidence(
        app.evidence,
        tenant,
        source="uncited-identity",
        item="source",
        content="Start Lantern.",
        revision="r2",
    )
    unrelated_context = app.retrieval.freeze_snapshot(tenant, viewer, RunId("unrelated"))
    store = PostgresInvestigationStore(connection_factory)
    assert (
        store.activate(
            tenant,
            viewer,
            RunId("unrelated"),
            (unrelated.evidence_id,),
            evidence_cutoff_sequence=unrelated_context.evidence_cutoff_sequence,
            max_results=3,
            inactivity_window=100,
            snapshot=unrelated_context,
        ).records
        == ()
    )
    trigger = commit_evidence(
        app.evidence,
        tenant,
        source="new-certificate",
        item="update",
        content="Atlas still awaits the cobalt release certificate.",
    )
    bind_objects(app.objects, trigger, (atlas,), viewer)
    snapshot = app.retrieval.freeze_snapshot(tenant, viewer, RunId("inquiry-followup"))
    activation = store.activate(
        tenant,
        viewer,
        RunId("inquiry-followup"),
        (trigger.evidence_id,),
        evidence_cutoff_sequence=snapshot.evidence_cutoff_sequence,
        max_results=3,
        inactivity_window=100,
        snapshot=snapshot,
    )
    assert len(activation.records) == 1
    assert activation.records[0].focus_object_ids == (atlas.object_id,)

    def read():
        return PostgresInvestigationStore(connection_factory).read_for_question(
            tenant,
            viewer,
            "Atlas cobalt certificate",
            (atlas.object_id,),
            evidence_cutoff_sequence=snapshot.evidence_cutoff_sequence,
            max_results=3,
            snapshot=snapshot,
        )

    from fyralis.app.company_view import CompanyView

    def company_questions():
        view = CompanyView(connection_factory, viewer, "Atlas", RunId("input-company-view"))
        return {q["id"] for q in view.snapshot()["inquiries"]}

    assert inquiry.investigation_id in company_questions()
    current = read()
    (frozen,) = current.question_read_receipts
    assert set(opening.input_evidence_ids) <= set(frozen.evidence_ids)
    assert set(opening.input_object_ids) <= set(frozen.object_ids)
    cached = app.answering.ask_with_receipt(
        request.model_copy(update={"question_run_id": RunId("cached-with-inquiry")})
    )
    assert inquiry.investigation_id in {q.investigation_id for q in cached.receipt.inputs.inquiries}
    assert set(opening.input_evidence_ids) <= set(cached.receipt.evidence_ids)
    assert set(opening.input_object_ids) <= set(cached.receipt.object_ids)
    calls = len(model.requests)
    uncited = next(e for e in receipt.evidence_ids if e != source.evidence_id)

    def change_access(revoke):
        if revocation == "document":
            documents.append_document_entitlement(
                tenant,
                added.source_instance_id,
                added.document_key,
                _entitlement(
                    "other" if revoke else str(viewer.principal_id),
                    observed_at=datetime(2026, 8, 13 if revoke else 14, tzinfo=UTC),
                ),
                "revoke" if revoke else "restore",
            )
        else:
            eid = identity_source.evidence_id if revocation == "object" else uncited
            with connection_factory() as conn:
                conn.execute(
                    "UPDATE evidence.items SET access_compartments=%s "
                    "WHERE tenant_id=%s AND evidence_id=%s",
                    (["private"] if revoke else [], str(tenant), str(eid)),
                )

    change_access(True)
    assert inquiry.investigation_id not in company_questions()
    assert read().question_read_receipts == ()
    assert (
        store.search_open(
            tenant,
            viewer,
            proposal.question,
            proposal.resolution_need,
            (atlas.object_id,),
            evidence_cutoff_sequence=snapshot.evidence_cutoff_sequence,
            snapshot=snapshot,
        ).items
        == ()
    )
    with pytest.raises(InvestigationStoreConflict, match="authorized"):
        store.reauthorize_activation(tenant, viewer, snapshot, activation)
    with pytest.raises(InvestigationStoreConflict, match="inaccessible"):
        store.reauthorize_question_reads(
            tenant,
            viewer,
            (frozen,),
            snapshot=snapshot,
            historical=True,
            evidence_cutoff_sequence=snapshot.evidence_cutoff_sequence,
        )
    with pytest.raises(Exception, match=r"inaccessible|changed|authorized|visible"):
        app.answering.reauthorize(viewer, cached)
    assert (
        admit_inquiry_proposals(
            connection_factory,
            viewer,
            released,
            (proposal,),
            config=request.config,
            clock=SystemClock(),
            **kwargs,
        ).status
        == "rejected"
    )

    change_access(False)
    assert inquiry.investigation_id in company_questions()
    assert read().question_read_receipts == (frozen,)
    store.reauthorize_activation(tenant, viewer, snapshot, activation)
    store.reauthorize_question_reads(
        tenant,
        viewer,
        (frozen,),
        snapshot=snapshot,
        historical=True,
        evidence_cutoff_sequence=snapshot.evidence_cutoff_sequence,
    )
    if revocation == "document":
        # Preserve the existing whole-Question snapshot fence after ACL version changes.
        from fyralis.retrieval import RetrievalStaleSnapshot

        with pytest.raises(RetrievalStaleSnapshot):
            app.answering.reauthorize(viewer, cached)
        fresh = app.answering.ask_with_receipt(
            request.model_copy(update={"question_run_id": RunId("fresh-after-entitlement-restore")})
        )
        app.answering.reauthorize(viewer, fresh)
    else:
        app.answering.reauthorize(viewer, cached)
    replay = admit_inquiry_proposals(
        connection_factory,
        viewer,
        released,
        (proposal,),
        config=request.config,
        clock=SystemClock(),
        **kwargs,
    )
    assert replay == admitted
    assert len(model.requests) == calls + (2 if revocation == "document" else 0)


def test_forward_upgrade_preserves_legacy_opening_and_read_digests(connection_factory, tenant):
    import json
    from pathlib import Path

    from fyralis.app import compose_runtime
    from fyralis.semantic_loop import InvestigationOpenEffect
    from scripts.migrate import apply_migrations
    from tests.retrieval.conftest import principal
    from tests.semantic_loop.test_investigations import _run
    from tests.support.app_identity_ingestion import NoModel

    app = compose_runtime(connection_factory, NoModel())
    viewer = principal(tenant)
    atlas = register_object(app.objects, tenant, "Atlas", "legacy-atlas")
    source = commit_evidence(
        app.evidence, tenant, source="legacy", item="opening", content="Atlas launch awaits review."
    )
    bind_objects(app.objects, source, (atlas,), viewer)
    context = _run(app.retrieval, app.journal, tenant, viewer, source, "legacy-opening")
    legacy = {
        "effect_ordinal": 1,
        "question": "When will Atlas launch?",
        "normalized_question": "when will atlas launch?",
        "materiality": "The date determines the launch commitment.",
        "resolution_need": "A launch date.",
        "focus_object_ids": [str(atlas.object_id)],
        "seed_evidence_ids": [str(source.evidence_id)],
        "access_compartments": [],
        "reviewed_investigation_ids": [],
        "novelty_reason": "No prior question.",
        "reuse_investigation_id": None,
    }
    opening = InvestigationOpenEffect.model_validate_json(json.dumps(legacy))
    assert opening.model_dump_json() == json.dumps(legacy, separators=(",", ":"))
    store = PostgresInvestigationStore(connection_factory)
    stored = store.apply_effects(
        tenant,
        RunId("legacy-opening"),
        (opening,),
        (),
        principal=viewer,
        snapshot=context.snapshot,
        max_open=100,
        inactivity_window=100,
    )
    before = store.read_for_question(
        tenant,
        viewer,
        "Atlas launch",
        (atlas.object_id,),
        evidence_cutoff_sequence=context.snapshot.evidence_cutoff_sequence,
        max_results=3,
        snapshot=context.snapshot,
    )
    assert len(before.question_read_receipts) == 1
    with connection_factory() as conn:
        # A legacy row and opening receipt predate the two new columns.
        conn.execute(
            "ALTER TABLE semantic_runs.investigations DROP COLUMN input_evidence_ids, "
            "DROP COLUMN input_object_ids"
        )
        migration = Path(__file__).resolve().parents[2] / (
            "migrations/semantic_runs/091_investigation_input_provenance.sql"
        )
        conn.execute(migration.read_text())
        assert conn.execute(
            "SELECT input_evidence_ids,input_object_ids FROM semantic_runs.investigations"
        ).fetchone() == ([], [])
        apply_migrations(conn)
    after = PostgresInvestigationStore(connection_factory).read_for_question(
        tenant,
        viewer,
        "Atlas launch",
        (atlas.object_id,),
        evidence_cutoff_sequence=context.snapshot.evidence_cutoff_sequence,
        max_results=3,
        snapshot=context.snapshot,
    )
    assert after == before
    replay = PostgresInvestigationStore(connection_factory).apply_effects(
        tenant,
        RunId("legacy-opening"),
        (opening,),
        (),
        principal=viewer,
        snapshot=context.snapshot,
        max_open=100,
        inactivity_window=100,
    )
    assert replay == stored
