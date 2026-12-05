"""Acknowledged research resumes only its current inquiry-admission decision."""

import asyncio
import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import httpx2
import pytest
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

from fyralis.app.learning_worker import BackgroundLearningWorker
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.codex_transport import CodexCliProtocolError
from fyralis.semantic_loop import (
    LearningInquiryReviewRepair,
    LearningPublicationReviewDecision,
    apply_publication_review_decision,
    learning_compat,
)
from fyralis.semantic_loop.learning import LearningRunIndeterminate
from fyralis.semantic_loop.learning_reference_repair import (
    LearningReferenceRepair,
    LearningReferenceRepairOutput,
    LearningReferenceReplacement,
    apply_reference_repair,
)
from tests.goals.test_pending_learning_goal_reasoning import (
    PendingSharedModel,
)
from tests.goals.test_pending_learning_goal_reasoning import (
    maintained as maintained,
)
from tests.goals.test_pending_learning_goal_reasoning import (
    pending_shared as pending_shared,
)
from tests.goals.test_pending_learning_goal_reasoning import (
    postgres_database_url as postgres_database_url,
)
from tests.support.app_background_learning import _batches


def sealed_research(connect):
    """Publication may change outcomes, never acknowledged inputs or output."""
    with connect() as connection:
        return (
            connection.execute(
                "SELECT semantic_run_id,attempt_number,request_digest,"
                "response_json,response_digest,repair_journal FROM semantic_runs.attempts "
                "WHERE response_json->>'decision'='investigation' ORDER BY semantic_run_id"
            ).fetchall(),
            connection.execute(
                "SELECT seed_id,seed_json,seed_digest FROM semantic_runs.learning_seeds "
                "ORDER BY seed_id"
            ).fetchall(),
            connection.execute(
                "SELECT seed_id,initial_context,initial_digest,issued_context,issued_digest "
                "FROM semantic_runs.learning_conversations ORDER BY seed_id"
            ).fetchall(),
        )


def reviewed_output(question, *, distinct=False):
    view = question.publication_review
    repair = LearningInquiryReviewRepair.model_validate_json(
        json.dumps(
            {
                "rejected_response_json": json.dumps(view["acknowledged_response"]),
                "candidates": view["candidates"],
                "access_compartments": view["access_compartments"],
            }
        )
    )
    return apply_publication_review_decision(
        repair,
        LearningPublicationReviewDecision(
            decision="review_inquiry_publication",
            novelty_reason="This independently scoped readiness question needs its own answer."
            if distinct
            else None,
            reuse_investigation_id=None if distinct else repair.candidates[0].investigation_id,
        ),
    )


class PublicationReviewModel(PendingSharedModel):
    supports_learning_publication_review = True

    def test_learning_hypothesis_with_tools(
        self,
        request,
        search,
        submit,
        current,
        *,
        reject_result=None,
        lookup_investigations=None,
        publication_review=None,
    ):
        assert publication_review is not None
        self.sessions += 1
        output = reviewed_output(SimpleNamespace(publication_review=publication_review))
        assert submit(output)["status"] == "accepted"
        return output

    def run_learning_pass_with_tools(
        self, request, select, prepare, *, resume_seed_ids=None, goal_reasoning=None
    ):
        if resume_seed_ids is None:
            return super().run_learning_pass_with_tools(
                request, select, prepare, goal_reasoning=goal_reasoning
            )
        self.sessions += 1
        self.resume_ids = resume_seed_ids
        assert goal_reasoning is None
        for identifier in resume_seed_ids:
            question = prepare(identifier)
            assert question.publication_review["phase"] == "publication_review"
            assert question.explain is None and question.publish_capabilities is None
            # An attempted substantive rewrite remains rejected, then the exact
            # same interaction can explicitly correct just admission metadata.
            output = reviewed_output(question)
            with pytest.raises(ValueError, match="same access"):
                question.submit(
                    output.model_copy(
                        update={
                            "proposal": output.proposal.model_copy(
                                update={"reuse_investigation_id": "unissued-inquiry"}
                            )
                        }
                    )
                )
            with pytest.raises(ValueError, match="frozen meaning"):
                question.submit(output.model_copy(update={"reason": "Replace the research"}))
            with pytest.raises(ValueError, match="only publication review"):
                question.search(("Search again",))
            assert question.submit(output)["status"] == "accepted"


