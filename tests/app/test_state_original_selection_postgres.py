"""Actual frozen State basis selection uses full source rights and ordinary acquisition."""

import asyncio
import json
from datetime import UTC, datetime

import pytest

from fyralis.connectors import normalize_document
from fyralis.evidence import DocumentBlock, DocumentBlockKind
from fyralis.foundation import RunId
from fyralis.providers.assimilation_handles import AssimilationHandles
from fyralis.providers.codex_search_mcp import CodexSearchMcpServer
from fyralis.providers.evidence_navigation import EvidenceNavigation
from fyralis.providers.identity_wire import ReconciliationDelta, reconciliation_belief_upserts
from fyralis.retrieval import (
    BootstrapMode,
    BootstrapRequest,
    RetrievalBudget,
    RetrievalHandleError,
    RetrievalStaleSnapshot,
)
from fyralis.semantic_loop import RunCapability, RunMode, SemanticRunConflict, SemanticRunRequest
from fyralis.semantic_loop.object_states import (
    ObjectLocalStateConflict,
    ObjectLocalStateFormationContext,
    make_object_local_state_entry_effect,
    make_object_local_state_entry_mutation,
)
from tests.app.test_shared_context_reuse import session_for
from tests.providers.test_native_staging_consistency import sdk_client
from tests.retrieval.conftest import bind_objects, register_object
from tests.support.app_shared_identity_batch import CONFIG, staged
from tests.support.retrieval_document_retrieval import _entitlement, _ledger, _occurrence
from tests.support.semantic_loop_object_states import _start_run


def _session(connection_factory, tenant):
    app, ids, viewer = staged(
        connection_factory,
        tenant,
        ("Project Lantern's baseline remains under review.",),
        write_capabilities=frozenset({RunCapability.OBJECT_STATE, RunCapability.SEARCH}),
    )
    owner = register_object(app.objects, tenant, "Project Lantern", "state-original-owner")
    trigger = app.evidence.get(tenant, ids[0], viewer)
    bind_objects(app.objects, trigger, (owner,), viewer)
    ledger = _ledger(connection_factory, tenant)
    documents = []
    for index in range(9):
        occurrence = _occurrence(
            tenant,
            _entitlement(str(viewer.principal_id)),
            document_key=f"basis-{index}",
            blocks=(
                DocumentBlock(
                    kind=DocumentBlockKind.PARAGRAPH,
                    native_block_id="original",
                    text=f"Project Lantern original {index}: Maya confirmed the baseline.",
                ),
            ),
        )
        ledger.append_document_revision(normalize_document(occurrence), f"basis-{index}")
        evidence_id = (
            ledger.document_manifest(
                tenant,
                occurrence.source_instance_id,
                occurrence.document_key,
                viewer,
            )
            .sections[0]
            .evidence_id
        )
        source = ledger.get(tenant, evidence_id, viewer)
        bind_objects(app.objects, source, (owner,), viewer)
        documents.append((occurrence, source))
    support = tuple(sorted((source.evidence_id for _, source in documents), key=str))
    context = _start_run(
        app.retrieval,
        app.journal,
        tenant,
        viewer,
        documents[0][1],
        "seed-original-basis",
    )
    target = app.object_states.load(tenant, viewer, context.snapshot, (owner.object_id,)).targets[0]
    mutation = make_object_local_state_entry_mutation(
        operation_ordinal=1,
        operation="add",
        dimension="Who confirmed the baseline?",
        entry_id="baseline-belief",
        entry_version=1,
        entry_version_id="baseline-belief-v1",
        statement="Maya confirmed Project Lantern's baseline.",
        basis_evidence_ids=support,
        grounded_object_ids=(owner.object_id,),
        predecessor_version_id=None,
        close_disposition=None,
        close_reason=None,
    )
    app.object_states.apply_effects(
        tenant,
        RunId("seed-original-basis"),
        viewer,
        (
            make_object_local_state_entry_effect(
                effect_ordinal=1,
                object_id=owner.object_id,
                expected_object_version=target.object_version,
                expected_state_version=0,
                expected_prior_effect_digest=None,
                supporting_evidence_ids=support,
                grounded_object_ids=(owner.object_id,),
                entry_mutations=(mutation,),
                active_entry_version_ids=(mutation.entry_version_id,),
                access_scope_digest=context.snapshot.access_scope_digest,
                formation_context=ObjectLocalStateFormationContext(
                    turn_request_digest="4" * 64,
                    model_evidence_ids=support,
                    trigger_evidence_ids=(documents[0][1].evidence_id,),
                    reconciliation_evidence_ids=tuple(
                        eid for eid in support if eid != documents[0][1].evidence_id
                    ),
                ),
            ),
        ),
    )
    current = app.retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId("read-state-originals"),
            trigger_evidence_ids=ids,
            object_ids=(owner.object_id,),
            budget=RetrievalBudget(max_results=1, max_characters=20_000),
        ),
    )
    request = SemanticRunRequest(
        tenant_id=tenant,
        principal=viewer,
        semantic_run_id=current.snapshot.scope_id,
        mode=RunMode.ASSIMILATE,
        capabilities=frozenset({RunCapability.OBJECT_STATE, RunCapability.SEARCH}),
        config=CONFIG.model_copy(update={"max_search_rounds": 0}),
        context=current,
        direct_state_object_ids=(owner.object_id,),
    )
    session = session_for(app, request)
    first = session.turn()
    entry = next(
        entry
        for owner in first.object_local_states
        for entry in owner.entries
        if entry.entry.token == "baseline-belief"
    )
    assert entry.support_evidence_count == 9 and not entry.supporting_evidence_handles
    initial = {
        item.evidence_id
        for item in session._context_preparation[1].state.exposure.evidence
        if item.handle in first.model_evidence_handles
    }
    visible = set(support) & initial
    unseen = set(support) - initial
    assert unseen, "The issued belief must include originals not already delivered to the model"
    print(
        "INITIAL_STATE_ORIGINALS "
        + json.dumps(
            {
                "support_count": len(support),
                "visible_count": len(visible),
                "unseen_count": len(unseen),
                "visible_ids": sorted(map(str, visible)),
                "unseen_ids": sorted(map(str, unseen)),
            },
            sort_keys=True,
        )
    )
    return session, ledger, documents, entry


