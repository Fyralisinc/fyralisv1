"""Inquiry delivery extends review custody without rebuilding unchanged State/history."""

import asyncio
import copy

import httpx2
import pytest
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

from fyralis.app import compose_runtime
from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner, _BatchSession
from fyralis.foundation import RunId
from fyralis.providers import ScriptedProvider
from fyralis.providers.codex_search_mcp import CodexSearchMcpServer
from fyralis.retrieval import RetrievalHandleError
from fyralis.semantic_loop import SemanticRunConflict
from tests.app.test_atomic_joint_validator import SOURCE, AtomicProposalModel
from tests.app.test_catalog_state_lookup_flow import _canonical_rows, _seed_state
from tests.app.test_inquiry_update_handoff import scenario, selection_request
from tests.app.test_prepared_identity_context import no_change
from tests.app.test_shared_context_reuse import count_preparations, session_for
from tests.evidence.conftest import candidate
from tests.semantic_loop.test_investigations import _open_effect, _run
from tests.support.app_identity_ingestion import NoModel
from tests.support.app_shared_identity_batch import CONFIG


def delivery_scenario(connect, tenant):
    app, ids, viewer, first = scenario(connect, tenant)
    with connect() as connection:
        seed_id, owner_id = connection.execute(
            "SELECT seed.evidence_id, inquiry.focus_object_ids[1] "
            "FROM semantic_runs.investigations inquiry "
            "JOIN semantic_runs.investigation_seed_evidence seed "
            "USING (tenant_id,investigation_id) "
            "WHERE inquiry.investigation_id=%s",
            (first,),
        ).fetchone()
    seed = app.evidence.get(tenant, seed_id, viewer)
    owner = app.objects.get(tenant, owner_id, viewer)
    _seed_state(app, tenant, viewer, owner, seed, 3)
    _run(app.retrieval, app.journal, tenant, viewer, seed, "delivery-inquiries")
    opened = app.investigations.apply_effects(
        tenant,
        RunId("delivery-inquiries"),
        tuple(
            _open_effect(
                question=f"What delivery milestone decision resolves dependency {index}?",
                resolution_need=f"A delivery milestone dependency {index} decision.",
                seed_evidence_ids=(seed.evidence_id,),
                focus_object_ids=(owner.object_id,),
                effect_ordinal=index + 1,
                reviewed_investigation_ids=(first,),
                novelty_reason=f"Dependency {index} is an independent milestone decision.",
            )
            for index in range(4)
        ),
        (),
        max_open=100,
        inactivity_window=5_000,
    )
    return app, ids, viewer, owner, (first, *opened.opened_investigation_ids)