class RepairedPublicationReviewModel(PublicationReviewModel):
    def test_learning_hypothesis(self, request):
        if isinstance(request.repair, LearningReferenceRepair):
            self.hypothesis_requests.append(request)
            return apply_reference_repair(
                request.repair,
                LearningReferenceRepairOutput(
                    replacements=tuple(
                        LearningReferenceReplacement(
                            path=issue.path,
                            replacement=request.trajectories[0].entries[0].entry_version_id,
                        )
                        for issue in request.repair.issues
                    ),
                ),
            )
        output = super().test_learning_hypothesis(request)
        invalid = output.model_copy(
            update={
                "assessment": output.assessment.model_copy(
                    update={"related_entry_version_ids": ("mistyped-state-reference",)}
                )
            }
        )
        raise CodexCliProtocolError(
            "unissued related State", diagnostic_response_bytes=invalid.model_dump_json().encode()
        )


class SdkPublicationReviewModel(PublicationReviewModel):
    def run_learning_pass_with_tools(
        self, request, select, prepare, *, resume_seed_ids=None, goal_reasoning=None
    ):
        if resume_seed_ids is None:
            return super().run_learning_pass_with_tools(request, select, prepare)
        self.sessions += 1
        self.resume_ids = resume_seed_ids

        def forbid(*args, **kwargs):
            raise AssertionError("Actual model/company calls are disabled")

        def drive(command, prompt, workspace, timeout, environment, abort=None):
            prefix = "mcp_servers.fyralis_search.url="
            url = json.loads(
                next(value[len(prefix) :] for value in command if value.startswith(prefix))
            )

            async def invoke():
                async with (
                    httpx2.AsyncClient(
                        headers={"Authorization": "Bearer " + next(iter(environment.values()))}
                    ) as http,
                    streamable_http_client(url, http_client=http) as streams,
                    ClientSession(*streams) as sdk,
                ):
                    await sdk.initialize()
                    for identifier in resume_seed_ids:
                        prepared = await sdk.call_tool(
                            "prepare_learning_question", {"seed_id": identifier}
                        )
                        assert not prepared.is_error, prepared
                        view = prepared.structured_content
                        assert view["phase"] == "publication_review"
                        result = {
                            "decision": "review_inquiry_publication",
                            "novelty_reason": None,
                            "reuse_investigation_id": view["candidates"][0]["investigation_id"],
                        }
                        invalid = await sdk.call_tool(
                            "submit_learning_result",
                            {
                                "seed_id": identifier,
                                "result": {**result, "reason": "Rewrite"},
                            },
                        )
                        assert invalid.structured_content["status"] == "rejected", invalid
                        assert invalid.structured_content["remaining_corrections"] == 2
                        accepted = await sdk.call_tool(
                            "submit_learning_result",
                            {
                                "seed_id": identifier,
                                "result": result,
                            },
                        )
                        assert not accepted.is_error, accepted
                        assert accepted.structured_content["status"] == "accepted", accepted

            try:
                asyncio.run(invoke())
            except BaseException as error:
                self.transport_error = error
                raise
            Path(command[command.index("--output-last-message") + 1]).write_text(
                '{"status":"completed"}'
            )
            return subprocess.CompletedProcess(command, 0, "", "")

        CodexCliProvider(
            CodexCliConfig(), runner=forbid, tool_runner=drive
        ).run_learning_pass_with_tools(
            request, select, prepare, resume_seed_ids=resume_seed_ids, goal_reasoning=None
        )


