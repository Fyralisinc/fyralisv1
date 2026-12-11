"""Small successive-pass tripwire: new research prepares once; completion only reads receipts."""

import json
import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest
from jsonschema import Draft202012Validator

from fyralis.foundation import RunId
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.capability_wire import inline_schema
from fyralis.retrieval import PostgresRetrieval
from tests.semantic_loop.test_learning_publication_pending import restart
from tests.semantic_loop.test_scientific_learning import LifecycleScientificModel
from tests.support.observed_states import (
    _append_connected_observed_states,
    _seed_connected_observed_states,
)
from tests.support.semantic_loop_native_learning_effect import capability_review
from tests.support.semantic_loop_scientific_learning import ScientificModel, _runtime


def test_two_native_passes_revise_prior_knowledge_without_repreparing_completed_questions(
    connection_factory, instant, evidence_ledger, object_registry, tenant
):
    class NativeLifecycleModel(LifecycleScientificModel):
        def __init__(self):
            super().__init__()
            self.sessions = 0

        def run_learning_pass_with_tools(self, *args, **kwargs):
            self.sessions += 1
            return ScientificModel.run_learning_pass_with_tools(self, *args, **kwargs)

        def test_learning_hypothesis(self, request):
            output = super().test_learning_hypothesis(request)
            return output.model_copy(update={"capability_review": capability_review(request)})

    model = NativeLifecycleModel()
    seeded = []

    def capture_seed(*args, **kwargs):
        value = _seed_connected_observed_states(*args, **kwargs)
        seeded.append(value)
        return value

    with patch(
        "tests.support.semantic_loop_scientific_learning._seed_connected_observed_states",
        side_effect=capture_seed,
    ):
        loop, frontier, request = _runtime(
            connection_factory,
            instant,
            evidence_ledger,
            object_registry,
            tenant,
            model,
            fallback_owner=True,
        )
    viewer, workflow, projects, store = seeded[0]
    with patch.object(
        loop, "_prepare_native_question", wraps=loop._prepare_native_question
    ) as preparations:
        first = loop.run_pass_with_tools(frontier, request)
        assert first.status == "completed" and first.outcomes[0].disposition == "learned_belief"
        assert preparations.call_count == 1
        first_write = first.outcomes[0].state_write
        assert first_write is not None
        with connection_factory() as connection:
            prior = connection.execute(
                "SELECT entry_version_id,statement FROM "
                "semantic_runs.object_local_state_entry_versions "
                "WHERE formation_mode='synthesized'"
            ).fetchall()
        assert len(prior) == 1
        _append_connected_observed_states(
            connection_factory,
            instant,
            evidence_ledger,
            object_registry,
            tenant,
            viewer,
            workflow,
            projects,
            store,
        )
        second_frontier = frontier.model_copy(
            update={"learning_run_id": RunId("learning-work-second-pass")}
        )
        snapshot = PostgresRetrieval(connection_factory).freeze_snapshot(
            tenant, viewer, RunId("learning-work-second-snapshot")
        )
        second_request = request.model_copy(update={"snapshot": snapshot})
        second = loop.run_pass_with_tools(second_frontier, second_request)
        assert second.status == "completed" and second.outcomes[0].disposition == "learned_belief"
        assert preparations.call_count == 2
        assert model.hypothesis_requests[-1].target_entry_version_id == prior[0][0]
        assert model.sessions == 2
        with connection_factory() as connection:
            after = connection.execute(
                "SELECT entry_version_id,statement FROM "
                "semantic_runs.object_local_state_entry_versions "
                "WHERE formation_mode='synthesized' ORDER BY entry_version"
            ).fetchall()
        assert len(after) == 2 and prior[0] in after
    fresh_model = NativeLifecycleModel()
    fresh = restart(loop, fresh_model)
    with patch.object(fresh, "_prepare_native_question", side_effect=AssertionError("reprepare")):
        replay = fresh.run_pass_with_tools(second_frontier, second_request)
    assert replay.replayed and replay.outcomes == second.outcomes
    assert fresh_model.sessions == 0
    assert not fresh_model.discovery_requests and not fresh_model.hypothesis_requests