@pytest.mark.parametrize("interrupt", [False, True], ids=["publication", "rollback-recovery"])
def test_native_inquiry_pages_bound_state_history_work_and_publish_reuse(
    connection_factory,
    tenant,
    monkeypatch,
    interrupt,
    record_property,
):
    app, ids, viewer, owner, inquiries = delivery_scenario(connection_factory, tenant)
    # Select the already-existing owner as a State read target while leaving inquiry
    # activation disabled. Lookup IDs must remain reuse-only, including at publication.
    config = CONFIG.model_copy(update={"max_activated_investigations_per_run": 0})
    from tests.retrieval.conftest import bind_objects

    source = candidate(
        tenant,
        "decisions",
        "delivery-state-source",
        "1",
        order=1,
        content=SOURCE + " Atlas reviews the milestone.",
    ).model_copy(
        update={
            "attributes": (("native_signal_type", "architecture_decisions.adr.decision"),),
        }
    )
    ids = (app.evidence.append_for_identity(source, "delivery-state-source").evidence.evidence_id,)
    bind_objects(app.objects, app.evidence.get(tenant, ids[0], viewer), (owner,), viewer)
    monkeypatch.setattr(
        app.semantic_loop,
        "initial_investigation_catalog",
        lambda request: {
            "complete": False,
            "items": [],
            "total": len(inquiries),
        },
    )
    preparations = count_preparations(app.semantic_loop, monkeypatch)
    history, load_history = [], app.object_states.load_history

    def counted_history(*args, **kwargs):
        history.append(args[3].object_id)
        return load_history(*args, **kwargs)

    monkeypatch.setattr(app.object_states, "load_history", counted_history)
    sessions, turn = [], _BatchSession.turn

    def observe_session(session):
        sessions.append(session)
        return turn(session)

    monkeypatch.setattr(_BatchSession, "turn", observe_session)

    class Model(AtomicProposalModel):
        def propose_atomic_joint_batch(self, request, sources, search, lookup, current, **kwargs):
            before = current()
            session = sessions[-1]
            cached = session._context_preparation[1]
            old_state = copy.deepcopy(cached.state)
            assert cached.state.object_state_snapshot.targets
            assert history  # Exercise the actual history primitive, not an empty State fixture.
            work = len(preparations), len(history)
            page_sizes = []
            callback = kwargs["lookup_investigations"]

            async def pages(server):
                async with (
                    httpx2.AsyncClient(headers={"Authorization": f"Bearer {server.token}"}) as http,
                    streamable_http_client(server.url, http_client=http) as streams,
                    ClientSession(*streams) as sdk,
                ):
                    await sdk.initialize()
                    query = {
                        "question": "What establishes the delivery milestone?",
                        "resolution_need": "A delivery milestone decision.",
                        "focus_objects": [],
                        "limit": 2,
                    }
                    mistaken = await sdk.call_tool(
                        "lookup_investigations",
                        {
                            "query": {**query, "focus_objects": ["h_unissued"]},
                        },
                    )
                    assert mistaken.structured_content["status"] == "rejected"
                    found, next_query = [], query
                    while True:
                        corrected = await sdk.call_tool(
                            "lookup_investigations",
                            {
                                "query": next_query,
                            },
                        )
                        assert not corrected.is_error, corrected
                        page = corrected.structured_content
                        assert page["reference_authority"] == "reuse_only"
                        assert all("handle" not in item for item in page["items"])
                        page_sizes.append(len(page["items"]))
                        found.extend(item["investigation_id"] for item in page["items"])
                        assert current() == before
                        assert (len(preparations), len(history)) == work
                        if page["continuation"] is None:
                            return found
                        next_query = {"continuation": page["continuation"]}

            with CodexSearchMcpServer(search, lookup_investigations=callback) as server:
                found = asyncio.run(pages(server))
            assert len(found) == len(set(found)) == len(inquiries)
            assert set(found) == set(inquiries)
            assert page_sizes == [2, 2, 1]
            advanced = session._context_preparation[1]
            assert set(advanced.request.prior_inquiry_lookup_ids) == set(inquiries)
            assert advanced.request.prior_investigation_selections == ()
            assert advanced.turn.activated_investigations == ()
            assert cached.state == old_state
            self.work = {
                "pages": len(page_sizes),
                "delivered_inquiries": len(found),
                "cold_builds_before_pages": work[0],
                "cold_builds_after_pages": len(preparations),
                "history_reads_before_pages": work[1],
                "history_reads_after_pages": len(history),
            }
            with app.database_scope.publication(repeatable_read=True):
                fresh = app.semantic_loop.prepare_identity_context(advanced.request)
                assert fresh.turn == advanced.turn
                assert fresh.state.object_state_snapshot == advanced.state.object_state_snapshot
                assert fresh.state.exposure == advanced.state.exposure
            result = super().propose_atomic_joint_batch(
                request,
                sources,
                search,
                lookup,
                current,
                **kwargs,
            )
            result["response"]["open_investigations"] = [
                {
                    "focus_objects": ["S1/N1"],
                    "question": "What fixes release timing?",
                    "resolution_need": "An authorized launch date.",
                    "materiality": "Launch coordination depends on the answer.",
                    "seed_evidence_handles": [
                        h.token for h in before.context.trigger.evidence_handles
                    ],
                    "novelty_reason": None,
                    "reuse_investigation_id": inquiries[-1],
                    "reviewed_investigation_ids": ["forged-model-coverage"],
                }
            ]
            return result

    model = Model()
    before = _canonical_rows(connection_factory)

    def fail_publication(stage):
        if stage == "after_identity_checkpoint":
            raise RuntimeError("injected publication rollback after inquiry delivery")

    runner = SharedIdentityBatchRunner(
        app,
        model,
        config,
        fault=fail_publication if interrupt else None,
    )
    if interrupt:
        with pytest.raises(RuntimeError, match="injected publication rollback"):
            runner.run(viewer, ids)
        assert _canonical_rows(connection_factory) == before
        assert SharedIdentityBatchRunner(app, model, config).run(viewer, ids).acknowledged
    else:
        assert runner.run(viewer, ids).acknowledged
    assert model.calls == 1
    with connection_factory() as connection:
        recovery = connection.execute(
            "SELECT recovery_json FROM workflow_assimilation.shared_identity_sessions",
        ).fetchone()[0]
        assert set(recovery["inquiry_lookup_ids"]) == set(inquiries)
        assert recovery["investigation_selections"] == []
        assert connection.execute(
            "SELECT disposition,investigation_id "
            "FROM semantic_runs.investigation_opening_admissions "
            "WHERE investigation_id=%s AND disposition='reused'",
            (inquiries[-1],),
        ).fetchone() == ("reused", inquiries[-1])
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.goal_versions",
        ).fetchone() == (1,)
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.object_local_state_entry_versions",
        ).fetchone() == (4,)
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.investigations",
        ).fetchone() == (5,)
    published = _canonical_rows(connection_factory)

    class ForbiddenModel(AtomicProposalModel):
        def propose_atomic_joint_batch(self, *args, **kwargs):
            pytest.fail("Saved source replay must not contact a provider")

    cold = compose_runtime(
        connection_factory,
        ScriptedProvider(()),
        identity_model=NoModel(),
        semantic_config=config,
        normal_write_capabilities=app.normal_write_capabilities,
    )
    assert SharedIdentityBatchRunner(cold, ForbiddenModel(), config).run(viewer, ids).replayed
    assert _canonical_rows(connection_factory) == published
    assert len(preparations) == (3 if interrupt else 2)
    assert len(history) == (4 if interrupt else 3)
    record_property(
        "inquiry_delivery_work",
        {
            **model.work,
            "rollback": interrupt,
            "scripted_contacts": model.calls,
            "total_cold_builds_including_fresh_oracle": len(preparations),
            "total_history_reads_including_fresh_oracle": len(history),
            "new_composition_replay": True,
        },
    )