def test_native_state_original_selection_pages_and_rejects_partial_support_rights(
    connection_factory,
    tenant,
):
    session, ledger, documents, entry = _session(connection_factory, tenant)
    first = session.read_state_originals(entry.entry.token)
    assert first["current_answer"] == entry.statement
    assert first["support_evidence_count"] == 9 and len(first["evidence"]) == 8
    assert first["continuation"] and not first["complete"]
    assert session.read_state_originals(entry.entry.token) == first
    second = session.read_state_originals(entry.entry.token, first["continuation"])
    assert len(second["evidence"]) == 1 and second["complete"]
    assert second["continuation"] is None
    assert set(first["evidence"]).isdisjoint(second["evidence"])
    contents = session.read_evidence_contents(tuple((*first["evidence"],)))
    assert all("Maya confirmed the baseline" in text for text in contents.values())
    assert len(session.document_read_evidence_ids) == 9
    hydrated = next(
        entry
        for owner in session.turn().object_local_states
        for entry in owner.entries
        if entry.entry.token == "baseline-belief"
    )
    assert len(hydrated.supporting_evidence_handles) == 9
    # Revoking a non-first-page source revokes the whole State basis, even though
    # the requested first page consists exclusively of previously acquired records.
    hidden_id = session.app.retrieval._resolve_evidence_handles(
        tenant,
        session.principal,
        session.snapshot,
        tuple(h for h in hydrated.supporting_evidence_handles if h.token == second["evidence"][0]),
    )[0]
    occurrence, _ = next(item for item in documents if item[1].evidence_id == hidden_id)
    ledger.append_document_entitlement(
        tenant,
        occurrence.source_instance_id,
        occurrence.document_key,
        _entitlement("other-reader", observed_at=datetime(2026, 8, 13, tzinfo=UTC)),
        "revoke-ninth",
    )
    before = session.document_read_evidence_ids.copy()
    with pytest.raises(
        (
            RetrievalHandleError,
            RetrievalStaleSnapshot,
            SemanticRunConflict,
            ObjectLocalStateConflict,
            ValueError,
        )
    ):
        session.read_state_originals(entry.entry.token)
    assert session.document_read_evidence_ids == before
    current_context = session.app.retrieval.bootstrap(
        tenant,
        session.principal,
        session.bootstrap.model_copy(
            update={
                "scope_id": RunId("revoked-state-originals"),
                "snapshot": None,
            }
        ),
    )
    expected_first = tuple(sorted((source.evidence_id for _, source in documents), key=str))[:8]
    authorized = session.app.retrieval.hydrate_evidence(
        tenant,
        session.principal,
        current_context.snapshot,
        expected_first,
    )
    assert len(authorized.evidence) == 8  # Each requested first-page source is readable.
    current_state = session.app.object_states.load(
        tenant,
        session.principal,
        current_context.snapshot,
        session.bootstrap.object_ids,
    )
    assert not any(
        active.entry_id == "baseline-belief"
        for target in current_state.targets
        if target.current is not None
        for active in target.current.active_entries
    ), "A current State read must not expose only eight of nine required support sources"
    ledger.append_document_entitlement(
        tenant,
        occurrence.source_instance_id,
        occurrence.document_key,
        _entitlement(
            str(session.principal.principal_id), observed_at=datetime(2026, 8, 14, tzinfo=UTC)
        ),
        "restore-ninth",
    )
    # Rights restoration does not silently refresh a frozen entitlement snapshot.
    with pytest.raises(RetrievalStaleSnapshot, match="entitlement version changed"):
        session.read_state_originals(entry.entry.token)
    restored_context = session.app.retrieval.bootstrap(
        tenant,
        session.principal,
        session.bootstrap.model_copy(
            update={
                "scope_id": RunId("restored-state-originals"),
                "snapshot": None,
                "budget": RetrievalBudget(max_results=1, max_characters=20_000),
            }
        ),
    )
    restored = session_for(
        session.app,
        SemanticRunRequest(
            tenant_id=tenant,
            principal=session.principal,
            semantic_run_id=restored_context.snapshot.scope_id,
            mode=RunMode.ASSIMILATE,
            capabilities=session.app.normal_write_capabilities,
            config=session.runner.config,
            context=restored_context,
            direct_state_object_ids=session.bootstrap.object_ids,
        ),
    )
    restored_entry = next(
        e
        for owner in restored.turn().object_local_states
        for e in owner.entries
        if e.entry.token == entry.entry.token
    )
    assert restored_entry.entry_version_id == entry.entry_version_id
    with pytest.raises(ValueError, match="continuation"):
        restored.read_state_originals(entry.entry.token, first["continuation"])
    restored_first = restored.read_state_originals(entry.entry.token)
    assert restored_first["support_evidence_count"] == first["support_evidence_count"] == 9
    restored_ids = restored.app.retrieval._resolve_evidence_handles(
        tenant,
        restored.principal,
        restored.snapshot,
        tuple(
            h
            for h in restored.turn().model_evidence_handles
            if h.token in restored_first["evidence"]
        ),
    )
    assert set(restored_ids) == set(expected_first)
    restored_second = restored.read_state_originals(
        entry.entry.token,
        restored_first["continuation"],
    )
    assert restored_second["complete"] and len(restored_second["evidence"]) == 1
    assert restored_first["continuation"] != first["continuation"]
    print(
        "STATE_ORIGINAL_AUTHORITY "
        + json.dumps(
            {
                "old_snapshot_denied_after_restore": True,
                "fresh_snapshot_read_succeeded": True,
                "first_page_source_ids_equal": True,
                "entry_version_unchanged": True,
                "old_continuation_rejected": True,
                "all_first_page_sources_readable_while_ninth_denied": True,
                "partial_support_state_hidden": True,
            },
            sort_keys=True,
        )
    )


