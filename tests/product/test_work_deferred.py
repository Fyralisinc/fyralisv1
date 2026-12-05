from datetime import timedelta

import pytest

from fyralis.app import compose_runtime
from fyralis.app.company_work_installation import CompanyWorkInstallation
from fyralis.execution import CompletionCheck, WorkDecision, WorkRequest, WorkWait
from fyralis.execution.contracts import (
    InvocationInputReference,
    ParallelRead,
    WorkPlan,
    WorkPlanStep,
)
from fyralis.execution.decisions import DecisionRequirement
from fyralis.execution.preparation import NativeSlotResolver
from fyralis.execution.preparation_contracts import (
    ArgumentHandoff,
    DraftBoundStep,
    ExactWriteReadback,
    ReadbackField,
)
from fyralis.execution.runner import operation_id
from fyralis.execution.store import WorkConflict
from fyralis.foundation import AccessLabel, Contract, FrozenClock
from fyralis.product.work import ProductWorkHttpApp
from fyralis.tools import (
    ToolBinding,
    ToolConnection,
    ToolGrant,
    ToolInvocation,
    ToolRef,
    ToolResource,
)
from tests.execution.test_runner import Script
from tests.execution.test_work_authority import http
from tests.retrieval.conftest import principal
from tests.support.modular_company_seed import NoSemanticCalls


class Resource(Contract):
    resource_id: str


class Job(Resource):
    job_id: str


class Status(Job):
    status: str


class Release(Resource):
    revision: str


