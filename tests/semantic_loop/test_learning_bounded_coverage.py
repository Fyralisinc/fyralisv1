"""Explicit bounded conclusions retain unread scope without claiming exhaustiveness."""

import asyncio
import json
import subprocess
from functools import partial
from pathlib import Path
from unittest.mock import patch

import pytest

from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.learning_handles import LearningHandles
from fyralis.semantic_loop.errors import SemanticRunConflict
from fyralis.semantic_loop.learning_assessment import LearningReadCoverage
from fyralis.semantic_loop.scientific_learning import learning_publication_readiness
from tests.retrieval.conftest import commit_evidence
from tests.semantic_loop.test_learning_publication_pending import restart
from tests.semantic_loop.test_learning_publication_prerequisites import _publication
from tests.support.capability_authoring import authored_capability_publication
from tests.support.learning_authored_replay import current_authored_arguments
from tests.support.native_mcp import client
from tests.support.observed_states import _seed_connected_observed_states
from tests.support.providers_learning_material import request_with_entries
from tests.support.semantic_loop_native_learning_effect import native_effect
from tests.support.semantic_loop_scientific_learning import ScientificModel, _runtime


def test_coverage_is_explicit_nonempty_and_legacy_omission_remains_strict():
    from fyralis.semantic_loop.scientific_learning import LearningHistoryReadReceipt

    context = request_with_entries().model_copy(
        update={
            "history_read_receipts": (
                LearningHistoryReadReceipt(
                    object_id="project",
                    after_sequence=0,
                    next_after_sequence=6,
                    entry_version_ids=("entry-0",),
                ),
            )
        }
    )
    for declaration in (
        None,
        LearningReadCoverage(mode="selected_scopes", limits=("Full scope needed.",)),
    ):
        assert (
            learning_publication_readiness(context, read_coverage=declaration)["status"]
            == "needs_material"
        )
    bounded = LearningReadCoverage(mode="bounded", limits=("Only the delivered page is assessed.",))
    assert learning_publication_readiness(context, read_coverage=bounded) is None
    with pytest.raises(ValueError):
        LearningReadCoverage(mode="bounded", limits=())
    with pytest.raises(ValueError):
        LearningReadCoverage(mode="invented", limits=("Untrusted declaration",))


