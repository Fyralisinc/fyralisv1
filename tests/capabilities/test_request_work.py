"""Requests use native work and native Learning, with all physical providers forbidden."""

import json
from datetime import timedelta
from decimal import Decimal

import pytest

from fyralis.app.capability_execution import (
    CapabilityExecutionBinding,
    CapabilityExecutionService,
    StepTool,
)
from fyralis.app.capability_request_work import RequestWorkCommand, RequestWorkEvidenceCommand
from fyralis.app.capability_requests import CapabilityReviewCommand
from fyralis.app.demonstrations import (
    DemoArtifact,
    DemonstrationImport,
    DemonstrationService,
    DemoStep,
)
from fyralis.app.goal_declarations import GoalDeclarationGrant
from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.execution import (
    PostgresWorkStore,
    WorkDecision,
    WorkInput,
    WorkPlan,
    WorkPlanStep,
    WorkRunner,
    WorkService,
)
from fyralis.foundation import AccessLabel, EvidenceId
from fyralis.semantic_loop.capability_operations import (
    AcceptanceInput,
    CapabilityOperationCommand,
    CapabilityRequestConflict,
    CommitmentInput,
    CreateCapabilityRequest,
    DeliveryReportInput,
    ResourceWindow,
)
from fyralis.tools import ToolResource
from tests.capabilities.test_operations_service import CONFIRMED, DELIVERED, OperationalIntake
from tests.capabilities.test_operations_service import operations_env as operations_env
from tests.execution.test_runner import Script, frame
from tests.support.app_shared_identity_batch import CONFIG
from tests.tools.test_dispatch import REF, request, setup


def install(e, *, external=False):
    dispatcher, state, binding = setup("write" if external else "read")
    state["connection"] = state["connection"].model_copy(update={"tenant_id": e.tenant})
    state["resources"] = (
        ToolResource(
            connection_id="jira",
            resource_id="F-1",
            role="target" if external else "input",
            label=AccessLabel(tenant_id=e.tenant),
        ),
    )
    if external:
        from dataclasses import replace

        from fyralis.connectors.operations.company import ProviderRecord
        from fyralis.tools import PostgresActionExecutor
        from tests.tools.test_actions import dispatcher as persistent_dispatcher

        def send(ctx, args):
            state["calls"].append(ctx.command_id)
            return ProviderRecord(
                resource_id=args.resource_id,
                native_id="native:" + ctx.command_id,
                content_json="{}",
                complete=True,
            )

        binding = replace(binding, output_type=ProviderRecord, invoke=send)
        dispatcher = persistent_dispatcher(
            state, binding, PostgresActionExecutor(e.connection_factory)
        )
    source_inputs = []
    prepared = []
    services = {}

    def prepare(p, command_id, message, outcome, kind):
        prepared.append((p, message, outcome))
        assert kind == "execute"
        pin = {}
        if not outcome.startswith("Obtain original evidence"):
            capability = e.app.capabilities.current(e.origin, e.learning.record.capability_id)
            pin = dict(
                capability_id=capability.record.capability_id,
                capability_version=capability.record.version,
                execution_binding_version=1,
            )
        if external:
            from fyralis.execution import CompletionCheck

            pin.update(
                planning_required=True,
                checks=(
                    CompletionCheck(
                        key="answer",
                        description="Capture the attributed answer",
                        tool=REF,
                        pointer="/complete",
                        equals_json="true",
                    ),
                ),
            )
        pin["planning_required"] = True
        return frame(
            command_id=command_id,
            outcome=outcome,
            deadline=e.instant + timedelta(hours=10),
            resource_ids=frozenset({"F-1"}),
            **pin,
        ).request

    def factory(evidence, capabilities):
        work = WorkService(
            PostgresWorkStore(e.connection_factory),
            WorkRunner(dispatcher, Script([]), clock=e.clock),
            authorize=lambda p, r: str(p.principal_id) in {"planner", "loader"},
            authorize_input=lambda p, i: (
                (
                    i.kind == "evidence"
                    and (ev := evidence.get(p.tenant_id, EvidenceId(i.reference), p)) is not None
                    and ev.stable_payload_digest == i.version
                    and json.loads(i.content_json) == {"text": ev.candidate.content}
                )
                or services["execution"].authorize_input(p, i)
            ),
            inputs=lambda p, r: tuple(source_inputs),
            prepare=prepare,
        )
        execution = CapabilityExecutionService(
            e.connection_factory,
            capabilities=capabilities,
            work=work,
            tools=dispatcher,
            authorize=lambda p, b: p == e.loader,
            read_demonstration=lambda p, eid: services["demonstrations"].read(p, eid),
        )
        services.update(work=work, execution=execution, factory=factory)
        return work, execution

    e.app = e.compose(work_factory=factory)
    return services, state, source_inputs, prepared


