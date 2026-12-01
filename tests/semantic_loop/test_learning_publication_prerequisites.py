"""Readiness progress cannot spend the invalid-output allowance or lose research."""

import asyncio
import json
import subprocess
from pathlib import Path
from unittest.mock import patch

import httpx2
import pytest
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.learning_handles import LearningHandles
from fyralis.semantic_loop.capabilities import (
    CapabilityChange,
    CapabilityDefinition,
    CapabilityGrounding,
    CapabilityPublication,
    CapabilityStep,
)
from fyralis.semantic_loop.learning_assessment import LearningObservation
from tests.retrieval.conftest import commit_evidence
from tests.semantic_loop.test_learning_publication_pending import restart
from tests.support.capability_authoring import authored_capability_publication
from tests.support.learning_authored_replay import current_authored_arguments
from tests.support.semantic_loop_native_learning_effect import native_effect
from tests.support.semantic_loop_scientific_learning import ScientificModel, _runtime


def _publication(context):
    entry = context.trajectories[0].entries[0]
    observation = LearningObservation(
        entry_version_id=entry.entry_version_id, quote=entry.statement
    )
    return CapabilityPublication(
        command_id="readiness-preserves-account",
        changes=(
            CapabilityChange(
                key="reported-work",
                operation="create",
                provider_object_id=context.owner_candidates[0].object_id,
                definition=CapabilityDefinition(
                    name="Describe the reported approval work",
                    outcome="Source-qualified account of reported approval work",
                    unknowns=("Execution and reliability remain unverified",),
                    steps=(
                        CapabilityStep(
                            key="report",
                            action="Report the observed approval work",
                            role="Reported workflow participant",
                            support=(observation,),
                        ),
                    ),
                ),
                assessment=CapabilityGrounding(
                    basis="reported_action",
                    scope="Fixture report of performed work",
                    observations=(observation,),
                    limits=("Does not establish reliability",),
                ),
            ),
        ),
    )


