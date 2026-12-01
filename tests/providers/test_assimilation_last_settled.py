"""Explicit selection of retained work uses host custody and fresh validation."""

import asyncio
import copy

import pytest

from fyralis.providers.codex_search_mcp import CodexSearchMcpServer
from fyralis.providers.state_review_session import StateReviewSession, draft_edit_schema
from tests.providers.test_native_staging_consistency import sdk_client
from tests.support.draft_edit_choices import assess_fixture_support, draft_choice
from tests.support.providers_state_change_review import case


def failed_edit(*, current=None, restored=None, checkpoints=None):
    request, good = case("Prior answer", "Good retained answer", existing=True)
    current = current if current is not None else [request]
    checkpoints = checkpoints if checkpoints is not None else []

    def validate(payload, context):
        if context.protocol_issue_codes:
            return ("current writer authority is unavailable",)
        answer = payload["source_reviews"][0]["candidates"][0]["current_answer"]
        return ("unsupported answer",) if answer == "Bad rejected answer" else ()

    session = StateReviewSession(
        lambda: current[0], validator=validate, checkpoint=checkpoints.append, restored=restored
    )
    if restored is None:
        accepted = session.stage_issued(good)
        assert accepted["settled"]
        target = draft_choice(accepted, fields=("current_answer",))
        rejected = session.amend_issued(
            {
                "updates": [
                    {
                        "target": target,
                        "fields": {"current_answer": "Bad rejected answer"},
                    }
                ]
            }
        )
        assert not rejected["settled"]
    return session, request, good, current, checkpoints


def test_read_catalog_and_explicit_restore_bind_exact_retained_candidate():
    session, _, good, _, checkpoints = failed_edit()
    bad_receipt = copy.deepcopy(checkpoints[-1])
    view = session.read_issued({"candidate": "last_settled"})
    assert view["submission"] == good
    choice = draft_choice(view, fields=("current_answer",))
    restored = session.amend_issued(
        {
            "candidate": "last_settled",
            "updates": [
                {
                    "target": choice,
                    "fields": {"current_answer": "Good retained answer"},
                }
            ],
        }
    )
    assert restored["settled"], restored
    assert session.finalize({"result": {"done": True}}) == good
    assert (
        bad_receipt["payload"]["source_reviews"][0]["candidates"][0]["current_answer"]
        == "Bad rejected answer"
    )
    assert bad_receipt["last_settled"]["payload"] == good
    assert checkpoints[-1]["payload"] == good


def test_restore_requires_a_current_display_and_changed_last_good_requires_a_new_read():
    session, _, _, _, _ = failed_edit()
    unavailable = session.amend_issued({"candidate": "last_settled", "updates": []})
    assert not unavailable["settled"] and "read_state_draft" in str(unavailable)
    session.read_issued({"candidate": "last_settled"})
    current = session.read_issued({})
    better = session.amend_issued(
        {
            "updates": [
                {
                    "target": draft_choice(current, fields=("current_answer",)),
                    "fields": {"current_answer": "Better supported answer"},
                }
            ]
        }
    )
    assert better["settled"]
    failed = session.amend_issued(
        {
            "updates": [
                {
                    "target": draft_choice(better, fields=("current_answer",)),
                    "fields": {"current_answer": "Bad rejected answer"},
                }
            ]
        }
    )
    assert not failed["settled"]
    stale = session.amend_issued({"candidate": "last_settled", "updates": []})
    assert not stale["settled"] and "read_state_draft" in str(stale)
    view = session.read_issued({"candidate": "last_settled"})
    assert (
        view["submission"]["source_reviews"][0]["candidates"][0]["current_answer"]
        == "Better supported answer"
    )
    assert session.amend_issued({"candidate": "last_settled", "updates": []})["settled"]


def test_cold_saved_approval_does_not_supply_a_restore_choice_or_current_authority():
    _, request, good, _, before = failed_edit()
    old_bad = copy.deepcopy(before[-1])
    restored, _, _, current, checkpoints = failed_edit(restored=old_bad)
    assert not restored.amend_issued({"candidate": "last_settled", "updates": []})["settled"]
    restored.read_issued({"candidate": "last_settled"})
    current[0] = request.model_copy(update={"protocol_issue_codes": ("writer_revoked",)})
    denied = restored.amend_issued({"candidate": "last_settled", "updates": []})
    assert not denied["settled"] and "authority" in str(denied)
    with pytest.raises(ValueError, match="pending"):
        restored.finalize({"result": {"done": True}})
    assert (
        old_bad["payload"]["source_reviews"][0]["candidates"][0]["current_answer"]
        == "Bad rejected answer"
    )
    assert checkpoints[-1]["last_settled"]["payload"] == good
    current[0] = request
    assert restored.amend_issued({"candidate": "last_settled", "updates": []})["settled"]
    assert restored.finalize({"result": {"done": True}}) == good


