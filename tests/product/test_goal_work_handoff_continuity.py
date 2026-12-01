"""Changed evidence and exact readback continue through the original Goal assignment."""

import json
from datetime import timedelta

import pytest

from fyralis.app.decisions import DecisionCommitRequest
from fyralis.execution import WorkDecision, WorkPlan, WorkPlanStep
from fyralis.execution.preparation_contracts import ExactWriteReadback, ReadbackField
from fyralis.execution.workflow_authoring import TrustedVerificationProfile, WorkflowDraft
from fyralis.foundation import AccessLabel, Contract, RunId
from fyralis.objects import ObjectKind
from fyralis.semantic_loop import AuthorityBinding
from fyralis.tools import ToolBinding, ToolInvocation, ToolRef, ToolResource, canonical_json
from tests.execution.test_goal_completion import goal_company as goal_company
from tests.product.test_goal_work_boundary_recovery import read_assignment
from tests.retrieval.conftest import register_object
from tests.support.goal_work_loop import APPLY, CHECK, install_world

CAPACITY = ToolRef(tool_id="handoff.capacity", version=1)
SAVE = ToolRef(tool_id="handoff.save", version=1)
READBACK = ToolRef(tool_id="handoff.readback", version=1)
RESOURCE = "company-files"


class Scoped(Contract):
    resource_id: str


class Capacity(Contract):
    hours: int


class Draft(Scoped):
    hours: int


class Saved(Contract):
    complete: bool
    hours: int
    plan_id: str
    conversion: str


def _result(content):
    try:
        result = json.loads(content)["result"]
        return result["tool"]["tool_id"], json.loads(result["data_json"])
    except (KeyError, ValueError, TypeError):
        return None, {}