@pytest.mark.parametrize(
    "prerequisite", ["material", "explanation", "invalid_owner", "unsupported_quote"]
)
def test_capability_prerequisites_preserve_research_then_publish_and_replay(
    connection_factory, instant, evidence_ledger, object_registry, tenant, prerequisite
):
    root_source = "jira://offline/DEP-41"
    if prerequisite == "material":
        for index in range(25):
            commit_evidence(
                evidence_ledger,
                tenant,
                source="readiness-source",
                item=str(index),
                locator=root_source if index == 0 else f"{root_source}/comment/{index:03}",
                content=f"Complete source record {index}.",
            )
    model = ScientificModel(
        write=True, contextualize_non_support=True, neutralize_first_non_support=True
    )
    loop, frontier, request = _runtime(
        connection_factory,
        instant,
        evidence_ledger,
        object_registry,
        tenant,
        model,
        fallback_owner=True,
    )
    handles = LearningHandles()
    question = None
    discovery = None
    sessions = 0
    feedback = []
    publication_result = None
    final_result = None
    finished_client = False
    publication_basis_checks = []
    expected_capabilities = 2 if prerequisite == "unsupported_quote" else 1
    account = "Keep the reported approval work bounded; execution reliability remains unproven."

    def runner(command, prompt, workspace, timeout, environment, abort=None):
        nonlocal sessions, publication_result, final_result, finished_client
        sessions += 1
        prefix = "mcp_servers.fyralis_search.url="
        url = json.loads(next(c[len(prefix) :] for c in command if c.startswith(prefix)))

        async def invoke():
            nonlocal publication_result, final_result, finished_client
            async with (
                httpx2.AsyncClient(
                    headers={"Authorization": f"Bearer {next(iter(environment.values()))}"}
                ) as client,
                streamable_http_client(url, http_client=client) as streams,
                ClientSession(*streams) as sdk,
            ):
                await sdk.initialize()
                chosen = await sdk.call_tool(
                    "select_learning_questions",
                    current_authored_arguments(
                        "select_learning_questions",
                        {
                            "result": handles.issue(
                                model.discover_learning(discovery).model_dump(mode="json")
                            )
                        },
                    ),
                )
                assert not chosen.is_error, chosen
                seed_id = chosen.structured_content["seed_ids"][0]
                assert question is not None
                context = question.current()
                publication = _publication(context)
                if prerequisite == "unsupported_quote":
                    payload = publication.model_dump(mode="json")
                    first = payload["changes"][0]
                    payload["changes"].append(
                        {
                            **first,
                            "key": "reported-work-scope",
                            "definition": {
                                **first["definition"],
                                "name": "Describe the bounded scope of reported approval work",
                                "outcome": "Source-qualified scope and limits of approval work",
                            },
                        }
                    )
                    publication = CapabilityPublication.model_validate_json(json.dumps(payload))
                wire = handles.display(authored_capability_publication(publication))
                cursor = None
                if prerequisite == "material":
                    page = await sdk.call_tool(
                        "read_learning_source",
                        {"seed_id": seed_id, "source_locator": root_source},
                    )
                    assert not page.is_error, page
                    cursor = page.structured_content["continuation"]
                    assert cursor is not None
                elif prerequisite in {"invalid_owner", "unsupported_quote"}:
                    saved = await sdk.call_tool(
                        "finish_learning_explanation", {"seed_id": seed_id, "explanation": account}
                    )
                    assert (
                        not saved.is_error
                        and saved.structured_content["status"] == "explanation_saved"
                    ), saved
                    if prerequisite == "invalid_owner":
                        wire["changes"][0]["provider_object_id"] = "O999999"
                    else:
                        wire["changes"][0]["assessment"]["observations"][0]["quote"] = (
                            "This authored quotation does not occur in the supplied observation."
                        )
                for _ in range(1 if prerequisite == "unsupported_quote" else 3):
                    result = await sdk.call_tool(
                        "publish_learning_capabilities", {"seed_id": seed_id, "publication": wire}
                    )
                    feedback.append(result.structured_content)
                if prerequisite != "invalid_owner":
                    wire = handles.display(authored_capability_publication(publication))
                    while cursor is not None:
                        page = await sdk.call_tool(
                            "read_learning_source",
                            {
                                "seed_id": seed_id,
                                "source_locator": root_source,
                                "continuation": cursor,
                            },
                        )
                        assert not page.is_error, page
                        cursor = page.structured_content["continuation"]
                    saved = await sdk.call_tool(
                        "finish_learning_explanation", {"seed_id": seed_id, "explanation": account}
                    )
                    assert (
                        not saved.is_error
                        and saved.structured_content["status"] == "explanation_saved"
                    ), saved
                    before_basis_checks = basis_checks.call_count
                    published = await sdk.call_tool(
                        "publish_learning_capabilities", {"seed_id": seed_id, "publication": wire}
                    )
                    publication_basis_checks.append(basis_checks.call_count - before_basis_checks)
                    publication_result = published.structured_content
                output = model.test_learning_hypothesis(question.current())
                result = await sdk.call_tool(
                    "submit_learning_result",
                    {
                        "seed_id": seed_id,
                        "result": handles.display(native_effect(output, question.current())),
                    },
                )
                final_result = result.structured_content
                finished_client = True

        asyncio.run(invoke())
        assert final_result.get("status") == "accepted", {
            "final": final_result,
            "publication": publication_result,
            "prerequisites": feedback,
        }
        if abort is not None:
            abort()
        Path(command[command.index("--output-last-message") + 1]).write_text(
            '{"status":"completed"}'
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    provider = CodexCliProvider(CodexCliConfig(), tool_runner=runner)

    def drive(discovery_request, select, prepare, *, resume_seed_ids=None):
        nonlocal discovery
        discovery = discovery_request

        def capture(seed_id):
            nonlocal question
            question = prepare(seed_id)
            return question

        return provider.run_learning_pass_with_tools(discovery_request, select, capture)

    with (
        patch("fyralis.providers.codex_cli.LearningHandles", return_value=handles),
        patch.object(model, "run_learning_pass_with_tools", side_effect=drive),
        patch.object(
            loop.capabilities, "_authorize_basis", wraps=loop.capabilities._authorize_basis
        ) as basis_checks,
    ):
        result = loop.run_pass_with_tools(frontier, request)

    # Assert after the acknowledged-tail recovery boundary as well: swallowed client
    # assertions cannot turn an incomplete scripted interaction into passing proof.
    assert finished_client and sessions == 1
    assert len(feedback) == (1 if prerequisite == "unsupported_quote" else 3)
    if prerequisite == "invalid_owner":
        assert [value["remaining_corrections"] for value in feedback] == [2, 1, 0]
        assert all(value["code"] == "submission_format_invalid" for value in feedback)
        assert final_result["status"] == "accepted"
        assert result.outcomes[0].disposition == "learned_belief"
        assert not result.outcomes[0].capability_writes
    else:
        if prerequisite == "unsupported_quote":
            assert feedback[0]["code"] == "submission_format_invalid"
            assert feedback[0]["remaining_corrections"] == 2
        else:
            status = "needs_material" if prerequisite == "material" else "needs_explanation"
            assert all(value["status"] == status for value in feedback)
            assert all("remaining_corrections" not in value for value in feedback)
        assert publication_result["status"] == "published"
        assert final_result["status"] == "accepted"
        assert result.outcomes[0].disposition == "learned_belief"
        assert question.current().working_explanation == account
        if prerequisite == "unsupported_quote":
            assert len(result.outcomes[0].capability_writes) == 2
            # Two records share one committed publication/input closure. Admission
            # checks it once, then fresh readback checks it once for the entire group.
            assert publication_basis_checks == [2]
        else:
            assert len(result.outcomes[0].capability_writes) == 1
    fresh_model = ScientificModel()
    fresh = restart(loop, fresh_model)
    replay = fresh.run_pass_with_tools(frontier, request)
    assert replay.replayed and replay.outcomes == result.outcomes
    assert not fresh_model.discovery_requests and not fresh_model.hypothesis_requests
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.object_local_state_entry_versions "
            "WHERE formation_mode='synthesized'"
        ).fetchone() == (1,)
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.capability_versions"
        ).fetchone() == ((0,) if prerequisite == "invalid_owner" else (expected_capabilities,))
    if prerequisite != "invalid_owner":
        ref = result.outcomes[0].capability_writes[0]
        definition = fresh.capabilities.get(request.principal, ref, review=False).record.definition
        assert (
            definition.model_dump(mode="json")
            == handles.decode(publication_result)["capabilities"][0]["record"]["definition"]
        )