def assess(e, key="create"):
    r = e.app.capability_requests.create(
        e.origin, CreateCapabilityRequest(command_id=key, terms=e.terms)
    ).request
    return e.app.capability_requests.assess(
        e.planner,
        r.request_id,
        CapabilityReviewCommand(command_id=key + "-assess", expected_version=r.version),
    ).request


def plan():
    return WorkDecision(
        kind="plan",
        plan=WorkPlan(
            version=1,
            reason="Execute the admitted request and inspect the actual result",
            steps=(
                WorkPlanStep(
                    key="operate", action="Use the permitted exact resource and inspect feedback"
                ),
            ),
            completion_keys=("finding",),
        ),
    )


def test_gap_work_original_intake_same_inquiry_reassessment_and_committed_execution(operations_env):
    e = operations_env
    services, state, inputs, prepared = install(e)
    work, execution = services["work"], services["execution"]
    r = assess(e)
    rid, inquiry = r.request_id, r.assessment.investigation_id
    assert r.status == "needs_information"
    assert r.assessment.human_question.recipient_object_id == e.actors["Maya"].object_id

    # A newly captured original has not yet been incorporated into company State.
    candidate = e.stock.candidate.model_copy(
        update={
            "source_item_key": "work-captured-answer",
            "revision_key": "r1",
            "content": "CementCo: "
            + CONFIRMED
            + " 120 tonnes unallocated; loading, transport and grade confirmed.",
            "author_locator": "person-object:" + str(e.actors["Maya"].object_id),
            "source_locator": "fixture://paper/work-captured-answer",
        }
    )
    answer = e.app.evidence.append_for_identity(candidate, "capture-work-answer").evidence
    inputs.append(
        WorkInput(
            key="captured-original",
            kind="evidence",
            reference=str(answer.evidence_id),
            version=answer.stable_payload_digest,
            content_json=json.dumps({"text": answer.candidate.content}),
            access=answer.candidate.access,
        )
    )
    cmd = RequestWorkCommand(command_id="gather", expected_version=r.version, purpose="gap")
    with pytest.raises(PermissionError):
        e.app.capability_request_work.launch(e.loader, rid, cmd)
    launched = e.app.capability_request_work.launch(e.planner, rid, cmd)
    work_id = launched.request.command_id
    assert prepared[-1][0] == e.planner
    assert prepared[-1][1].startswith(f"Ask Maya ({e.actors['Maya'].object_id}):")
    assert (
        launched.inputs[-1].reference == rid
        and len(e.app.capability_request_work.list(e.planner, rid)) == 1
    )
    assert e.app.capability_request_work.launch(e.planner, rid, cmd) == launched
    assert (
        e.app.capability_request_work.original_source(e.planner, rid, work_id, answer.evidence_id)[
            "content"
        ]
        == candidate.content
    )
    with pytest.raises(PermissionError):
        e.app.capability_request_work.original_source(
            e.planner, rid, work_id, e.private.evidence_id
        )
    assert len(prepared) == 1
    with pytest.raises(CapabilityRequestConflict):
        e.app.capability_request_work.launch(
            e.planner, rid, cmd.model_copy(update={"purpose": "fulfillment"})
        )

    state["grant"] = state["grant"].model_copy(
        update={
            "tenant_id": e.tenant,
            "principal_id": e.planner.principal_id,
        }
    )
    work.runner.model = Script(
        [
            plan(),
            WorkDecision(
                kind="invoke",
                step_key="operate",
                invocation=request('{"resource_id":"F-1"}', command="mistaken"),
            ),
            WorkDecision(
                kind="invoke",
                step_key="operate",
                invocation=request('{"resource_id":"F-1","count":2}', command="corrected"),
            ),
            WorkDecision(kind="complete", evidence_commands=("corrected",)),
        ]
    )
    assert len(work.tick(e.planner, work_id).plan_history) == 1 and not state["calls"]
    rejected = work.tick(e.planner, work_id)
    assert rejected.results[-1].feedback.code == "invalid_arguments"
    work.tick(e.planner, work_id)
    completed = work.tick(e.planner, work_id)
    assert completed.status == "completed" and len(state["calls"]) == 1
    assert e.app.capability_requests.get(e.planner, rid).status == "needs_information"

    intake = OperationalIntake()
    runner = SharedIdentityBatchRunner(e.app, intake, CONFIG)
    learn = RequestWorkEvidenceCommand(
        command_id="learn-answer",
        expected_version=r.version,
        work_id=work_id,
        evidence_id=answer.evidence_id,
    )
    with pytest.raises(PermissionError):
        e.app.capability_request_work.learn(
            e.planner,
            rid,
            learn.model_copy(update={"evidence_id": e.private.evidence_id}),
            runner=runner,
        )
    from fyralis.app.capability_request_http import CapabilityRequestHttpApp
    from tests.capabilities.test_operations_http import invoke

    api = CapabilityRequestHttpApp(
        e.app.capability_requests,
        authenticate=lambda h: e.planner,
        runner_factory=lambda: runner,
        work=e.app.capability_request_work,
    )
    status, _, source = invoke(
        api,
        f"/capability-requests/{rid}/work-evidence?work_id={work_id}&evidence_id={answer.evidence_id}",
    )
    assert status == 200 and source["content"] == candidate.content
    status, _, missing = invoke(
        api,
        f"/capability-requests/{rid}/work-evidence?work_id=absent&evidence_id={answer.evidence_id}",
    )
    assert status == 404 and missing["error"] == "request_work_not_found"
    status, _, learned = invoke(
        api,
        f"/capability-requests/{rid}/work-learn",
        method="POST",
        body=learn.model_dump(mode="json"),
        headers=((b"content-type", b"application/json"),),
    )
    assert status == 200, learned
    r = e.app.capability_requests.get(e.planner, rid)
    assert r.status == "ready" and r.assessment.assessment.capability.version == 2
    assert r.assessment.investigation_id == inquiry
    assert answer.evidence_id in r.evidence_ids
    calls = (e.learning.calls, intake.calls)
    assert e.app.capability_request_work.learn(e.planner, rid, learn, runner=runner).replayed
    assert calls == (e.learning.calls, intake.calls)
    # Durable work history remains readable after the Request has advanced.
    completed = e.app.capability_request_work.read(e.planner, rid, work_id)
    assert completed.status == "completed"
    effects = state["calls"].copy()
    assert work.tick(e.planner, work_id) == completed
    assert state["calls"] == effects
    assert work.read(e.planner, work_id) == completed

    def op(person, action, **data):
        nonlocal r
        r = e.app.capability_requests.operate(
            person,
            rid,
            CapabilityOperationCommand(
                command_id=f"{action}-{r.version}",
                expected_version=r.version,
                action=action,
                **data,
            ),
        ).request

    op(
        e.planner,
        "commit",
        commitment=CommitmentInput(
            assessment_run_id=r.assessment.learning_run_id,
            capability=r.assessment.assessment.capability,
            promised_by=e.instant + timedelta(hours=20),
            reservation_reference="Paper reservation31",
            inventory_evidence_ids=(e.stock.evidence_id,),
            resources=(
                ResourceWindow(
                    resource_object_id=e.bay.object_id,
                    starts_at=e.instant + timedelta(hours=2),
                    ends_at=e.instant + timedelta(hours=3),
                ),
            ),
        ),
    )
    with pytest.raises(CapabilityRequestConflict, match="commit and start"):
        e.app.capability_request_work.launch(
            e.loader,
            rid,
            RequestWorkCommand(
                command_id="too-early", expected_version=r.version, purpose="fulfillment"
            ),
        )
    op(e.loader, "start")
    demo = DemonstrationService(
        e.connection_factory,
        retrieval=e.app.retrieval,
        evidence=e.app.evidence,
        authorize=lambda p, owner: GoalDeclarationGrant(
            actor_object_id=e.actors["loader"].object_id
        ),
        clock=e.clock,
    )
    services["demonstrations"] = demo
    original = e.stock
    step = e.app.capabilities.current(
        e.origin, r.commitment.capability.capability_id
    ).record.definition.steps[0]
    demo_id = demo.submit(
        e.loader,
        DemonstrationImport(
            command_id="request-execution-demo",
            provider_object_id=e.owner.object_id,
            demonstrator_object_id=e.actors["loader"].object_id,
            scope="Reported practice for this dispatch step",
            raw_evidence_id=original.evidence_id,
            raw_payload_digest=original.stable_payload_digest,
            steps=(
                DemoStep(
                    key=step.key,
                    action=step.action,
                    artifacts=(DemoArtifact(evidence_id=original.evidence_id, revision="r1"),),
                    rationale="Reported dispatch procedure",
                    meaning="observed_practice",
                ),
            ),
        ),
    )
    state["grant"] = state["grant"].model_copy(update={"principal_id": e.loader.principal_id})
    binding = CapabilityExecutionBinding(
        capability=r.commitment.capability,
        version=1,
        step_tools=(StepTool(step_key=step.key, tool=REF),),
        demonstrations=(demo_id,),
    )
    execution.publish(e.loader, binding)
    execution_cmd = RequestWorkCommand(
        command_id="fulfill", expected_version=r.version, purpose="fulfillment"
    )
    launched = e.app.capability_request_work.launch(e.loader, rid, execution_cmd)
    assert any(i.kind == "capability" for i in launched.inputs)
    assert launched.request.capability_version == 2
    assert e.app.capability_request_work.launch(e.loader, rid, execution_cmd) == launched
    work.runner.model = Script(
        [
            plan(),
            WorkDecision(
                kind="invoke",
                step_key="operate",
                invocation=request('{"resource_id":"F-1","count":2}', command="delivery-read"),
            ),
            WorkDecision(kind="complete", evidence_commands=("delivery-read",)),
        ]
    )
    assert len(work.tick(e.loader, launched.request.command_id).plan_history) == 1
    work.tick(e.loader, launched.request.command_id)
    assert work.tick(e.loader, launched.request.command_id).status == "completed"
    assert e.app.capability_requests.get(e.loader, rid).status == "in_progress"
    op(
        e.loader,
        "report",
        report=DeliveryReportInput(
            quantity=Decimal("120"),
            unit="tonne",
            observed_at=e.instant,
            completed=True,
            note="CementCo: " + DELIVERED,
        ),
    )
    assert r.status == "awaiting_acceptance"
    op(
        e.acceptor,
        "accept",
        acceptance=AcceptanceInput(
            report_evidence_id=r.report.evidence_id,
            confirmed_criteria=r.terms.acceptance_criteria,
            destination_confirmed=True,
            specification_confirmed=True,
            note="Customer checked paper tickets.",
        ),
    )
    r = e.app.capability_requests.learn(
        e.planner,
        rid,
        CapabilityReviewCommand(
            command_id="learn-performance",
            expected_version=r.version,
            evidence_id=r.report.evidence_id,
        ),
        runner=runner,
    ).request
    assert r.status == "fulfilled" and r.feedback.assessment.capability.version == 3
    assert (
        e.app.capability_request_work.read(e.loader, rid, launched.request.command_id).status
        == "completed"
    )