def current_writer_race(pending_shared, model_type=PublicationReviewModel):
    app, _, reader, _, old, loop, frontier, seed, free_slot = pending_shared
    model = model_type(old.answer_model)
    loop._model = model
    initial = loop.run_pass_with_tools(frontier, seed)
    assert initial.status == "publication_pending"
    frozen = sealed_research(app.connect)
    observed = loop.observed_input(frontier, seed)
    free_slot()
    recovered = loop.run_pass_with_tools(frontier, seed)
    assert recovered.status == "publication_pending"
    assert sorted(item.disposition for item in recovered.outcomes) == [
        "investigation",
        "publication_pending",
    ]
    assert recovered.outcomes[1].publication_block == "inquiry_review"
    assert model.sessions == 1
    assert sealed_research(app.connect) == frozen
    return app, reader, model, loop, frontier, seed, frozen, observed


@pytest.mark.parametrize("sdk", [False, True])
def test_current_writer_review_completes_without_rewriting_research(pending_shared, sdk):
    app, reader, model, loop, frontier, seed, frozen, observed = current_writer_race(
        pending_shared, SdkPublicationReviewModel if sdk else PublicationReviewModel
    )
    calls = len(model.discovery_requests), len(model.hypothesis_requests)
    completed = loop.run_pass_with_tools(frontier, seed, resume_publication_review=True)
    if hasattr(model, "transport_error"):
        raise model.transport_error
    assert completed.status == "completed" and completed.provider_sessions == 2
    assert model.sessions == 2 and len(model.resume_ids) == 1
    assert (len(model.discovery_requests), len(model.hypothesis_requests)) == calls
    assert completed.outcomes[0].investigation_ids == completed.outcomes[1].investigation_ids
    assert sealed_research(app.connect) == frozen
    loop.authorize_observed_input(reader, observed)
    loop.authorize_completed_input(reader, loop.completed_input(frontier, seed))
    with app.connect() as connection:
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.capability_versions"
        ).fetchone() == (2,)
        assert (
            connection.execute(
                "SELECT publication_review->>'status',publication_review->'decision' "
                "FROM semantic_runs.attempts WHERE publication_review IS NOT NULL"
            ).fetchone()[0]
            == "completed"
        )
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.investigations WHERE status='open'"
        ).fetchone() == (2,)
    with patch.object(
        model, "run_learning_pass_with_tools", side_effect=AssertionError("No replay call")
    ):
        replay = loop.run_pass_with_tools(frontier, seed, resume_publication_review=True)
    assert replay.replayed and replay.model_copy(update={"replayed": False}) == completed


def test_publication_review_dispatch_claim_is_concurrent_and_unknown_does_not_repeat(
    pending_shared,
):
    app, reader, model, loop, frontier, seed, frozen, _ = current_writer_race(pending_shared)
    with app.connect() as connection:
        identifier = connection.execute(
            "SELECT semantic_run_id FROM semantic_runs.attempts "
            "WHERE publication_review IS NOT NULL"
        ).fetchone()[0]
    request = seed.model_copy(update={"seed_id": identifier})

    def claim():
        try:
            return loop._claim_publication_review(request, identifier, provider_call_count=0)
        except LearningRunIndeterminate:
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        claimed = list(pool.map(lambda _: claim(), range(2)))
    assert sum(value is not None for value in claimed) == 1
    replay = loop.run_pass_with_tools(frontier, seed)
    assert replay.status == "publication_pending" and model.sessions == 1
    with pytest.raises(LearningRunIndeterminate, match="unresolved dispatch"):
        loop.run_pass_with_tools(frontier, seed, resume_publication_review=True)
    assert model.sessions == 1 and sealed_research(app.connect) == frozen
    blockers = loop.recovery_blockers(reader, seed.learning_scope, (frontier.learning_run_id,))
    assert any("publication review" in item.lower() for item in blockers)


