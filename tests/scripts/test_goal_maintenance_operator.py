"""Operator ordering and stop conditions; inference and database access are forbidden."""

import json
import subprocess
from datetime import timedelta
from types import SimpleNamespace

import pytest

from fyralis.app.goal_feedback_maintenance import GoalFeedbackMaintenanceResult
from fyralis.app.goal_gap_worker import GoalGapWorkerResult
from fyralis.providers.conversation_usage import ConversationAllowanceExceeded
from fyralis.semantic_loop import SemanticExecutionConfig
from scripts import run_current


@pytest.mark.parametrize("next_failed", [0, 1])
def test_learning_poll_prepares_goals_before_research_and_stops_on_next_failure(
    monkeypatch, tmp_path, next_failed
):
    order = []
    configured = []

    def maintain(*args, **kwargs):
        order.append("goals")
        return GoalGapWorkerResult(next_processed=1, next_failed=next_failed)

    def learn(*args, **kwargs):
        order.append("research")
        return {"status": "not_due"}

    def compose(connect, provider, **kwargs):
        configured.append(kwargs)
        return SimpleNamespace(
            normal_write_capabilities=frozenset(),
            workflow_lease_duration=timedelta(seconds=30),
            config=SemanticExecutionConfig(),
            goal_gap_worker=SimpleNamespace(run_once=maintain),
            learning_worker=SimpleNamespace(run_once=learn),
        )

    monkeypatch.setenv("FYRALIS_DATABASE_URL", "postgresql:///must-not-connect")
    monkeypatch.setattr(run_current, "compose_runtime", compose)
    monkeypatch.setattr(
        run_current, "CodexCliProvider", lambda config, **kwargs: SimpleNamespace(config=config)
    )
    receipt = tmp_path / "receipts"
    result = run_current.main(
        [
            "learn",
            "--tenant",
            "company",
            "--principal",
            "founder",
            "--gap-owner-object-id",
            "owner",
            "--next-owner-object-id",
            "owner",
            "--authorize-live",
            "--receipts",
            str(receipt),
        ]
    )
    assert result == next_failed
    assert order == (["goals"] if next_failed else ["goals", "research"])
    assert configured[0]["goal_gap_worker_authorizer"] is not None
    assert configured[0]["goal_next_authorizer"] is not None
    assert configured[0]["goal_review_model"] is None
    poll = json.loads((receipt / "poll-0001.json").read_text())
    assert poll["goal_maintenance"]["next_failed"] == next_failed
    assert poll["status"] == ("needs_attention" if next_failed else "not_due")


@pytest.mark.parametrize("action", ["learn", "refresh-gaps"])
def test_unscoped_automatic_next_rejected_before_transport_or_receipt(
    monkeypatch, tmp_path, action
):
    def forbidden(*args, **kwargs):
        raise AssertionError("No provider or runtime may be constructed")

    monkeypatch.setattr(run_current, "CodexCliProvider", forbidden)
    monkeypatch.setattr(run_current, "compose_runtime", forbidden)
    receipt = tmp_path / "receipts"
    with pytest.raises(SystemExit, match="2"):
        run_current.main(
            [
                action,
                "--gap-owner-object-id",
                "one",
                "--next-owner-object-id",
                "other",
                "--receipts",
                str(receipt),
            ]
        )
    assert not receipt.exists()


def operator(monkeypatch, tmp_path, *, feedback=(), outcome_failed=0):
    """Fake only component boundaries; run the actual argument, poll and receipt code."""
    order, configuration, feedback_context = [], [], []
    results = iter(feedback)

    def maintain(principal, **kwargs):
        order.append(("goals", principal, kwargs))
        return GoalGapWorkerResult(
            outcome_processed=1 if kwargs["maintain_outcomes"] else 0, outcome_failed=outcome_failed
        )

    def learn(principal, **kwargs):
        order.append(("research", principal, kwargs))
        return {"status": "not_due"}

    def compose(connect, provider, **kwargs):
        configuration.append(kwargs)
        return SimpleNamespace(
            normal_write_capabilities=frozenset(),
            workflow_lease_duration=timedelta(seconds=30),
            config=SemanticExecutionConfig(),
            goal_gap_worker=SimpleNamespace(run_once=maintain),
            learning_worker=SimpleNamespace(run_once=learn),
        )

    class Feedback:
        def __init__(self, app, runner, **kwargs):
            feedback_context.append((app, runner, kwargs))

        def run_once(self, principal, **kwargs):
            order.append(("feedback", principal, kwargs))
            return next(results)

    monkeypatch.setenv("FYRALIS_DATABASE_URL", "postgresql:///must-not-connect")
    monkeypatch.setattr(run_current, "compose_runtime", compose)
    monkeypatch.setattr(
        run_current, "CodexCliProvider", lambda config, **kwargs: SimpleNamespace(config=config)
    )
    monkeypatch.setattr(run_current, "SharedIdentityBatchRunner", lambda *args: args)
    monkeypatch.setattr(run_current, "GoalFeedbackMaintenance", Feedback)
    monkeypatch.setattr(run_current.time, "sleep", lambda seconds: order.append(("sleep", seconds)))
    args = [
        "--tenant",
        "company",
        "--principal",
        "founder",
        "--gap-owner-object-id",
        "owner",
        "--goal-id",
        "selected",
        "--authorize-live",
        "--receipts",
        str(tmp_path / "receipts"),
    ]
    return args, order, configuration, feedback_context


