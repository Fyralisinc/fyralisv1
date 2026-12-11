"""Authored native Goal/Request origins share one preparer and executor; no providers."""

import asyncio
import json
from datetime import datetime, timedelta

from fyralis.answering import PostgresGoalGapStore
from fyralis.app import CapabilityOperationGrant
from fyralis.app.capability_request_http import CapabilityRequestHttpApp
from fyralis.app.goal_gaps import GoalGapService
from fyralis.app.goal_next import GoalNextService
from fyralis.foundation import TenantId
from fyralis.product.goal_work import ProductGoalWorkHttpApp
from fyralis.providers.learning_wire import decode_learning_effect
from fyralis.semantic_loop import GoalNextAction, GoalNextAnswer
from fyralis.semantic_loop.capabilities import CapabilityReference
from fyralis.semantic_loop.capability_inquiries import CapabilityRequestAssessment
from fyralis.semantic_loop.goal_next import GoalNextExecutionRef
from fyralis.semantic_loop.learning_assessment import LearningObservation
from fyralis.semantic_loop.scientific_learning import LearningDiscoveryOutput, LearningSeedProposal
from fyralis_evaluation.goals.gap_cases import CASES, gap_config, seed_gap_case
from tests.execution.test_modular_company_preparation import (
    installed_company,
    run_until_wait_or_terminal,
)
from tests.goals.test_goal_next_core import NextCoreModel, resolve_next
from tests.support.modular_company_workflows import default_seed_abilities
from tests.support.semantic_loop_native_learning_effect import capability_review


async def http(app, path, *, body=None, method="POST", authenticated=True):
    sent = []

    async def receive():
        return {"type": "http.request", "body": json.dumps(body).encode() if body else b""}

    async def send(message):
        sent.append(message)

    await app(
        {
            "type": "http",
            "method": method,
            "path": path,
            "headers": [(b"authorization", b"fixture"), (b"content-type", b"application/json")]
            if authenticated
            else [],
        },
        receive,
        send,
    )
    return sent[0]["status"], json.loads(sent[1]["body"])


def test_goal_next_product_launch_wrong_digest_corrected_defaults_native_completion_replay(
    connection_factory,
    tmp_path,
    instant,
):
    model = NextCoreModel()
    tenant = TenantId("gap-core-" + CASES[0].name)
    runtime, host, p, work_model, seeded, _ = installed_company(
        connection_factory, tmp_path, tenant, instant, ask_model=model
    )
    goal_seed, _, _ = seed_gap_case(runtime, CASES[0])
    store = PostgresGoalGapStore(connection_factory, clock=host.clock)
    gaps = GoalGapService(
        connection_factory,
        answering=runtime.answering,
        retrieval=runtime.retrieval,
        goals=runtime.goals,
        store=store,
        config=gap_config(),
        authorizer=lambda p, g: True,
        clock=host.clock,
    )
    next_service = GoalNextService(
        connection_factory,
        answering=runtime.answering,
        retrieval=runtime.retrieval,
        goals=runtime.goals,
        gaps=gaps,
        gap_store=store,
        config=gap_config(),
        authorizer=lambda p, g: True,
        clock=host.clock,
    )
    record, binding = seeded.records[0], seeded.bindings[0]
    execution = GoalNextExecutionRef(capability=binding.capability, binding_version=binding.version)
    next_service._execution_options = lambda actor, goal: (execution,)

    def recommend(request, source, proposal):
        return GoalNextAnswer(
            status="ready",
            recommendation=GoalNextAction(
                execution=execution,
                no_expectation_reason="Qualify native operational launch only.",
                statement=record.definition.outcome,
                intended_effect="Produce the exact current report.",
                rationale="Use the installed company procedure.",
                constraints="Local fixture scope only.",
                subject_handles=(),
                state_entry_version_ids=(),
                capability_entry_version_ids=(),
                basis_evidence=(source.handle,),
            ),
        )

    model.recommendation = recommend
    goal = gaps.get(p, goal_seed.goal_id).goal
    issued, _ = resolve_next((runtime, model, p, goal, gaps, next_service), "modular-next")
    host.preparation.install_origins(next_service, runtime.capability_request_work)
    api = ProductGoalWorkHttpApp(
        next_service, host.execution, authenticate=lambda h: p if h.get("authorization") else None
    )
    path = f"/goals/{goal.goal_id}/next/{issued.run_id}/work"
    command = {"command_id": "goal-default-work", "proposal_digest": issued.proposal_digest}

    async def launch():
        assert (await http(api, path, body=command, authenticated=False))[0] == 401
        code, rejected = await http(api, path, body={**command, "proposal_digest": "wrong"})
        assert code == 409 and rejected["error"] == "goal_next_changed"
        code, accepted = await http(api, path, body=command)
        assert code == 202, accepted
        return accepted["work"]

    accepted = asyncio.run(launch())
    assert accepted["request"]["preparation_version"] == 1
    assert accepted["request"]["goal_next_run_id"] == issued.run_id
    assert {i["kind"] for i in accepted["inputs"]} >= {"goal", "capability"}
    done = run_until_wait_or_terminal(host, p, accepted["request"]["command_id"])
    assert done.status == "completed", done.model_dump_json()
    calls, decisions = len(model.requests), len(work_model.calls)
    code, replayed = asyncio.run(http(api, path, body=command))
    assert code == 202 and replayed["work"] == done.model_dump(mode="json")
    assert (len(model.requests), len(work_model.calls)) == (calls, decisions)
    assert done.request.max_model_calls == accepted["request"]["max_model_calls"]


