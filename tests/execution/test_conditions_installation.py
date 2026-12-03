"""Neutral maintenance through the installed native observer and finite worker."""

import json
from datetime import UTC, datetime, timedelta

from fyralis.app import (
    CompanyWorkInstallation,
    ConditionProbe,
    ConditionReading,
    ConditionSource,
    compose_runtime,
)
from fyralis.execution import (
    CompletionCheck,
    MaintainedCondition,
    NativeSlotResolver,
    WorkDecision,
    WorkPlan,
    WorkPlanStep,
    WorkRequest,
    WorkWait,
)
from fyralis.foundation import AccessLabel, Contract, FrozenClock, SourceInstanceId, TenantId
from fyralis.tools import (
    ArtifactOutput,
    ArtifactRef,
    ToolBinding,
    ToolInvocation,
    ToolRef,
    ToolResource,
)
from tests.retrieval.conftest import principal


class CheckInput(Contract):
    resource_id: str


class CheckOutput(Contract):
    valid: bool
    source: ArtifactRef


class NativeScript:
    """Authored controller; the verifier, not this script, owns report validity."""

    def __init__(self, clock):
        self.clock = clock
        self.contacts = 0
        self.human_decision = False

    def deliberate(self, request):
        raise AssertionError("The installation mechanics gate must not invoke semantic Learning")

    def next(self, context):
        self.contacts += 1
        frame = context.frame
        if not frame.plan_history or frame.plan_needs_revision:
            return WorkDecision(
                kind="plan",
                plan=WorkPlan(
                    version=(frame.plan_history[-1].version + 1 if frame.plan_history else 1),
                    reason="Read the current source and verify the supplier report.",
                    steps=(WorkPlanStep(key="verify", action="Verify the actual imported report"),),
                    completion_keys=("report_current",),
                ),
            )
        if frame.outcome.condition != "ready":
            return WorkDecision(
                kind="wait",
                step_key="verify",
                wait=WorkWait(
                    key=f"source:{frame.version}",
                    reason="human_decision" if self.human_decision else "external_event",
                    question="Waiting for a current, independently valid supplier report.",
                    expires_at=frame.request.deadline,
                ),
            )
        current = [
            result
            for result in frame.results
            if result.status == "completed" and result.command_id not in frame.invalidated_commands
        ]
        if current:
            return WorkDecision(kind="complete", evidence_commands=(current[-1].command_id,))
        return WorkDecision(
            kind="invoke",
            step_key="verify",
            invocation=ToolInvocation(
                command_id=f"verify:{frame.tool_calls}",
                tool=ToolRef(tool_id="supplier.report.verify", version=1),
                arguments_json='{"resource_id":"company-files"}',
            ),
        )


