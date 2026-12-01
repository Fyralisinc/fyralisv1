"""Real inquiry selection, dynamic identity delivery, publication and replay boundaries."""

import asyncio
import copy

import httpx2
import pytest
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.foundation import RunId
from fyralis.providers.codex_search_mcp import CodexSearchMcpServer
from fyralis.retrieval import BootstrapMode, BootstrapRequest
from fyralis.semantic_loop import RunCapability, reconciliation_request
from fyralis.semantic_loop.investigations import InvestigationStoreConflict
from fyralis.semantic_loop.types import RunMode, SemanticRunRequest
from tests.app.test_atomic_joint_validator import SOURCE, AtomicProposalModel
from tests.evidence.conftest import candidate
from tests.retrieval.conftest import bind_objects, register_object
from tests.semantic_loop.test_investigations import _open_effect, _run
from tests.support.app_shared_identity_batch import CONFIG, staged


def scenario(connect, tenant, *, automatic=False):
    app, early, viewer = staged(
        connect,
        tenant,
        ("Atlas and Project Lantern are awaiting a delivery milestone decision.",),
        write_capabilities=frozenset({RunCapability.OBJECT_STATE, RunCapability.GOAL}),
    )
    owner = register_object(
        app.objects, tenant, "Project Lantern" if automatic else "Atlas", "focus"
    )
    seed = app.evidence.get(tenant, early[0], viewer)
    bind_objects(app.objects, seed, (owner,), viewer)
    _run(app.retrieval, app.journal, tenant, viewer, seed, "open-inquiry")
    opened = app.investigations.apply_effects(
        tenant,
        RunId("open-inquiry"),
        (
            _open_effect(
                question="What establishes the delivery milestone?",
                seed_evidence_ids=early,
                focus_object_ids=(owner.object_id,),
                resolution_need="A delivery milestone decision.",
            ),
        ),
        (),
        max_open=100,
        inactivity_window=5_000,
    )
    record = candidate(tenant, "decisions", "later", "1", order=1, content=SOURCE).model_copy(
        update={"attributes": (("native_signal_type", "architecture_decisions.adr.decision"),)}
    )
    later = app.evidence.append_for_identity(record, "later").evidence.evidence_id
    return app, (later,), viewer, opened.opened_investigation_ids[0]


def update_row(handle, evidence):
    return {
        "investigation": handle,
        "disposition": "keep_open",
        "reason": "The new record establishes a milestone but does not confirm delivery.",
        "evidence_handles": [evidence],
        "working_state": "The declared delivery milestone is August 7; delivery is unconfirmed.",
        "next_needed": "Evidence of completed delivery.",
        "durability": None,
    }