class AuthoredRequestReview:
    """A request assessment through native Learning issuance; no new capability claim."""

    def __init__(self):
        self.calls = 0

    def run_learning_pass_with_tools(self, request, select, prepare, **options):
        self.calls += 1
        need = request.capability_need
        assert need is not None
        ids = select(
            LearningDiscoveryOutput(
                seeds=(
                    LearningSeedProposal(
                        ordinal=1,
                        hypothesis="Can the installed procedure produce this exact local report?",
                        why_useful="Commit a bounded artifact task with exact native terms.",
                        focus_object_ids=tuple(
                            sorted({e.object_id for e in request.frontier_entries})
                        ),
                        source_entry_version_ids=tuple(
                            e.entry_version_id for e in request.frontier_entries
                        ),
                    ),
                )
            )
        )
        q = prepare(ids[0])
        q.read_capabilities({})
        current = next(
            v.record
            for v in q.current().capability_context
            if v.record.capability_id == need.capability.capability_id
        )
        entry = q.current().trajectories[0].entries[0]
        observation = LearningObservation(
            entry_version_id=entry.entry_version_id, quote=entry.statement
        )
        q.explain("Authored local report assessment; no physical delivery or audited performance.")
        assessment = CapabilityRequestAssessment(
            capability=CapabilityReference(
                capability_id=current.capability_id, version=current.version
            ),
            status="supported",
            summary="Installed local procedure supports the specified report task.",
            observations=(observation,),
        )
        authored = assessment.model_dump(mode="json")
        effect = {
            "result": {
                "decision": "no_candidate",
                "reason": "No new general capability is asserted.",
                "capability_review": capability_review(q.current()).model_dump(mode="json"),
                "request_assessment": authored,
            }
        }
        output, issues = decode_learning_effect(effect, q.current())
        assert output is None
        assert [issue["code"] for issue in issues] == ["requested_capability_target_is_host_owned"]
        authored.pop("capability")
        output, issues = decode_learning_effect(effect, q.current())
        assert not issues and output is not None, issues
        assert output.request_assessment == assessment
        assert output.request_assessment.capability == need.capability
        receipt = q.submit(output)
        assert receipt["status"] == "accepted", receipt


