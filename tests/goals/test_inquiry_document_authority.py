"""Document-specific grants cannot be approximated by Investigation compartments."""

from datetime import UTC, datetime

import pytest

from fyralis.connectors import normalize_document
from fyralis.evidence import DocumentBlock, DocumentBlockKind
from fyralis.foundation import PrincipalId, RunId, SourceInstanceId
from fyralis.semantic_loop import (
    InvestigationDecisionEffect,
    InvestigationDisposition,
    InvestigationStoreConflict,
    PostgresInvestigationStore,
    PostgresRunJournal,
)
from tests.goals.test_goal_store import scenario as scenario
from tests.retrieval.conftest import bind_objects, commit_evidence
from tests.semantic_loop.test_investigations import _open_effect, _run
from tests.support.retrieval_document_retrieval import _entitlement, _ledger, _occurrence


@pytest.fixture(params=("seed", "working-state"))
def protected(request, scenario, connection_factory):
    tenant, reader, sources, _, _, _, operation, retrieval, registry, _ = scenario
    documents = _ledger(connection_factory, tenant)
    document = documents.append_document_revision(
        normalize_document(
            _occurrence(
                tenant,
                _entitlement(str(reader.principal_id)),
                blocks=(
                    DocumentBlock(
                        kind=DocumentBlockKind.PARAGRAPH,
                        native_block_id="private-inquiry",
                        text="Rook Atlas cobalt delivery depends on a confidential permit.",
                    ),
                ),
            )
        ),
        "private-inquiry-doc",
    ).inserted_evidence[0]
    objects = tuple(registry.get(tenant, item, reader) for item in operation().grounded_object_ids)
    bind_objects(registry, document, objects, reader)
    journal = PostgresRunJournal(connection_factory)
    store = PostgresInvestigationStore(connection_factory)
    seed = document if request.param == "seed" else sources[0]
    context = _run(retrieval, journal, tenant, reader, seed, "inquiry-private-open")
    opening = _open_effect(
        question="What is the confidential cobalt permit delivery?",
        resolution_need="Confirmed cobalt permit delivery date",
        seed_evidence_ids=(seed.evidence_id,),
        focus_object_ids=operation().grounded_object_ids,
        novelty_reason="No prior inquiry",
    )
    saved = store.apply_effects(
        tenant,
        RunId("inquiry-private-open"),
        (opening,),
        (),
        max_open=20,
        inactivity_window=200,
        principal=reader,
        snapshot=context.snapshot,
    )
    identifier = saved.opened_investigation_ids[0]
    if request.param == "working-state":
        context = _run(retrieval, journal, tenant, reader, document, "inquiry-private-continue")
        store.apply_effects(
            tenant,
            RunId("inquiry-private-continue"),
            (),
            (
                InvestigationDecisionEffect(
                    effect_ordinal=1,
                    investigation_id=identifier,
                    disposition=InvestigationDisposition.KEEP_OPEN,
                    reason="Private progress",
                    evidence_ids=(document.evidence_id,),
                    matched_evidence_sequence=document.evidence_sequence,
                    working_state="Confidential permit holder identified.",
                    next_needed="Permit delivery date.",
                ),
            ),
            max_open=20,
            inactivity_window=200,
            principal=reader,
            snapshot=context.snapshot,
        )
    trigger = commit_evidence(
        documents,
        tenant,
        source="public-followup",
        item="trigger",
        content="Rook Atlas cobalt certificate delivery needs confirmation.",
    )
    bind_objects(registry, trigger, objects, reader)
    return (
        tenant,
        reader,
        document,
        documents,
        store,
        identifier,
        trigger,
        retrieval,
        journal,
        opening,
    )


def surface_reads(protected, reader, label, snapshot=None):
    tenant, _, _, _, store, _, trigger, retrieval, journal, opening = protected
    context = _run(retrieval, journal, tenant, reader, trigger, label)
    frozen = snapshot or context.snapshot
    activation = store.activate(
        tenant,
        reader,
        RunId(label),
        (trigger.evidence_id,),
        evidence_cutoff_sequence=frozen.evidence_cutoff_sequence,
        max_results=8,
        inactivity_window=200,
        snapshot=frozen,
    )
    lookup = store.search_open(
        tenant,
        reader,
        opening.question,
        opening.resolution_need,
        opening.focus_object_ids,
        evidence_cutoff_sequence=frozen.evidence_cutoff_sequence,
        snapshot=frozen,
    )
    question = store.read_for_question(
        tenant,
        reader,
        opening.question,
        opening.focus_object_ids,
        evidence_cutoff_sequence=frozen.evidence_cutoff_sequence,
        max_results=8,
        snapshot=frozen,
    )
    return activation, lookup, question, frozen