@pytest.mark.parametrize("action", ["refresh-gaps", "learn"])
def test_feedback_processing_default_denied_and_outcomes_explicit(monkeypatch, tmp_path, action):
    args, order, _, context = operator(monkeypatch, tmp_path)
    assert run_current.main([action, *args]) == 0
    assert not context
    assert [item[0] for item in order] == (
        ["goals", "research"] if action == "learn" else ["goals"]
    )
    assert order[0][2]["maintain_outcomes"] is False
    config = json.loads((tmp_path / "receipts" / "configuration.json").read_text())
    assert config["goal_feedback_processing"] is False
    assert config["goal_outcome_maintenance"] is False


@pytest.mark.parametrize("action", ["refresh-gaps", "learn"])
def test_feedback_finishes_before_assessment_outcomes_next_and_research(
    monkeypatch, tmp_path, action
):
    args, order, _, context = operator(
        monkeypatch,
        tmp_path,
        feedback=(
            GoalFeedbackMaintenanceResult(
                status="completed", processed=1, evidence_ids=("source",)
            ),
        ),
    )
    assert (
        run_current.main(
            [action, *args, "--process-feedback", "--outcome-owner-object-id", "owner"]
        )
        == 0
    )
    assert [item[0] for item in order] == (
        ["feedback", "goals", "research"] if action == "learn" else ["feedback", "goals"]
    )
    assert all(item[1] == order[0][1] for item in order)
    assert order[0][2] == {"limit": 1, "goal_ids": ("selected",)}
    assert order[1][2]["maintain_outcomes"] is True
    assert context[0][0] is context[0][1][0]  # Same runtime/database scope and provider runner.
    record = "poll-0001.json" if action == "learn" else "result.json"
    saved = json.loads((tmp_path / "receipts" / record).read_text())
    assert saved["goal_feedback"]["evidence_ids"] == ["source"]


@pytest.mark.parametrize("action", ["refresh-gaps", "learn"])
@pytest.mark.parametrize(
    "status,exit_code", [("failed", 1), ("needs_attention", 1), ("pending", 0)]
)
def test_pending_failed_or_paused_feedback_prevents_later_stages(
    monkeypatch, tmp_path, action, status, exit_code
):
    args, order, _, _ = operator(
        monkeypatch,
        tmp_path,
        feedback=(GoalFeedbackMaintenanceResult(status=status, pending=True),),
    )
    assert run_current.main([action, *args, "--process-feedback"]) == exit_code
    assert [item[0] for item in order] == ["feedback"]


@pytest.mark.parametrize("action", ["refresh-gaps", "learn"])
@pytest.mark.parametrize("pending_stage", ("intake", "scheduling"))
def test_watch_discovers_later_feedback_and_preserves_per_poll_bound(
    monkeypatch,
    tmp_path,
    action,
    pending_stage,
):
    args, order, _, _ = operator(
        monkeypatch,
        tmp_path,
        feedback=(
            GoalFeedbackMaintenanceResult(status="idle"),
            GoalFeedbackMaintenanceResult(
                status="pending",
                processed=int(pending_stage == "intake"),
                refreshes_requested=int(pending_stage == "scheduling"),
                pending=True,
            ),
            GoalFeedbackMaintenanceResult(status="completed", processed=1),
            GoalFeedbackMaintenanceResult(status="needs_attention", pending=True),
        ),
    )
    assert run_current.main([action, *args, "--process-feedback", "--watch"]) == 1
    kinds = [item[0] for item in order]
    expected = ["feedback", "goals"] + (["research"] if action == "learn" else [])
    expected += ["sleep", "feedback", "sleep", "feedback", "goals"]
    expected += (["research"] if action == "learn" else []) + ["sleep", "feedback"]
    assert kinds == expected
    assert all(item[2]["limit"] == 1 for item in order if item[0] == "feedback")
    assert all((tmp_path / "receipts" / f"poll-{i:04d}.json").exists() for i in range(1, 5))


@pytest.mark.parametrize("action", ["refresh-gaps", "learn"])
def test_outcome_failure_stops_maintenance_before_research(monkeypatch, tmp_path, action):
    args, order, _, _ = operator(monkeypatch, tmp_path, outcome_failed=1)
    assert run_current.main([action, *args, "--outcome-owner-object-id", "owner"]) == 1
    assert [item[0] for item in order] == ["goals"]
    assert order[0][2]["maintain_outcomes"] is True