def test_request_native_assess_commit_launch_corrected_defaults_report_accept_and_replay(
    connection_factory,
    tmp_path,
    tenant,
    instant,
):
    runtime, host, p, work_model, seeded, _ = installed_company(
        connection_factory, tmp_path, tenant, instant
    )
    grant = CapabilityOperationGrant(
        actor_object_id=seeded.actor.object_id,
        roles=frozenset({"request", "plan", "execute", "accept"}),
        resource_object_ids=frozenset({seeded.actor.object_id}),
    )
    runtime.capability_requests._authorizer = lambda actor, provider: (
        grant if actor == p and provider == seeded.company.object_id else None
    )
    runtime.capability_inquiries._authorizer = lambda actor, provider: (
        grant if actor == p and provider == seeded.company.object_id else None
    )
    review = AuthoredRequestReview()
    runtime.capability_inquiries._loop._model = review
    api = CapabilityRequestHttpApp(
        runtime.capability_requests,
        authenticate=lambda h: p if h.get("authorization") else None,
        work=runtime.capability_request_work,
    )
    record = seeded.records[0]
    outcome = default_seed_abilities()[0].definition.outcome

    async def workflow():
        code, created = await http(
            api,
            "/capability-requests",
            body={
                "command_id": "report-order",
                "terms": {
                    "capability": {
                        "capability_id": record.capability_id,
                        "version": record.version,
                    },
                    "provider_object_id": str(seeded.company.object_id),
                    "outcome": outcome,
                    "quantity": "1",
                    "unit": "report",
                    "destination": "Company files",
                    "specification": "Exact supplier exceptions; disclose missing due dates",
                    "deliver_by": (instant + timedelta(hours=2)).isoformat(),
                    "acceptance_criteria": [
                        "input_coverage",
                        "quantity_arithmetic",
                        "status_classification",
                        "source_currentness",
                        "unknowns_disclosed",
                        "artifact_readback",
                    ],
                },
            },
        )
        assert code == 200, created
        r = created["request"]
        path = "/capability-requests/" + r["request_id"]
        code, unavailable = await http(
            api,
            path + "/work",
            body={
                "command_id": "before-commit",
                "expected_version": r["version"],
                "purpose": "fulfillment",
            },
        )
        assert code == 409 and "error" in unavailable
        code, assessed = await http(
            api,
            path + "/assess",
            body={"command_id": "review-report", "expected_version": r["version"]},
        )
        assert code == 200, assessed
        r = assessed["request"]
        assert r["status"] == "ready"
        commitment = {
            "assessment_run_id": r["assessment"]["learning_run_id"],
            "capability": r["assessment"]["assessment"]["capability"],
            "promised_by": (instant + timedelta(hours=1)).isoformat(),
            "reservation_reference": "Authored one-report preparer slot; no physical reservation",
            "inventory_evidence_ids": [str(seeded.sources[0])],
            "resources": [
                {
                    "resource_object_id": str(seeded.actor.object_id),
                    "starts_at": instant.isoformat(),
                    "ends_at": (instant + timedelta(hours=1)).isoformat(),
                }
            ],
        }
        for action, extras in (("commit", {"commitment": commitment}), ("start", {})):
            code, operated = await http(
                api,
                path + "/commands",
                body={
                    "command_id": action,
                    "expected_version": r["version"],
                    "action": action,
                    **extras,
                },
            )
            assert code == 200, operated
            r = operated["request"]
        code, displayed = await http(api, path, method="GET")
        assert code == 200 and displayed["work_available"]
        command = {
            "command_id": "request-default-work",
            "expected_version": r["version"],
            "purpose": "fulfillment",
        }
        code, clarify = await http(
            api, path + "/work", body={**command, "values": {"workspace": "missing"}}
        )
        assert code == 200 and clarify["preparation"]["status"] == "needs_clarification", clarify
        code, accepted = await http(api, path + "/work", body=command)
        assert code == 200 and "work" in accepted, accepted
        return path, r, command, accepted["work"]

    path, request, command, accepted = asyncio.run(workflow())
    assert accepted["request"]["preparation_version"] == 1
    assert datetime.fromisoformat(
        accepted["request"]["deadline"].replace("Z", "+00:00")
    ) <= instant + timedelta(hours=1)
    done = run_until_wait_or_terminal(host, p, accepted["request"]["command_id"])
    assert done.status == "completed", done.model_dump_json()
    assert runtime.capability_requests.get(p, request["request_id"]).status == "in_progress"
    calls = len(work_model.calls), review.calls
    code, replayed = asyncio.run(http(api, path + "/work", body=command))
    assert code == 200 and replayed["work"] == done.model_dump(mode="json")
    assert (len(work_model.calls), review.calls) == calls
    output = next(
        json.loads(r.data_json)["artifacts"][0]
        for r in done.results
        if r.status == "completed" and r.tool.tool_id == "table.reconcile"
    )

    async def accept():
        code, reported = await http(
            api,
            path + "/commands",
            body={
                "command_id": "report-ready",
                "expected_version": request["version"],
                "action": "report",
                "report": {
                    "quantity": "1",
                    "unit": "report",
                    "observed_at": instant.isoformat(),
                    "completed": True,
                    "note": "Checked local report; delivery states remain report data.",
                    "source_evidence_ids": [output["evidence_id"]],
                },
            },
        )
        assert code == 200 and reported["request"]["status"] == "awaiting_acceptance", reported
        r = reported["request"]
        command = {
            "command_id": "accept-report",
            "expected_version": r["version"],
            "action": "accept",
            "acceptance": {
                "report_evidence_id": r["report"]["evidence_id"],
                "confirmed_criteria": r["terms"]["acceptance_criteria"],
                "destination_confirmed": True,
                "specification_confirmed": True,
                "note": "Authenticated fixture actor accepts the exact local report only.",
            },
        }
        code, accepted = await http(api, path + "/commands", body=command)
        assert code == 200 and accepted["request"]["status"] == "fulfilled", accepted
        assert (await http(api, path + "/commands", body=command))[1]["replayed"]

    asyncio.run(accept())
    assert host.work.read(p, done.request.command_id).request == done.request