def test_publication_review_reauthorizes_sources_before_dispatch(pending_shared):
    app, _, model, loop, frontier, seed, frozen, _ = current_writer_race(pending_shared)
    with (
        patch(
            "fyralis.semantic_loop.scientific_learning._current_evidence_visible",
            return_value=False,
        ),
        pytest.raises((PermissionError, LearningRunIndeterminate)),
    ):
        loop.run_pass_with_tools(frontier, seed, resume_publication_review=True)
    assert model.sessions == 1 and sealed_research(app.connect) == frozen


def test_worker_explicit_resume_reviews_only_pending_publication(pending_shared):
    app, _, reader, _, old, loop, _, seed, free_slot = pending_shared
    model = PublicationReviewModel(old.answer_model)
    loop._model = model
    worker = BackgroundLearningWorker(app.connect, loop, app.retrieval)
    _batches(app.connect, reader, 1, 5)
    pending = worker.run_once(
        reader, fallback_owner_object_id=seed.fallback_owner_object_id, max_passes=1
    )
    assert pending["status"] == "publication_pending"
    frozen = sealed_research(app.connect)
    assert worker.run_once(reader, max_passes=1)["status"] == "not_due"
    assert model.sessions == 1
    free_slot()
    completed = worker.resume_failed(reader, pending["job_id"], max_passes=1)
    assert completed["status"] == "completed" and model.sessions == 2
    assert sealed_research(app.connect) == frozen
    inspection = worker.inspect_job(reader, pending["job_id"])
    assert inspection["previous_failures"] == [pending]
    assert inspection["status"] == "completed"


def test_worker_restart_continues_claimed_publication_review(pending_shared, monkeypatch):
    app, _, reader, _, old, loop, _, seed, free_slot = pending_shared

    class PositiveReview(PublicationReviewModel):
        def run_learning_pass_with_tools(
            self, request, select, prepare, *, resume_seed_ids=None, goal_reasoning=None
        ):
            if resume_seed_ids is None:
                return super().run_learning_pass_with_tools(
                    request, select, prepare, goal_reasoning=goal_reasoning
                )
            self.sessions += 1
            assert len(resume_seed_ids) == 1 and goal_reasoning is None
            question = prepare(resume_seed_ids[0])
            assert question.publication_review["phase"] == "publication_review"
            assert question.submit(reviewed_output(question))["status"] == "accepted"

    model = PositiveReview(old.answer_model)
    loop._model = model
    worker = BackgroundLearningWorker(app.connect, loop, app.retrieval)
    _batches(app.connect, reader, 1, 5)
    pending = worker.run_once(
        reader, fallback_owner_object_id=seed.fallback_owner_object_id, max_passes=1
    )
    assert pending["status"] == "publication_pending" and model.sessions == 1
    frozen = sealed_research(app.connect)
    free_slot()

    class WorkerStopped(BaseException):
        pass

    def stop_before_execution(*args, **kwargs):
        raise WorkerStopped

    with monkeypatch.context() as cut:
        cut.setattr(worker, "_execute", stop_before_execution)
        with pytest.raises(WorkerStopped):
            worker.resume_failed(reader, pending["job_id"], max_passes=1)
    assert worker.inspect_job(reader, pending["job_id"])["status"] == "running"

    replacement = BackgroundLearningWorker(app.connect, loop, app.retrieval)
    completed = replacement.run_once(reader)
    assert completed["status"] == "completed" and model.sessions == 2
    assert completed["job_id"] == pending["job_id"]
    assert completed["snapshot"] == pending["snapshot"]
    assert sealed_research(app.connect) == frozen
    assert replacement.inspect_job(reader, pending["job_id"])["previous_failures"] == [pending]
    assert replacement.run_once(reader)["status"] == "not_due"
    assert model.sessions == 2