def test_registered_native_restore_choice_recovers_without_paths_or_model_digests():
    _, request, good, _, saved = failed_edit()
    session, _, _, current, _ = failed_edit(restored=copy.deepcopy(saved[-1]))
    server = CodexSearchMcpServer(lambda _: None, state_review_tools=session.tools)

    async def drive():
        async with sdk_client(server) as sdk:
            tools = {tool.name: tool for tool in (await sdk.list_tools()).tools}
            assert "refresh" not in tools
            assert "candidate" in str(tools["amend_state_changes"].input_schema)
            unavailable = (
                await assess_fixture_support(
                    sdk,
                    await sdk.call_tool(
                        "amend_state_changes",
                        {
                            "amendment": {
                                "candidate": "last_settled",
                                "updates": [],
                            }
                        },
                    ),
                )
            ).structured_content
            assert not unavailable["settled"] and "read_state_draft" in str(unavailable)
            read = (
                await sdk.call_tool(
                    "read_state_draft",
                    {
                        "query": {"candidate": "last_settled"},
                    },
                )
            ).structured_content
            assert read["submission"] == good
            current[0] = request.model_copy(
                update={
                    "protocol_issue_codes": ("writer_revoked",),
                }
            )
            denied = (
                await assess_fixture_support(
                    sdk,
                    await sdk.call_tool(
                        "amend_state_changes",
                        {
                            "amendment": {
                                "candidate": "last_settled",
                                "updates": [],
                            }
                        },
                    ),
                )
            ).structured_content
            assert not denied["settled"] and "authority" in str(denied)
            current[0] = request
            view = (
                await sdk.call_tool(
                    "read_state_draft",
                    {
                        "query": {"candidate": "last_settled"},
                    },
                )
            ).structured_content
            better = (
                await assess_fixture_support(
                    sdk,
                    await sdk.call_tool(
                        "amend_state_changes",
                        {
                            "amendment": {
                                "candidate": "last_settled",
                                "updates": [
                                    {
                                        "target": draft_choice(view, fields=("current_answer",)),
                                        "fields": {"current_answer": "Better supported answer"},
                                    }
                                ],
                            }
                        },
                    ),
                )
            ).structured_content
            assert better["settled"], better
            bad = (
                await assess_fixture_support(
                    sdk,
                    await sdk.call_tool(
                        "amend_state_changes",
                        {
                            "amendment": {
                                "updates": [
                                    {
                                        "target": draft_choice(better, fields=("current_answer",)),
                                        "fields": {"current_answer": "Bad rejected answer"},
                                    }
                                ],
                            }
                        },
                    ),
                )
            ).structured_content
            assert not bad["settled"]
            stale = (
                await assess_fixture_support(
                    sdk,
                    await sdk.call_tool(
                        "amend_state_changes",
                        {
                            "amendment": {
                                "candidate": "last_settled",
                                "updates": [],
                            }
                        },
                    ),
                )
            ).structured_content
            assert not stale["settled"] and "read_state_draft" in str(stale)
            latest = (
                await sdk.call_tool(
                    "read_state_draft",
                    {
                        "query": {"candidate": "last_settled"},
                    },
                )
            ).structured_content
            assert (
                latest["submission"]["source_reviews"][0]["candidates"][0]["current_answer"]
                == "Better supported answer"
            )
            reply = await assess_fixture_support(
                sdk,
                await sdk.call_tool(
                    "amend_state_changes",
                    {
                        "amendment": {
                            "candidate": "last_settled",
                            "updates": [],
                        }
                    },
                ),
            )
            assert not reply.is_error and reply.structured_content["settled"], reply

    with server:
        asyncio.run(drive())
    final = session.finalize({"result": {"done": True}})
    assert final["source_reviews"][0]["candidates"][0]["current_answer"] == (
        "Better supported answer"
    )
    assert draft_edit_schema()["properties"]["candidate"]["enum"] == ["last_settled"]
