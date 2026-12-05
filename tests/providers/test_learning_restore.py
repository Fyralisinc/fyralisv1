"""Same-session receiver recovery and exact selected-support delivery, no model/DB."""

import asyncio
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest

from fyralis.providers.codex_search_mcp import CodexSearchMcpServer
from fyralis.providers.codex_transport import NativeStageTerminal
from fyralis.providers.learning_material import LearningMaterialDelivery
from tests.providers.test_goal_context_pagination import connection
from tests.providers.test_learning_selection_preparation import _drive, _question
from tests.support.native_mcp import client
from tests.support.providers_learning_material import request_with_entries


def _through_sdk(tools, actor):
    with CodexSearchMcpServer(None, learning_pass_tools=tools) as server:
        command, environment = connection(server)
        command = tuple(
            "mcp_servers.fyralis_search.tool_timeout_sec=3"
            if value.startswith("mcp_servers.fyralis_search.tool_timeout_sec=")
            else value
            for value in command
        )

        async def run():
            async with client(command, environment) as sdk:
                await actor(sdk)

        try:
            asyncio.run(run())
        finally:
            server.raise_if_host_defect()


def _drive_observed_successor(actor, first, later):
    initial = first.initial.model_copy(
        update={
            "target_entry_version_id": None,
            "working_explanation": "This initial material is orientation.",
        }
    )
    settled = Mock()
    settled.return_value = {"status": "accepted", "outcome": {"disposition": "no_candidate"}}
    earlier = replace(
        first,
        initial=initial,
        current=lambda: initial,
        submit=settled,
        outcome=lambda: SimpleNamespace(disposition="no_candidate") if settled.called else None,
    )
    terminal = NativeStageTerminal()
    terminal.metered = True
    with patch("fyralis.providers.codex_cli.NativeStageTerminal", return_value=terminal):
        _drive(
            lambda tools: _through_sdk(tools, actor),
            Mock(return_value=("seed", "later")),
            lambda seed: earlier if seed == "seed" else later,
        )


async def _finish_orientation(sdk, first_id, later_id):
    settled = await sdk.call_tool(
        "submit_learning_result",
        {
            "seed_id": first_id,
            "result": {
                "decision": "no_candidate",
                "reason": "This initial material is orientation.",
            },
        },
    )
    assert not settled.is_error, settled
    assert settled.structured_content["status"] == "accepted", settled
    assert settled.structured_content["prepared_question"]["seed_id"] == later_id


def _selected_investigation(ids, entries):
    return {
        "decision": "investigation",
        "reason": "The selected report needs a bounded follow-up.",
        "observations": [
            {"entry_version_id": identifier, "quote": entry.statement[:2_000]}
            for identifier, entry in zip(ids, entries, strict=True)
        ],
        "next_needed": "Obtain a later observed outcome.",
        "novelty_reason": "The case-specific outcome remains unresolved.",
    }


def test_restore_resends_full_projection_without_rebuilding_acquired_records():
    import fyralis.providers.learning_material as material

    request = request_with_entries()
    history = request.trajectories[0]
    later = request.model_copy(
        update={
            "seed_id": "later",
            "trajectories": (
                history.model_copy(
                    update={
                        "entries": (
                            history.entries[0].model_copy(
                                update={
                                    "entry_version_id": "other-entry",
                                }
                            ),
                        ),
                    }
                ),
            ),
        }
    )
    delivery = LearningMaterialDelivery()
    with patch.object(material, "MaterialEntry", wraps=material.MaterialEntry) as build:
        first = delivery.context(request)
        delivery.context(later)
        count = build.call_count
        restored = delivery.context(request, restore=True)
        assert restored.index == first.index
        assert restored.index_update == "replace"
        assert restored.eligible_entry_version_ids == first.eligible_entry_version_ids
        assert restored.source_searches_update == "replace"
        assert restored.goal_context_update == "replace"
        assert restored.capability_context_update == "replace"
        assert build.call_count == count
        assert delivery.context(request).index == ()
        # Other lost questions must also reissue their contracts/metadata once.
        later_view = delivery.context(later)
        assert {row.entry_version_id for row in later_view.index} == {"other-entry"}
        assert set(later_view.eligible_entry_version_ids) == {"other-entry", "learned"}
        assert delivery.context(later).index == ()
        assert build.call_count == count


