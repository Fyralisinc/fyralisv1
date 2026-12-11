"""The same shared driver is used by native and separately authorized model trials."""

import json

import pytest

from scripts.goal_work_trial import TrialStopped, run_authorized_trial, run_trial
from tests.execution.test_goal_completion import goal_company as goal_company
from tests.support.goal_work_causal import UPDATE, install_causal_world


def test_verifier_dates_actual_cohort_execution_without_rewriting_old_readings(
    connection_factory, tmp_path, tenant, instant
):
    from datetime import timedelta
    from types import SimpleNamespace

    from fyralis.evidence import EvidenceLedger
    from tests.retrieval.conftest import commit_evidence, principal
    from tests.support.goal_work_causal import CausalWorld, Reading

    ledger, p = EvidenceLedger(connection_factory), principal(tenant)
    policy = commit_evidence(
        ledger,
        tenant,
        source="synthetic-policy",
        item="approved",
        content="Approved queue blue; fixed O001-O100 cohort; retain false handover.",
    )
    path = tmp_path / "world.json"
    path.write_text(json.dumps(dict(enterprise_queue="legacy", handover_ready=False, commands={})))
    clock = SimpleNamespace(now=lambda: instant)
    world = CausalWorld(path, SimpleNamespace(evidence=ledger), p, policy.evidence_id)
    world.clock = clock
    first = world.reading()
    assert getattr(first, "cohort_measured_at", None) == instant
    original = world.publish(clock)
    clock.now = lambda: instant + timedelta(minutes=1)
    second = world.reading()
    assert second.cohort_measured_at == instant + timedelta(minutes=1)
    assert second.failed == first.failed == 18 and second.total == first.total == 100
    assert world.publish(clock) == original  # State replay is not a new tool execution.
    historical = first.model_dump(mode="json")
    historical.pop("cohort_measured_at")
    old = Reading.model_validate_json(json.dumps(historical))
    assert old.cohort_measured_at is None and old.model_dump(mode="json") == historical


@pytest.mark.parametrize("incident", [False, True])
def test_onboarding_verifier_and_published_original_measure_one_state(
    connection_factory, tmp_path, tenant, instant, monkeypatch, incident
):
    from hashlib import sha256
    from pathlib import Path
    from types import SimpleNamespace

    from fyralis.evidence import EvidenceLedger
    from tests.retrieval.conftest import commit_evidence, principal
    from tests.support.goal_work_causal import CausalWorld
    from tests.support.goal_work_incident import IncidentWorld

    ledger = EvidenceLedger(connection_factory)
    policy = commit_evidence(ledger, tenant, source="policy", item="route", content="Use blue.")
    path = tmp_path / "world.json"
    world_type = IncidentWorld if incident else CausalWorld
    world = world_type(
        path, SimpleNamespace(evidence=ledger), principal(tenant), policy.evidence_id
    )
    if incident:
        world.paired_healthy = True
    clock = SimpleNamespace(now=lambda: instant)

    def state(queue, commands):
        return json.dumps(
            {
                "enterprise_queue": queue,
                "handover_ready": True,
                "commands": commands,
            }
        ).encode()

    path.write_bytes(state("legacy", {}))
    assert "failed=18; total=100" in world.publish(clock).candidate.content
    command = {"one-command": {"work_id": "same-assignment"}}
    wrong, correct = state("wrong", command), state("blue", command)
    path.write_bytes(wrong)
    assert "failed=18; total=100" in world.publish(clock).candidate.content

    # The configuration changes while the publisher obtains its state fingerprint.
    read_bytes = Path.read_bytes

    def concurrent_read(file):
        if file == path:
            path.write_bytes(correct)
        return read_bytes(file)

    with monkeypatch.context() as patch:
        patch.setattr(Path, "read_bytes", concurrent_read)
        observed = world.publish(clock).candidate.content
    for data, failures in ((wrong, 18), (correct, 0)):
        if sha256(data).hexdigest() in observed:
            assert f"failed={failures}; total=100" in observed
            break
    else:
        pytest.fail("Original does not identify either configuration")
    assert "failed=0; total=100" in world.publish(clock).candidate.content

    # A policy lookup may also overlap a new configuration while VERIFY runs.
    path.write_bytes(wrong)
    get = ledger.get

    def concurrent_get(*args, **kwargs):
        path.write_bytes(correct)
        return get(*args, **kwargs)

    monkeypatch.setattr(ledger, "get", concurrent_get)
    reading = world.reading()
    assert (reading.enterprise_queue, reading.failed, reading.total) in {
        ("wrong", 18, 100),
        ("blue", 0, 100),
    }


