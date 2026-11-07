"""Local inquiry answers do not require a reusable learned-State claim."""

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import patch

import httpx2
import pytest
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

from fyralis.foundation import EvidenceId, FrozenClock, ObjectId, RunId
from fyralis.providers.codex_search_mcp import CodexSearchMcpServer
from fyralis.retrieval import PostgresRetrieval
from fyralis.semantic_loop import PostgresRunJournal, learning_compat
from fyralis.semantic_loop.errors import SemanticRunConflict
from fyralis.semantic_loop.scientific_learning import (
    LearningHypothesisOutput,
    validate_learning_assessment_references,
)
from tests.providers.test_learning_selection_preparation import _drive
from tests.semantic_loop.test_investigations import _open_effect, _run
from tests.support.semantic_loop_learning_reference_repair import restart
from tests.support.semantic_loop_native_learning_effect import capability_review, native_effect
from tests.support.semantic_loop_scientific_learning import ScientificModel, _runtime


def _output(context, decision):
    entry = context.trajectories[0].entries[0]
    return LearningHypothesisOutput.model_validate_json(
        json.dumps(
            {
                "decision": decision,
                "reason": "The issued local condition is answered by the cited observation; "
                "no new reusable claim is proposed.",
                **(
                    {"capability_review": capability_review(context).model_dump(mode="json")}
                    if context.capability_review_required
                    else {}
                ),
                "assessment": {
                    "claim_change": "new",
                    "comparison_unit": "The issued inquiry's local condition",
                    "cases": [
                        {
                            "scope": "One local recorded condition, not an independent pattern",
                            "observations": [
                                {
                                    "entry_version_id": entry.entry_version_id,
                                    "quote": entry.statement,
                                }
                            ],
                            "grounding": False,
                            "falsification_test": False,
                            "counterexample": False,
                        }
                    ],
                    "case_separation": "One local answer needs no invented second occurrence.",
                    "contribution": "already_represented",
                    "contribution_explanation": "The answer already exists in observed State.",
                    "related_entry_version_ids": [],
                    "owner_object_id": None,
                    "owner_reason": "The host uses the issued inquiry identity, not a new owner.",
                },
            }
        )
    )


class SettlementModel(ScientificModel):
    def __init__(self, decision, *, mcp=False):
        super().__init__()
        self.decision = decision
        self.mcp = mcp
        self.sessions = 0
        self.context = None
        self.completed_mcp_driver = False

    def test_learning_hypothesis(self, request):
        self.hypothesis_requests.append(request)
        self.context = request
        return _output(request, self.decision)

    def run_learning_pass_with_tools(self, request, select, prepare, *, resume_seed_ids=None):
        self.sessions += 1
        ids = select(self.discover_learning(request))
        question = prepare(ids[0])
        self.context = question.current()
        assert self.context.investigation is not None
        if not self.mcp:
            question.explain("A qualified local answer; it is not a learned generalization.")
            question.submit(_output(question.current(), self.decision))
            return

        def invoke(tools):
            with CodexSearchMcpServer(None, learning_pass_tools=tools) as server:

                async def drive():
                    async with (
                        httpx2.AsyncClient(
                            headers={"Authorization": f"Bearer {server.token}"}
                        ) as client,
                        streamable_http_client(server.url, http_client=client) as streams,
                        ClientSession(*streams) as session,
                    ):
                        await session.initialize()
                        prepared = await session.call_tool(
                            "prepare_learning_question", {"seed_id": ids[0]}
                        )
                        reference = next(
                            item["entry_version_id"]
                            for item in (
                                prepared.structured_content["index"]
                                + prepared.structured_content.get("selected_entries", [])
                            )
                            if item["kind"] == "observed"
                        )
                        read = await session.call_tool(
                            "read_learning_material",
                            {"seed_id": ids[0], "entry_version_ids": [reference]},
                        )
                        assert not read.is_error
                        record = read.structured_content["entries"][0]
                        unavailable = await session.call_tool(
                            "read_learning_source",
                            {"seed_id": ids[0], "source_locator": "jira://offline/ABSENT-999"},
                        )
                        assert unavailable.is_error
                        feedback = " ".join(item.text for item in unavailable.content)
                        assert "source_unavailable_in_snapshot" in feedback
                        assert "exact locator" in feedback
                        locator = (
                            question.current()
                            .trajectories[0]
                            .entries[0]
                            .source_metadata[0]
                            .source_locator
                        )
                        original = await session.call_tool(
                            "read_learning_source",
                            {"seed_id": ids[0], "source_locator": locator},
                        )
                        assert not original.is_error, original
                        assert original.structured_content["next_offset"] is None
                        assert original.structured_content["context"]["evidence"]
                        saved = await session.call_tool(
                            "finish_learning_explanation",
                            {
                                "seed_id": ids[0],
                                "explanation": "The local evidence answers "
                                "the issued condition without a new empirical pattern.",
                            },
                        )
                        assert not saved.is_error
                        raw = native_effect(
                            _output(question.current(), self.decision), question.current()
                        )
                        raw["observations"] = [
                            {"entry_version_id": reference, "quote": record["statement"]}
                        ]
                        if "capability_review" in raw:
                            # The MCP delivery issued this S handle. Canonical fixture IDs
                            # must not leak through the current native compact interface.
                            raw["capability_review"]["observations"] = raw["observations"]
                        mistaken = {**raw, "observations": []}
                        refused = await session.call_tool(
                            "submit_learning_result", {"seed_id": ids[0], "result": mistaken}
                        )
                        assert refused.structured_content["code"] == "submission_format_invalid"
                        assert refused.structured_content["remaining_corrections"] > 0
                        accepted = await session.call_tool(
                            "submit_learning_result", {"seed_id": ids[0], "result": raw}
                        )
                        assert not accepted.is_error, accepted
                        assert accepted.structured_content["status"] == "accepted"

                asyncio.run(drive())
                self.completed_mcp_driver = True

        _drive(invoke, lambda _: ids, lambda _: question, resume_seed_ids=ids)