def test_native_restore_recovers_contracts_then_corrects_without_resetting_allowance():
    first = _question()
    context = first.initial.model_copy(
        update={
            "working_explanation": "The complete selected record supports no broader finding.",
            "target_entry_version_id": None,
        }
    )
    authorize = Mock()
    submit = Mock(return_value={"status": "accepted", "outcome": {"disposition": "no_candidate"}})
    question = replace(
        first,
        initial=context,
        current=lambda: context,
        authorize_context=authorize,
        submit=submit,
    )

    async def actor(sdk):
        tools = {tool.name: tool for tool in (await sdk.list_tools()).tools}
        assert tools["prepare_learning_question"].input_schema["properties"]["view"]["enum"] == [
            "changes",
            "restore",
        ]
        assert "bind_support" not in tools["read_learning_material"].input_schema["properties"]
        initial = (
            await sdk.call_tool("select_learning_questions", {"result": {"seeds": []}})
        ).structured_content["prepared_question"]
        repeated = await sdk.call_tool("prepare_learning_question", {"seed_id": "Q1"})
        assert repeated.structured_content["index"] == []
        assert "submission_schema" not in repeated.structured_content
        wrong = {"seed_id": "Q1", "result": {"decision": "unsupported", "reason": "Wrong effect"}}
        rejected = await sdk.call_tool("submit_learning_result", wrong)
        assert rejected.structured_content["remaining_corrections"] == 2

        authorize.side_effect = ValueError("Support was withdrawn")
        denied = await sdk.call_tool(
            "prepare_learning_question", {"seed_id": "Q1", "view": "restore"}
        )
        assert denied.is_error and "withdrawn" in denied.content[0].text
        authorize.side_effect = None
        # Simulate a receiver which lost every earlier schema/index, then recover
        # from the actual native response instead of copying host-private objects.
        restored = (
            await sdk.call_tool("prepare_learning_question", {"seed_id": "Q1", "view": "restore"})
        ).structured_content
        assert restored["index"] == initial["index"]
        assert restored["eligible_entry_version_ids"] == initial["eligible_entry_version_ids"]
        assert restored["submission_schema"] == initial["submission_schema"]
        assert restored["capability_publication_schema"] == initial["capability_publication_schema"]
        assert restored["index_update"] == "replace"
        assert restored["source_searches_update"] == "replace"
        assert restored["remaining_search_rounds"] == initial["remaining_search_rounds"]
        twice = await sdk.call_tool("submit_learning_result", wrong)
        assert twice.structured_content["remaining_corrections"] == 1
        accepted = await sdk.call_tool(
            "submit_learning_result",
            {
                "seed_id": "Q1",
                "result": {"decision": "no_candidate", "reason": "Preserve the bounded account."},
            },
        )
        assert accepted.structured_content["status"] == "accepted"
        assert submit.call_count == 1
        assert authorize.call_count == 2

    _drive(
        lambda tools: _through_sdk(tools, actor),
        Mock(return_value=("seed",)),
        Mock(return_value=question),
    )