def test_conditional_rejection_read_reassessment_then_exact_action_completes(
    connection_factory, tmp_path, tenant, instant
):
    """Captured failure shape through native boundaries; scripted, not model qualification."""
    from fyralis.foundation import HandleKind
    from fyralis.providers.workflow_authoring import WorkflowAuthoringProposal
    from fyralis.retrieval import make_run_handle
    from fyralis.semantic_loop import GoalNextAnswer, GoalNextQuestion
    from tests.support.goal_work_causal import READ
    from tests.support.goal_work_incident import NativeController, install

    class CorrectingController(NativeController):
        def __init__(self):
            super().__init__()
            self.selected = []
            self.rejected = []

        def deliberate(self, request):
            result = super().deliberate(request)
            if request.goal_next_context is None:
                return result
            answer = result.calls[0]
            selected = answer.goal_next
            if self.next_count == 2:
                selected = selected.model_copy(
                    update={
                        "recommendation": selected.recommendation.model_copy(
                            update={
                                "constraints": "Read current configuration; write copper only if needed; "
                                "skip an already completed correction. Bob must approve each exact write.",
                            }
                        ),
                    }
                )
            elif self.next_count == 3:
                assert (
                    "no conditional dispatch guard" in request.goal_next_context.correction_feedback
                )
                selected = GoalNextAnswer(
                    status="ready",
                    recommendation=GoalNextQuestion(
                        purpose="factual",
                        question="What are the current onboarding configuration and cohort results?",
                        rationale="Reconcile the current state before selecting an exact correction.",
                        materiality="Current state determines whether a correction is still needed.",
                        resolution_need="Read current policy, configuration and all 100 results.",
                        focus_objects=(
                            make_run_handle(
                                self.tenant_id,
                                request.context.snapshot,
                                HandleKind.OBJECT,
                                str(self.owner_id),
                            ),
                        ),
                        basis_evidence=selected.recommendation.basis_evidence,
                        novelty_reason="Bounded reconciliation after unsupported conditional Work.",
                    ),
                )
            elif self.next_count == 4:
                assert self.selected[-1].type == "question"
                assert any(
                    r.tool == READ and r.status == "completed"
                    for r in self.decisions[-1].frame.results
                )
                # New cycle must issue an exact correction, not carry forward the rejected
                # model-invented conditional. Required Bob approval remains native.
                assert "only if" not in selected.recommendation.constraints
            self.selected.append(selected.recommendation)
            return result.model_copy(
                update={
                    "calls": (answer.model_copy(update={"goal_next": selected}),),
                }
            )

        def propose(self, request):
            if "skip an already completed correction" in getattr(
                request.next_context, "constraints", ""
            ):
                self.rejected.append(request)
                return WorkflowAuthoringProposal(
                    kind="unsupported",
                    explanation="The workflow has no conditional dispatch guard. "
                    "First reconcile read-only, then propose the exact remaining write.",
                )
            return super().propose(request)

    model = CorrectingController()
    env = install(
        connection_factory,
        tmp_path,
        tenant,
        instant,
        semantic_model=model,
        work_model=model,
        proposer=model,
    )
    result = run_trial(env, tmp_path / "trial", write_tool=UPDATE)
    assert result["metrics"] == [18, 18, 0]  # The driver measures after writes, not reads.
    assert result["approvals"] == 2 and result["cold_read"]
    assert env[0].goal_gaps.read_goal(env[2], env[3].goal_id).close_reason == "achieved"
    assert env[6].measure() == (0, 100) and not env[6].config()["handover_ready"]
    assert [s.type for s in model.selected] == ["action", "action", "question", "action"]
    assert len(model.rejected) == 1
    assert [e["arguments"]["enterprise_queue"] for e in env[6].effects()] == ["blue", "copper"]