def test_recover_saved_v47_question_without_offering_new_capability_publication(
    connection_factory,
    instant,
    evidence_ledger,
    object_registry,
    tenant,
):
    class PhysicalLimitReached(RuntimeError):
        pass

    class Interrupted(ScientificModel):
        def run_learning_pass_with_tools(self, request, select, prepare, **kwargs):
            self.ids = select(self.discover_learning(request))
            assert len(self.ids) == 2
            with connection_factory() as connection:
                connection.execute(
                    "UPDATE semantic_runs.learning_batches SET "
                    "contract_version='scientific-learning-v47' "
                    "WHERE tenant_id=%s AND learning_run_id=%s",
                    (str(tenant), str(request.learning_run_id)),
                )
            first = prepare(self.ids[0])
            output = self.test_learning_hypothesis(first.current())
            first.explain(output.reason)
            first.submit(output)
            prepare(self.ids[1])
            raise PhysicalLimitReached

    stopped = Interrupted()
    stopped.seed_count = 2
    loop, frontier, request = _runtime(
        connection_factory,
        instant,
        evidence_ledger,
        object_registry,
        tenant,
        stopped,
        fallback_owner=True,
    )
    with pytest.raises(PhysicalLimitReached):
        loop.run_pass_with_tools(frontier, request)
    checkpoint = loop._checkpoint_native_budget(
        frontier,
        stopped.ids,
        {"tool": "verified_provider_call_limit", "arguments": {}},
    )
    assert checkpoint["checkpoint"]["reason"] == "provider_call_limit"
    paused = loop._finish_native_pass(frontier, request, replayed=True)
    assert paused.paused_seed_ids == stopped.ids[1:]
    assert tuple(outcome.seed_id for outcome in paused.outcomes) == stopped.ids[:1]

    class Resume(ScientificModel):
        def run_learning_pass_with_tools(self, discovery, select, prepare, *, resume_seed_ids):
            assert resume_seed_ids == stopped.ids[1:]
            resumed = prepare(resume_seed_ids[0])
            assert resumed.publish_capabilities is None
            assert resumed.capability_publication_schema is None
            output = self.test_learning_hypothesis(resumed.current())
            resumed.explain(output.reason)
            resumed.submit(output)

    continued = Resume()
    recovered = restart(loop, continued).run_pass_with_tools(
        frontier,
        request,
        resume_budget_paused=True,
    )
    assert recovered.status == "completed"
    assert recovered.outcomes[0] == paused.outcomes[0]
    assert tuple(outcome.seed_id for outcome in recovered.outcomes) == stopped.ids
    assert not continued.discovery_requests and len(continued.hypothesis_requests) == 1
    assert restart(loop, ScientificModel()).run_pass_with_tools(frontier, request).replayed