def test_capability_postcommit_readback_fault_aborts_without_model_retry(
    connection_factory, instant, evidence_ledger, object_registry, tenant
):
    from threading import Event, Thread

    from fyralis.semantic_loop import SemanticHostDefect
    from fyralis.semantic_loop.capabilities import CapabilityReference
    from fyralis.semantic_loop.learning import LearningRunIndeterminate

    model = ScientificModel()
    loop, frontier, request = _runtime(
        connection_factory,
        instant,
        evidence_ledger,
        object_registry,
        tenant,
        model,
        fallback_owner=True,
    )
    handles = LearningHandles()
    question = discovery = None
    sessions = readbacks = 0
    clients = []
    publication_responses = []
    client_errors = []
    account = "Preserve the source-qualified understanding if publication readback fails."
    original_get_many = loop.capabilities.get_many

    def lost_readback(*args, **kwargs):
        nonlocal readbacks
        actual = original_get_many(*args, **kwargs)
        if not actual:
            return actual
        readbacks += 1
        with connection_factory() as connection:
            assert connection.execute(
                "SELECT count(*) FROM semantic_runs.capability_versions"
            ).fetchone() == (1,)
        raise ValueError("injected host readback failure after capability commit")

    def runner(command, prompt, workspace, timeout, environment, abort=None):
        nonlocal sessions
        sessions += 1
        prefix = "mcp_servers.fyralis_search.url="
        url = json.loads(next(c[len(prefix) :] for c in command if c.startswith(prefix)))
        done = Event()
        running = {}

        async def invoke():
            running["loop"] = asyncio.get_running_loop()
            running["task"] = asyncio.current_task()
            async with (
                httpx2.AsyncClient(
                    headers={"Authorization": f"Bearer {next(iter(environment.values()))}"}
                ) as client,
                streamable_http_client(url, http_client=client) as streams,
                ClientSession(*streams) as sdk,
            ):
                await sdk.initialize()
                selected = await sdk.call_tool(
                    "select_learning_questions",
                    current_authored_arguments(
                        "select_learning_questions",
                        {
                            "result": handles.issue(
                                model.discover_learning(discovery).model_dump(mode="json")
                            )
                        },
                    ),
                )
                assert not selected.is_error, selected
                seed_id = selected.structured_content["seed_ids"][0]
                saved = await sdk.call_tool(
                    "finish_learning_explanation", {"seed_id": seed_id, "explanation": account}
                )
                assert saved.structured_content["status"] == "explanation_saved"
                response = await sdk.call_tool(
                    "publish_learning_capabilities",
                    {
                        "seed_id": seed_id,
                        "publication": handles.display(
                            authored_capability_publication(_publication(question.current()))
                        ),
                    },
                )
                publication_responses.append(response)

        def client():
            try:
                asyncio.run(invoke())
            except BaseException as error:
                client_errors.append(type(error).__name__)
            finally:
                done.set()

        thread = Thread(target=client, daemon=True)
        clients.append(thread)
        thread.start()
        try:
            while not done.wait(0.01):
                abort()
            if client_errors:
                raise AssertionError(client_errors)
            raise AssertionError("Host fault unexpectedly returned to the model client")
        finally:
            if not done.is_set() and running:
                running["loop"].call_soon_threadsafe(running["task"].cancel)

    provider = CodexCliProvider(CodexCliConfig(), tool_runner=runner)

    def drive(discovery_request, select, prepare, *, resume_seed_ids=None):
        nonlocal discovery
        discovery = discovery_request

        def capture(seed_id):
            nonlocal question
            question = prepare(seed_id)
            return question

        return provider.run_learning_pass_with_tools(discovery_request, select, capture)

    with (
        patch("fyralis.providers.codex_cli.LearningHandles", return_value=handles),
        patch.object(model, "run_learning_pass_with_tools", side_effect=drive),
        patch.object(loop.capabilities, "get_many", side_effect=lost_readback),
        pytest.raises(SemanticHostDefect, match="capability_publication_host_failure"),
    ):
        loop.run_pass_with_tools(frontier, request)
    for client in clients:
        client.join(10)
        assert not client.is_alive()
    assert sessions == readbacks == 1 and not publication_responses
    assert question.current().working_explanation == account
    with connection_factory() as connection:
        identifier, version = connection.execute(
            "SELECT capability_id,version FROM semantic_runs.capability_versions"
        ).fetchone()
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.attempts WHERE status='completed'"
        ).fetchone() == (0,)
    fresh_model = ScientificModel()
    fresh = restart(loop, fresh_model)
    ref = CapabilityReference(capability_id=identifier, version=version)
    assert fresh.capabilities.get(request.principal, ref, review=False).record.version == 1
    with pytest.raises(LearningRunIndeterminate, match="pending questions"):
        fresh.run_pass_with_tools(frontier, request)
    assert not fresh_model.discovery_requests and not fresh_model.hypothesis_requests
