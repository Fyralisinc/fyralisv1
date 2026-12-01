"""The same resolved source is one read scope through native publication and replay."""

import asyncio
import json
from unittest.mock import patch

import httpx2
import pytest
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

from fyralis.providers.codex_search_mcp import CodexSearchMcpServer
from fyralis.providers.learning_handles import LearningHandles
from fyralis.retrieval import postgres as retrieval_postgres
from fyralis.semantic_loop import LearningHypothesisRequest
from fyralis.semantic_loop.scientific_learning import (
    SemanticRunConflict,
    _digest,
    incomplete_learning_reads,
)
from tests.providers.test_learning_selection_preparation import _drive
from tests.retrieval.conftest import commit_evidence
from tests.semantic_loop.test_learning_publication_pending import restart
from tests.semantic_loop.test_learning_publication_prerequisites import _publication
from tests.support.capability_authoring import authored_capability_publication
from tests.support.semantic_loop_native_learning_effect import native_effect
from tests.support.semantic_loop_scientific_learning import ScientificModel, _runtime


@pytest.mark.parametrize("read_mode", ["same_spelling", "alias", "unfinished"])
def test_source_scope_identity_survives_native_read_publication_and_cold_replay(
    connection_factory, instant, evidence_ledger, object_registry, tenant, read_mode
):
    """Alias publication succeeds first time; both controls finish the real workflow.

    Retain and complete any corrective path before asserting the first-attempt
    law. A regression then identifies the wrong completion guard, rather than
    an abandoned scripted conversation or an invalid proposal.
    """
    source_key = "CONTRACT-41"
    source_uri = f"jira://offline/{source_key}"
    evidence_ids = []
    for ordinal in range(25):
        evidence = commit_evidence(
            evidence_ledger,
            tenant,
            source="source-identity-contract",
            item=str(ordinal),
            locator=source_uri if ordinal == 0 else f"{source_uri}/comment/{ordinal:03}",
            content=(
                f"Complete rollback ownership source record {ordinal}; "
                "deployment success remains unverified."
            ),
        )
        evidence_ids.append(str(evidence.evidence_id))

    class Model(ScientificModel):
        def __init__(self):
            super().__init__()
            self.first_publication = None
            self.corrected_publication = None
            self.scientific_result = None
            self.explanation_calls = 0
            self.correction_reads = []
            self.source_pages = []
            self.initial_cursor = None
            self.final_pages = ()
            self.completed_clients = 0

        def run_learning_pass_with_tools(self, discovery, select, prepare, *, resume_seed_ids=None):
            seed_id = (resume_seed_ids or select(self.discover_learning(discovery)))[0]
            question = prepare(seed_id)
            handles = LearningHandles()

            def invoke(tools):
                with CodexSearchMcpServer(None, learning_pass_tools=tools) as server:

                    async def drive():
                        seed_choice = seed_id
                        async with (
                            httpx2.AsyncClient(
                                headers={"Authorization": f"Bearer {server.token}"}
                            ) as client,
                            streamable_http_client(server.url, http_client=client) as streams,
                            ClientSession(*streams) as sdk,
                        ):
                            await sdk.initialize()
                            prepared = await sdk.call_tool(
                                "prepare_learning_question", {"seed_id": seed_choice}
                            )
                            assert not prepared.is_error, prepared
                            seed_choice = prepared.structured_content["seed_id"]
                            searched = await sdk.call_tool(
                                "search_state_history",
                                {
                                    "seed_id": seed_choice,
                                    "questions": ["rollback ownership"],
                                    "source_reads": [source_key],
                                },
                            )
                            assert not searched.is_error, searched
                            initial_pages = question.current().source_read_pages
                            initial_page = initial_pages[0]
                            assert initial_page.source_locator == source_key
                            assert len(initial_page.evidence_ids) == 6
                            assert initial_page.next_offset == 6
                            self.initial_cursor = initial_pages[-1].next_offset
                            assert self.initial_cursor is not None
                            self.source_pages.extend(initial_pages)

                            async def read_source(locator, continuation=None):
                                result = await sdk.call_tool(
                                    "read_learning_source",
                                    {
                                        "seed_id": seed_choice,
                                        "source_locator": locator,
                                        "continuation": continuation,
                                    },
                                )
                                assert not result.is_error, result
                                self.source_pages.append(result.structured_content)
                                return result.structured_content

                            if read_mode == "same_spelling":
                                progress = searched.structured_content["source_read_progress"]
                                continuation = next(
                                    p["continuation"]
                                    for p in progress
                                    if p["source_locator"] == source_key
                                )
                                while continuation is not None:
                                    continuation = (await read_source(source_key, continuation))[
                                        "continuation"
                                    ]
                            elif read_mode == "alias":
                                prior = question.current().model_dump(mode="json")
                                with (
                                    patch.object(
                                        retrieval_postgres,
                                        "_exact_source_reads",
                                        wraps=retrieval_postgres._exact_source_reads,
                                    ) as wrong_offset_resolution,
                                    patch.object(
                                        loop._retrieval,
                                        "hydrate_evidence",
                                        side_effect=AssertionError("Hydrated invalid continuation"),
                                    ) as wrong_offset_hydration,
                                    pytest.raises(ValueError, match=r"next_offset \(6\)"),
                                ):
                                    # The preserved canonical reader still rejects a gap
                                    # before hydrating bodies. Current SDK authors instead
                                    # select an issued continuation and cannot supply positions.
                                    question.read_source(source_uri, offset=7)
                                wrong = await sdk.call_tool(
                                    "read_learning_source",
                                    {
                                        "seed_id": seed_choice,
                                        "source_locator": source_uri,
                                        "continuation": "unissued-page",
                                    },
                                )
                                assert wrong.is_error, wrong
                                assert "continuation issued" in " ".join(
                                    item.text for item in wrong.content
                                )
                                assert wrong_offset_resolution.call_count == 1
                                assert wrong_offset_hydration.call_count == 0
                                assert question.current().model_dump(mode="json") == prior
                                with (
                                    patch.object(
                                        retrieval_postgres,
                                        "_exact_source_reads",
                                        wraps=retrieval_postgres._exact_source_reads,
                                    ) as search_resolution,
                                    patch.object(
                                        loop._retrieval,
                                        "hydrate_evidence",
                                        side_effect=AssertionError("Repeated Search bodies"),
                                    ),
                                ):
                                    repeated = await sdk.call_tool(
                                        "search_state_history",
                                        {
                                            "seed_id": seed_choice,
                                            "questions": ["rollback ownership"],
                                            "source_reads": [source_uri],
                                        },
                                    )
                                assert not repeated.is_error, repeated
                                assert search_resolution.call_count == 1
                                assert question.current().model_dump(mode="json") == prior
                                with (
                                    patch.object(
                                        retrieval_postgres,
                                        "_exact_source_reads",
                                        wraps=retrieval_postgres._exact_source_reads,
                                    ) as resolution,
                                    patch.object(
                                        loop._retrieval,
                                        "hydrate_evidence",
                                        side_effect=AssertionError("Duplicate body read"),
                                    ) as hydration,
                                ):
                                    page = await read_source(source_uri)
                                # One current-authority resolution, zero repeated bodies,
                                # and no new issued context/explanation obligation.
                                assert resolution.call_count == 1 and hydration.call_count == 0
                                assert question.current().model_dump(mode="json") == prior
                                assert page["evidence_ids"] == list(initial_page.evidence_ids)
                                # Only the accepted navigation spelling differs. Even the
                                # embedded context, source bodies and frozen snapshot agree.
                                before = initial_page.model_dump(mode="json")
                                assert {
                                    k: v for k, v in before.items() if k != "source_locator"
                                } == {
                                    k: v
                                    for k, v in page.items()
                                    if k
                                    not in {
                                        "source_locator",
                                        "continuation",
                                        "session_time_budget",
                                        "seed_id",
                                    }
                                }
                                assert page["seed_id"] == seed_choice
                                # Tool time metadata is a live envelope, not part of the
                                # frozen source page; its clock must still be monotonic.
                                budget = page["session_time_budget"]
                                initial_budget = searched.structured_content["session_time_budget"]
                                assert budget["limit_seconds"] == initial_budget["limit_seconds"]
                                assert 0 <= budget["remaining_seconds"] <= budget["limit_seconds"]
                                assert (
                                    budget["elapsed_seconds"] >= initial_budget["elapsed_seconds"]
                                )
                                continuation = page["continuation"]
                                while continuation is not None:
                                    continuation = (await read_source(source_uri, continuation))[
                                        "continuation"
                                    ]

                            ids = searched.structured_content["eligible_entry_version_ids"]
                            for start in range(0, len(ids), 6):
                                material = await sdk.call_tool(
                                    "read_learning_material",
                                    {
                                        "seed_id": seed_choice,
                                        "entry_version_ids": ids[start : start + 6],
                                    },
                                )
                                assert not material.is_error, material

                            async def explain():
                                self.explanation_calls += 1
                                result = await sdk.call_tool(
                                    "finish_learning_explanation",
                                    {
                                        "seed_id": seed_choice,
                                        "explanation": "Retain the source-qualified account; "
                                        "no source record proves deployment readiness.",
                                    },
                                )
                                assert not result.is_error, result

                            await explain()
                            publication = _publication(question.current())
                            wire = handles.display(authored_capability_publication(publication))
                            first = await sdk.call_tool(
                                "publish_learning_capabilities",
                                {"seed_id": seed_choice, "publication": wire},
                            )
                            assert not first.is_error, first
                            self.first_publication = first.structured_content

                            # Complete the current corrective path, while preserving its
                            # first receipt for the intentionally red first-attempt law.
                            if self.first_publication["status"] == "needs_material":
                                for pending in self.first_publication["pending_reads"]:
                                    assert pending["kind"] == "source"
                                    continuation = pending["continuation"]
                                    while continuation is not None:
                                        self.correction_reads.append(
                                            {**pending, "continuation": continuation}
                                        )
                                        continuation = (
                                            await read_source(
                                                pending["source_locator"], continuation
                                            )
                                        )["continuation"]
                                await explain()
                                retried = await sdk.call_tool(
                                    "publish_learning_capabilities",
                                    {"seed_id": seed_choice, "publication": wire},
                                )
                                assert not retried.is_error, retried
                                self.corrected_publication = retried.structured_content
                                assert self.corrected_publication["status"] == "published"
                            else:
                                assert self.first_publication["status"] == "published"

                            output = self.test_learning_hypothesis(question.current())
                            settled = await sdk.call_tool(
                                "submit_learning_result",
                                {
                                    "seed_id": seed_choice,
                                    "result": handles.display(
                                        native_effect(output, question.current())
                                    ),
                                },
                            )
                            assert not settled.is_error, settled
                            self.scientific_result = settled.structured_content
                            assert self.scientific_result["status"] == "accepted"
                            self.final_pages = question.current().source_read_pages
                            self.completed_clients += 1

                    asyncio.run(drive())

            with patch("fyralis.providers.codex_cli.LearningHandles", return_value=handles):
                _drive(invoke, None, lambda _: question, resume_seed_ids=(seed_id,))

    model = Model()
    loop, frontier, request = _runtime(
        connection_factory,
        instant,
        evidence_ledger,
        object_registry,
        tenant,
        model,
        fallback_owner=True,
    )
    result = loop.run_pass_with_tools(frontier, request)
    assert model.completed_clients == 1 and result.status == "completed"
    assert {str(key) for page in model.final_pages for key in page.evidence_ids} == set(
        evidence_ids
    )
    assert len(result.outcomes[0].capability_writes) == 1
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.capability_versions"
        ).fetchone() == (1,)
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.capability_publications"
        ).fetchone() == (1,)
    fresh_model = ScientificModel()
    cold = restart(loop, fresh_model).run_pass_with_tools(frontier, request)
    assert cold.replayed and cold.outcomes == result.outcomes
    assert not fresh_model.discovery_requests and not fresh_model.hypothesis_requests

    if read_mode in {"same_spelling", "alias"}:
        legacy = model.hypothesis_requests[-1].model_dump(mode="json")
        for page in legacy["source_read_pages"]:
            page.pop("source_scope_id")
        for round_ in legacy["search_rounds"]:
            if round_.get("source_search"):
                round_["source_search"].pop("source_read_scopes", None)
        old = LearningHypothesisRequest.model_validate_json(json.dumps(legacy))
        assert old.model_dump(mode="json") == legacy
        with patch.object(
            loop._retrieval,
            "hydrate_evidence",
            side_effect=AssertionError("Rehydrated old immutable bodies"),
        ):
            loop._authorize_source_searches_many(request, (old,))
        assert old.model_dump(mode="json") == legacy
        with (
            patch.object(
                retrieval_postgres,
                "_exact_source_reads",
                wraps=retrieval_postgres._exact_source_reads,
            ) as resolutions,
            patch.object(
                loop._retrieval,
                "hydrate_evidence",
                side_effect=AssertionError("Legacy normalization acquired bodies"),
            ),
        ):
            normalized = loop._normalize_legacy_source_scopes(request, old)
            expected_scopes = {page.source_locator for page in old.source_read_pages}
            assert resolutions.call_count == len(expected_scopes)
            assert not incomplete_learning_reads(normalized)
            assert loop._normalize_legacy_source_scopes(request, normalized) is normalized
            assert resolutions.call_count == len(expected_scopes)
        assert old.model_dump(mode="json") == legacy
        if read_mode == "alias":
            with connection_factory() as connection:
                connection.execute(
                    "UPDATE evidence.items SET access_compartments=ARRAY['private']::text[] "
                    "WHERE tenant_id=%s AND evidence_id=%s",
                    (str(tenant), evidence_ids[-1]),
                )
            with pytest.raises(SemanticRunConflict, match="changed snapshot or visibility"):
                loop._normalize_legacy_source_scopes(request, old)
            with connection_factory() as connection:
                connection.execute(
                    "UPDATE evidence.items SET access_compartments=ARRAY[]::text[] "
                    "WHERE tenant_id=%s AND evidence_id=%s",
                    (str(tenant), evidence_ids[-1]),
                )
            assert not incomplete_learning_reads(loop._normalize_legacy_source_scopes(request, old))

    assert model.first_publication is not None
    if read_mode == "unfinished":
        assert model.first_publication["status"] == "needs_material"
        assert model.first_publication["code"] == "context_reads_incomplete"
        assert {k: v for k, v in model.correction_reads[0].items() if k != "continuation"} == {
            "kind": "source",
            "source_locator": source_key,
            "offset": model.initial_cursor,
        }
        assert model.correction_reads[0]["continuation"]
        assert model.explanation_calls == 2
    else:
        # The former alias guard demanded bare-key rereads despite complete URI pages.
        assert model.first_publication["status"] == "published", model.first_publication
        assert not model.correction_reads
        assert model.explanation_calls == 1


