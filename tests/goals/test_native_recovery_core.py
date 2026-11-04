"""Expected correction completes through SDK, acknowledgment, publication and restart."""

import asyncio
import copy
import json
import subprocess
from pathlib import Path

import pytest

from fyralis.app.goal_review import GoalReviewService
from fyralis.app.goal_review_material import GoalReviewMaterial
from fyralis.foundation import FrozenClock
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.semantic_loop.delivered_quotes import resolve_delivered_quote
from tests.goals.test_goal_review_core import proposal, session
from tests.goals.test_goal_review_service import ReviewModel, seed_pair
from tests.goals.test_goal_store import scenario as scenario
from tests.retrieval.conftest import commit_evidence
from tests.support.native_mcp import client


def test_initial_case_resolves_only_delivered_source_words():
    assert (
        resolve_delivered_quote(
            "it looks like virtual cards first.", ["It looks like virtual cards first."]
        )
        == "It looks like virtual cards first."
    )
    for wrong in (
        "It looks like physical cards first.",
        "It  looks like virtual cards first.",
        "It looks like virtual cards first!",
        "",
        " ",
    ):
        assert resolve_delivered_quote(wrong, ["It looks like virtual cards first."]) is None


def test_native_sdk_reserves_correction_at_source_limit_and_returns_all_quote_paths():
    review = session()
    calls = []

    def runner(command, prompt, workspace, timeout, environment, abort):
        calls.append(prompt)

        async def exercise():
            async with client(command, environment) as sdk:
                for _ in range(4):
                    await sdk.call_tool(
                        "search_goal_context", {"goal": "G1", "query": "integration"}
                    )
                for _ in range(10):
                    await sdk.call_tool("read_goal_source", {"source": "E3"})
                refused = await sdk.call_tool("read_goal_source", {"source": "E3"})
                assert not refused.structured_content["acknowledged"]
                assert refused.structured_content["budget"]["total_calls_remaining"] == 2
                wrong = proposal()
                wrong["pairs"][0]["support"][0]["quote"] = "Invented pilot promise."
                wrong["connections"][0]["support"][0]["quote"] = "Invented integration promise."
                failed = (
                    await sdk.call_tool("submit_goal_review", {"result": wrong})
                ).structured_content
                assert [i["path"] for i in failed["issues"]] == [
                    "/pairs/0/support/0/quote",
                    "/connections/0/support/0/quote",
                ]
                fixed = proposal()
                fixed["pairs"][0]["support"][0]["quote"] = "launch the customer pilot."
                passed = (
                    await sdk.call_tool("submit_goal_review", {"result": fixed})
                ).structured_content
                assert passed["acknowledged"]

        asyncio.run(exercise())
        Path(command[command.index("--output-last-message") + 1]).write_text('{"completed":true}')
        return subprocess.CompletedProcess(command, 0, "", "")

    result = CodexCliProvider(CodexCliConfig(), tool_runner=runner).review_goals(review)
    assert len(calls) == 1 and result["tool_calls"] == 16
    assert result["result"] == proposal()  # Stored wording is exact original capitalization.


def test_case_quote_is_published_and_fresh_service_replays_without_provider(
    scenario, connection_factory, instant
):
    first, _ = seed_pair(scenario)
    _, viewer, *_ = scenario

    class LowerCase(ReviewModel):
        def review_goals(self, session):
            original = session.submit

            def submit(value):
                value = copy.deepcopy(value)
                for group in ("pairs", "connections"):
                    for row in value[group]:
                        for cite in row["support"]:
                            cite["quote"] = cite["quote"][:1].lower() + cite["quote"][1:]
                return original(value)

            session.submit = submit
            return super().review_goals(session)

    service = GoalReviewService(
        connection_factory,
        model=LowerCase(),
        authorizer=lambda p, g: True,
        clock=FrozenClock(instant),
    )
    result = service.review(viewer, "case-correction")
    connections = service.connections(viewer, first.goal_id)
    assert connections and all(
        c["quote"].startswith("Rook") for link in connections for c in link["citations"]
    )

    class Forbidden:
        def review_goals(self, session):
            raise AssertionError("Saved replay must not invoke a provider")

    restarted = GoalReviewService(
        connection_factory,
        model=Forbidden(),
        authorizer=lambda p, g: True,
        clock=FrozenClock(instant),
    )
    assert restarted.review(viewer, "case-correction")["replayed"]
    assert restarted.connections(viewer, first.goal_id) == connections
    assert result["status"] == "completed"