class SelectionModel(AtomicProposalModel):
    def __init__(self, inquiry_id, *, corrupt=False, http=False):
        super().__init__()
        self.inquiry_id, self.corrupt, self.http = inquiry_id, corrupt, http
        self.selected = None
        self.proposal = None

    def propose_atomic_joint_batch(self, request, sources, search, lookup, current, **kwargs):
        if kwargs["repair_feedback"] is not None:
            self.calls += 1
            feedback = kwargs["repair_feedback"]
            assert feedback["requires_inquiry_lookup"]
            assert "ih_invented" in feedback["error"]
            assert feedback["targets"][0]["path"] == "/response/investigation_decisions/0"
            result = copy.deepcopy(self.proposal)
            result["response"]["investigation_decisions"][0]["investigation"] = self.selected
            return result
        assert not request.activated_investigations
        token = (
            reconciliation_request(request, identity_pending=True).trigger_evidence_handles[0].token
        )
        query = {
            "select_investigation_id": self.inquiry_id,
            "evidence_handles": [token],
            "reason": "The milestone decision advances this existing delivery inquiry.",
        }
        callback = kwargs["lookup_investigations"]
        if self.http:

            async def invoke(server):
                async with (
                    httpx2.AsyncClient(
                        headers={"Authorization": f"Bearer {server.token}"}
                    ) as client,
                    streamable_http_client(server.url, http_client=client) as streams,
                    ClientSession(*streams) as session,
                ):
                    await session.initialize()
                    bad = await session.call_tool(
                        "lookup_investigations",
                        {
                            "query": {
                                **query,
                                "evidence_handles": ["h_invented"],
                            }
                        },
                    )
                    assert bad.structured_content["status"] == "rejected"
                    good = await session.call_tool("lookup_investigations", {"query": query})
                    return good.structured_content

            with CodexSearchMcpServer(search, lookup_investigations=callback) as server:
                selected = asyncio.run(invoke(server))
        else:
            selected = callback(query)
        assert callback(query) == selected  # Exact retry preserves one selection receipt.
        assert selected["reference_authority"] == "selected_update"
        assert "continue_investigation" in selected["allowed_tools"]
        selected_inquiry = selected["activated_investigations"][0]
        assert selected_inquiry["activation_routes"] == ["model_selection"]
        self.selected = selected_inquiry["handle"]["token"]
        assert self.selected != self.inquiry_id.replace("inv_", "ih_")
        assert current().activated_investigations[0].handle.token == self.selected
        result = super().propose_atomic_joint_batch(
            request, sources, search, lookup, current, **kwargs
        )
        result["response"]["investigation_decisions"] = [
            update_row("ih_invented" if self.corrupt else self.selected, token)
        ]
        self.proposal = copy.deepcopy(result)
        return result


@pytest.mark.parametrize("corrupt,http", [(False, True), (True, False)])
def test_missed_inquiry_selection_publishes_state_goal_progress_and_replays(
    connection_factory, tenant, corrupt, http
):
    app, ids, viewer, inquiry = scenario(connection_factory, tenant)
    model = SelectionModel(inquiry, corrupt=corrupt, http=http)
    runner = SharedIdentityBatchRunner(app, model, CONFIG)
    result = runner.run(viewer, ids)
    assert result.acknowledged
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT working_state, progress_count FROM semantic_runs.investigations "
            "WHERE investigation_id=%s",
            (inquiry,),
        ).fetchone() == (update_row("", "")["working_state"], 1)
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.goal_versions"
        ).fetchone() == (1,)
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.object_local_state_entry_versions"
        ).fetchone() == (1,)
    calls = model.calls
    assert runner.run(viewer, ids).replayed
    assert model.calls == calls == (2 if corrupt else 1)


@pytest.mark.parametrize("update_inquiry", [True, False])
@pytest.mark.parametrize("interrupted", [False, True])
def test_identity_activated_inquiry_is_delivered_before_update_and_replay(
    connection_factory, tenant, update_inquiry, interrupted
):
    app, ids, viewer, inquiry = scenario(connection_factory, tenant, automatic=True)

    class IdentityActivationModel(AtomicProposalModel):
        def propose_atomic_joint_batch(self, request, sources, search, lookup, current, **kwargs):
            feedback = kwargs["repair_feedback"]
            if feedback:
                self.calls += 1
                assert feedback["code"] == "new_context_requires_review"
                assert not feedback["new_state"] and not feedback["new_goals"]
                assert "continue_investigation" in feedback["allowed_tools"]
                if interrupted and not getattr(self, "interrupted", False):
                    self.interrupted = True
                    raise RuntimeError("stop after receiving inquiry feedback")
                result = copy.deepcopy(self.proposal)
                handle = feedback["new_investigations"][0]["handle"]["token"]
                token = result["response"]["objects"][0]["beliefs"][0]["basis_evidence_handles"][0]
                # Comparing full feedback may legitimately leave this inquiry unchanged.
                result["response"]["investigation_decisions"] = (
                    [update_row(handle, token)] if update_inquiry else []
                )
                return result
            assert not request.activated_investigations
            result = super().propose_atomic_joint_batch(
                request, sources, search, lookup, current, **kwargs
            )
            target = next(
                item
                for item in reconciliation_request(request, identity_pending=True).object_catalog
                if item.canonical_name == "Project Lantern"
            )
            identity = result["identity_batch"]["sources"][0]["decisions"]["proposals"][0]
            identity.update(action="match", targets=[sources[0]["candidate_links"][0]["selector"]])
            for key in ("local_id", "name", "kind"):
                identity.pop(key)
            result["response"]["objects"][0]["object"] = target.object.token
            goal = result["response"]["goal_updates"][0]
            goal.update(owner=target.object.token, grounded_objects=[target.object.token])
            self.proposal = copy.deepcopy(result)
            return result

    model = IdentityActivationModel()
    runner = SharedIdentityBatchRunner(app, model, CONFIG)
    if interrupted:
        with pytest.raises(RuntimeError, match="receiving inquiry feedback"):
            runner.run(viewer, ids)
        runner = SharedIdentityBatchRunner(app, model, CONFIG)
    assert runner.run(viewer, ids).acknowledged
    expected_calls = 3 if interrupted else 2
    assert model.calls == expected_calls
    assert runner.run(viewer, ids).replayed and model.calls == expected_calls
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT progress_count FROM semantic_runs.investigations WHERE investigation_id=%s",
            (inquiry,),
        ).fetchone() == (int(update_inquiry),)

        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.object_local_state_entry_versions"
        ).fetchone() == (1,)
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.goal_versions"
        ).fetchone() == (1,)