def test_installed_neutral_report_change_outage_correction_restart_stop_and_expiry(
    connection_factory, tmp_path
):
    tenant = TenantId("neutral-installation")
    p = principal(tenant)
    clock = FrozenClock(datetime(2026, 10, 29, tzinfo=UTC))
    model = NativeScript(clock)
    current_host = []
    report_path = tmp_path / "supplier-report.json"
    checker = ToolRef(tool_id="supplier.report.verify", version=1)

    def check(items):
        ref = ArtifactRef.model_validate(json.loads(items[0].candidate.content)["artifact"])
        raw = current_host[0].artifacts.read(p, ref)
        value = json.loads(raw)["valid_report"]
        if type(value) is not bool:
            raise ValueError("The report must explicitly state its fixture oracle result")
        return ConditionReading("satisfied" if value else "unsatisfied", "report_verified")

    probe = ConditionProbe(
        subject_id="supplier-report",
        check_key="report_current",
        checker=checker,
        sources=(
            ConditionSource(CompanyWorkInstallation.artifact_source("company-files"), "report"),
        ),
        evaluate=check,
    )

    def module(connection, artifacts):
        def resolve(ctx, args):
            return (
                ToolResource(
                    connection_id=connection,
                    resource_id=args.resource_id,
                    role="input",
                    label=artifacts.label(ctx.principal, args.resource_id),
                ),
            )

        def invoke(ctx, args):
            ref = artifacts.reference(ctx.principal, args.resource_id, "report")
            raw = artifacts.read(ctx.principal, ref)
            return CheckOutput(valid=json.loads(raw)["valid_report"], source=ref)

        return (
            ToolBinding(
                checker,
                "Read and independently verify the installed synthetic supplier report",
                "read",
                connection,
                CheckInput,
                CheckOutput,
                resolve,
                invoke,
                authorize_output=lambda ctx, args, out: bool(
                    artifacts.read(ctx.principal, out.source)
                ),
                output_is_current=lambda ctx, args, out: artifacts.is_current(
                    ctx.principal, out.source
                ),
            ),
        )

    def install():
        host = CompanyWorkInstallation(
            connection_factory,
            tenant_id=tenant,
            model=model,
            workspaces={"company-files": (tmp_path, AccessLabel(tenant_id=tenant))},
            authority=lambda actor, command: None,
            references=NativeSlotResolver(candidates=lambda p: (), current=lambda p, r: False),
            reference_authorized=lambda actor, ref: False,
            authorize_binding=lambda actor, binding: False,
            can_manage=lambda actor, tenant_id: actor.tenant_id == tenant_id,
            probes=(probe,),
            modules=(module,),
            clock=clock,
        )
        compose_runtime(connection_factory, model, clock=clock, company_work_installation=host)
        # This gate isolates native maintenance mechanics. Shared-entry admission has
        # its own production-origin gates; no model controls this fixture authority.
        host.work.authorize = lambda actor, request: actor == p
        current_host[:] = [host]
        return host

    host = install()
    host.grant_local_tools(p, (p,), valid_until=clock.now() + timedelta(days=2))

    def publish(revision, valid):
        report_path.write_text(json.dumps({"valid_report": valid}))
        result = host.dispatcher.invoke(
            p,
            ToolInvocation(
                command_id=f"import:{revision}",
                tool=ToolRef(tool_id="artifact.import", version=1),
                arguments_json=json.dumps(
                    {
                        "resource_id": "company-files",
                        "path": report_path.name,
                        "artifact_id": "report",
                        "media_type": "application/json",
                        "expected_revision": revision - 1 if revision > 1 else None,
                    }
                ),
            ),
        )
        assert result.status == "completed"
        return ArtifactOutput.model_validate_json(result.data_json).artifacts[0]

    initial = publish(1, True)
    deadline = clock.now() + timedelta(days=1)

    def submit(work_id):
        return host.work.submit(
            p,
            WorkRequest(
                command_id=work_id,
                outcome="Keep this supplier report independently valid and current",
                checks=(
                    CompletionCheck(
                        key="report_current",
                        description="The native report verifier accepts the current source",
                        tool=checker,
                        resource_ids=frozenset({"company-files"}),
                        depends_on_resource_ids=frozenset({"supplier-report"}),
                        pointer="/valid",
                        equals_json="true",
                    ),
                ),
                tools=(checker,),
                resource_ids=frozenset({"company-files"}),
                max_model_calls=30,
                max_tool_calls=5,
                deadline=deadline,
                maintenance=MaintainedCondition(
                    subject_ids=("supplier-report",),
                    fresh_for_seconds=3600,
                    ends_at=deadline,
                    max_repairs=10,
                ),
            ),
        )

    worker = host.worker(principal=lambda tenant_id, actor_id: p)
    work_id = "maintain-supplier-report"
    submit(work_id)

    def drain(expected):
        for _ in range(8):
            worker.run_once()
            frame = host.work.read(p, work_id)
            if frame.status == "waiting" and frame.outcome.condition == expected:
                return frame
        raise AssertionError(f"Did not reach waiting/{expected}: {frame}")

    ready = drain("ready")
    assert ready.tool_calls == 1 and ready.repairs == 0
    assert ready.outcome.observations[0].sources[0].evidence_id == initial.evidence_id
    stable = (ready.version, ready.model_calls, ready.tool_calls, ready.repairs, model.contacts)
    assert worker.run_once() == ()
    unchanged = host.work.read(p, work_id)
    assert (
        unchanged.version,
        unchanged.model_calls,
        unchanged.tool_calls,
        unchanged.repairs,
        model.contacts,
    ) == stable

    changed = publish(2, False)
    failed = drain("needs_work")
    assert failed.invalidated_commands == (ready.results[0].command_id,)
    assert failed.outcome.observations[0].sources[0].evidence_id == changed.evidence_id
    # The missing physical import cannot be refreshed from its cached immutable blob.
    report_path.unlink()
    unknown = drain("unknown")
    assert not unknown.outcome.observations[0].sources
    report_path.write_text(json.dumps({"valid_report": False}))
    restored = drain("needs_work")
    assert restored.outcome.observations[0].sources[0].evidence_id == changed.evidence_id

    # A source correction must not answer or resume an explicit human decision.
    model.human_decision = True
    host.work.control(
        p,
        work_id,
        command_id="request-human-review",
        expected_version=restored.version,
        kind="steer",
        message="Pause for my explicit decision before continuing with corrected sources.",
    )
    paused = drain("needs_work")
    assert paused.wait.reason == "human_decision"
    pause_counts = (paused.model_calls, paused.tool_calls, model.contacts)
    corrected = publish(3, True)
    assert worker.run_once() == ()
    corrected_paused = host.work.read(p, work_id)
    assert corrected_paused.status == "waiting" and corrected_paused.wait == paused.wait
    assert corrected_paused.outcome.condition == "ready"
    assert (
        corrected_paused.model_calls,
        corrected_paused.tool_calls,
        model.contacts,
    ) == pause_counts
    host.work.control(
        p,
        work_id,
        command_id="explicitly-continue-corrected-report",
        expected_version=corrected_paused.version,
        kind="reply",
        wait_key=corrected_paused.wait.key,
        message="Use the corrected report and continue within the existing allowances.",
    )
    model.human_decision = False
    corrected_ready = drain("ready")
    assert corrected_ready.tool_calls == 2
    assert corrected_ready.outcome.observations[0].sources[0].evidence_id == corrected.evidence_id
    assert host.observer.authorize_input(p, ready.inputs[0])
    assert not host.observer.input_is_current(p, ready.inputs[0])
    stable = (
        corrected_ready.model_calls,
        corrected_ready.tool_calls,
        corrected_ready.repairs,
        model.contacts,
    )
    for _ in range(2):
        assert worker.run_once() == ()
    current = host.work.read(p, work_id)
    assert (current.model_calls, current.tool_calls, current.repairs, model.contacts) == stable

    # A fresh composition uses persisted sources, grants, work and action journals.
    host = install()
    worker = host.worker(principal=lambda tenant_id, actor_id: p)
    assert host.work.read(p, work_id) == current
    assert worker.run_once() == ()
    stopped = host.work.control(
        p,
        work_id,
        command_id="stop-maintenance",
        expected_version=current.version,
        kind="cancel",
    )
    publish(4, False)
    assert worker.run_once() == ()
    assert host.work.read(p, work_id) == stopped
    assert model.contacts == stable[-1]

    # Expiry is a native transition and cannot spend another model/tool allowance.
    expiring = submit("expiring-report")
    before = model.contacts
    clock._instant = deadline
    assert worker.run_once() == ()
    expired = host.work.read(p, expiring.request.command_id)
    assert expired.status == "needs_attention" and expired.outcome.condition == "ended"
    assert expired.model_calls == expired.tool_calls == 0 and model.contacts == before