@pytest.mark.parametrize("incident", [False, True])
def test_synthetic_measurement_replays_with_advancing_clock_and_current_access(
    connection_factory, tmp_path, tenant, instant, incident
):
    from datetime import timedelta
    from types import SimpleNamespace

    from fyralis.evidence import EvidenceLedger
    from tests.retrieval.conftest import principal
    from tests.support.goal_work_causal import CausalWorld
    from tests.support.goal_work_incident import IncidentWorld

    ledger = EvidenceLedger(connection_factory)
    runtime, p = SimpleNamespace(evidence=ledger), principal(tenant)
    path = tmp_path / "world.json"
    path.write_text(json.dumps(dict(enterprise_queue="black", handover_ready=False, commands={})))
    world_type = IncidentWorld if incident else CausalWorld
    world = world_type(path, runtime, p, None)
    clock = SimpleNamespace(now=lambda: instant)
    first = world.publish(clock)
    clock.now = lambda: instant + timedelta(minutes=1)
    restored = world_type(path, runtime, p, None)
    assert restored.publish(clock) == first
    with connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['revoked'] "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (str(tenant), str(first.evidence_id)),
        )
    with pytest.raises(PermissionError):
        restored.publish(clock)
    with connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments='{}' "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (str(tenant), str(first.evidence_id)),
        )
    assert restored.publish(clock) == first
    path.write_text(json.dumps(dict(enterprise_queue="blue", handover_ready=False, commands={})))
    changed = restored.publish(clock)
    assert changed.evidence_id != first.evidence_id
    assert changed.candidate.content != first.candidate.content
    assert world_type(path, runtime, p, None).publish(clock) == changed
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT count(*) FROM evidence.items WHERE tenant_id=%s", (str(tenant),)
        ).fetchone() == (2,)


def test_synthetic_incident_lost_publication_ack_reuses_native_original(
    connection_factory, tmp_path, tenant, instant, monkeypatch
):
    from datetime import timedelta
    from types import SimpleNamespace

    from fyralis.evidence import EvidenceLedger
    from tests.retrieval.conftest import principal
    from tests.support.goal_work_incident import IncidentWorld

    ledger, p = EvidenceLedger(connection_factory), principal(tenant)
    runtime = SimpleNamespace(evidence=ledger)
    path = tmp_path / "world.json"
    path.write_text(
        json.dumps(
            dict(enterprise_queue="blue", handover_ready=False, commands={"work-one": "applied"})
        )
    )
    state = SimpleNamespace(phase="observe", work_id="work-one")
    host = SimpleNamespace(
        work=SimpleNamespace(
            read=lambda *args: SimpleNamespace(
                status="completed", results=(SimpleNamespace(tool=UPDATE, status="completed"),)
            )
        )
    )
    service = SimpleNamespace(read_pursuit=lambda *args: state)

    def restore():
        world = IncidentWorld(path, runtime, p, None)
        world.host, world.service = host, service
        world.initial = SimpleNamespace(pursuit_id="synthetic-pursuit")
        return world

    append, lost = ledger.append, []

    def lost_ack(candidate, command):
        result = append(candidate, command)
        if candidate.source_instance_id == "synthetic-onboarding-incident" and not lost:
            lost.append(result.evidence.evidence_id)
            raise RuntimeError("Lost committed incident acknowledgement")
        return result

    monkeypatch.setattr(ledger, "append", lost_ack)
    clock = SimpleNamespace(now=lambda: instant)
    with pytest.raises(RuntimeError, match="Lost committed"):
        restore().publish(clock)
    clock.now = lambda: instant + timedelta(minutes=1)
    resumed = restore()
    measurement = resumed.publish(clock)
    assert resumed.incident_id == lost[0]
    assert restore().publish(clock) == measurement
    state.phase = "execute"
    with pytest.raises(AssertionError):
        restore().publish(clock)
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT count(*) FROM evidence.items WHERE tenant_id=%s", (str(tenant),)
        ).fetchone() == (2,)


@pytest.mark.parametrize("read_only", [True, False])
def test_scripted_world_executes_only_its_compiled_steps(read_only):
    """Cheap fixture smoke before the complete native read/write journeys."""
    from types import SimpleNamespace

    from fyralis.execution.preparation_contracts import PursuitBoundStep
    from tests.support.goal_work_loop import APPLY, CHECK, WorldModel

    tools = (CHECK,) if read_only else (APPLY, CHECK)
    bindings = tuple(
        PursuitBoundStep(
            key="step-" + str(index),
            local_step_key="local-" + str(index),
            proposal_receipt_id="native-proposal",
            draft_digest="a" * 64,
            tools=(tool,),
        )
        for index, tool in enumerate(tools)
    )
    frame = SimpleNamespace(
        request=SimpleNamespace(
            step_bindings=bindings, outcome="Observe the current state.", command_id="work-smoke"
        ),
        plan_history=(),
        results=(),
        messages=(),
    )
    context = SimpleNamespace(frame=frame, pursuit_allowance=object())
    model = WorldModel()
    plan = model.next(context)
    assert plan.kind == "plan"
    assert tuple(step.key for step in plan.plan.steps) == tuple(b.key for b in bindings)
    frame.plan_history = (plan.plan,)
    invoked = []
    for tool in tools:
        decision = model.next(context)
        assert decision.kind == "invoke" and decision.invocation.tool == tool
        assert decision.step_key == bindings[len(invoked)].key
        invoked.append(tool)
        frame.results += (
            SimpleNamespace(
                status="completed", tool=tool, command_id=decision.invocation.command_id
            ),
        )
    complete = model.next(context)
    assert complete.kind == "complete" and complete.evidence_commands == ("check",)
    assert invoked == list(tools)