def test_native_binding_selects_delivered_observed_bodies_without_attaching_unread_tail():
    first = _question()
    history = first.initial.trajectories[0]
    entries = tuple(
        entry.model_copy(update={"statement": "Complete selected report. " * 700})
        if index < 2
        else entry
        for index, entry in enumerate(history.entries)
    )
    first_context = first.initial.model_copy(
        update={
            "trajectories": (history.model_copy(update={"entries": entries}),),
        }
    )
    current = [
        first_context.model_copy(
            update={
                "seed_id": "later",
                "target_entry_version_id": None,
                "active_synthesized_entries": (),
                "working_explanation": "The selected report supports a bounded follow-up.",
                "trajectories": (history.model_copy(update={"entries": entries[-1:]}),),
            }
        )
    ]
    bound = []
    authorize = Mock()
    accepted = Mock(
        return_value={"status": "accepted", "outcome": {"disposition": "investigation"}}
    )
    binding_allowed = [False]

    def bind(ids):
        if not binding_allowed[0]:
            raise ValueError("Selected support was withdrawn")
        bound.append(ids)
        selected = tuple(entry for entry in entries if entry.entry_version_id in ids)
        existing = current[0].trajectories[0]
        current[0] = current[0].model_copy(
            update={
                "trajectories": (
                    existing.model_copy(
                        update={
                            "entries": (*existing.entries, *selected),
                        }
                    ),
                ),
            }
        )

    later = replace(
        first,
        initial=current[0],
        current=lambda: current[0],
        authorize_material=authorize,
        bind_material=bind,
        submit=accepted,
    )

    async def actor(sdk):
        selection = (
            await sdk.call_tool("select_learning_questions", {"result": {"seeds": []}})
        ).structured_content
        selected = selection["prepared_question"]
        first_id, later_id = selection["seed_ids"]
        premature = await sdk.call_tool("prepare_learning_question", {"seed_id": later_id})
        assert premature.is_error and "Finish the current question" in premature.content[0].text
        await _finish_orientation(sdk, first_id, later_id)
        ids = [row["entry_version_id"] for row in selected["index"] if row["kind"] == "observed"][
            :2
        ]
        ordinary = await sdk.call_tool(
            "read_learning_material",
            {
                "seed_id": later_id,
                "entry_version_ids": ids,
            },
        )
        assert not ordinary.is_error, ordinary
        page = ordinary.structured_content
        assert page["support_eligible_entry_version_ids"] == []
        assert len(page["entries"]) == 1
        assert page["remaining_entry_version_ids"] == ids[1:]
        assert not bound
        unread = await sdk.call_tool(
            "submit_learning_result",
            {
                "seed_id": later_id,
                "result": _selected_investigation(ids, entries[:2]),
            },
        )
        assert unread.structured_content["code"] == "observations_not_read"
        assert not bound and not accepted.called
        result = _selected_investigation(ids[:1], entries[:1])
        denied = await sdk.call_tool(
            "submit_learning_result",
            {
                "seed_id": later_id,
                "result": result,
            },
        )
        assert denied.structured_content["status"] == "rejected"
        assert "withdrawn" in denied.structured_content["reason"]
        assert not bound and not accepted.called
        assert {e.entry_version_id for e in current[0].trajectories[0].entries} == {"entry-5"}
        binding_allowed[0] = True
        completed = await sdk.call_tool(
            "submit_learning_result",
            {
                "seed_id": later_id,
                "result": result,
            },
        )
        assert not completed.is_error, completed
        assert completed.structured_content["status"] == "accepted", completed
        assert bound == [("entry-0",)]
        assert accepted.call_count == 1
        assert "entry-1" not in {
            entry.entry_version_id for entry in current[0].trajectories[0].entries
        }
        # Read checks and selected-support binding retain their separate fresh authority.
        authorize.assert_called_once_with(("entry-0", "entry-1"))
        assert (
            accepted.call_args.args[0].assessment.cases[0].observations[0].quote
            == entries[0].statement[:2_000]
        )

    _drive_observed_successor(actor, replace(first, initial=first_context), later)