@pytest.mark.parametrize("follow_up", [False, True])
def test_host_settles_saved_standalone_question_and_cold_replays(
    connection_factory,
    instant,
    evidence_ledger,
    object_registry,
    tenant,
    follow_up,
):
    class Interrupted(ScientificModel):
        def run_learning_pass_with_tools(self, request, select, prepare, **kwargs):
            self.ids = select(self.discover_learning(request))
            first = prepare(self.ids[0])
            result = self.test_learning_hypothesis(first.current())
            first.explain(result.reason)
            first.submit(result)
            prepare(self.ids[1])
            raise RuntimeError("Recorded pre-reservation refusal")

    interrupted = Interrupted()
    interrupted.seed_count = 2
    loop, frontier, request = _runtime(
        connection_factory,
        instant,
        evidence_ledger,
        object_registry,
        tenant,
        interrupted,
        fallback_owner=True,
    )
    with pytest.raises(RuntimeError, match="pre-reservation refusal"):
        loop.run_pass_with_tools(frontier, request)
    loop._checkpoint_native_budget(
        frontier, interrupted.ids, {"tool": "verified_provider_call_limit"}
    )
    before = loop._finish_native_pass(frontier, request, replayed=True)
    assert before.paused_seed_ids == interrupted.ids[1:]

    contacts = []

    def runner(command, prompt, workspace, timeout, environment=None, abort=None):
        assert "HOST-OWNED LEARNING" in prompt
        assert not any(".enabled_tools=" in item for item in command)
        packet = json.loads(prompt.split("HOST LEARNING INPUT\n", 1)[1])
        assert packet["owners"] and all(
            item["object_id"].startswith("O") for item in packet["owners"]
        )
        assert set(item["object_id"] for item in packet["owners"]) <= set(
            packet["capability_provider_object_ids"]
        )
        assert "each contract's own $defs" in prompt
        publication = packet["capability_contract"]
        expanded = inline_schema(publication)
        assert len(json.dumps(publication)) < 0.65 * len(json.dumps(expanded))
        Draft202012Validator.check_schema(publication)
        contacts.append(packet["question"])
        file = Path(command[command.index("--output-last-message") + 1])
        if follow_up and len(contacts) == 1:
            file.write_text(
                json.dumps(
                    {
                        "action": "evidence",
                        "explanation": "Compare the recorded ownership and its limits.",
                        "payload_json": json.dumps(
                            {"questions": ["Who owns the current process?"]}
                        ),
                    }
                )
            )
            return subprocess.CompletedProcess(command, 0)
        if follow_up:
            assert packet["feedback"]["status"] == "evidence_acquired"
        observed = next(row for row in packet["state"] if row["kind"] == "observed")
        result = {
            "decision": "no_candidate",
            "reason": "The retained observations do not warrant a new general claim.",
            "capability_review": {
                "disposition": "not_supported",
                "reason": "The record does not establish a reusable program.",
                "observations": [
                    {
                        "entry_version_id": observed["entry_version_id"],
                        "quote": observed["statement"],
                    }
                ],
            },
        }
        Draft202012Validator(packet["result_contract"]).validate(result)
        file.write_text(
            json.dumps(
                {
                    "action": "result",
                    "explanation": "The issued observations establish only the stated local facts.",
                    "payload_json": json.dumps(result),
                }
            )
        )
        return subprocess.CompletedProcess(command, 0)

    provider = CodexCliProvider(CodexCliConfig(), tool_runner=runner)
    recovered = restart(loop, provider).run_pass_with_tools(
        frontier,
        request,
        resume_budget_paused=True,
    )
    assert recovered.status == "completed"
    assert tuple(outcome.seed_id for outcome in recovered.outcomes) == interrupted.ids
    assert recovered.outcomes[0] == before.outcomes[0]
    assert recovered.outcomes[1].disposition == "no_candidate"
    assert len(contacts) == (2 if follow_up else 1)
    cold = restart(loop, ScientificModel()).run_pass_with_tools(frontier, request)
    assert cold.replayed and cold.outcomes == recovered.outcomes