def _case(connection_factory, instant, evidence_ledger, object_registry, tenant, model):
    loop, frontier, request = _runtime(
        connection_factory, instant, evidence_ledger, object_registry, tenant, model
    )
    with connection_factory() as connection:
        evidence_id = connection.execute(
            "SELECT evidence_id FROM evidence.items ORDER BY evidence_sequence LIMIT 1"
        ).fetchone()[0]
        focus = connection.execute(
            "SELECT object_id FROM objects.objects WHERE canonical_name='Atlas'"
        ).fetchone()[0]
    context = _run(
        PostgresRetrieval(connection_factory),
        PostgresRunJournal(connection_factory, clock=FrozenClock(instant)),
        tenant,
        request.principal,
        SimpleNamespace(evidence_id=EvidenceId(evidence_id)),
        "local-settlement-intake",
    )
    receipt = loop._investigations.apply_effects(
        tenant,
        RunId("local-settlement-intake"),
        (
            _open_effect(
                question="Missing rollback ownership may be associated with readiness waits.",
                resolution_need="Observe comparable release outcomes.",
                seed_evidence_ids=(EvidenceId(evidence_id),),
                focus_object_ids=(ObjectId(focus),),
                access_compartments=tuple(sorted(request.principal.compartments)),
            ),
        ),
        (),
        principal=request.principal,
        snapshot=context.snapshot,
        max_open=100,
        inactivity_window=10_000,
    )
    return loop, frontier, request, receipt.opened_investigation_ids[0]


@pytest.mark.parametrize(
    "decision,status",
    [
        ("resolve_investigation", "resolved"),
        ("reject_investigation", "rejected"),
    ],
)
def test_native_mcp_corrects_then_settles_locally_without_learned_state(
    connection_factory, instant, evidence_ledger, object_registry, tenant, decision, status
):
    model = SettlementModel(decision, mcp=True)
    loop, frontier, request, inquiry_id = _case(
        connection_factory, instant, evidence_ledger, object_registry, tenant, model
    )
    done = loop.run_pass_with_tools(frontier, request)
    assert done.status == "completed" and model.sessions == 1
    assert model.completed_mcp_driver
    assert done.outcomes[0].investigation_ids == (inquiry_id,)
    assert done.outcomes[0].state_write is None
    with connection_factory() as connection:
        row = connection.execute(
            "SELECT status,close_durability FROM semantic_runs.investigations "
            "WHERE investigation_id=%s",
            (inquiry_id,),
        ).fetchone()
        assert row == (status, "local_only" if status == "resolved" else None)
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.object_local_state_entry_versions "
            "WHERE formation_mode='synthesized'"
        ).fetchone() == (0,)
    fresh = restart(loop)
    fresh._model = ScientificModel()
    assert fresh.run_pass_with_tools(frontier, request).replayed