def test_native_original_acquisition_failure_rolls_back_then_explicit_retry_succeeds(
    connection_factory,
    tenant,
    monkeypatch,
):
    session, _, _, entry = _session(connection_factory, tenant)
    original = session.turn
    prior = (
        session.document_read_evidence_ids.copy(),
        session.issued_evidence.copy(),
        session._context_preparation,
        session._delivered_turn,
        session._issued_source_references.copy(),
        session.retained_state_entry_handles.copy(),
        session._prepared_request_inputs,
        session._document_preparation,
    )

    def failure():
        if session.document_read_evidence_ids:
            raise RuntimeError("injected original acquisition failure")
        return original()

    monkeypatch.setattr(session, "turn", failure)
    with pytest.raises(RuntimeError, match="injected original acquisition failure"):
        session.read_state_originals(entry.entry.token)
    assert (
        session.document_read_evidence_ids,
        session.issued_evidence,
        session._context_preparation,
        session._delivered_turn,
        session._issued_source_references,
        session.retained_state_entry_handles,
        session._prepared_request_inputs,
        session._document_preparation,
    ) == prior
    monkeypatch.setattr(session, "turn", original)
    result = session.read_state_originals(entry.entry.token)
    assert len(result["evidence"]) == 8


def test_native_changed_entry_body_reference_resolves_and_rechecks_full_source_authority(
    connection_factory,
    tenant,
):
    session, ledger, documents, entry = _session(connection_factory, tenant)

    def current():
        # The native reader needs the authorized source/State view, not the
        # unrelated semantic signal classifier used by full reconciliation.
        turn = session.turn()
        records = {
            item.handle: item
            for item in (
                *turn.context.visible_evidence,
                *(
                    item
                    for result in turn.search_results
                    for item in result.results.visible_evidence
                ),
            )
        }
        return {
            "evidence": [
                {"handle": handle.token, "content": records[handle].content}
                for handle in turn.model_evidence_handles
            ],
            "objects": [
                {
                    "object": owner.object_handle.token,
                    "current_beliefs": [
                        {
                            "belief": row.entry.token,
                            "current_answer": row.statement,
                            "basis": [handle.token for handle in row.supporting_evidence_handles],
                        }
                        for row in owner.entries
                    ],
                }
                for owner in turn.object_local_states
            ],
        }

    initial = current()
    first = session.read_state_originals(entry.entry.token)
    session.read_state_originals(entry.entry.token, first["continuation"])
    delta = ReconciliationDelta(initial).update(current())
    references = AssimilationHandles()
    references.issue(initial)
    shown = references.issue(delta)
    changed = next(
        row
        for owner in shown["objects"]["upsert"]
        for row in reconciliation_belief_upserts(owner)
        if "current_answer_from_belief" in row
    )
    choice = changed["current_answer_from_belief"]
    assert choice == changed["belief"]
    assert entry.statement not in json.dumps(shown)
    nav = EvidenceNavigation(
        initial,
        current,
        read_contents=session.read_evidence_contents,
        read_state_originals=session.read_state_originals,
        read_state_originals_many=session.read_state_originals_many,
    )
    server = CodexSearchMcpServer(
        lambda _: None,
        evidence_navigation=nav,
        references=references,
        state_review_tools={"stage": lambda _: {}, "amend": lambda _: {}, "read": lambda _: {}},
    )

    async def drive():
        async with sdk_client(server) as sdk:
            result = await sdk.call_tool(
                "read_evidence",
                {
                    "reads": [
                        {"belief": choice},
                        {"belief": choice, "continuation": first["continuation"]},
                        {"belief": choice, "part": "full"},
                    ]
                },
            )
            assert not result.is_error, result
            selected = result.structured_content["state_sources"]
            assert len(selected) == 3 and all(
                row["current_answer"] == entry.statement for row in selected
            )
            assert [len(row["evidence"]) for row in selected] == [8, 1, 8]
            assert len(result.structured_content["reads"]) == 9
            occurrence, _ = documents[-1]
            ledger.append_document_entitlement(
                tenant,
                occurrence.source_instance_id,
                occurrence.document_key,
                _entitlement("other-reader", observed_at=datetime(2026, 8, 13, tzinfo=UTC)),
                "body-reference-revoke",
            )
            before = session.document_read_evidence_ids.copy()
            denied = await sdk.call_tool("read_evidence", {"reads": [{"belief": choice}]})
            assert denied.is_error or denied.structured_content["error"] == "evidence_read_rejected"
            assert not (denied.structured_content or {}).get("reads")
            assert session.document_read_evidence_ids == before

    with server:
        asyncio.run(drive())