@pytest.mark.parametrize(
    "resumed", [False, True, "deadline", "late_dispatch", "late_at_runner", "cap"]
)
def test_host_batches_fresh_and_pending_questions_through_native_completion(
    connection_factory,
    instant,
    evidence_ledger,
    object_registry,
    tenant,
    resumed,
):
    stop = resumed if isinstance(resumed, str) else None
    resumed = resumed is True
    clock = [0.0]
    pause = [bool(stop)]

    def choices(entries, count):
        return [
            {
                "hypothesis": f"What ownership constraint does case {number + 1} establish?",
                "why_useful": "Distinguish the scope of the observed readiness decisions.",
                "focus_object_ids": [row["object_id"]],
                "source_entry_version_ids": [row["entry_version_id"]],
            }
            for number, row in enumerate(entries[:count])
        ]

    class Interrupted(ScientificModel):
        def run_learning_pass_with_tools(self, request, select, prepare, **kwargs):
            from fyralis.providers.codex_cli import _learning_discovery_from_wire

            entries = [row.model_dump(mode="json") for row in request.frontier_entries]
            self.ids = select(_learning_discovery_from_wire({"seeds": choices(entries, 3)}))
            assert len(self.ids) == 3
            first = prepare(self.ids[0])
            result = self.test_learning_hypothesis(first.current())
            first.explain(result.reason)
            first.submit(result)
            prepare(self.ids[1])
            raise RuntimeError("Interrupted with two frozen questions")

    interrupted = Interrupted()
    loop, frontier, request = _runtime(
        connection_factory,
        instant,
        evidence_ledger,
        object_registry,
        tenant,
        interrupted,
        fallback_owner=True,
    )
    prior = None
    if resumed:
        with pytest.raises(RuntimeError, match="two frozen questions"):
            loop.run_pass_with_tools(frontier, request)
        loop._checkpoint_native_budget(
            frontier, interrupted.ids, {"tool": "verified_provider_call_limit"}
        )
        prior = loop._finish_native_pass(frontier, request, replayed=True)
        assert prior.paused_seed_ids == interrupted.ids[1:]

    contacts = []

    def runner(command, prompt, workspace, timeout, environment=None, abort=None):
        assert not any(".enabled_tools=" in item for item in command)
        assert not environment
        if "HOST LEARNING FRONTIER\n" in prompt:
            assert not resumed and not contacts
            packet = json.loads(prompt.split("HOST LEARNING FRONTIER\n", 1)[1])
            contacts.append("frontier")
            response = {
                "selection_json": json.dumps(
                    {
                        "seeds": choices(packet["frontier"]["frontier_entries"], 2),
                    }
                )
            }
        else:
            single = "HOST LEARNING INPUT\n" in prompt
            if single:
                assert stop and not pause[0]
                packets = [json.loads(prompt.split("HOST LEARNING INPUT\n", 1)[1])]
                contacts.append("settlement")
            else:
                assert "HOST LEARNING BATCH\n" in prompt
                packets = json.loads(prompt.split("HOST LEARNING BATCH\n", 1)[1])["questions"]
                assert len(packets) == 2
                assert len({item["seed_id"] for item in packets}) == 2
                contacts.append("batch")
            responses = []
            for packet in packets:
                observed = next(row for row in packet["state"] if row["kind"] == "observed")
                result = {
                    "decision": "no_candidate",
                    "reason": "The retained observations do not warrant a new general claim.",
                    "capability_review": {
                        "disposition": "not_supported",
                        "reason": "The record does not establish a reusable program.",
                        "observations": [
                            {
                                "entry_version_id": observed["entry_version_id"],
                                "quote": observed["statement"],
                            }
                        ],
                    },
                }
                responses.append(
                    {
                        "seed_id": packet["seed_id"],
                        "explanation": "The issued observations establish only the stated local facts.",
                        "result_json": json.dumps(result),
                    }
                )
            if single:
                response = {
                    "action": "result",
                    "explanation": responses[0]["explanation"],
                    "payload_json": responses[0]["result_json"],
                }
            else:
                if pause[0]:
                    responses[1]["result_json"] = ""
                    if stop == "deadline":
                        clock[0] = 120.0
                    elif stop == "late_dispatch":
                        clock[0] = 109.1
                response = {"answers": responses}
        destination = Path(command[command.index("--output-last-message") + 1])
        destination.write_text(json.dumps(response))
        return subprocess.CompletedProcess(command, 0)

    def preflight(stage):
        if stop == "late_at_runner" and pause[0] and stage == "learning-host-settlement":
            clock[0] = 109.1
        if stop == "cap" and pause[0] and stage == "learning-host-settlement":
            from fyralis.providers.conversation_usage import ConversationAllowanceExceeded

            raise ConversationAllowanceExceeded(
                "conversation allowance exhausted before next provider call",
                error_code="conversation_call_allowance_exhausted",
            )

    provider = CodexCliProvider(CodexCliConfig(), tool_runner=runner, stage_preflight=preflight)
    with patch("fyralis.providers.codex_cli.monotonic", side_effect=lambda: clock[0]):
        complete = restart(loop, provider).run_pass_with_tools(
            frontier,
            request,
            resume_budget_paused=resumed,
        )
    if stop:
        assert complete.status == "budget_paused"
        assert len(complete.outcomes) == len(complete.paused_seed_ids) == 1
        assert contacts == ["frontier", "batch"]
        saved = complete.outcomes
        pause[0] = False
        complete = restart(loop, provider).run_pass_with_tools(
            frontier,
            request,
            resume_budget_paused=True,
        )
        assert complete.outcomes[:1] == saved
    assert complete.status == "completed"
    if prior is not None:
        assert tuple(outcome.seed_id for outcome in complete.outcomes) == interrupted.ids
        assert complete.outcomes[0] == prior.outcomes[0]
    assert [outcome.disposition for outcome in complete.outcomes[-2:]] == ["no_candidate"] * 2
    expected = ["batch"] if resumed else ["frontier", "batch"]
    if stop:
        expected.append("settlement")
    assert contacts == expected

    class NoContact(ScientificModel):
        def run_learning_pass_with_tools(self, *args, **kwargs):
            pytest.fail("Cold reopen contacted the provider")

    cold = restart(loop, NoContact()).run_pass_with_tools(frontier, request)
    assert cold.replayed and cold.outcomes == complete.outcomes