def test_all_model_visible_inquiry_reads_require_document_grant(protected):
    _, reader, _, _, _, identifier, *_ = protected
    visible = surface_reads(protected, reader, "visible")
    assert visible[0].records[0].investigation_id == identifier
    assert visible[1].items[0].investigation_id == identifier
    assert visible[2].question_uncertainties
    other = reader.model_copy(update={"principal_id": PrincipalId("without-document-grant")})
    hidden = surface_reads(protected, other, "hidden")
    assert not hidden[0].records
    assert not hidden[1].items and hidden[1].total == 0
    assert not hidden[2].question_uncertainties


def test_revocation_hides_originally_authorized_frozen_inquiry(protected):
    tenant, reader, _, documents, _, _, *_ = protected
    frozen = surface_reads(protected, reader, "before-revoke")[3]
    documents.append_document_entitlement(
        tenant,
        SourceInstanceId("knowledge-docs"),
        "annual-plan",
        _entitlement("another-reader", observed_at=datetime(2026, 8, 13, tzinfo=UTC)),
        "revoke-inquiry",
    )
    hidden = surface_reads(protected, reader, "after-revoke", snapshot=frozen)
    assert not hidden[0].records and not hidden[1].items and not hidden[2].question_uncertainties


def test_new_grant_does_not_authorize_a_pre_grant_snapshot(protected):
    tenant, reader, _, documents, _, _, *_ = protected
    other = reader.model_copy(update={"principal_id": PrincipalId("later-granted")})
    frozen = surface_reads(protected, other, "before-grant")[3]
    documents.append_document_entitlement(
        tenant,
        SourceInstanceId("knowledge-docs"),
        "annual-plan",
        _entitlement("later-granted", observed_at=datetime(2026, 8, 13, tzinfo=UTC)),
        "grant-inquiry",
    )
    old = surface_reads(protected, other, "old-grant", snapshot=frozen)
    assert not old[0].records and not old[1].items and not old[2].question_uncertainties
    fresh = surface_reads(protected, other, "new-grant")
    assert fresh[0].records and fresh[1].items and fresh[2].question_uncertainties


def test_hidden_inquiry_is_not_reused_or_named_by_writer(protected):
    tenant, reader, document, _, store, identifier, trigger, retrieval, journal, opening = protected
    other = reader.model_copy(update={"principal_id": PrincipalId("without-document-grant")})
    context = _run(retrieval, journal, tenant, other, trigger, "public-opening")
    duplicate = opening.model_copy(update={"seed_evidence_ids": (trigger.evidence_id,)})
    with pytest.raises(InvestigationStoreConflict, match="admission unavailable") as error:
        store.apply_effects(
            tenant,
            RunId("public-opening"),
            (duplicate,),
            (),
            max_open=20,
            inactivity_window=200,
            principal=other,
            snapshot=context.snapshot,
        )
    assert identifier not in str(error.value)
    distinct = duplicate.model_copy(
        update={
            "question": "Has the cobalt shipment reached Atlas?",
            "normalized_question": "has the cobalt shipment reached atlas",
        }
    )
    store.validate_opening(
        tenant,
        other,
        distinct,
        evidence_cutoff_sequence=context.snapshot.evidence_cutoff_sequence,
        snapshot=context.snapshot,
    )
    result = store.apply_effects(
        tenant,
        RunId("public-opening"),
        (distinct,),
        (),
        max_open=20,
        inactivity_window=200,
        principal=other,
        snapshot=context.snapshot,
    )
    assert result.opened_investigation_ids and not result.deduplicated_investigation_ids
    missing_principal = opening.model_copy(update={"seed_evidence_ids": (document.evidence_id,)})
    with pytest.raises(InvestigationStoreConflict, match="admission unavailable"):
        store.apply_effects(
            tenant,
            RunId("no-principal"),
            (missing_principal,),
            (),
            max_open=20,
            inactivity_window=200,
        )