def test_shared_driver_preserves_approved_checkpoint_and_completes_same_native_goal(
    connection_factory, tmp_path, tenant, instant
):
    from fyralis.product.conversation import ProductConversation
    from fyralis.semantic_loop.types import MessageInterpretation
    from tests.execution.test_conversation_controls import Feedback, values

    def admit(runtime, host, principal, goal, service):
        request, answer = values(
            "Complete this goal.",
            MessageInterpretation(
                work_outcome="Finish the selected Goal",
                work_passage="Complete this goal.",
                work_kind="execute",
                complete_goal=True,
            ),
            principal=principal,
        )
        request = request.model_copy(
            update={
                "goal_id": goal.goal_id,
                "message_goal_version_id": goal.version_id,
            }
        )
        chat = ProductConversation(
            Feedback(),
            owners=frozenset(),
            goal_reader=lambda *a: None,
            work=host.work,
        )
        result = chat.apply(request, answer)
        assert "goal_pursuit" in result and "work" not in result
        state = service.read_pursuit(principal, result["goal_pursuit"]["pursuit_id"])
        assert state.phase == "assess" and state.work_id is None
        assert state.allowance.model_calls == state.allowance.tool_calls == 0
        return state

    env = install_causal_world(connection_factory, tmp_path, tenant, instant, admit=admit)
    runtime, _host, principal, goal, service, initial, world, _, _ = env
    root = tmp_path / "trial"
    closed = []
    with pytest.raises(TrialStopped, match="Intentional checkpoint"):
        run_trial(
            env,
            root,
            write_tool=UPDATE,
            close_egress=lambda: closed.append(True),
            stop_after_approval=True,
        )
    assert closed == [True]
    held = json.loads((root / "checkpoint.json").read_text())
    assert held["status"] == "held" and held["egress"] == "closed"
    assert held["pursuit_id"] == initial.pursuit_id and held["approvals"]
    assert world.config()["commands"] == {}
    work_id = held["pursuit"]["work_id"]
    allowance = service.read_pursuit(principal, initial.pursuit_id).allowance
    with pytest.raises(PermissionError, match="explicit continuation"):
        run_trial(env, root, write_tool=UPDATE, close_egress=lambda: closed.append(True))
    assert service.read_pursuit(principal, initial.pursuit_id).allowance == allowance
    assert closed == [True, True] and world.config()["commands"] == {}
    before_world = world.path.read_bytes()
    world.path.write_bytes(before_world + b" ")
    with pytest.raises(PermissionError, match="world changed"):
        run_trial(env, root, write_tool=UPDATE, resume_authorized=True)
    world.path.write_bytes(before_world)
    assert service.read_pursuit(principal, initial.pursuit_id).allowance == allowance
    # A new driver/worker reads the same durable native predecessor. No replan,
    # copied database, restored JSON frame or replenished allowance is involved.
    with pytest.raises(TrialStopped, match="Intentional checkpoint after independent"):
        run_trial(
            env,
            root,
            write_tool=UPDATE,
            resume_authorized=True,
            stop_after_measurement=True,
            close_egress=lambda: closed.append(True),
        )
    measured = json.loads((root / "checkpoint.json").read_text())
    assert measured["status"] == "held" and measured["metrics"] == [18, 18]
    assert len(world.config()["commands"]) == 1
    assert len(measured["measurements"]) == len(measured["delivered_measurements"]) == 1
    result = run_trial(
        env,
        root,
        write_tool=UPDATE,
        resume_authorized=True,
        close_egress=lambda: closed.append(True),
    )
    assert result["metrics"] == [18, 18, 0]
    assert result["approvals"] == 2 and result["cold_read"] is True
    assert work_id in result["already_resumed_work"]
    assert len(world.config()["commands"]) == 2
    assert runtime.goal_gaps.read_goal(principal, goal.goal_id).close_reason == "achieved"
    terminal = json.loads((root / "checkpoint.json").read_text())
    assert terminal["status"] == "achieved" and terminal["egress"] == "closed"
    assert len(terminal["measurements"]) == 2 and len(terminal["delivered_measurements"]) == 2
    before = world.path.read_bytes()
    before_allowance = service.read_pursuit(principal, initial.pursuit_id).allowance
    # Terminal reopening does not call the worker or repeat measurements/effects.
    again = run_trial(env, root, write_tool=UPDATE)
    assert again == result and world.path.read_bytes() == before
    assert service.read_pursuit(principal, initial.pursuit_id).allowance == before_allowance