def test_inquiry_delivery_advancement_preserves_governing_scope_and_failed_transaction_controls(
    connection_factory,
    tenant,
):
    app, ids, viewer, _, inquiries = delivery_scenario(connection_factory, tenant)
    request = selection_request(app, ids, viewer)
    with app.database_scope.publication(repeatable_read=True):
        prepared = app.semantic_loop.prepare_identity_context(request)
        # IDs are set-valued delivery custody. Sorted coordinator issuance can insert
        # an earlier ID; neither prefix order nor a new activation is implied.
        first = prepared.request.model_copy(update={"prior_inquiry_lookup_ids": (inquiries[1],)})
        advanced = app.semantic_loop.advance_identity_context(first, prepared)
        assert advanced is not None and advanced.turn == prepared.turn
        grown = first.model_copy(update={"prior_inquiry_lookup_ids": (inquiries[0], inquiries[1])})
        advanced = app.semantic_loop.advance_identity_context(grown, advanced)
        assert advanced is not None and advanced.turn == prepared.turn
        assert (
            app.semantic_loop.advance_identity_context(
                advanced.request.model_copy(update={"prior_inquiry_lookup_ids": (inquiries[0],)}),
                advanced,
            )
            is None
        )
        selection = app.semantic_loop.select_investigation(
            grown,
            {
                "select_investigation_id": inquiries[0],
                "evidence_handles": [grown.context.trigger.evidence_handles[0].token],
                "reason": "This record advances the selected delivery inquiry.",
            },
        )
        variants = (
            grown.model_copy(update={"prior_investigation_selections": (selection,)}),
            grown.model_copy(update={"principal": viewer.model_copy(update={"policy_version": 2})}),
            grown.model_copy(
                update={
                    "config": grown.config.model_copy(
                        update={
                            "max_search_rounds": 0,
                        }
                    )
                }
            ),
            grown.model_copy(
                update={
                    "context": grown.context.model_copy(
                        update={
                            "snapshot": grown.context.snapshot.model_copy(
                                update={
                                    "evidence_cutoff_sequence": grown.context.snapshot.evidence_cutoff_sequence
                                    + 1,
                                }
                            ),
                        }
                    )
                }
            ),
            grown.model_copy(
                update={
                    "context": grown.context.model_copy(
                        update={
                            "visible_evidence": grown.context.visible_evidence[1:],
                        }
                    )
                }
            ),
            grown.model_copy(
                update={
                    "context": grown.context.model_copy(
                        update={
                            "visible_evidence": (
                                grown.context.visible_evidence[0].model_copy(
                                    update={
                                        "quality_flags": ("changed delivered input",),
                                    }
                                ),
                                *grown.context.visible_evidence[1:],
                            ),
                        }
                    )
                }
            ),
        )
        for changed in variants:
            assert app.semantic_loop.advance_identity_context(changed, advanced) is None
        selected = app.semantic_loop.prepare_identity_context(variants[0])
        records = selected.state.investigation_activation.records
        assert [item.investigation_id for item in records] == [inquiries[0]]
        with (
            pytest.raises(RuntimeError, match="failed nested publication"),
            app.database_scope.publication(),
        ):
            raise RuntimeError("failed nested publication")
        with pytest.raises(SemanticRunConflict, match="prepared_context_scope_changed"):
            app.semantic_loop.advance_identity_context(grown, advanced)
        fresh = app.semantic_loop.prepare_identity_context(grown)
        assert fresh.turn == advanced.turn
        assert app.semantic_loop.validate_prepared_identity_proposal(fresh, no_change()) == ()