def test_expired_installed_human_wait_never_becomes_freshness_permission(
    connection_factory, tmp_path
):
    tenant = TenantId("neutral-human-expiry")
    p = principal(tenant)
    now = datetime(2026, 10, 29, tzinfo=UTC)
    clock = FrozenClock(now)

    class HumanWait:
        contacts = 0

        def deliberate(self, request):
            raise AssertionError("No semantic Learning is authorized")

        def next(self, context):
            self.contacts += 1
            assert self.contacts == 1, "An expired human wait cannot authorize another contact"
            return WorkDecision(
                kind="wait",
                wait=WorkWait(
                    key="human-choice",
                    reason="human_decision",
                    question="Choose the source before continuing.",
                    expires_at=now + timedelta(minutes=1),
                ),
            )

    model = HumanWait()
    checker = ToolRef(tool_id="artifact.head", version=1)
    probe = ConditionProbe(
        subject_id="report",
        check_key="source_current",
        checker=checker,
        sources=(ConditionSource(SourceInstanceId("not-yet-provided"), "report"),),
        evaluate=lambda items: ConditionReading("unknown", "source_unavailable", False),
    )
    host = CompanyWorkInstallation(
        connection_factory,
        tenant_id=tenant,
        model=model,
        workspaces={"company-files": (tmp_path, AccessLabel(tenant_id=tenant))},
        authority=lambda actor, command: None,
        references=NativeSlotResolver(candidates=lambda p: (), current=lambda p, r: False),
        reference_authorized=lambda actor, ref: False,
        authorize_binding=lambda actor, binding: False,
        can_manage=lambda actor, tenant_id: actor.tenant_id == tenant_id,
        probes=(probe,),
        clock=clock,
    )
    compose_runtime(connection_factory, model, clock=clock, company_work_installation=host)
    host.work.authorize = lambda actor, request: actor == p
    request = WorkRequest(
        command_id="await-source-choice",
        planning_required=False,
        outcome="Maintain a sourced report after the requester supplies a source",
        checks=(
            CompletionCheck(
                key="source_current",
                description="Requires an independently current source",
                tool=checker,
                depends_on_resource_ids=frozenset({"report"}),
                pointer="/complete",
                equals_json="true",
            ),
        ),
        tools=(checker,),
        max_model_calls=4,
        max_tool_calls=0,
        deadline=now + timedelta(hours=1),
        maintenance=MaintainedCondition(
            subject_ids=("report",),
            fresh_for_seconds=3600,
            ends_at=now + timedelta(hours=1),
            max_repairs=2,
        ),
    )
    host.work.submit(p, request)
    worker = host.worker(principal=lambda tenant_id, actor_id: p)
    worker.run_once()
    paused = host.work.read(p, request.command_id)
    assert paused.status == "waiting" and paused.outcome.condition == "unknown"
    assert paused.wait.reason == "human_decision" and paused.model_calls == model.contacts == 1
    clock._instant = now + timedelta(minutes=2)
    assert worker.run_once() == ()
    expired = host.work.read(p, request.command_id)
    assert expired.status == "needs_attention" and expired.wait == paused.wait
    assert expired.model_calls == model.contacts == 1 and expired.tool_calls == 0
    assert worker.run_once() == ()