def test_request_revision_and_source_revocation_stop_shared_work_without_spending(operations_env):
    e = operations_env
    services, state, _, prepared = install(e)
    r = assess(e)
    bridge, work = e.app.capability_request_work, services["work"]
    cmd = RequestWorkCommand(command_id="stale-gap", expected_version=r.version, purpose="gap")
    launched = bridge.launch(e.planner, r.request_id, cmd)
    with e.connection_factory() as c:
        c.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['restricted'] "
            "WHERE evidence_id=%s",
            (str(e.private.evidence_id),),
        )
    with pytest.raises(PermissionError):
        bridge.read(e.planner, r.request_id, launched.request.command_id)
    with e.connection_factory() as c:
        c.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY[]::text[] WHERE evidence_id=%s",
            (str(e.private.evidence_id),),
        )
    assert bridge.read(e.planner, r.request_id, launched.request.command_id).model_calls == 0
    e.app.capability_requests.operate(
        e.origin,
        r.request_id,
        CapabilityOperationCommand(
            command_id="revise-before-dispatch",
            expected_version=r.version,
            action="revise",
            terms=e.terms.model_copy(update={"quantity": Decimal("121")}),
        ),
    )
    with pytest.raises(PermissionError, match="Refresh"):
        work.tick(e.planner, launched.request.command_id)
    assert work.read(e.planner, launched.request.command_id).model_calls == 0
    assert not state["calls"] and len(prepared) == 1