def test_legacy_raw_scope_checkpoint_resumes_through_cas_publication_and_cold_replay(
    connection_factory,
    instant,
    evidence_ledger,
    object_registry,
    tenant,
):
    root = "jira://offline/LEGACY-32"
    for index in range(25):
        commit_evidence(
            evidence_ledger,
            tenant,
            source="legacy-scope",
            item=str(index),
            locator=root if index == 0 else f"{root}/comment/{index:03}",
            content=f"Rollback qualification record {index}; readiness remains unverified.",
        )

    class Model(ScientificModel):
        def __init__(self):
            super().__init__()
            self.sessions = 0
            self.seed_id = None

        def run_learning_pass_with_tools(self, discovery, select, prepare, *, resume_seed_ids=None):
            self.sessions += 1
            self.seed_id = (resume_seed_ids or select(self.discover_learning(discovery)))[0]
            question = prepare(self.seed_id)
            if self.sessions == 1:
                question.search(("rollback ownership",), source_reads=("LEGACY-32",))
                assert question.current().source_read_pages[-1].next_offset == 6
                question.checkpoint_budget(
                    {
                        "tool": "read_learning_source",
                        "arguments": {
                            "source_locator": root,
                            "offset": 6,
                        },
                    }
                )
                return
            assert question.current().source_read_pages[0].source_scope_id is not None
            offset = 6
            while offset is not None:
                offset = question.read_source(root, offset=offset)["next_offset"]
            assert not incomplete_learning_reads(question.current())
            question.explain("The complete scoped records leave qualification unverified.")
            output = self.test_learning_hypothesis(question.current())
            assert question.submit(output)["status"] == "accepted"

    model = Model()
    loop, frontier, request = _runtime(
        connection_factory,
        instant,
        evidence_ledger,
        object_registry,
        tenant,
        model,
        fallback_owner=True,
    )
    assert loop.run_pass_with_tools(frontier, request).status == "budget_paused"
    with connection_factory() as connection:
        initial_context, initial_digest, issued = connection.execute(
            "SELECT initial_context,initial_digest,issued_context "
            "FROM semantic_runs.learning_conversations WHERE tenant_id=%s AND seed_id=%s",
            (str(tenant), model.seed_id),
        ).fetchone()
        # Recreate only the unacknowledged historical fixture shape. Initial
        # request bytes stay fixed; production/human data is never touched.
        for page in issued["source_read_pages"]:
            page.pop("source_scope_id")
            page["source_locator"] = root
        for round_ in issued["search_rounds"]:
            round_["source_search"].pop("source_read_scopes")
        digest = _digest(issued)
        connection.execute(
            "UPDATE semantic_runs.learning_conversations SET issued_context=%s::jsonb, "
            "issued_digest=%s WHERE tenant_id=%s AND seed_id=%s",
            (json.dumps(issued), digest, str(tenant), model.seed_id),
        )
        checkpoint = connection.execute(
            "SELECT budget_checkpoint FROM semantic_runs.learning_passes "
            "WHERE tenant_id=%s AND learning_run_id=%s",
            (str(tenant), str(frontier.learning_run_id)),
        ).fetchone()[0]
        checkpoint["issued_context_digests"][model.seed_id] = digest
        connection.execute(
            "UPDATE semantic_runs.learning_passes SET budget_checkpoint=%s::jsonb, "
            "budget_checkpoints=jsonb_build_array(%s::jsonb) "
            "WHERE tenant_id=%s AND learning_run_id=%s",
            (
                json.dumps(checkpoint),
                json.dumps(checkpoint),
                str(tenant),
                str(frontier.learning_run_id),
            ),
        )
    done = loop.run_pass_with_tools(frontier, request, resume_budget_paused=True)
    assert done.status == "completed" and model.sessions == 2
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT initial_context,initial_digest FROM semantic_runs.learning_conversations "
            "WHERE tenant_id=%s AND seed_id=%s",
            (str(tenant), model.seed_id),
        ).fetchone() == (initial_context, initial_digest)
    cold_model = ScientificModel()
    replay = restart(loop, cold_model).run_pass_with_tools(frontier, request)
    assert replay.replayed and replay.outcomes == done.outcomes
    assert not cold_model.discovery_requests and not cold_model.hypothesis_requests
