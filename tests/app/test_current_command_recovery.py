"""Actual command composition: finite contact preflight and independent native Learning."""

import asyncio
import json
import subprocess
from dataclasses import replace
from pathlib import Path

import pytest

from fyralis.app.learning_worker import BackgroundLearningWorker
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock
from fyralis.objects import ObjectRegistry
from fyralis.providers.conversation_usage import ConversationAllowanceExceeded
from scripts import run_current
from tests.goals.test_goal_review_service import seed_pair
from tests.goals.test_goal_store import scenario as scenario
from tests.support.app_background_learning import _batches
from tests.support.app_shared_identity_batch import staged
from tests.support.native_mcp import client
from tests.support.semantic_loop_native_learning_pass import PassModel
from tests.support.semantic_loop_scientific_learning import _runtime


@pytest.mark.parametrize(
    "goals,calls,correction", [(True, 1, False), (True, 3, True), (False, 1, True)]
)
def test_infeasible_profile_refuses_before_contact_without_charging(
    connection_factory,
    postgres_database_url,
    tenant,
    tmp_path,
    monkeypatch,
    goals,
    calls,
    correction,
):
    _, ids, viewer = staged(connection_factory, tenant, ("Start Project Lantern.",))
    monkeypatch.setenv("FYRALIS_DATABASE_URL", postgres_database_url)
    monkeypatch.setattr(
        run_current, "_run_process", lambda *a, **k: pytest.fail("Provider forbidden")
    )
    receipts = tmp_path / "infeasible"
    with pytest.raises(ConversationAllowanceExceeded, match="requires at least"):
        run_current.main(
            [
                "assimilate",
                "--authorize-live",
                "--tenant",
                str(tenant),
                "--principal",
                str(viewer.principal_id),
                "--source",
                str(ids[0]),
                "--max-calls",
                str(calls),
                "--receipts",
                str(receipts),
                *(["--goals"] if goals else []),
                *(["--require-correction"] if correction else []),
            ]
        )
    assert json.loads((receipts / "usage.json").read_text())["physical_calls"] == 0
    assert not list(receipts.glob("call-*-request.json"))
    with connection_factory() as c:
        assert c.execute("SELECT count(*) FROM semantic_runs.goal_versions").fetchone() == (0,)
        assert c.execute("SELECT count(*) FROM objects.objects").fetchone() == (0,)


def test_failed_native_goal_review_does_not_block_cli_learning_claim_publication_and_restart(
    scenario, connection_factory, postgres_database_url, instant, tmp_path, monkeypatch
):
    first, _ = seed_pair(scenario)
    tenant = scenario[0]
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    registry = ObjectRegistry(connection_factory, ledger, clock=FrozenClock(instant))
    model = PassModel()
    loop, _, seed = _runtime(
        connection_factory, instant, ledger, registry, tenant, model, fallback_owner=True
    )
    viewer = seed.principal
    _batches(connection_factory, viewer, 1, 5)
    compose = run_current.compose_runtime

    def composed(connect, provider, **kwargs):
        # Same native workers/stores with an injected deterministic research model.
        kwargs["scientific_learning_model"] = model
        app = compose(connect, provider, **kwargs)
        worker = BackgroundLearningWorker(
            connect, loop, app.retrieval, goal_review=app.goal_reviews.run_once
        )
        assert app.goal_reasoning is None
        return replace(app, learning_worker=worker, scientific_learning_loop=loop)

    contacts = []

    def transport(command, prompt, workspace, timeout, **kwargs):
        contacts.append(prompt)
        packet = json.loads(prompt.splitlines()[-1])
        assert packet["contract"].startswith("learning-goal-review-")

        async def reject():
            async with client(command, kwargs["child_environment"]) as sdk:
                draft = {
                    "pairs": [
                        {
                            "pair": p["handle"],
                            "verdict": "unresolved",
                            "reason": "Preserve bounded scope uncertainty.",
                            "support": [],
                            "missing_evidence": "Compare current pursuit scopes.",
                        }
                        for p in packet["pairs"]
                    ],
                    "connections": [
                        {
                            "goal": packet["goals"][0]["handle"],
                            "objects": [],
                            "state_entries": [],
                            "relation": "context",
                            "reason": "This deliberately invalid test never publishes.",
                            "support": [
                                {
                                    "source": packet["sources"][0]["handle"],
                                    "quote": "Invented confirmation.",
                                }
                            ],
                        }
                    ],
                }
                rejected = (
                    await sdk.call_tool("submit_goal_review", {"result": draft})
                ).structured_content
                assert rejected["issues"][0]["path"] == "/connections/0/support/0/quote"

        asyncio.run(reject())
        Path(command[command.index("--output-last-message") + 1]).write_text('{"completed":true}')
        kwargs["diagnostic_sink"]({"cli_event": "turn.completed", "usage": {"input_tokens": 0}})
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setenv("FYRALIS_DATABASE_URL", postgres_database_url)
    monkeypatch.setattr(run_current, "compose_runtime", composed)
    monkeypatch.setattr(run_current, "_run_process", transport)
    args = [
        "learn",
        "--authorize-live",
        "--tenant",
        str(tenant),
        "--principal",
        str(viewer.principal_id),
        "--policy-version",
        str(viewer.policy_version),
        "--gap-owner-object-id",
        str(first.owner_object_id),
        "--review-goal-owner-object-id",
        str(first.owner_object_id),
        # Narrow QA to no due request; review still scans the authorized owner.
        "--goal-id",
        "no-due-qa",
        "--fallback-owner-object-id",
        str(seed.fallback_owner_object_id),
    ]
    for compartment in viewer.compartments:
        args += ["--compartment", compartment]
    for label in ("first", "restart"):
        receipts = tmp_path / label
        assert run_current.main([*args, "--receipts", str(receipts)]) == 0
        result = json.loads((receipts / "poll-0001.json").read_text())
        assert result["maintenance_needs_attention"] is True
        assert result["goal_maintenance"]["goal_review"]["status"] in {"failed", "needs_attention"}
        assert result["status"] == ("completed" if label == "first" else "not_due"), result
        assert json.loads((receipts / "usage.json").read_text())["physical_calls"] == (
            1 if label == "first" else 0
        )
        if label == "first":
            assert result["through_batch_count"] == 5
            assert result["seed_outcomes"][0]["disposition"] == "learned_belief"
    assert len(contacts) == model.sessions == 1
    with connection_factory() as c:
        assert c.execute("SELECT status FROM semantic_runs.goal_reviews").fetchall() == [
            ("failed",)
        ]
        assert c.execute(
            "SELECT status FROM semantic_runs.background_learning_jobs"
        ).fetchall() == [("completed",)]