@pytest.mark.parametrize(
    "approval_wait",
    [
        False,
        True,
        "exact",
        "exact-with-headroom",
        "direct-poll",
        "parallel-poll",
        "saved-before-fix",
    ],
)
def test_native_worker_polls_exact_job_and_reopens_original_work(
    connection_factory,
    tmp_path,
    tenant,
    instant,
    monkeypatch,
    approval_wait,
    record_testsuite_property,
):
    from fyralis.app.work_deferred import DeferredJobRoute

    actor = principal(tenant)
    target = "resource:42"
    connection = "data-account-a"
    start = ToolRef(tool_id="controlled.start", version=1)
    poll = ToolRef(tool_id="controlled.poll", version=1)
    side = ToolRef(tool_id="controlled.read", version=1)
    writer = ToolRef(tool_id="controlled.release", version=1)
    verifier = ToolRef(tool_id="controlled.verify_release", version=1)
    exact = isinstance(approval_wait, str)
    legacy_status = approval_wait == "saved-before-fix"
    parallel_poll = approval_wait in ("parallel-poll", "saved-before-fix")
    direct_poll = parallel_poll or approval_wait == "direct-poll"
    destination = "release:17"
    label = AccessLabel(tenant_id=tenant)
    clock = FrozenClock(instant)
    work_id = "deferred-job-work"
    queued_job = Job(resource_id=target, job_id="job-42")
    provider = {"job": "job-42", "status": "pending", "requests": []}
    releases = []

    def resources(ctx, args):
        return (
            ToolResource(
                connection_id=ctx.connection.connection_id,
                resource_id=args.resource_id,
                role="input",
                label=label,
            ),
        )

    def launch(ctx, args):
        ctx.check_dispatch()
        provider["requests"].append(("start", args))
        return queued_job

    def observe(ctx, args):
        ctx.check_dispatch()
        provider["requests"].append(("poll", args))
        return Status(resource_id=target, job_id=provider["job"], status=provider["status"])

    def publish(ctx, args):
        ctx.check_dispatch()
        release = Release(resource_id=args.resource_id, revision="published-1")
        releases.append(release)
        return release

    def readback(ctx, args):
        ctx.check_dispatch()
        return next(item for item in releases if item.resource_id == args.resource_id)

    def construct(decisions):
        host = CompanyWorkInstallation(
            connection_factory,
            tenant_id=tenant,
            model=Script(decisions),
            workspaces={"local": (tmp_path, label)},
            authority=lambda *_: None,
            references=NativeSlotResolver(candidates=lambda _: (), current=lambda *_: False),
            reference_authorized=lambda *_: False,
            authorize_binding=lambda *_: False,
            can_manage=lambda p, t: p == actor and t == tenant,
            deferred_jobs=(DeferredJobRoute(start, poll, interval_seconds=30),),
            modules=(
                lambda *_: (
                    ToolBinding(
                        start,
                        "Run the scoped lookup",
                        "read",
                        connection,
                        Resource,
                        Job,
                        resources,
                        launch,
                    ),
                    ToolBinding(
                        poll,
                        "Read the exact job result",
                        "read",
                        connection,
                        Job,
                        Status,
                        resources,
                        observe,
                    ),
                    ToolBinding(
                        side,
                        "Check independent release info",
                        "read",
                        connection,
                        Resource,
                        Resource,
                        resources,
                        lambda _, args: args,
                    ),
                    ToolBinding(
                        writer,
                        "Publish the exact release",
                        "write",
                        connection,
                        Resource,
                        Release,
                        lambda ctx, args: (
                            resources(ctx, args)[0].model_copy(update={"role": "target"}),
                        ),
                        publish,
                    ),
                    ToolBinding(
                        verifier,
                        "Independently read the release",
                        "read",
                        connection,
                        Resource,
                        Release,
                        resources,
                        readback,
                    ),
                ),
            ),
            clock=clock,
        )
        compose_runtime(
            connection_factory, NoSemanticCalls(), clock=clock, company_work_installation=host
        )
        host.work.authorize = lambda p, request: p == actor and request.command_id == work_id
        return host

    deadline = instant + timedelta(minutes=10)
    steps = (("start-job", start), ("observe-job", poll))
    if exact:
        steps += (("prepare-release", side), ("approval", writer), ("verify-release", verifier))
    elif approval_wait:
        steps += (("approval", side),)
    release_check = CompletionCheck(
        key="released",
        description="The exact approved release was saved",
        tool=verifier,
        resource_ids=frozenset({destination}),
        pointer="/resource_id",
        equals_json='"release:17"',
        exact_write=ExactWriteReadback(
            write_tool=writer,
            fields=(
                ReadbackField(
                    source="arguments",
                    source_pointer="/resource_id",
                    readback_pointer="/resource_id",
                ),
                ReadbackField(
                    source="result", source_pointer="/revision", readback_pointer="/revision"
                ),
            ),
        ),
    )
    req = WorkRequest(
        command_id=work_id,
        outcome="Read the verified result of the deferred lookup",
        checks=(
            CompletionCheck(
                key="done",
                description="The actual job is complete",
                tool=poll,
                pointer="/status",
                equals_json='"completed"',
            ),
            *((release_check,) if exact else ()),
        ),
        resource_ids=frozenset({target, destination} if exact else {target}),
        tools=tuple(tool for _, tool in steps),
        step_bindings=tuple(
            DraftBoundStep(
                key=key,
                local_step_key=key,
                draft_evidence_id="deferred-test-draft",
                draft_digest="a" * 64,
                tools=(ref,),
            )
            for key, ref in steps
        ),
        handoffs=tuple(
            ArgumentHandoff(
                source_step="start-job",
                source_tool=start,
                output_pointer=pointer,
                target_step="observe-job",
                target_tool=poll,
                argument_pointer=pointer,
            )
            for pointer in ("/resource_id", "/job_id")
        ),
        decision_requirements=(
            DecisionRequirement(
                key="release-approval",
                question="Approve the exact release?",
                basis_steps=("prepare-release",),
                guarded_steps=("approval",),
                expires_at=deadline,
            ),
        )
        if exact
        else (),
        max_tool_calls=(
            8 if direct_poll or approval_wait == "exact-with-headroom" else 7 if exact else 4
        ),
        max_model_calls=8 if exact else 6 if approval_wait else 3,
        deadline=deadline,
        planning_required=bool(approval_wait),
    )
    human_wait = WorkWait(
        key="approve-release",
        reason="human_decision",
        question="Approve the release?",
        expires_at=deadline,
    )
    plan = WorkPlan(
        version=1,
        reason="Track the deferred report while collecting release approval.",
        completion_keys=("done", "released") if exact else ("done",),
        steps=(
            WorkPlanStep(key="start-job", action="Start report"),
            WorkPlanStep(key="observe-job", action="Read report", depends_on=("start-job",)),
            *(
                (
                    WorkPlanStep(
                        key="prepare-release", action="Read the independent release information"
                    ),
                    WorkPlanStep(
                        key="approval",
                        action="Publish the proposed release",
                        depends_on=("prepare-release",),
                    ),
                    WorkPlanStep(
                        key="verify-release", action="Reopen the release", depends_on=("approval",)
                    ),
                )
                if exact
                else (WorkPlanStep(key="approval", action="Ask the release owner"),)
            ),
        ),
    )
    observe_job = ParallelRead(
        step_key="observe-job",
        invocation=ToolInvocation(command_id="direct-status", tool=poll, arguments_json="{}"),
        input_references=tuple(
            InvocationInputReference(
                source_command_id=operation_id(work_id, "start"),
                output_pointer=pointer,
                target_pointer=pointer,
            )
            for pointer in ("/resource_id", "/job_id")
        ),
    )
    prepare_release = ParallelRead(
        step_key="prepare-release",
        invocation=ToolInvocation(
            command_id="prepare-release",
            tool=side,
            arguments_json=Resource(resource_id=destination).model_dump_json(),
        ),
    )
    if parallel_poll:
        status_decision = WorkDecision(
            kind="invoke_parallel",
            parallel_reads=(observe_job, prepare_release),
        )
    elif direct_poll:
        status_decision = WorkDecision(
            kind="invoke",
            step_key=observe_job.step_key,
            invocation=observe_job.invocation,
            input_references=observe_job.input_references,
        )
    else:
        status_decision = WorkDecision(
            kind="wait",
            step_key="observe-job",
            wait=WorkWait(
                key="native-job-result",
                reason="external_event",
                question="Wait for the lookup",
                originating_action_id=operation_id(work_id, "start"),
                expires_at=deadline,
            ),
        )
    host = construct(
        [
            *([WorkDecision(kind="plan", plan=plan)] if approval_wait else []),
            WorkDecision(
                kind="invoke",
                step_key="start-job",
                invocation=ToolInvocation(
                    command_id="start",
                    tool=start,
                    arguments_json=Resource(resource_id=target).model_dump_json(),
                ),
            ),
            status_decision,
            *(
                [
                    WorkDecision(
                        kind="invoke",
                        step_key=key,
                        invocation=ToolInvocation(
                            command_id=key,
                            tool=tool,
                            arguments_json=Resource(resource_id=destination).model_dump_json(),
                        ),
                    )
                    for key, tool in (
                        (("approval", writer),)
                        if parallel_poll
                        else (("prepare-release", side), ("approval", writer))
                    )
                ]
                if exact
                else [WorkDecision(kind="wait", step_key="approval", wait=human_wait)]
                if approval_wait
                else []
            ),
        ]
    )
    manager = host.authority
    manager.put_connection(
        actor,
        ToolConnection(
            connection_id=connection,
            tenant_id=tenant,
            provider="controlled",
            actor_id="a",
            generation=1,
        ),
    )
    for ref in req.tools:
        manager.put_grant(
            actor,
            ToolGrant(
                grant_id=ref.tool_id,
                issuer_id=str(actor.principal_id),
                principal_id=actor.principal_id,
                tenant_id=tenant,
                tool=ref,
                connection_id=connection,
                connection_generation=1,
                effect="write" if ref == writer else "read",
                resource_ids=frozenset(
                    {destination} if exact and ref in {side, writer, verifier} else {target}
                ),
                valid_until=deadline,
            ),
            expected=None,
        )

    api = ProductWorkHttpApp(host.work, authenticate=lambda _: actor)
    assert http(api, "POST", "/work", req.model_dump(mode="json"))[0] == 202
    link = f"/work/{work_id}"
    worker = host.worker(principal=lambda *_: actor)
    with monkeypatch.context() as patch:
        if legacy_status:
            patch.setattr(host.work.runner, "settle_deferred_status", lambda frame, _: frame)
            patch.setattr(host.deferred_intake, "_recover_saved_pending", lambda _, frame: frame)
        for _ in range(5 if exact else 4 if approval_wait else 2):
            worker.run_once()
    initial_wait = http(api, "GET", link)[1]["work"]
    assert initial_wait["status"] == "waiting"
    if legacy_status:
        assert not initial_wait.get("deferred_waits")
        decision_before_restart = initial_wait["wait"]["decision"]
        host = construct([])
        worker = host.worker(principal=lambda *_: actor)
        worker.run_once()
        api = ProductWorkHttpApp(host.work, authenticate=lambda _: actor)
        initial_wait = http(api, "GET", link)[1]["work"]
        assert initial_wait["wait"]["decision"] == decision_before_restart
    if exact:
        assert initial_wait["wait"]["decision"]["action"] == initial_wait["pending"]
        assert "observe-job" in initial_wait["deferred_waits"] and not releases
        if direct_poll:
            assert operation_id(work_id, "direct-status") in initial_wait["invalidated_commands"]
        assert {row["tool"]["tool_id"] for row in initial_wait["results"]} >= {side.tool_id}
        decision = initial_wait["wait"]["decision"]
    elif approval_wait:
        assert initial_wait["wait"]["key"] == human_wait.key
        assert "observe-job" in initial_wait["deferred_waits"]
    worker.run_once()
    worker.run_once()
    assert provider["requests"] == [("start", Resource(resource_id=target)), ("poll", queued_job)]

    # A foreign handle reaches the connector, but never becomes available as Work evidence.
    provider["job"] = "foreign-job"
    clock._instant += timedelta(seconds=30)
    worker.run_once()
    waiting = http(api, "GET", link)[1]["work"]
    assert waiting["status"] == "waiting"
    assert waiting["results"][-1]["feedback"]["code"] == "deferred_result_mismatch"
    assert "foreign-job" not in str(waiting)

    original_grant = manager.grant(actor, poll)
    assert original_grant is not None
    revoked = original_grant.model_copy(update={"revoked": True})
    manager.put_grant(actor, revoked, expected=original_grant)
    clock._instant += timedelta(seconds=30)
    worker.run_once()
    assert len(provider["requests"]) == 3
    manager.put_grant(actor, original_grant, expected=revoked)

    # Recompose the native worker before the provider makes the result available.
    provider.update(job="job-42", status="completed")
    from fyralis.app.work_deferred import deferred_poll_id

    poll_id = deferred_poll_id(work_id, 5 if exact else 3)
    host = construct([])
    assert host.deferred_intake is not None

    def interrupt(*_):
        raise WorkConflict("Worker interrupted after the status receipt was saved")

    with monkeypatch.context() as patch:
        patch.setattr(host.deferred_intake, "_wake", interrupt)
        host.worker(principal=lambda *_: actor).run_once()
    paused = http(ProductWorkHttpApp(host.work, authenticate=lambda _: actor), "GET", link)[1]
    assert paused["work"]["status"] == "waiting"
    assert paused["work"]["invocation_steps"][poll_id] == "observe-job"
    assert {
        transfer["source_command_id"] for transfer in paused["work"]["invocation_sources"][poll_id]
    } == {operation_id(work_id, "start")}
    verification = WorkDecision(
        kind="invoke",
        step_key="verify-release",
        invocation=ToolInvocation(
            command_id="read-release",
            tool=verifier,
            arguments_json=Resource(resource_id=destination).model_dump_json(),
        ),
    )
    host = construct(
        [
            *([verification] if exact else []),
            WorkDecision(
                kind="complete",
                evidence_commands=(poll_id, "read-release") if exact else (poll_id,),
            ),
        ]
    )
    provider_calls_before_recovery = tuple(provider["requests"])
    host.worker(principal=lambda *_: actor).run_once()
    if approval_wait:
        api = ProductWorkHttpApp(host.work, authenticate=lambda _: actor)
        still_waiting = http(api, "GET", link)[1]["work"]
        if exact:
            assert still_waiting["wait"]["decision"] == decision
            assert not releases
            assert still_waiting["tool_calls"] == paused["work"]["tool_calls"]
            assert still_waiting["model_calls"] == paused["work"]["model_calls"]
            assert tuple(provider["requests"]) == provider_calls_before_recovery
        else:
            assert still_waiting["wait"]["key"] == human_wait.key
        assert not still_waiting.get("deferred_waits")
        assert (
            http(
                api,
                "POST",
                link + "/control",
                {
                    "command_id": "release-owner-replied",
                    "expected_version": still_waiting["version"],
                    "kind": "reply",
                    "wait_key": still_waiting["wait"]["key"],
                    **(
                        {
                            "decision": {
                                "choice": "approve",
                                "basis_digest": decision["basis_digest"],
                            }
                        }
                        if exact
                        else {"message": "Approve the release."}
                    ),
                },
            )[0]
            == 200
        )
        for _ in range(3 if exact else 1):
            host.worker(principal=lambda *_: actor).run_once()
    status, response = http(
        ProductWorkHttpApp(host.work, authenticate=lambda _: actor), "GET", link
    )
    assert status == 200 and response["work"]["status"] == "completed"
    assert response["work"]["request"]["command_id"] == work_id
    assert response["work"]["tool_calls"] == (7 if exact else 4)
    expected_models = 6 if parallel_poll else 7 if exact else 5 if approval_wait else 3
    assert response["work"]["model_calls"] == expected_models
    if exact:
        assert releases == [Release(resource_id=destination, revision="published-1")]
        assert len(response["work"]["decision_receipts"]) == 1
        assert (
            response["work"]["verified_checks"]["released"]
            in response["work"]["completion_commands"]
        )
    if approval_wait == "exact":
        record_testsuite_property(
            "verified_export",
            f"{link} saved export settled with 0 extra calls; exact approved release completed and verified",
        )
    assert [call[0] for call in provider["requests"]] == ["start", "poll", "poll", "poll"]