def test_binding_metadata_growth_preserves_every_selected_complete_body():
    first = _question()
    original = first.initial
    history = original.trajectories[0]
    current = [
        original.model_copy(
            update={
                "seed_id": "later",
                "target_entry_version_id": None,
                "active_synthesized_entries": (),
                "working_explanation": "The selected reports retain their original qualifications.",
                "trajectories": (history.model_copy(update={"entries": history.entries[-1:]}),),
            }
        )
    ]
    bound = []
    authorize = Mock()
    accepted = Mock(
        return_value={"status": "accepted", "outcome": {"disposition": "investigation"}}
    )

    def bind(ids):
        bound.append(ids)
        selected = tuple(
            entry.model_copy(update={"source_lineage_ids": ("source-" + "x" * 40_000,)})
            for entry in history.entries
            if entry.entry_version_id in ids
        )
        current[0] = current[0].model_copy(
            update={
                "trajectories": (
                    history.model_copy(
                        update={
                            "entries": (*current[0].trajectories[0].entries, *selected),
                        }
                    ),
                ),
            }
        )

    later = replace(
        first,
        initial=current[0],
        current=lambda: current[0],
        authorize_material=authorize,
        bind_material=bind,
        submit=accepted,
    )

    async def actor(sdk):
        selection = (
            await sdk.call_tool("select_learning_questions", {"result": {"seeds": []}})
        ).structured_content
        packet = selection["prepared_question"]
        first_id, later_id = selection["seed_ids"]
        await _finish_orientation(sdk, first_id, later_id)
        ids = [r["entry_version_id"] for r in packet["index"] if r["kind"] == "observed"][:2]
        result = await sdk.call_tool(
            "read_learning_material",
            {
                "seed_id": later_id,
                "entry_version_ids": ids,
            },
        )
        assert not result.is_error, result
        page = result.structured_content
        assert [e["entry_version_id"] for e in page["entries"]] == ids
        assert page["support_eligible_entry_version_ids"] == []
        assert page["remaining_entry_version_ids"] == []
        assert not bound
        completed = await sdk.call_tool(
            "submit_learning_result",
            {
                "seed_id": later_id,
                "result": _selected_investigation(ids, history.entries[:2]),
            },
        )
        assert not completed.is_error, completed
        assert completed.structured_content["status"] == "accepted", completed
        assert bound == [("entry-0", "entry-1")]
        authorize.assert_called_once_with(("entry-0", "entry-1"))
        assert [e["statement"] for e in page["entries"]] == [
            e.statement for e in history.entries[:2]
        ]
        selected = accepted.call_args.args[0].assessment.cases[0].observations
        assert [(o.entry_version_id, o.quote) for o in selected] == [
            (e.entry_version_id, e.statement[:2_000]) for e in history.entries[:2]
        ]
        assert {e.entry_version_id for e in current[0].trajectories[0].entries} >= {
            "entry-0",
            "entry-1",
        }

    _drive_observed_successor(actor, first, later)


def test_publication_review_restore_reissues_only_its_closed_research_contract():
    first = _question()
    authorize = Mock()
    review = {
        "phase": "publication_review",
        "seed_id": "seed",
        "question": "Existing question",
        "acknowledged_response": {"decision": "investigation"},
        "candidates": [],
        "access_compartments": [],
        "instruction": "Review only the pending admission.",
    }
    question = replace(first, publication_review=review, authorize_context=authorize)

    def actor(tools):
        first_view = tools["prepare_learning_question"]({"seed_id": "Q1"})
        assert "submission_schema" not in tools["prepare_learning_question"]({"seed_id": "Q1"})
        restored = tools["prepare_learning_question"]({"seed_id": "Q1", "view": "restore"})
        assert restored == first_view
        assert restored["phase"] == "publication_review"
        assert "index" not in restored and "capability_publication_schema" not in restored
        authorize.assert_called_once()

    _drive(actor, Mock(), Mock(return_value=question), resume_seed_ids=("seed",))


def test_invalid_restore_view_does_not_clear_existing_delivery():
    def actor(tools):
        tools["select_learning_questions"]({"result": {"seeds": []}})
        with pytest.raises(ValueError, match="changes or restore"):
            tools["prepare_learning_question"]({"seed_id": "Q1", "view": "unknown"})
        again = tools["prepare_learning_question"]({"seed_id": "Q1"})
        assert again["index"] == [] and "submission_schema" not in again

    _drive(actor, Mock(return_value=("seed",)), Mock(return_value=_question()))