@pytest.mark.parametrize("partial_history", [False, True])
def test_bounded_native_correction_withdrawal_contrary_page_publication_and_replay(
    connection_factory, instant, evidence_ledger, object_registry, tenant, partial_history
):
    locator = "jira://offline/BOUNDED-41"
    for i in range(13):
        commit_evidence(
            evidence_ledger,
            tenant,
            source="bounded-pages",
            item=str(i),
            locator=locator if i == 0 else f"{locator}/comment/{i:03}",
            content=(
                "A later contrary case waited despite assigned rollback ownership."
                if i == 6
                else f"Bounded source record {i}."
            ),
        )
    model = ScientificModel(investigate=True)
    with patch(
        "tests.support.semantic_loop_scientific_learning._seed_connected_observed_states",
        partial(_seed_connected_observed_states, owner_count=13 if partial_history else 3),
    ):
        loop, frontier, seed = _runtime(
            connection_factory,
            instant,
            evidence_ledger,
            object_registry,
            tenant,
            model,
            fallback_owner=True,
        )
    handles = LearningHandles()
    discovery = question = None
    replies = []

    def runner(command, prompt, workspace, timeout, environment, abort):
        async def invoke():
            async with client(command, environment) as sdk:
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
                sid = chosen.structured_content["seed_ids"][0]
                page = await sdk.call_tool(
                    "read_learning_source", {"seed_id": sid, "source_locator": locator}
                )
                assert page.structured_content["next_offset"] == 6
                if partial_history:
                    history = max(question.current().trajectories, key=lambda h: len(h.entries))
                    reference = handles.display(
                        {"entry_version_id": history.entries[0].entry_version_id}
                    )["entry_version_id"]
                    history_page = await sdk.call_tool(
                        "read_learning_history",
                        {
                            "seed_id": sid,
                            "entry_version_id": reference,
                        },
                    )
                    assert history_page.structured_content["next_after_sequence"] is not None
                payload = handles.display(
                    authored_capability_publication(_publication(question.current()))
                )
                envelope = {
                    "seed_id": sid,
                    "publication": payload,
                    "explanation": "The delivered State supports reported work. "
                    "The opened source family is only partly read.",
                }
                # Shape feedback must precede an unrelated scan prerequisite.
                bad = json.loads(json.dumps(envelope))
                bad["publication"]["changes"][0]["definition"]["steps"][0] = "Malformed step"
                rejected = await sdk.call_tool("publish_learning_capabilities", bad)
                assert rejected.structured_content["issues"][0]["path"].endswith("/steps/0")
                assert rejected.structured_content["remaining_corrections"] == 2
                wrong_quote = json.loads(json.dumps(envelope))
                wrong_quote["publication"]["changes"][0]["assessment"]["observations"][0][
                    "quote"
                ] = "Unsupported source view"
                quote = await sdk.call_tool("publish_learning_capabilities", wrong_quote)
                assert quote.structured_content["code"] == "submission_format_invalid"
                assert quote.structured_content["issues"][0]["path"].endswith("/quote")
                assert quote.structured_content["remaining_corrections"] == 1
                full = await sdk.call_tool("publish_learning_capabilities", envelope)
                assert full.structured_content["status"] == "needs_material"
                assert "remaining_corrections" not in full.structured_content
                coverage = {
                    "mode": "bounded",
                    "limits": [
                        "Only delivered records are assessed; later source pages remain unresolved."
                    ],
                }
                payload["read_coverage"] = coverage
                # Uncited acquired input remains part of privacy even with bounded semantics.
                with connection_factory() as c:
                    source = c.execute(
                        "SELECT evidence_id,access_compartments FROM evidence.items "
                        "WHERE source_locator=%s",
                        (locator,),
                    ).fetchone()
                    c.execute(
                        "UPDATE evidence.items SET access_compartments=%s WHERE evidence_id=%s",
                        (["withdrawn-bounded-input"], source[0]),
                    )
                try:
                    with pytest.raises(SemanticRunConflict, match="authorized"):
                        question.publish_capabilities(handles.decode(payload))
                finally:
                    with connection_factory() as c:
                        c.execute(
                            "UPDATE evidence.items SET access_compartments=%s WHERE evidence_id=%s",
                            (source[1], source[0]),
                        )
                published = await sdk.call_tool(
                    "publish_learning_capabilities", {"seed_id": sid, "publication": payload}
                )
                assert published.structured_content["status"] == "published"
                record = published.structured_content["capabilities"][0]["record"]
                assert record["read_coverage"] == coverage
                # Select the version actually issued by the native publication result.
                target = next(
                    choice
                    for choice, reference in published.structured_content[
                        "capability_choices"
                    ].items()
                    if reference
                    == {"capability_id": record["capability_id"], "version": record["version"]}
                )
                continued = await sdk.call_tool(
                    "publish_learning_capabilities",
                    {
                        "seed_id": sid,
                        "publication": {
                            "changes": [
                                {
                                    "operation": "episode",
                                    "key": "reported-followup",
                                    "target": target,
                                    "episode": {
                                        "key": "followup",
                                        "summary": "Another bounded report.",
                                        "step_status": {"report": "reported_done"},
                                        "support": payload["changes"][0]["assessment"][
                                            "observations"
                                        ],
                                    },
                                }
                            ],
                        },
                    },
                )
                assert continued.structured_content["status"] == "published", (
                    continued.structured_content
                )
                continued_record = continued.structured_content["capabilities"][0]["record"]
                assert continued_record["read_coverage"] == coverage
                # A later-page contradiction is acquired and changes the authored account.
                later = await sdk.call_tool(
                    "read_learning_source",
                    {
                        "seed_id": sid,
                        "source_locator": locator,
                        "continuation": page.structured_content["continuation"],
                    },
                )
                assert later.structured_content["next_offset"] == 12
                assert any(
                    "contrary case" in r["content"]
                    for r in later.structured_content["context"]["evidence"]
                )
                effect = handles.issue(
                    native_effect(
                        model.test_learning_hypothesis(question.current()), question.current()
                    )
                )
                effect["read_coverage"] = {
                    "mode": "selected_scopes",
                    "limits": ["This request needs all selected pages."],
                }
                waiting = await sdk.call_tool(
                    "submit_learning_result", {"seed_id": sid, "result": effect}
                )
                assert waiting.structured_content["status"] == "needs_material"
                effect["read_coverage"] = coverage
                settled = await sdk.call_tool(
                    "submit_learning_result",
                    {
                        "seed_id": sid,
                        "result": effect,
                        "explanation": "A later contrary case waited with an owner. "
                        "Ownership alone is not established as an explanation. "
                        "One source record remains unread; keep the question open.",
                    },
                )
                assert settled.structured_content["status"] == "accepted", settled
                replies.extend(
                    [
                        rejected.structured_content,
                        full.structured_content,
                        published.structured_content,
                        settled.structured_content,
                    ]
                )

        asyncio.run(invoke())
        abort()
        Path(command[command.index("--output-last-message") + 1]).write_text(
            '{"status":"completed"}'
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    provider = CodexCliProvider(
        CodexCliConfig(executable="/providers-disabled/codex"), tool_runner=runner
    )

    def drive(request, select, prepare, **options):
        nonlocal discovery
        discovery = request

        def capture(sid):
            nonlocal question
            question = prepare(sid)
            return question

        return provider.run_learning_pass_with_tools(request, select, capture)

    with (
        patch.object(model, "run_learning_pass_with_tools", side_effect=drive),
        patch("fyralis.providers.codex_cli.LearningHandles", return_value=handles),
    ):
        outcome = loop.run_pass_with_tools(frontier, seed)
    assert len(replies) == 4 and outcome.status == "completed"
    assert outcome.outcomes[0].disposition == "investigation"
    assert "later source pages remain unresolved" in outcome.outcomes[0].reason
    fresh = restart(loop, ScientificModel())
    replay = fresh.run_pass_with_tools(frontier, seed)
    assert replay.replayed and replay.outcomes == outcome.outcomes
    record = fresh.capabilities.get(
        seed.principal, outcome.outcomes[0].capability_writes[0], review=False
    ).record
    assert record.read_coverage.mode == "bounded" and record.read_coverage.limits