def test_selected_inquiry_survives_publication_rollback_and_saved_candidate_recovery(
    connection_factory, tenant
):
    app, ids, viewer, inquiry = scenario(connection_factory, tenant)
    model = SelectionModel(inquiry)

    def fault(stage):
        if stage == "after_identity_checkpoint":
            raise RuntimeError("publication interrupted")

    with pytest.raises(RuntimeError, match="publication interrupted"):
        SharedIdentityBatchRunner(app, model, CONFIG, fault=fault).run(viewer, ids)
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT progress_count FROM semantic_runs.investigations"
        ).fetchone() == (0,)
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.goal_versions"
        ).fetchone() == (0,)
    assert SharedIdentityBatchRunner(app, model, CONFIG).run(viewer, ids).acknowledged
    assert model.calls == 1


def selection_request(app, ids, viewer, *, config=CONFIG):
    context = app.retrieval.bootstrap(
        viewer.tenant_id,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId("selection-check"),
            trigger_evidence_id=ids[0],
        ),
    )
    return SemanticRunRequest(
        tenant_id=viewer.tenant_id,
        principal=viewer,
        context=context,
        semantic_run_id=context.snapshot.scope_id,
        mode=RunMode.ASSIMILATE,
        capabilities=frozenset({RunCapability.OBJECT_STATE}),
        config=config,
    )


@pytest.mark.parametrize("case", ["unknown", "hidden", "closed", "snapshot", "budget", "evidence"])
def test_unavailable_selection_rejects_without_publication(connection_factory, tenant, case):
    app, ids, viewer, inquiry = scenario(connection_factory, tenant)
    request = selection_request(app, ids, viewer)
    token = request.context.trigger.evidence_handles[0].token
    query = {
        "select_investigation_id": inquiry,
        "evidence_handles": [token],
        "reason": "New evidence could advance the delivery inquiry.",
    }
    if case == "unknown":
        query["select_investigation_id"] = "inv_missing"
    elif case == "evidence":
        query["evidence_handles"] = ["h_unissued"]
    elif case == "budget":
        request = request.model_copy(
            update={
                "config": CONFIG.model_copy(
                    update={
                        "max_activated_investigations_per_run": 0,
                    }
                )
            }
        )
    else:
        with connection_factory() as connection:
            if case == "hidden":
                connection.execute(
                    "UPDATE semantic_runs.investigations SET "
                    "state_access_compartments=ARRAY['leadership']"
                )
            elif case == "closed":
                connection.execute(
                    "UPDATE semantic_runs.investigations SET status='resolved', "
                    "closed_by_run='open-inquiry', closed_at=now(), "
                    "close_reason='Fixture closure'"
                )
            else:
                connection.execute(
                    "UPDATE semantic_runs.investigations SET created_evidence_sequence=%s",
                    (request.context.snapshot.evidence_cutoff_sequence + 1,),
                )
    with pytest.raises(
        ValueError, match=r"selected inquiry|activation budget|issued current trigger"
    ):
        app.semantic_loop.select_investigation(request, query)
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT progress_count FROM semantic_runs.investigations"
        ).fetchone() == (0,)
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.goal_versions"
        ).fetchone() == (0,)
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.object_local_state_entry_versions"
        ).fetchone() == (0,)


