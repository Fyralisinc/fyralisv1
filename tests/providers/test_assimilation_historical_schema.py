"""Historical read compatibility cannot bypass current structural validation."""

import asyncio
import copy

from fyralis.providers import belief_reconciliation_output_schema, joint_identity_schema
from fyralis.providers.codex_search_mcp import CodexSearchMcpServer
from fyralis.providers.native_joint_wire import expand
from fyralis.providers.state_review_session import StateReviewSession, compatible_submission_schema
from fyralis.semantic_loop import question_review
from tests.providers.test_interaction_contracts import sdk_client
from tests.providers.test_native_staging_consistency import _schema, proposal
from tests.support.draft_edit_choices import assess_fixture_support, draft_choice
from tests.support.providers_state_change_review import case


def compatible(request):
    historical = joint_identity_schema(
        belief_reconciliation_output_schema(
            request,
            dynamic_identity=True,
            contextual_participants=True,
        ),
        selector_mode=True,
        passage_mode=True,
    )
    return compatible_submission_schema(
        question_review.direct_schema(historical, request),
        historical,
    )


def test_registered_native_amendment_cannot_switch_into_a_historical_generation_wrapper():
    request, compact = proposal()
    full, wire = _schema(request)
    saved = []
    session = StateReviewSession(
        lambda: request, normalize=expand, schema=full, checkpoint=saved.append
    )
    server = CodexSearchMcpServer(
        lambda _: None,
        state_review_tools=session.tools,
        state_review_schema=wire,
    )

    async def drive():
        async with sdk_client(server) as sdk:
            accepted = (
                await assess_fixture_support(
                    sdk,
                    await sdk.call_tool(
                        "stage_state_changes",
                        {
                            "submission": compact,
                        },
                    ),
                )
            ).structured_content
            assert accepted["settled"]
            rejected = (
                await assess_fixture_support(
                    sdk,
                    await sdk.call_tool(
                        "amend_state_changes",
                        {
                            "amendment": {
                                "updates": [
                                    {
                                        "target": draft_choice(accepted, fields=("response",)),
                                        "fields": {
                                            "source_reviews": [
                                                {
                                                    "evidence": request.trigger_evidence_handles[
                                                        0
                                                    ].token,
                                                    "existing_answer_comparison": "No further State changes.",
                                                    "candidates": [],
                                                    "no_additional_changes_reason": "No additional question is needed.",
                                                }
                                            ]
                                        },
                                    }
                                ],
                            }
                        },
                    ),
                )
            ).structured_content
            assert not rejected["settled"]
            assert "historical source_reviews wrapper" in str(rejected)
            assert saved[-1]["payload"] == compact
            assert saved[-1]["last_settled"]["payload"] == compact
            fixed = (
                await assess_fixture_support(
                    sdk,
                    await sdk.call_tool(
                        "amend_state_changes",
                        {
                            "amendment": {
                                "updates": [
                                    {
                                        "target": draft_choice(
                                            rejected, fields=("current_answer",)
                                        ),
                                        "fields": {
                                            "current_answer": "Capacity is 15 jobs; approval remains unknown."
                                        },
                                    }
                                ],
                            }
                        },
                    ),
                )
            ).structured_content
            assert fixed["settled"], fixed

    with server:
        asyncio.run(drive())
    final = session.finalize({"result": {"done": True}})
    assert "source_reviews" not in final
    assert final["response"]["objects"][0]["beliefs"][0]["current_answer"] == (
        "Capacity is 15 jobs; approval remains unknown."
    )


def test_restored_historical_candidate_uses_canonical_schema_without_rewriting_saved_bytes():
    request, historical = case("Before", "Old rejected wording", existing=True)
    checkpoint = {"payload": historical, "feedback": {"settled": False}}
    original = copy.deepcopy(checkpoint)
    saved = []
    session = StateReviewSession(
        lambda: request, restored=checkpoint, schema=compatible(request), checkpoint=saved.append
    )
    server = CodexSearchMcpServer(lambda _: None, state_review_tools=session.tools)

    async def correct():
        async with sdk_client(server) as sdk:
            view = (await sdk.call_tool("read_state_draft", {"query": {}})).structured_content
            assert view["submission"] == historical
            fixed = (
                await assess_fixture_support(
                    sdk,
                    await sdk.call_tool(
                        "amend_state_changes",
                        {
                            "amendment": {
                                "updates": [
                                    {
                                        "target": draft_choice(view, fields=("current_answer",)),
                                        "fields": {"current_answer": "New supported wording"},
                                    }
                                ]
                            }
                        },
                    ),
                )
            ).structured_content
            assert fixed["settled"], fixed

    with server:
        asyncio.run(correct())
    assert checkpoint == original
    assert (
        saved[-1]["payload"]["source_reviews"][0]["candidates"][0]["current_answer"]
        == "New supported wording"
    )
    assert (
        session.finalize({"result": {"done": True}})["source_reviews"]
        == (saved[-1]["payload"]["source_reviews"])
    )


def test_historical_removal_cannot_bypass_the_current_canonical_shape():
    request, historical = case("Before", "Unused wording", existing=True)
    historical["source_reviews"][0].update(
        candidates=[],
        no_additional_changes_reason="The prior answer is closed.",
    )
    owner = request.objects[-1]
    historical["response"]["objects"] = [
        {
            "object": owner.object.token,
            "beliefs": [],
            "remove": [
                {
                    "belief": owner.beliefs[0].belief.token,
                    "disposition": "resolved",
                }
            ],
        }
    ]
    original = copy.deepcopy(historical)
    saved = []
    session = StateReviewSession(
        lambda: request,
        schema=compatible(request),
        checkpoint=saved.append,
    )
    rejected = session.stage_issued(historical)
    assert not rejected["settled"]
    assert "State submission" in str(rejected) and "violates" in str(rejected)
    assert saved[-1]["payload"] == original
    assert historical == original
    corrected = session.amend_issued(
        {
            "updates": [
                {
                    "target": draft_choice(rejected, fields=("belief", "disposition")),
                    "fields": {
                        "reason": "The cited current record establishes completion.",
                        "basis_evidence_handles": [request.trigger_evidence_handles[0].token],
                    },
                }
            ]
        }
    )
    assert corrected["settled"], corrected
    final = session.finalize({"result": {"done": True}})
    removal = final["response"]["objects"][0]["remove"][0]
    assert removal["belief"] == owner.beliefs[0].belief.token
    assert removal["basis_evidence_handles"] == [request.trigger_evidence_handles[0].token]
