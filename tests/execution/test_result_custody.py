"""Saved verifier output retains native custody and separately checks current use."""

import hashlib
import json
from dataclasses import replace
from datetime import timedelta

import pytest

from fyralis.app import ReviewEvidenceObserver, ReviewSource
from fyralis.app.review_verification import ReviewVerifier
from fyralis.execution import (
    CompletionCheck,
    MaintainedOutcome,
    PostgresWorkStore,
    ReviewObservation,
    WorkDecision,
    WorkPlan,
    WorkPlanStep,
    WorkRequest,
    WorkRunner,
    WorkService,
)
from fyralis.foundation import AccessLabel, FrozenClock, SourceInstanceId
from fyralis.tools import ToolConnection, ToolDispatcher, ToolGrant, ToolInvocation
from tests.execution.test_review_verification import review_case as review_case
from tests.execution.test_runner import Script
from tests.retrieval.conftest import commit_evidence
from tests.tools.test_dispatch import NOW, P


def decision_plan(version=1):
    return WorkDecision(
        kind="plan",
        plan=WorkPlan(
            version=version,
            reason="Verify current original sources before relying on acceptance",
            steps=(WorkPlanStep(key="verify", action="Verify current finding, test and packet"),),
            completion_keys=("accepted",),
        ),
    )


def host(connect, review_case):
    ledger, case, publish, helpers, current = review_case
    verifier = ReviewVerifier(ledger, {case.case_id: case})
    label = AccessLabel(tenant_id=P.tenant_id, required_compartments=P.compartments)
    bindings = (
        verifier.binding("evidence", {case.case_id: label}),
        verifier.source_binding("evidence", {case.case_id: label}),
    )
    state = {"source_calls": 0}
    source_invoke = bindings[1].invoke

    def counted(context, arguments):
        state["source_calls"] += 1
        return source_invoke(context, arguments)

    bindings = (bindings[0], replace(bindings[1], invoke=counted))
    connection = ToolConnection(
        connection_id="evidence",
        tenant_id=P.tenant_id,
        provider="native",
        actor_id="reader",
        generation=1,
    )
    grants = {
        binding.ref: ToolGrant(
            grant_id="custody:" + binding.ref.tool_id,
            issuer_id="host",
            tenant_id=P.tenant_id,
            principal_id=P.principal_id,
            tool=binding.ref,
            connection_id="evidence",
            connection_generation=1,
            effect="read",
            resource_ids=frozenset({case.case_id}),
            valid_until=NOW + timedelta(hours=2),
        )
        for binding in bindings
    }
    dispatcher = ToolDispatcher(
        connections=lambda _: connection,
        grants=lambda p, tool: grants.get(tool),
        clock=FrozenClock(NOW),
    )
    for binding in bindings:
        dispatcher.register(binding)
    model = Script([])
    svc = WorkService(
        PostgresWorkStore(connect),
        WorkRunner(dispatcher, model, clock=FrozenClock(NOW)),
        authorize=lambda p, r: p == P,
    )
    observer = ReviewEvidenceObserver(ledger, svc)
    svc.authorize_input = observer.authorize_input
    svc.input_is_current = observer.input_is_current
    req = WorkRequest(
        command_id="native-output-custody",
        outcome="Maintain acceptance of the installed current review packet",
        resource_ids=frozenset({case.case_id}),
        checks=(
            CompletionCheck(
                key="accepted",
                description="Actual current reviewer acceptance",
                tool=bindings[0].ref,
                resource_ids=frozenset({case.case_id}),
                depends_on_resource_ids=frozenset({case.case_id}),
                pointer="/acceptance",
                equals_json='"satisfied"',
            ),
        ),
        tools=tuple(binding.ref for binding in bindings),
        max_model_calls=12,
        max_tool_calls=6,
        deadline=NOW + timedelta(hours=1),
        maintenance=MaintainedOutcome(
            release="custody-gate",
            finding_ids=(case.case_id,),
            desired="review_accepted",
            fresh_for_seconds=1800,
            ends_at=NOW + timedelta(hours=1),
            max_repairs=6,
        ),
    )
    svc.submit(P, req)
    observation_source = SourceInstanceId("native-result-custody-condition")
    source = ReviewSource(
        case.case_id,
        observation_source,
        case.case_id,
        lambda ev: ReviewObservation.model_validate_json(ev.candidate.content),
    )
    count = 0

    def observe():
        nonlocal count
        count += 1
        verification = verifier.verify(P, case.case_id)
        value = ReviewObservation(
            finding_id=case.case_id,
            cursor=count,
            observed_at=NOW,
            complete=True,
            repository=verification.repository,
            fix_revision=verification.fix_revision,
            executed_revision=verification.executed_revision,
            test_artifact_id=verification.test_artifact_id,
            accepted_revision=verification.accepted_revision,
            acceptance_source_id=verification.acceptance_source_id,
            readiness_status=verification.readiness,
            acceptance_status=verification.acceptance,
            verification_digest=hashlib.sha256(verification.model_dump_json().encode()).hexdigest(),
        )
        from fyralis.evidence import RevisionCapability

        commit_evidence(
            ledger,
            P.tenant_id,
            source=str(observation_source),
            item=case.case_id,
            content=value.model_dump_json(),
            revision=str(count),
            order=count,
            capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
            compartments=P.compartments,
        )
        return observer.poll(P, req.command_id, (source,))

    observe()

    def invocation(command="verify", *, role=None):
        arguments = {"resource_id": case.case_id}
        if role is not None:
            arguments["role"] = role
        return ToolInvocation(
            command_id=command,
            tool=bindings[0 if role is None else 1].ref,
            arguments_json=json.dumps(arguments),
        )

    def run(decisions):
        svc.runner.model = Script(decisions)
        result = None
        for _ in decisions:
            result = svc.tick(P, req.command_id)
        return result

    return svc, ledger, publish, helpers, current, observe, invocation, run, state