@pytest.mark.parametrize("entrypoint", ["native", "standalone", "standalone_repaired"])
def test_supported_seed_entrypoints_resume_only_publication(pending_shared, entrypoint):
    if entrypoint == "native":
        app, _, model, loop, frontier, seed, frozen, _ = current_writer_race(pending_shared)
        with app.connect() as connection:
            identifier = connection.execute(
                "SELECT semantic_run_id FROM semantic_runs.attempts "
                "WHERE publication_review IS NOT NULL"
            ).fetchone()[0]
        request = seed.model_copy(update={"seed_id": identifier})
        result = learning_compat.run_next_seed_with_tools(
            loop, request, resume_publication_review=True
        )
        assert result.disposition == "investigation" and model.sessions == 2
        assert loop.run_pass_with_tools(frontier, seed).status == "completed"
    else:
        app, _, _, _, old, loop, frontier, seed, free_slot = pending_shared
        model = (
            RepairedPublicationReviewModel
            if entrypoint == "standalone_repaired"
            else PublicationReviewModel
        )(old.answer_model)
        loop._model = model
        selected = learning_compat.run_frontier_once(loop, frontier)
        requests = tuple(seed.model_copy(update={"seed_id": item}) for item in selected.seed_ids)
        assert all(
            learning_compat.run_next_seed(loop, item).disposition == "publication_pending"
            for item in requests
        )
        frozen = sealed_research(app.connect)
        free_slot()
        first = learning_compat.run_next_seed(loop, requests[0])
        pending = learning_compat.run_next_seed(loop, requests[1])
        assert (
            first.disposition == "investigation" and pending.publication_block == "inquiry_review"
        )
        result = learning_compat.run_next_seed(loop, requests[1], resume_publication_review=True)
        assert result.disposition == "investigation" and model.sessions == 1
        assert result.investigation_ids == first.investigation_ids
        assert result.provider_calls == (3 if entrypoint == "standalone_repaired" else 2)
        if entrypoint == "standalone_repaired":
            with app.connect() as connection:
                assert connection.execute(
                    "SELECT count(*) FROM semantic_runs.attempts "
                    "WHERE repair_journal->>'status'='completed'"
                ).fetchone() == (2,)
        with patch.object(
            model, "test_learning_hypothesis_with_tools", side_effect=AssertionError("No replay")
        ):
            assert learning_compat.run_next_seed(loop, requests[1]).replayed
    assert sealed_research(app.connect) == frozen


@pytest.mark.parametrize("boundary", ["before_writer", "after_commit"])
def test_approved_publication_recovers_transaction_and_lost_ack_without_model(
    pending_shared, boundary
):
    app, _, model, loop, frontier, seed, frozen, _ = current_writer_race(pending_shared)
    original = loop._investigations.apply_effects
    calls = []

    def interrupted(*args, **kwargs):
        with app.connect() as connection:
            approved = connection.execute(
                "SELECT 1 FROM semantic_runs.attempts "
                "WHERE publication_review->>'status'='completed'"
            ).fetchone()
        if approved is None:
            return original(*args, **kwargs)
        calls.append(1)
        if boundary == "before_writer":
            raise RuntimeError("Fault before canonical writer transaction")
        original(*args, **kwargs)
        raise RuntimeError("Lost canonical writer acknowledgement")

    with (
        patch.object(loop._investigations, "apply_effects", side_effect=interrupted),
        pytest.raises(RuntimeError, match=r"Fault before|Lost canonical"),
    ):
        loop.run_pass_with_tools(frontier, seed, resume_publication_review=True)
    assert calls and model.sessions == 2
    assert sealed_research(app.connect) == frozen
    with app.connect() as connection:
        assert connection.execute(
            "SELECT publication_review->>'status' FROM semantic_runs.attempts "
            "WHERE publication_review IS NOT NULL"
        ).fetchone() == ("completed",)
    with patch.object(
        model, "run_learning_pass_with_tools", side_effect=AssertionError("No model")
    ):
        recovered = loop.run_pass_with_tools(frontier, seed)
    assert recovered.status == "completed"
    assert recovered.outcomes[0].investigation_ids == recovered.outcomes[1].investigation_ids
    assert sealed_research(app.connect) == frozen