def test_selection_shares_activation_budget_and_default_lookup_is_reuse_only(
    connection_factory, tenant
):
    app, ids, viewer, inquiry = scenario(connection_factory, tenant)
    with connection_factory() as connection:
        seed_id = connection.execute(
            "SELECT evidence_id FROM evidence.items ORDER BY evidence_sequence LIMIT 1"
        ).fetchone()[0]
    seed = app.evidence.get(tenant, seed_id, viewer)
    # Open a distinct inquiry through the existing store; its same-scope lookup is reviewed.
    owner = register_object(app.objects, tenant, "Beacon", "second-focus")
    _run(app.retrieval, app.journal, tenant, viewer, seed, "open-second")
    second = app.investigations.apply_effects(
        tenant,
        RunId("open-second"),
        (
            _open_effect(
                question="Which acceptance decision establishes delivery?",
                seed_evidence_ids=(seed.evidence_id,),
                focus_object_ids=(owner.object_id,),
                resolution_need="A delivery milestone decision.",
                reviewed_investigation_ids=(inquiry,),
                novelty_reason="Separate acceptance decision.",
            ),
        ),
        (),
        max_open=100,
        inactivity_window=5_000,
    ).opened_investigation_ids[0]
    request = selection_request(
        app,
        ids,
        viewer,
        config=CONFIG.model_copy(
            update={
                "max_activated_investigations_per_run": 1,
            }
        ),
    )
    page = app.semantic_loop.lookup_investigations(
        request,
        {
            "question": "What establishes the delivery milestone?",
            "resolution_need": "",
            "focus_objects": [],
        },
    )
    assert page["reference_authority"] == "reuse_only"
    assert all("handle" not in item for item in page["items"])
    query = {
        "select_investigation_id": inquiry,
        "evidence_handles": [request.context.trigger.evidence_handles[0].token],
        "reason": "Milestone decision advances the inquiry.",
    }
    receipt = app.semantic_loop.select_investigation(request, query)
    request = request.model_copy(update={"prior_investigation_selections": (receipt,)})
    with pytest.raises(ValueError, match="activation budget"):
        app.semantic_loop.select_investigation(
            request, {**query, "select_investigation_id": second}
        )
    assert len(app.semantic_loop.preview_identity_turn(request).activated_investigations) == 1


@pytest.mark.parametrize("interrupt", [False, True])
def test_selection_reauthorization_blocks_revoked_replay_or_recovery(
    connection_factory, tenant, interrupt
):
    app, ids, viewer, inquiry = scenario(connection_factory, tenant)
    model = SelectionModel(inquiry)

    def fault(stage):
        if stage == "after_identity_checkpoint":
            raise RuntimeError("publication interrupted")

    runner = SharedIdentityBatchRunner(app, model, CONFIG, fault=fault if interrupt else None)
    if interrupt:
        with pytest.raises(RuntimeError, match="publication interrupted"):
            runner.run(viewer, ids)
    else:
        assert runner.run(viewer, ids).acknowledged
    with connection_factory() as connection:
        connection.execute(
            "UPDATE semantic_runs.investigations SET state_access_compartments=ARRAY['leadership']"
        )
    with pytest.raises(InvestigationStoreConflict, match=r"visible|authorized"):
        SharedIdentityBatchRunner(app, model, CONFIG).run(viewer, ids)
    assert model.calls == 1