@pytest.mark.parametrize("role", ["finding", "packet"])
def test_selective_original_withdrawal_hides_saved_verifier_until_restored(
    connection_factory, review_case, monkeypatch, role
):
    svc, ledger, _, _, current, _, invocation, run, _ = host(connection_factory, review_case)
    saved = run(
        [decision_plan(), WorkDecision(kind="invoke", step_key="verify", invocation=invocation())]
    )
    hidden_id = current[role].evidence_id
    native_get = ledger.get
    monkeypatch.setattr(
        ledger,
        "get",
        lambda tenant, evidence_id, principal: (
            None if evidence_id == hidden_id else native_get(tenant, evidence_id, principal)
        ),
    )
    with pytest.raises(PermissionError, match="native source custody"):
        svc.read(P, saved.request.command_id)
    # Durable history remains present, while authorized reads cannot expose it.
    assert svc.store.read(P, saved.request.command_id).results == saved.results
    monkeypatch.setattr(ledger, "get", native_get)
    assert svc.read(P, saved.request.command_id) == saved
    completed = run([WorkDecision(kind="complete", evidence_commands=("verify",))])
    assert completed.status == "waiting" and completed.outcome.condition == "ready"
    assert completed.model_calls == 3 and completed.request == saved.request


@pytest.mark.parametrize("role", ["finding", "packet"])
def test_single_source_output_callback_protects_its_original_after_saved_read(
    connection_factory, review_case, monkeypatch, role
):
    svc, ledger, _, _, current, _, invocation, run, _ = host(connection_factory, review_case)
    saved = run(
        [
            decision_plan(),
            WorkDecision(
                kind="invoke", step_key="verify", invocation=invocation("read-source", role=role)
            ),
        ]
    )
    native_get = ledger.get
    hidden = current[role].evidence_id
    monkeypatch.setattr(ledger, "get", lambda t, e, p: None if e == hidden else native_get(t, e, p))
    with pytest.raises(PermissionError):
        svc.read(P, saved.request.command_id)
    monkeypatch.setattr(ledger, "get", native_get)
    assert svc.read(P, saved.request.command_id) == saved