def test_failed_review_saves_expanded_material_and_restart_keeps_hold(
    scenario, connection_factory, instant, monkeypatch
):
    seed_pair(scenario)
    tenant, viewer, initial, *_, ledger = scenario
    initial = [
        *initial,
        *[
            commit_evidence(
                ledger,
                tenant,
                source="diagnostic-initial",
                item=str(index),
                content=f"Historical source observation {index}.",
            )
            for index in range(26)
        ],
    ]
    groups = {"cardinalalpha": 4, "cardinalbeta": 4, "cardinalgamma": 4, "cardinaldelta": 2}
    expanded = [
        commit_evidence(
            ledger,
            tenant,
            source="diagnostic-expanded",
            item=f"{group}-{index}",
            content=f"{group} newly acquired observation {index}.",
        )
        for group, count in groups.items()
        for index in range(count)
    ]
    prepare = GoalReviewMaterial.prepare

    def prepare_issued_material(material, after_goal_id=""):
        prepare(material, after_goal_id)
        # Mirror the captured failure's cardinality using the existing authorized
        # source issuer; acquisition/publication/replay still use native machinery.
        for source in initial:
            material._source(source.evidence_id)
        assert len(material.data["sources"]) == 29

    monkeypatch.setattr(GoalReviewMaterial, "prepare", prepare_issued_material)

    class Failing:
        def review_goals(self, session):
            assert len(session.packet()["sources"]) == 29
            for group in groups:
                packet = session.search_context("G1", group)
            assert len(packet["sources"]) == 43
            added = packet["sources"][-1]
            session.read_source(added["handle"], 0)
            pair = session.packet()["pairs"][0]["handle"]
            rejected = session.submit(
                {
                    "pairs": [
                        {
                            "pair": pair,
                            "verdict": "related",
                            "reason": "Different launch conditions.",
                            "missing_evidence": None,
                            "support": [
                                {"source": added["handle"], "quote": "Invented confirmation."}
                            ],
                        }
                    ],
                    "connections": [],
                }
            )
            assert rejected["issues"][0]["path"] == "/pairs/0/support/0/quote"
            session.completed_result()

    service = GoalReviewService(
        connection_factory,
        model=Failing(),
        authorizer=lambda p, g: True,
        clock=FrozenClock(instant),
    )
    with pytest.raises(ValueError, match="no acknowledged"):
        service.review(viewer, "failed-expanded")
    with connection_factory() as c:
        material, failure, result = c.execute(
            "SELECT material,failure,result FROM semantic_runs.goal_reviews"
        ).fetchone()
        assert c.execute("SELECT count(*) FROM semantic_runs.goal_connections").fetchone() == (0,)
    assert result is None and len(material["sources"]) == 43
    assert {source["evidence_id"] for source in material["sources"].values()} == {
        str(source.evidence_id) for source in (*initial, *expanded)
    }
    assert material["review_diagnostics"]["citation_issues"]
    assert set(material["sources"]) == set(material["review_diagnostics"]["delivered_sources"])
    assert json.loads(failure)["type"] == "ValueError"

    restarted = GoalReviewService(
        connection_factory,
        model=Failing(),
        authorizer=lambda p, g: True,
        clock=FrozenClock(instant),
    )
    held = restarted.run_once(viewer)
    assert held["status"] == "needs_attention"
    assert held["diagnostics"] == material["review_diagnostics"]
    # Explicit new command can succeed without rewriting the failed command/receipt.
    repaired = GoalReviewService(
        connection_factory,
        model=ReviewModel(),
        authorizer=lambda p, g: True,
        clock=FrozenClock(instant),
    )
    assert repaired.review(viewer, "explicit-corrected")["status"] == "completed"
    with connection_factory() as c:
        assert (
            c.execute(
                "SELECT material FROM semantic_runs.goal_reviews WHERE command_id=%s",
                ("failed-expanded",),
            ).fetchone()[0]
            == material
        )
