"""Known source-review failures need trusted, exact-candidate approval, not an edit."""

import asyncio
import copy

import pytest

from fyralis.providers.codex_search_mcp import CodexSearchMcpServer
from fyralis.providers.state_review_session import StateReviewSession
from fyralis.semantic_loop import question_review
from tests.providers.test_interaction_contracts import sdk_client
from tests.support.draft_edit_choices import assess_fixture_support, draft_choice
from tests.support.providers_state_change_review import case

FAILURE = {
    "code": "source_attribution_incorrect",
    "error": "Both originals have the same reporter; review and correct the attribution.",
}
CORRECTED = "The same participant reported both observations."


def scenario(*, restored=None, current=None, checkpoints=None):
    request, archived = case("Prior observation", "Another participant reported it.")
    payload = question_review.normalize(archived, request)
    current = current if current is not None else [request]
    checkpoints = checkpoints if checkpoints is not None else []
    validations = []

    def validate(candidate, context):
        validations.append((copy.deepcopy(candidate), context))
        if context.protocol_issue_codes:
            return ("current source authority is unavailable",)
        return ()

    session = StateReviewSession(
        lambda: current[0],
        validator=validate,
        checkpoint=checkpoints.append,
        restored=restored,
    )
    if restored is None:
        assert session.stage_issued(payload)["settled"]
    return session, payload, current, checkpoints, validations


def answer(payload):
    return payload["response"]["objects"][0]["beliefs"][0]["current_answer"]


def edit(session, **fields):
    view = session.read_issued({})
    return session.amend_issued(
        {
            "updates": [
                {
                    "target": draft_choice(view, fields=tuple(fields)),
                    "fields": fields,
                }
            ]
        }
    )


def pending(session, result):
    assert not result["settled"], result
    assert "same reporter" in str(result)
    with pytest.raises(ValueError, match="pending"):
        session.finalize({"result": {"done": True}})


@pytest.mark.parametrize("change", ["empty", "unrelated", "answer", "replacement"])
def test_edit_cannot_discharge_known_source_review(change):
    session, original, _, checkpoints, _ = scenario()
    pending(session, session.require_source_review(FAILURE))
    if change == "empty":
        result = session.amend_issued({"updates": []})
    elif change == "unrelated":
        result = edit(session, consequence="This observation affects readiness.")
    elif change == "answer":
        result = edit(session, current_answer=CORRECTED)
    else:
        replacement = copy.deepcopy(original)
        replacement["response"]["objects"][0]["beliefs"][0]["current_answer"] = CORRECTED
        result = session.stage(replacement)
    pending(session, result)
    assert checkpoints[-1]["source_review"]["feedback"] == FAILURE
    assert "approved" not in checkpoints[-1]["source_review"]
    if change not in {"answer", "replacement"}:
        assert answer(session.read_issued({})["submission"]) == answer(original)


def test_only_exact_trusted_review_allows_corrected_candidate_acknowledgment():
    session, original, _, checkpoints, validations = scenario()
    pending(session, session.require_source_review(FAILURE))
    pending(session, edit(session, current_answer=CORRECTED))
    with pytest.raises(ValueError):
        session.approve_source_review(original)
    candidate = session.read_issued({})["submission"]
    before = len(validations)
    approved = session.approve_source_review(copy.deepcopy(candidate))
    assert approved["settled"], approved
    assert len(validations) > before
    assert checkpoints[-1]["source_review"]["feedback"] == FAILURE
    assert set(checkpoints[-1]["source_review"]["approved"]) == {"candidate", "context"}
    assert session.finalize({"result": {"done": True}}) == candidate
    assert answer(candidate) == CORRECTED
    assert answer(original) == "Another participant reported it."


def test_later_edit_invalidates_exact_approved_candidate():
    session, _, _, checkpoints, _ = scenario()
    session.require_source_review(FAILURE)
    edit(session, current_answer=CORRECTED)
    approved_candidate = session.read_issued({})["submission"]
    assert session.approve_source_review(approved_candidate)["settled"]
    pending(session, edit(session, consequence="A changed consequence needs review too."))
    with pytest.raises(ValueError):
        session.approve_source_review(approved_candidate)
    assert checkpoints[-1]["source_review"]["feedback"] == FAILURE
    current_candidate = session.read_issued({})["submission"]
    assert session.approve_source_review(current_candidate)["settled"]
    assert session.finalize({"result": {"done": True}}) == current_candidate


def test_changed_original_requires_new_review_even_when_proposal_is_unchanged():
    session, _, current, checkpoints, _ = scenario()
    session.require_source_review(FAILURE)
    edit(session, current_answer=CORRECTED)
    candidate = session.read_issued({})["submission"]
    assert session.approve_source_review(candidate)["settled"]
    original = current[0]
    first, *rest = original.evidence
    current[0] = original.model_copy(
        update={
            "evidence": (first.model_copy(update={"content": "The source was corrected."}), *rest),
        }
    )
    pending(session, session.amend_issued({"updates": []}))
    assert "approved" not in checkpoints[-1]["source_review"]
    # Returning to old bytes cannot revive an approval invalidated by new context.
    current[0] = original
    pending(session, session.amend_issued({"updates": []}))
    assert session.approve_source_review(candidate)["settled"]
    assert session.finalize({"result": {"done": True}}) == candidate