def test_requests_http_uses_shared_authenticated_work_and_native_controls(operations_env):
    from pydantic import SecretStr

    from fyralis.app import GoalHostPolicy
    from fyralis.product import ProductGoalBrowserHttpApp
    from tests.capabilities.test_operations_http import ORIGIN, invoke

    e = operations_env
    services, state, _, _ = install(e)
    r = assess(e)
    token = SecretStr("request-work-http-012345678901234567890123456789")
    grant = e.grants[str(e.planner.principal_id)]
    host = ProductGoalBrowserHttpApp(
        e.app,
        bearer_secret=token,
        origin=ORIGIN,
        secure_cookie=False,
        policy=GoalHostPolicy(
            principal=e.planner,
            actor_object_id=grant.actor_object_id,
            capability_provider_object_id=e.owner.object_id,
            capability_roles=grant.roles,
            capability_resource_object_ids=grant.resource_object_ids,
        ),
    )
    _, headers, session = invoke(
        host,
        "/session",
        method="POST",
        headers=(
            (b"origin", ORIGIN.encode()),
            (b"authorization", ("Bearer " + token.get_secret_value()).encode()),
        ),
    )
    cookie = headers[b"set-cookie"].split(b";", 1)[0]
    auth = (
        (b"cookie", cookie),
        (b"origin", ORIGIN.encode()),
        (b"x-fyralis-csrf", session["csrf_token"].encode()),
        (b"content-type", b"application/json"),
    )
    path = "/capability-requests/" + r.request_id
    body = {"command_id": "http-gather", "expected_version": r.version, "purpose": "gap"}
    assert invoke(host, path + "/work", method="POST", body=body)[0] == 401
    assert (
        invoke(host, path + "/work", method="POST", body=body, headers=((b"cookie", cookie),))[0]
        == 403
    )
    status, _, launched = invoke(host, path + "/work", method="POST", body=body, headers=auth)
    assert status == 200, launched
    assert launched["request"]["request_id"] == r.request_id
    work_id = launched["work"]["request"]["command_id"]
    status, _, detail = invoke(host, path, headers=auth)
    assert status == 200 and detail["work_available"] and len(detail["work"]) == 1
    status, _, stopped = invoke(
        host,
        "/work/" + work_id + "/control",
        method="POST",
        body={
            "command_id": "http-stop",
            "expected_version": launched["work"]["version"],
            "kind": "cancel",
        },
        headers=auth,
    )
    assert status == 200 and stopped["work"]["status"] == "cancelled"
    assert services["work"].tick(e.planner, work_id).status == "cancelled"
    assert not state["calls"]
    assert e.app.capability_requests.get(e.planner, r.request_id).status == "needs_information"