def test_inquiry_delivery_keeps_fresh_authority_and_restores_after_withdrawal(
    connection_factory,
    tenant,
    monkeypatch,
):
    app, ids, viewer, _, inquiries = delivery_scenario(connection_factory, tenant)
    request = selection_request(app, ids, viewer)
    session = session_for(app, request)
    session.fence = lambda: None  # Read-only fixture has no batch workflow lease.
    preparations = count_preparations(app.semantic_loop, monkeypatch)
    first = session.turn()
    page = session.lookup_investigations(
        {
            "question": "What establishes the delivery milestone?",
            "limit": 2,
        }
    )
    assert page["items"]
    assert session.turn() == first and len(preparations) == 1
    saved = session._context_preparation
    # The source itself is a governing dependency even though the only request
    # addition was read-only inquiry custody. A changed fresh stamp cannot reuse it.
    with connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['withdrawn'] WHERE evidence_id=%s",
            (str(ids[0]),),
        )
    with pytest.raises(RetrievalHandleError):
        session.lookup_investigations({"question": "What establishes the delivery milestone?"})
    assert session._context_preparation is saved
    with connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY[]::text[] WHERE evidence_id=%s",
            (str(ids[0]),),
        )
    restored = session.lookup_investigations(
        {
            "question": "What establishes the delivery milestone?",
            "limit": 50,
        }
    )
    assert {item["investigation_id"] for item in restored["items"]} == set(inquiries)
    assert session.turn() == first
    assert len(preparations) == 2
    # Previously delivered IDs cannot keep a now-hidden inquiry in a later page.
    with connection_factory() as connection:
        connection.execute(
            "UPDATE semantic_runs.investigations SET state_access_compartments=ARRAY['withdrawn'] "
            "WHERE investigation_id=%s",
            (inquiries[0],),
        )
    hidden = session.lookup_investigations(
        {
            "question": "What establishes the delivery milestone?",
            "limit": 50,
        }
    )
    assert {item["investigation_id"] for item in hidden["items"]} == set(inquiries[1:])
    assert inquiries[0] in session.inquiry_lookup_ids
    assert len(preparations) == 3
    with connection_factory() as connection:
        connection.execute(
            "UPDATE semantic_runs.investigations SET state_access_compartments=ARRAY[]::text[] "
            "WHERE investigation_id=%s",
            (inquiries[0],),
        )
    restored = session.lookup_investigations(
        {
            "question": "What establishes the delivery milestone?",
            "limit": 50,
        }
    )
    assert {item["investigation_id"] for item in restored["items"]} == set(inquiries)
    assert session.turn() == first
    assert len(preparations) == 4
