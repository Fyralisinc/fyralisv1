"""Post-validation publication faults abort the client, then replay one exact command."""

import json
import os
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.codex_transport import _run_process
from fyralis.semantic_loop import SemanticHostDefect, learning_compat
from tests.goals.test_learning_publication_review import (
    PublicationReviewModel,
    current_writer_race,
    sealed_research,
)
from tests.goals.test_learning_publication_review import maintained as maintained
from tests.goals.test_learning_publication_review import pending_shared as pending_shared
from tests.goals.test_learning_publication_review import (
    postgres_database_url as postgres_database_url,
)


class AbortReviewModel(PublicationReviewModel):
    def provider(self):
        return CodexCliProvider(
            CodexCliConfig(timeout_seconds=15),
            runner=lambda *_: pytest.fail("No real model/company provider"),
            tool_runner=self.drive,
        )

    def run_learning_pass_with_tools(
        self, request, select, prepare, *, resume_seed_ids=None, goal_reasoning=None
    ):
        if resume_seed_ids is None:
            return super().run_learning_pass_with_tools(request, select, prepare)
        self.sessions += 1
        self.native_seed_id = resume_seed_ids[0]
        self.review_view = None
        self.provider().run_learning_pass_with_tools(
            request, select, prepare, resume_seed_ids=resume_seed_ids
        )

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
        self.sessions += 1
        self.native_seed_id = None
        self.review_view = publication_review
        return self.provider().test_learning_hypothesis_with_tools(
            request,
            search,
            submit,
            current,
            reject_result=reject_result,
            lookup_investigations=lookup_investigations,
            publication_review=publication_review,
        )

    def drive(self, command, prompt, workspace, timeout, environment, abort=None):
        prefix = "mcp_servers.fyralis_search.url="
        url = json.loads(
            next(value[len(prefix) :] for value in command if value.startswith(prefix))
        )
        code = """
import asyncio, json, os
from pathlib import Path
import httpx2
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client
async def run():
    async with (
        httpx2.AsyncClient(headers={"Authorization": "Bearer " + os.environ["TEST_TOKEN"]}) as http,
        streamable_http_client(os.environ["TEST_URL"], http_client=http) as streams,
        ClientSession(*streams) as sdk,
    ):
        await sdk.initialize()
        seed_id = os.environ["TEST_SEED"]
        if seed_id:
            prepared = await sdk.call_tool("prepare_learning_question", {"seed_id": seed_id})
            assert not prepared.is_error, prepared
            view = prepared.structured_content
        else:
            view = json.loads(os.environ["TEST_VIEW"])
        arguments = {"result": {"decision": "review_inquiry_publication",
            "novelty_reason": None,
            "reuse_investigation_id": view["candidates"][0]["investigation_id"]}}
        if seed_id:
            arguments["seed_id"] = seed_id
        await sdk.call_tool("submit_learning_result", arguments)
        Path(os.environ["TEST_MARKER"]).touch()
asyncio.run(run())
"""
        self.events = []
        try:
            result = _run_process(
                (sys.executable, "-c", code),
                "",
                workspace,
                timeout,
                child_environment={
                    "TEST_TOKEN": next(iter(environment.values())),
                    "TEST_URL": url,
                    "TEST_SEED": self.native_seed_id or "",
                    "TEST_VIEW": json.dumps(self.review_view),
                    "TEST_MARKER": str(self.marker),
                },
                diagnostic_sink=self.events.append,
                abort=abort,
            )
        except SemanticHostDefect as error:
            self.host_error = error
            raise
        Path(command[command.index("--output-last-message") + 1]).write_text(
            '{"status":"completed"}'
        )
        return result


@pytest.mark.parametrize("entrypoint", ["whole_pass", "standalone_native"])
@pytest.mark.parametrize("fault", ["precommit", "lost_ack"])
def test_post_validation_host_fault_aborts_without_repair_then_replays(
    pending_shared, tmp_path, entrypoint, fault
):
    app, _, model, loop, frontier, seed, frozen, _ = current_writer_race(
        pending_shared, AbortReviewModel
    )
    model.marker = tmp_path / "received-repair-response"
    original = loop._investigations.apply_effects
    interrupted = []
    with app.connect() as connection:
        identifier = connection.execute(
            "SELECT semantic_run_id FROM semantic_runs.attempts "
            "WHERE publication_review IS NOT NULL"
        ).fetchone()[0]

    def host_fault(*args, **kwargs):
        with app.connect() as connection:
            approved = connection.execute(
                "SELECT 1 FROM semantic_runs.attempts "
                "WHERE publication_review->>'status'='completed'"
            ).fetchone()
        if approved is not None and not interrupted:
            interrupted.append(1)
            if fault == "lost_ack":
                original(*args, **kwargs)
            raise ValueError("Trusted post-validation publication failure")
        return original(*args, **kwargs)

    with patch.object(loop._investigations, "apply_effects", side_effect=host_fault):
        if entrypoint == "whole_pass":
            with pytest.raises(SemanticHostDefect, match="publication_review_host_failure"):
                loop.run_pass_with_tools(frontier, seed, resume_publication_review=True)
        else:
            with pytest.raises(SemanticHostDefect, match="publication_review_host_failure"):
                learning_compat.run_next_seed_with_tools(
                    loop,
                    seed.model_copy(update={"seed_id": identifier}),
                    resume_publication_review=True,
                )
    # Durable completion can replay after either physical adapter reported its
    # genuine host fault. An accepted result never suppresses the original fault.
    completed = loop.run_pass_with_tools(frontier, seed)
    assert completed.status == "completed" and model.sessions == 2
    assert isinstance(model.host_error, SemanticHostDefect) and interrupted == [1]
    assert not model.marker.exists()
    pid = next(event["pid"] for event in model.events if event["event"] == "process_started")
    with pytest.raises(ProcessLookupError):
        os.kill(pid, 0)
    assert completed.outcomes[0].investigation_ids == completed.outcomes[1].investigation_ids
    assert sealed_research(app.connect) == frozen
    with patch.object(
        model, "run_learning_pass_with_tools", side_effect=AssertionError("No replay model")
    ):
        assert loop.run_pass_with_tools(frontier, seed).replayed