@pytest.mark.parametrize(
    "interrupt",
    [
        pytest.param(None, id="normal"),
        pytest.param("retirement", id="lost-retirement-response"),
        pytest.param("readback", id="lost-verified-readback-response"),
    ],
)
def test_stale_approval_automatically_replans_and_verifies_on_original_assignment(
    goal_company, tmp_path, monkeypatch, interrupt
):
    runtime, host, actor, _, _, seed, _ = goal_company
    reviewer = register_object(
        runtime.objects,
        actor.tenant_id,
        "Handoff reviewer",
        "handoff-reviewer",
        kind=ObjectKind.PERSON,
    )
    provider = {"hours": 10, "records": [], "capacity_reads": 0, "readbacks": 0}
    decisions = {}
    observed_capacity = []
    model_errors = []

    def before_start(runtime, host, p, goal, coordinator):
        def resolve(role):
            def resources(ctx, args):
                return (
                    ToolResource(
                        connection_id=ctx.connection.connection_id,
                        resource_id=args.resource_id,
                        role=role,
                        label=AccessLabel(tenant_id=p.tenant_id),
                    ),
                )

            return resources

        def capacity(_ctx, _args):
            provider["capacity_reads"] += 1
            return Capacity(hours=provider["hours"])

        def save(ctx, args):
            ctx.check_dispatch()
            saved = Saved(
                complete=True,
                hours=args.hours,
                plan_id="accepted-plan",
                conversion="conversion=26%",
            )
            provider["records"].append(saved)
            return saved

        def readback(_ctx, _args):
            provider["readbacks"] += 1
            saved = provider["records"][-1]
            # A complete record with the right ID and different approved fields is insufficient.
            return saved.model_copy(update={"hours": 10}) if provider["readbacks"] == 1 else saved

        bindings = (
            ToolBinding(
                CAPACITY,
                "Read current engineering hours.",
                "read",
                host.connection_id,
                Scoped,
                Capacity,
                resolve("input"),
                capacity,
                recheck_before_write=True,
            ),
            ToolBinding(
                SAVE,
                "Save the approved allocation.",
                "write",
                host.connection_id,
                Draft,
                Saved,
                resolve("target"),
                save,
            ),
            ToolBinding(
                READBACK,
                "Read the saved allocation independently.",
                "read",
                host.connection_id,
                Scoped,
                Saved,
                resolve("input"),
                readback,
            ),
        )
        for binding in bindings:
            host.dispatcher.register(binding)
        host.bindings = (*host.bindings, *bindings)
        host.grant_local_tools(p, (p,), valid_until=host.clock.now() + timedelta(days=1))
        host.goal_completion_approvals = {SAVE.tool_id: "exact-handoff-review"}
        runtime.decision_service._authorizer = lambda *_: True
        runtime.authority_bindings.write(
            p.tenant_id,
            p,
            runtime.retrieval.freeze_snapshot(p.tenant_id, p, RunId("handoff-review")),
            command_id="bind-handoff-review",
            expected_version=0,
            binding=AuthorityBinding(
                binding_id="exact-handoff-review",
                subject_object_id=reviewer.object_id,
                scope="approval",
                target_goal_ids=(goal.goal_id,),
                rationale="Approve exact allocations.",
                basis_evidence_ids=(seed.sources[0],),
            ),
        )
        coordinator.oneoff_profiles = (
            TrustedVerificationProfile(
                profile_id="synthetic-completion",
                tool=READBACK,
                pointer="/complete",
                semantics="Match the same saved plan and the approved hours.",
                exact_write=ExactWriteReadback(
                    write_tool=SAVE,
                    fields=(
                        ReadbackField(
                            source="result", source_pointer="/plan_id", readback_pointer="/plan_id"
                        ),
                        ReadbackField(
                            source="arguments", source_pointer="/hours", readback_pointer="/hours"
                        ),
                    ),
                ),
            ),
        )
        model = coordinator.proposer
        propose = model.propose
        deliberate = model.deliberate

        def proposal(request):
            outcome = propose(request)
            raw = outcome.draft.model_dump(mode="json")
            raw["digest"] = ""
            steps = raw["method"]["steps"]
            for step, original, new in zip(steps, (APPLY, CHECK), (SAVE, READBACK), strict=True):
                assert step["tools"] == [original.model_dump()]
                step["tools"] = [new.model_dump()]
            original_hours = [
                data["hours"]
                for e in request.examples
                for tool, data in [_result(e.content)]
                if tool == CAPACITY.tool_id
            ]
            if original_hours:
                observed_capacity.append(original_hours)
            else:
                steps[0]["depends_on"] = ["coverage"]
                steps.insert(
                    0,
                    {
                        "key": "coverage",
                        "action": "Read current capacity.",
                        "tools": [CAPACITY.model_dump()],
                    },
                )
            check = raw["preparation"]["checks"][0]
            check.update(tool=READBACK.model_dump(), pointer="/complete")
            return outcome.model_copy(
                update={"draft": WorkflowDraft.model_validate_json(canonical_json(raw))}
            )

        def choose(context):
            f = context.frame
            bindings = f.request.step_bindings
            assert f.request.checks[0].exact_write.write_tool == SAVE
            if not f.plan_history:
                return WorkDecision(
                    kind="plan",
                    plan=WorkPlan(
                        version=1,
                        reason="Use the admitted coverage in the exact allocation.",
                        steps=tuple(
                            WorkPlanStep(
                                key=b.key,
                                action=b.local_step_key,
                                depends_on=(bindings[i - 1].key,) if i else (),
                            )
                            for i, b in enumerate(bindings)
                        ),
                        completion_keys=("done",),
                    ),
                )
            receipts = {r.tool: r for r in f.results}
            assert not (
                READBACK in receipts and json.loads(receipts[READBACK].data_json)["hours"] == 8
            ), "Crediting the exact readback must not require another Work model turn"
            if (
                READBACK in receipts
                and "Completion evidence does not meet every check." not in f.messages[-1:]
            ):
                return WorkDecision(
                    kind="complete",
                    evidence_commands=tuple(r.command_id for r in f.results if r.tool == READBACK),
                )
            tool = next((b.tools[0] for b in bindings if b.tools[0] not in receipts), READBACK)
            args = {"resource_id": RESOURCE}
            if tool == SAVE:
                if CAPACITY in receipts:
                    args["hours"] = json.loads(receipts[CAPACITY].data_json)["hours"]
                else:
                    originals = [
                        data["hours"]
                        for i in f.inputs
                        if i.key.startswith("goal-original:")
                        for ref, data in [
                            _result(json.loads(i.content_json)["original"]["candidate"]["content"])
                        ]
                        if ref == CAPACITY.tool_id
                    ]
                    assert originals == [8]
                    args["hours"] = originals[0]
            return WorkDecision(
                kind="invoke",
                step_key=next(b.key for b in bindings if tool in b.tools),
                invocation=ToolInvocation(
                    command_id=tool.tool_id + ("-retry" if READBACK in receipts else ""),
                    tool=tool,
                    arguments_json=canonical_json(args),
                ),
            )

        def assess(request):
            response = deliberate(request)
            # Make the test model depend on what canonical reassessment was actually given.
            exact = next(
                (
                    item
                    for item in request.context.visible_evidence
                    if _result(item.content)
                    == (
                        READBACK.tool_id,
                        {
                            "complete": True,
                            "hours": 8,
                            "plan_id": "accepted-plan",
                            "conversion": "conversion=26%",
                        },
                    )
                ),
                None,
            )
            if exact is not None and request.allow_goal_gap:
                call = response.calls[0]
                gap = call.goal_gap
                finding = "Independent readback reports conversion=26%."
                return response.model_copy(
                    update={
                        "calls": (
                            call.model_copy(
                                update={
                                    "segments": (
                                        call.segments[0].model_copy(
                                            update={
                                                "text": finding,
                                                "citation_handles": (exact.handle,),
                                            }
                                        ),
                                    ),
                                    "goal_gap": gap.model_copy(
                                        update={
                                            "brief": gap.brief.model_copy(
                                                update={"basis_evidence": (exact.handle,)}
                                            ),
                                            "achievement": gap.achievement.model_copy(
                                                update={
                                                    "status": "achieved",
                                                    "basis_evidence": (exact.handle,),
                                                    "rationale": finding,
                                                }
                                            ),
                                        }
                                    ),
                                }
                            ),
                        )
                    }
                )
            return response

        model.propose = proposal

        def recorded_choice(context):
            try:
                return choose(context)
            except Exception as error:
                model_errors.append(repr(error))
                raise

        model.next = recorded_choice
        model.deliberate = assess

    runtime, host, p, goal, service, entry, _, _ = install_world(
        goal_company,
        tmp_path,
        before_start=before_start,
    )

    def worker_for_assignment():
        return host.worker(
            principal=lambda tenant, principal: (
                p if (tenant, principal) == (p.tenant_id, p.principal_id) else None
            )
        )

    class WorkerLost(BaseException):
        pass

    native_change = service.pursuits.change
    interrupts = []
    if interrupt == "retirement":

        def lose_retirement_response(*args, **kwargs):
            if args[4] == "replan" and not interrupts:
                prior = host.work.store.read(p, kwargs["payload"]["retired_work_id"])
                assert prior.status == "cancelled" and prior.stale_action_id is not None
                interrupts.append(prior.version)
                raise WorkerLost()
            return native_change(*args, **kwargs)

        monkeypatch.setattr(service.pursuits, "change", lose_retirement_response)

    if interrupt == "readback":
        save_frame = host.work.store.save

        def lose_readback_response(*args, **kwargs):
            saved = save_frame(*args, **kwargs)
            if args[3] == "tool_result" and saved.frame.verified_checks and not interrupts:
                assert saved.frame.status == "completed"
                interrupts.append(saved.frame.version)
                raise WorkerLost()
            return saved

        monkeypatch.setattr(host.work.store, "save", lose_readback_response)

    worker = worker_for_assignment()
    for _ in range(64):
        try:
            worker.run_once(limit=1)
        except WorkerLost:
            worker = worker_for_assignment()
            continue
        pursuit = service.read_pursuit(p, entry.pursuit_id)
        assert pursuit.status != "needs_attention", (
            pursuit.message,
            model_errors,
            provider,
            observed_capacity,
        )
        if pursuit.status == "achieved":
            break
        if pursuit.work_id is None:
            continue
        f = host.work.read(p, pursuit.work_id)
        if (
            f.wait is None
            or f.wait.native_decision_id is None
            or f.wait.native_decision_id in decisions
        ):
            continue
        decision = runtime.decision_service.get(p, f.wait.native_decision_id)
        frozen = json.loads(decision.constraints[0].removeprefix("Exact action and result basis: "))
        assert frozen["action"] == f.pending.model_dump(mode="json")
        hours = json.loads(f.pending.arguments_json)["hours"]
        assert hours == (10 if not decisions else 8)
        runtime.decision_service.commit(
            p,
            decision.decision_id,
            DecisionCommitRequest(
                command_id="approve:" + decision.decision_id,
                expected_version=decision.version,
                chosen_option_id="approve",
            ),
            actor_object_id=reviewer.object_id,
        )
        decisions[decision.decision_id] = hours
        if hours == 10:
            provider["hours"] = 8
    else:
        raise AssertionError("The assignment did not finish within the native worker tick bound")

    assert list(decisions.values()) == [10, 8]
    assert [r.hours for r in provider["records"]] == [8]
    assert provider["capacity_reads"] == 3 and provider["readbacks"] == 2
    assert observed_capacity == [[8]]
    assert len(interrupts) == int(interrupt is not None)
    assert pursuit.allowance.unsettled == ()
    assert runtime.goal_gaps.read_goal(p, goal.goal_id).close_reason == "achieved"
    detail = read_assignment(service, p, entry.pursuit_id)
    assert detail.assignment.assignment_id == entry.pursuit_id
    assert detail.assignment.status == "achieved" and detail.observation is not None
    retired, completed = detail.jobs
    assert retired.status == "cancelled" and completed.status == "completed"
    assert len(completed.completion_commands) == 1
    accepted = next(
        r for r in completed.results if r.command_id == completed.completion_commands[0]
    )
    assert json.loads(accepted.data_json)["hours"] == 8
    assert completed.verified_checks == {"done": accepted.command_id}