@pytest.mark.parametrize("denied", ["proof", "authority"])
def test_paid_entry_blocks_before_native_worker_or_egress(tmp_path, monkeypatch, denied):
    checks, closes = [], []

    def proof(path):
        checks.append("proof")
        if denied == "proof":
            raise PermissionError("Missing current proof")

    def authorize():
        checks.append("authority")
        raise PermissionError("Closed allowance")

    monkeypatch.setattr("scripts.goal_work_trial.require_goal_loop_proof", proof)
    with pytest.raises(PermissionError):
        run_authorized_trial(
            None,
            tmp_path,
            proof=tmp_path / "proof.json",
            authorize_contact=authorize,
            write_tool=UPDATE,
            close_egress=lambda: closes.append(True),
        )
    assert checks == (["proof"] if denied == "proof" else ["proof", "authority"])
    assert closes == [True] and not (tmp_path / "checkpoint.json").exists()


def test_retirement_preserves_unfinished_or_unowned_checkpoint(tmp_path):
    from scripts.goal_work_trial import retire_checkpoint

    path = tmp_path / "checkpoint.json"
    value = {"status": "held", "database": {"name": "company", "oid": 1}}
    path.write_text(json.dumps(value))
    with pytest.raises(PermissionError, match="current working use"):
        retire_checkpoint(tmp_path, admin_dsn="must-not-connect")
    with pytest.raises(PermissionError, match=r"ownership|owned"):
        retire_checkpoint(tmp_path, admin_dsn="must-not-connect", explicitly_disposed=True)
    assert json.loads(path.read_text()) == value


@pytest.mark.parametrize("fault", [None, "oid", "clients", "drop"])
def test_retirement_rechecks_current_identity_consumers_and_final_catalog(
    tmp_path, monkeypatch, fault
):
    from types import SimpleNamespace

    from scripts.goal_work_trial import retire_checkpoint

    database = {"name": "fyralis_goal_owned_trial", "oid": 7}
    path = tmp_path / "checkpoint.json"
    value = {
        "status": "achieved",
        "cold_read": True,
        "database": database,
        "owned_database": {**database, "independent_empty_synthetic": True},
    }
    path.write_text(json.dumps(value))
    calls = []

    class Admin:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def execute(self, query, params=None):
            calls.append((str(query), params))
            if str(query).startswith("SELECT oid"):
                return SimpleNamespace(fetchone=lambda: (8 if fault == "oid" else 7,))
            if str(query).startswith("SELECT pid"):
                return SimpleNamespace(fetchall=lambda: [(22,)] if fault == "clients" else [])
            if str(query).startswith("SELECT 1"):
                return SimpleNamespace(fetchone=lambda: (1,) if fault == "drop" else None)
            return SimpleNamespace()

    monkeypatch.setattr("scripts.goal_work_trial.psycopg.connect", lambda *a, **k: Admin())
    if fault is None:
        retire_checkpoint(tmp_path, admin_dsn="owned")
        assert json.loads(path.read_text())["database_retired"] is True
    else:
        with pytest.raises((PermissionError, RuntimeError)):
            retire_checkpoint(tmp_path, admin_dsn="owned")
        assert json.loads(path.read_text()) == value
    assert len(calls) == {None: 4, "oid": 1, "clients": 2, "drop": 4}[fault]


def test_cold_read_round_trips_native_json_without_calls_or_effects(goal_company, tmp_path):
    from types import SimpleNamespace

    from scripts.goal_work_trial import _cold_read

    runtime, host, principal, goal, service, *_ = goal_company
    initial = service.start_pursuit(
        principal,
        "cold-trial",
        "Complete this goal.",
        goal.goal_id,
        goal.version_id,
    )
    path = tmp_path / "cold-world.json"
    path.write_text("{}")
    env = runtime, host, principal, goal, service, initial, SimpleNamespace(path=path), None, None
    assert _cold_read(env, tmp_path) is True
    assert service.read_pursuit(principal, initial.pursuit_id) == initial
    assert initial.allowance.model_calls == initial.allowance.tool_calls == 0
    assert path.read_text() == "{}" and not (tmp_path / ".cold-read.json").exists()