@pytest.mark.parametrize(
    "decision,status",
    [
        ("resolve_investigation", "resolved"),
        ("reject_investigation", "rejected"),
    ],
)
def test_settlement_recovers_after_canonical_commit_without_research(
    connection_factory, instant, evidence_ledger, object_registry, tenant, decision, status
):
    model = SettlementModel(decision)
    loop, frontier, request, inquiry_id = _case(
        connection_factory, instant, evidence_ledger, object_registry, tenant, model
    )
    with (
        patch.object(loop, "_complete_seed", side_effect=RuntimeError("lost completion")),
        pytest.raises(RuntimeError, match="lost completion"),
    ):
        loop.run_pass_with_tools(frontier, request)
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT status FROM semantic_runs.investigations WHERE investigation_id=%s",
            (inquiry_id,),
        ).fetchone() == (status,)
    never = ScientificModel()
    fresh = restart(loop)
    fresh._model = never
    done = fresh.run_pass_with_tools(frontier, request)
    assert done.status == "completed" and done.replayed
    assert not never.discovery_requests and not never.hypothesis_requests
    assert fresh.run_pass_with_tools(frontier, request).outcomes == done.outcomes


@pytest.mark.parametrize(
    "decision,status",
    [
        ("resolve_investigation", "resolved"),
        ("reject_investigation", "rejected"),
    ],
)
def test_standalone_settlement_uses_same_canonical_store_and_replays_without_calls(
    connection_factory, instant, evidence_ledger, object_registry, tenant, decision, status
):
    model = SettlementModel(decision)
    loop, frontier, request, inquiry_id = _case(
        connection_factory, instant, evidence_ledger, object_registry, tenant, model
    )
    selected = learning_compat.run_frontier_once(loop, frontier)
    outcome = learning_compat.run_next_seed(loop, request)
    assert outcome is not None and outcome.state_write is None
    assert outcome.investigation_ids == (inquiry_id,)
    assert len(model.hypothesis_requests) == 1

    with connection_factory() as connection:
        assert connection.execute(
            "SELECT status FROM semantic_runs.investigations WHERE investigation_id=%s",
            (inquiry_id,),
        ).fetchone() == (status,)
    replay = learning_compat.run_next_seed(
        restart(loop), request.model_copy(update={"seed_id": selected.seed_ids[0]})
    )
    assert replay is not None and replay.replayed
    assert len(model.hypothesis_requests) == 1


@pytest.mark.parametrize("decision", ["resolve_investigation", "reject_investigation"])
def test_local_settlement_rechecks_current_support_access_before_commit(
    connection_factory, instant, evidence_ledger, object_registry, tenant, decision
):
    class RevokingModel(SettlementModel):
        def run_learning_pass_with_tools(self, request, select, prepare, *, resume_seed_ids=None):
            question = prepare(select(self.discover_learning(request))[0])
            output = _output(question.current(), self.decision)
            question.explain("The issued observation answers this local condition.")
            with connection_factory() as connection:
                connection.execute("UPDATE evidence.items SET access_compartments=ARRAY['secret']")
            question.submit(output)

    model = RevokingModel(decision)
    loop, frontier, request, inquiry_id = _case(
        connection_factory, instant, evidence_ledger, object_registry, tenant, model
    )
    with pytest.raises(
        SemanticRunConflict, match="Saved Learning research is no longer authorized"
    ):
        loop.run_pass_with_tools(frontier, request)
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT status FROM semantic_runs.investigations WHERE investigation_id=%s",
            (inquiry_id,),
        ).fetchone() == ("open",)
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.object_local_state_entry_versions "
            "WHERE formation_mode='synthesized'"
        ).fetchone() == (0,)


@pytest.mark.parametrize("restriction", ["unissued", "settled", "maintenance", "quote"])
def test_settlement_requires_issued_open_inquiry_and_supported_local_basis(
    connection_factory, instant, evidence_ledger, object_registry, tenant, restriction
):
    model = SettlementModel("resolve_investigation")
    loop, frontier, request, _ = _case(
        connection_factory, instant, evidence_ledger, object_registry, tenant, model
    )
    loop.run_pass_with_tools(frontier, request)
    context = model.context
    output = _output(context, model.decision)
    if restriction == "unissued":
        context = context.model_copy(update={"investigation": None})
    elif restriction == "settled":
        context = context.model_copy(
            update={
                "investigation": context.investigation.model_copy(update={"status": "resolved"})
            }
        )
    elif restriction == "maintenance":
        context = context.model_copy(update={"target_entry_version_id": "required-target"})
    else:
        raw = json.loads(output.model_dump_json())
        raw["assessment"]["cases"][0]["observations"][0]["quote"] = "An invented answer."
        output = LearningHypothesisOutput.model_validate_json(json.dumps(raw))
    with pytest.raises(ValueError):
        validate_learning_assessment_references(context, output)