@pytest.mark.parametrize("boundary", ["before_model", "during_complete", "before_dispatch"])
def test_changed_original_blocks_current_use_then_native_refresh_replans_and_completes(
    connection_factory, review_case, boundary
):
    svc, _, publish, helpers, _, observe, invocation, run, state = host(
        connection_factory, review_case
    )
    saved = run(
        [decision_plan(), WorkDecision(kind="invoke", step_key="verify", invocation=invocation())]
    )
    old_command = saved.results[-1].command_id
    original_request = saved.request

    def advance():
        publish("finding", helpers["finding"]("R4"))

    if boundary == "before_model":
        advance()
        svc.runner.model = Script([WorkDecision(kind="complete", evidence_commands=("verify",))])
        blocked = svc.tick(P, saved.request.command_id)
        # A moved source head is refreshable. Normal tick invalidates the saved proof
        # before reasoning and refuses completion until a new plan and proof exist.
        assert blocked.model_calls == 3 and len(svc.runner.model.contexts) == 1
        assert blocked.status != "completed" and blocked.plan_needs_revision
        assert old_command in blocked.invalidated_commands
        context = svc.runner.model.contexts[0]
        assert old_command in context.frame.invalidated_commands
        assert context.frame.plan_needs_revision
        assert blocked.tool_calls == saved.tool_calls
        assert blocked.request == original_request
        assert blocked.plan_history == saved.plan_history
        assert "Persist a current small plan" in blocked.messages[-1]
    else:

        class AdvancingModel:
            def next(self, context):
                advance()
                if boundary == "during_complete":
                    return WorkDecision(kind="complete", evidence_commands=("verify",))
                return WorkDecision(
                    kind="invoke",
                    step_key="verify",
                    invocation=invocation("stale-read", role="finding"),
                )

        svc.runner.model = AdvancingModel()
        blocked = svc.tick(P, saved.request.command_id)
        assert blocked.model_calls == 3 and blocked.status != "completed"
        if boundary == "during_complete":
            assert (
                blocked.plan_needs_revision and "changed during reasoning" in blocked.messages[-1]
            )
        else:
            assert blocked.results[-1].feedback.code == "work_stopped"
            assert state["source_calls"] == 0
    # A source-head change does not revoke historical authorized custody.
    assert old_command in {
        result.command_id for result in svc.read(P, saved.request.command_id).results
    }
    stale = observe()
    assert old_command in stale.invalidated_commands and stale.plan_needs_revision
    assert stale.outcome.condition == "needs_work"
    publish("test", helpers["test"]("R4"))
    publish("packet", helpers["packet"]("R4"))
    publish("review", helpers["review"]("R4"))
    refreshed = observe()
    assert refreshed.outcome.condition == "ready"
    completed = run(
        [
            decision_plan(2),
            WorkDecision(kind="invoke", step_key="verify", invocation=invocation("verified-r4")),
            WorkDecision(kind="complete", evidence_commands=("verified-r4",)),
        ]
    )
    assert completed.status == "waiting" and completed.outcome.condition == "ready"
    assert completed.request == original_request and len(completed.plan_history) == 2
    assert completed.model_calls == blocked.model_calls + 3
    assert old_command in completed.invalidated_commands


def test_saved_output_identity_and_schema_are_checked_before_native_reader(
    connection_factory, review_case
):
    svc, _, _, _, _, _, invocation, run, _ = host(connection_factory, review_case)
    saved = run(
        [decision_plan(), WorkDecision(kind="invoke", step_key="verify", invocation=invocation())]
    )
    result, command = saved.results[0], saved.invocations[0]
    for changes in ({"command_id": "unrelated"}, {"data_json": '{"invented":true}'}):
        with pytest.raises(PermissionError):
            svc.runner.dispatcher.reauthorize(P, command, result=result.model_copy(update=changes))
