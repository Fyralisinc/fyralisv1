"""Current native authors select meaning; fixed transport and edit types are host-owned."""

import asyncio
import copy
import json

import jsonschema

from fyralis.providers.codex_search_mcp import CodexSearchMcpServer
from fyralis.providers.identity_batch import (
    IdentityWireBatchDecisions,
    identity_wire_model_schema,
)
from fyralis.providers.native_joint_wire import expand
from fyralis.providers.state_review_session import StateReviewSession, draft_edit_schema
from tests.providers.test_native_joint_wire import _schema
from tests.providers.test_native_staging_consistency import proposal, sdk_client
from tests.support.draft_edit_choices import assess_fixture_support, draft_choice


def test_identity_current_omission_defaults_do_not_change_canonical_saved_decisions():
    current = {
        "sources": [
            {
                "source": "S1",
                "decisions": {
                    "proposals": [
                        {
                            "action": "match",
                            "mention": {"text": "Atlas", "passage": "S1/P1"},
                            "targets": ["S1/C1"],
                            "reason": "This occurrence refers to the issued project.",
                        }
                    ]
                },
            }
        ]
    }
    jsonschema.validate(current, identity_wire_model_schema())
    decoded = IdentityWireBatchDecisions.model_validate_json(json.dumps(current))
    assert decoded.finish is True
    assert decoded.sources[0].decisions.proposals[0].mention.choice is None
    historical = copy.deepcopy(current)
    historical["finish"] = True
    historical["sources"][0]["decisions"]["proposals"][0]["mention"]["choice"] = None
    assert IdentityWireBatchDecisions.model_validate_json(json.dumps(historical)) == decoded
    prefix = {**current, "finish": False}
    jsonschema.validate(prefix, identity_wire_model_schema())
    assert not IdentityWireBatchDecisions.model_validate_json(json.dumps(prefix)).finish


def test_typed_native_correction_preserves_siblings_and_current_authority():
    request, compact = proposal()
    owner = compact["response"]["objects"][0]
    sibling = copy.deepcopy(owner["beliefs"][0])
    sibling.update(stable_question="What remains uncertain?", current_answer="Approval is unknown.")
    owner["beliefs"].append(sibling)
    owner["beliefs"][0]["current_answer"] = "Unsupported claim."
    full, wire = _schema(request)
    contexts, saved = [], []
    revoked = [False]

    def validate(payload, _):
        if revoked[0]:
            return ("current source authority withdrawn",)
        answer = payload["response"]["objects"][0]["beliefs"][0]["current_answer"]
        return (
            ("unsupported answer; correct the selected entry",)
            if answer == "Unsupported claim."
            else ()
        )

    session = StateReviewSession(
        lambda: contexts.append(request) or request,
        normalize=expand,
        schema=full,
        validator=validate,
        checkpoint=saved.append,
    )
    server = CodexSearchMcpServer(
        lambda _: None,
        state_review_tools=session.tools,
        state_review_schema=wire,
    )

    async def drive():
        async with sdk_client(server) as sdk:
            rejected = await assess_fixture_support(
                sdk, await sdk.call_tool("stage_state_changes", {"submission": compact})
            )
            assert not rejected.is_error and not rejected.structured_content["settled"]
            target = draft_choice(
                rejected.structured_content,
                fields=("current_answer",),
                stable_question="What limits release?",
            )
            before = len(contexts)
            for fields in ({"current_answer": []}, {"draft_digest": "invented"}, {"beliefs": []}):
                malformed = await assess_fixture_support(
                    sdk,
                    await sdk.call_tool(
                        "amend_state_changes",
                        {
                            "amendment": {
                                "updates": [{"target": target, "fields": fields}],
                            }
                        },
                    ),
                )
                assert malformed.is_error, malformed
                assert len(contexts) == before
            stale = await assess_fixture_support(
                sdk,
                await sdk.call_tool(
                    "amend_state_changes",
                    {
                        "amendment": {
                            "updates": [
                                {"target": "Dforeign", "fields": {"current_answer": "Supported."}}
                            ],
                        }
                    },
                ),
            )
            assert not stale.is_error and not stale.structured_content["settled"]
            revoked[0] = True
            denied = await assess_fixture_support(
                sdk,
                await sdk.call_tool(
                    "amend_state_changes",
                    {
                        "amendment": {
                            "updates": [
                                {
                                    "target": target,
                                    "fields": {
                                        "current_answer": "Capacity is 14 jobs; approval remains unknown.",
                                    },
                                }
                            ],
                        }
                    },
                ),
            )
            assert not denied.is_error and not denied.structured_content["settled"]
            assert "authority withdrawn" in str(denied.structured_content)
            revoked[0] = False
            accepted = await assess_fixture_support(
                sdk, await sdk.call_tool("amend_state_changes", {"amendment": {}})
            )
            assert not accepted.is_error and accepted.structured_content["settled"], accepted

    with server:
        asyncio.run(drive())
    result = session.finalize({"result": {"done": True}})
    rows = result["response"]["objects"][0]["beliefs"]
    assert rows[0]["current_answer"] == "Capacity is 14 jobs; approval remains unknown."
    assert (
        rows[1]
        == expand({"response": {"objects": [{"beliefs": [sibling]}]}})["response"]["objects"][0][
            "beliefs"
        ][0]
    )
    assert saved[0]["payload"] == compact
    assert saved[0]["feedback"]["settled"] is False


def test_typed_additions_reuse_complete_native_row_contract():
    request, compact = proposal()
    _, wire = _schema(request)
    schema = draft_edit_schema(wire)
    row = compact["response"]["objects"][0]["beliefs"][0]
    amendment = {"additions": [{"target": "Dissued", "value": row}]}
    jsonschema.validate(amendment, schema)
    wrong = copy.deepcopy(amendment)
    wrong["additions"][0]["value"]["basis_evidence_handles"] = [False]
    try:
        jsonschema.validate(wrong, schema)
    except jsonschema.ValidationError:
        pass
    else:
        raise AssertionError("native addition must retain issued-reference types")


def test_explicit_retained_candidate_selection_needs_no_empty_edit_list():
    from tests.providers.test_assimilation_last_settled import failed_edit

    session, _, good, _, saved = failed_edit()
    before = copy.deepcopy(saved[-1])
    # A read cannot silently resume a previously rejected candidate.
    view = session.read_issued({"candidate": "last_settled"})
    assert view["submission"] == good
    assert saved[-1] == before
    assert session.amend_issued({"candidate": "last_settled"})["settled"]
    assert session.finalize({"result": {"done": True}}) == good