def test_new_failure_invalidates_old_approval_even_for_unchanged_candidate():
    session, _, _, checkpoints, _ = scenario()
    session.require_source_review(FAILURE)
    edit(session, current_answer=CORRECTED)
    candidate = session.read_issued({})["submission"]
    assert session.approve_source_review(candidate)["settled"]
    next_failure = {
        **FAILURE,
        "error": "The same reporter is now correct; review the unsupported concurrency claim.",
    }
    pending(session, session.require_source_review(next_failure))
    pending(session, session.amend_issued({"updates": []}))
    assert checkpoints[-1]["source_review"]["feedback"] == next_failure
    assert "approved" not in checkpoints[-1]["source_review"]
    assert session.approve_source_review(candidate)["settled"]
    assert session.finalize({"result": {"done": True}}) == candidate


@pytest.mark.parametrize("approved_before_restart", [False, True])
def test_cold_restore_preserves_review_and_current_authority(approved_before_restart):
    session, _, current, checkpoints, _ = scenario()
    session.require_source_review(FAILURE)
    edit(session, current_answer=CORRECTED)
    candidate = session.read_issued({})["submission"]
    if approved_before_restart:
        assert session.approve_source_review(candidate)["settled"]
    saved = copy.deepcopy(checkpoints[-1])
    restored, _, _, after, validations = scenario(
        restored=saved,
        current=current,
    )
    current[0] = current[0].model_copy(update={"protocol_issue_codes": ("revoked",)})
    denied = restored.amend_issued({"updates": []})
    assert not denied["settled"] and "authority" in str(denied)
    with pytest.raises(ValueError, match="pending"):
        restored.finalize({"result": {"done": True}})
    assert after[-1]["source_review"]["feedback"] == FAILURE
    assert validations
    current[0] = current[0].model_copy(update={"protocol_issue_codes": ()})
    retried = restored.amend_issued({"updates": []})
    if not approved_before_restart:
        pending(restored, retried)
    candidate = restored.read_issued({})["submission"]
    assert restored.approve_source_review(candidate)["settled"]
    assert restored.finalize({"result": {"done": True}}) == candidate
    assert saved["source_review"]["feedback"] == FAILURE


def test_last_settled_candidate_cannot_escape_new_review_failure():
    session, original, _, _, _ = scenario()
    session.require_source_review(FAILURE)
    edit(session, current_answer=CORRECTED)
    view = session.read_issued({"candidate": "last_settled"})
    assert view["submission"] == original
    selected = session.amend_issued({"candidate": "last_settled", "updates": []})
    pending(session, selected)
    assert answer(session.read_issued({})["submission"]) == answer(original)


def test_identity_rebase_and_terminal_reset_preserve_source_review():
    session, original, _, checkpoints, _ = scenario()
    session.require_source_review(FAILURE)
    rebased = session.rebase_after_identity_acceptance()
    assert rebased is not None
    pending(session, rebased)
    assert checkpoints[-1]["source_review"]["feedback"] == FAILURE
    session.restart_after_terminal_identity_rejection()
    pending(session, session.stage_issued(original))
    assert checkpoints[-1]["source_review"]["feedback"] == FAILURE
    pending(session, edit(session, current_answer=CORRECTED))
    corrected = session.read_issued({})["submission"]
    assert session.approve_source_review(corrected)["settled"]
    assert session.finalize({"result": {"done": True}}) == corrected


def test_actual_mcp_correction_needs_host_review_without_exposing_approval_tool():
    session, _, _, checkpoints, _ = scenario()
    session.require_source_review(FAILURE)
    server = CodexSearchMcpServer(lambda _: None, state_review_tools=session.tools)

    async def drive():
        async with sdk_client(server) as sdk:
            names = {tool.name for tool in (await sdk.list_tools()).tools}
            assert {"read_state_draft", "amend_state_changes"} <= names
            assert not any("approve" in name or "source_review" in name for name in names)
            view = (await sdk.call_tool("read_state_draft", {"query": {}})).structured_content
            assert "same reporter" in str(view)
            empty = (
                await assess_fixture_support(
                    sdk,
                    await sdk.call_tool(
                        "amend_state_changes",
                        {
                            "amendment": {"updates": []},
                        },
                    ),
                )
            ).structured_content
            pending(session, empty)
            correction = (
                await assess_fixture_support(
                    sdk,
                    await sdk.call_tool(
                        "amend_state_changes",
                        {
                            "amendment": {
                                "updates": [
                                    {
                                        "target": draft_choice(view, fields=("current_answer",)),
                                        "fields": {"current_answer": CORRECTED},
                                    }
                                ],
                            }
                        },
                    ),
                )
            ).structured_content
            pending(session, correction)
            current = (
                await sdk.call_tool(
                    "read_state_draft",
                    {
                        "query": {},
                    },
                )
            ).structured_content
            candidate = current["submission"]
            assert answer(candidate) == CORRECTED
            assert session.approve_source_review(candidate)["settled"]
            acknowledged = (
                await assess_fixture_support(
                    sdk,
                    await sdk.call_tool(
                        "amend_state_changes",
                        {
                            "amendment": {"updates": []},
                        },
                    ),
                )
            ).structured_content
            assert acknowledged["settled"], acknowledged
            return candidate

    with server:
        reviewed = asyncio.run(drive())
    assert session.finalize({"result": {"done": True}}) == reviewed
    assert checkpoints[-1]["source_review"]["approved"]