@pytest.mark.parametrize(
    "extra",
    [
        ["refresh-gaps", "--gap-owner-object-id", "one", "--outcome-owner-object-id", "other"],
        ["learn", "--gap-owner-object-id", "one", "--outcome-owner-object-id", "other"],
        ["inspect", "--process-feedback"],
        ["learn", "--process-feedback"],
        [
            "refresh-gaps",
            "--gap-owner-object-id",
            "owner",
            "--process-feedback",
            "--max-gap-refreshes",
            "0",
        ],
    ],
)
def test_feedback_and_outcome_authority_rejected_before_construction(monkeypatch, tmp_path, extra):
    def forbidden(*args, **kwargs):
        raise AssertionError("No runtime/provider or canonical writes permitted")

    monkeypatch.setattr(run_current, "compose_runtime", forbidden)
    monkeypatch.setattr(run_current, "CodexCliProvider", forbidden)
    receipt = tmp_path / "receipts"
    with pytest.raises(SystemExit, match="2"):
        run_current.main([*extra, "--receipts", str(receipt)])
    assert not receipt.exists()


def test_feedback_and_assessment_share_one_dispatch_budget(monkeypatch, tmp_path):
    """The second stage cannot obtain a new allowance after feedback spends the first call."""
    transports, providers = [], []
    schema, response = tmp_path / "schema.json", tmp_path / "response.json"
    schema.write_text("{}")
    command = (
        "controlled-provider",
        "--output-schema",
        str(schema),
        "--output-last-message",
        str(response),
    )

    def transport(*args, **kwargs):
        transports.append(args[1])
        response.write_text("{}")
        return subprocess.CompletedProcess(args[0], 0, "", "")

    class Provider:
        def __init__(self, config, *, runner, **kwargs):
            self.config, self.runner = config, runner
            providers.append(self)

        def invoke(self, prompt):
            self.runner(command, prompt, tmp_path, 10)

    def compose(connect, provider, **kwargs):
        def maintain(*args, **kwargs):
            with pytest.raises(ConversationAllowanceExceeded):
                provider.invoke("assessment needs a second physical call")
            return GoalGapWorkerResult(failed=1)

        return SimpleNamespace(
            normal_write_capabilities=frozenset(),
            workflow_lease_duration=timedelta(seconds=30),
            config=SemanticExecutionConfig(),
            goal_gap_worker=SimpleNamespace(run_once=maintain),
        )

    class Feedback:
        def __init__(self, app, runner, **kwargs):
            self.provider = runner[1]

        def run_once(self, *args, **kwargs):
            self.provider.invoke("feedback uses the authorized first physical call")
            return GoalFeedbackMaintenanceResult(status="completed", processed=1)

    monkeypatch.setenv("FYRALIS_DATABASE_URL", "postgresql:///must-not-connect")
    monkeypatch.setattr(run_current, "compose_runtime", compose)
    monkeypatch.setattr(run_current, "CodexCliProvider", Provider)
    monkeypatch.setattr(run_current, "SharedIdentityBatchRunner", lambda *args: args)
    monkeypatch.setattr(run_current, "GoalFeedbackMaintenance", Feedback)
    monkeypatch.setattr(run_current, "_run_process", transport)
    receipt = tmp_path / "receipts"
    assert (
        run_current.main(
            [
                "refresh-gaps",
                "--tenant",
                "company",
                "--principal",
                "founder",
                "--gap-owner-object-id",
                "owner",
                "--process-feedback",
                "--max-calls",
                "1",
                "--authorize-live",
                "--receipts",
                str(receipt),
            ]
        )
        == 1
    )
    assert len(providers) == len(transports) == 1
    assert json.loads((receipt / "usage.json").read_text())["physical_calls"] == 1
    assert (receipt / "call-0001-request.json").exists()
    assert not (receipt / "call-0002-request.json").exists()


@pytest.mark.parametrize("status,code", [("running", 0), ("completed", 0), ("budget_paused", 1)])
def test_explicit_learning_recovery_keeps_cycle_bound_and_reports_progress(
    monkeypatch, tmp_path, status, code
):
    args, _, _, _ = operator(monkeypatch, tmp_path)
    compose = run_current.compose_runtime
    calls = []

    def recovery(principal, job_id, **kwargs):
        calls.append((job_id, kwargs))
        return {"status": status}

    def runtime(*args, **kwargs):
        app = compose(*args, **kwargs)
        app.learning_worker.resume_failed = recovery
        return app

    monkeypatch.setattr(run_current, "compose_runtime", runtime)
    # resume-learning does not accept maintenance Goal filters.
    args = args[:]
    index = args.index("--goal-id")
    del args[index : index + 2]
    assert run_current.main(["resume-learning", *args, "--job-id", "owned-job"]) == code
    assert calls == [("owned-job", {"max_passes": 1})]
