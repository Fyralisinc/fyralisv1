"""Selected evidence compiles to native support without a model binding ritual."""

import json
from dataclasses import replace
from unittest.mock import Mock

import pytest

from tests.providers.test_learning_restore import _through_sdk
from tests.providers.test_learning_selection_preparation import _drive, _question


def test_all_discovery_producers_derive_ordinals_from_the_authored_order():
    from fyralis.providers.codex_cli import (
        CodexCliConfig,
        CodexCliProvider,
        _learning_discovery_from_wire,
        _learning_discovery_schema,
    )
    from fyralis.semantic_loop.scientific_learning import (
        LearningDiscoveryRequest,
        LearningFrontierEntry,
    )

    request = LearningDiscoveryRequest(
        learning_run_id="host-owned-order",
        frontier_entries=(
            LearningFrontierEntry(
                learning_sequence=1,
                entry_id="entry",
                entry_version_id="observed",
                object_id="project",
                object_name="Project",
                dimension="progress",
                statement="A bounded reported change needs investigation.",
            ),
        ),
    )
    payload = {
        "seeds": [
            {
                "hypothesis": "Which observed change matters?",
                "why_useful": "Distinguish outcomes.",
                "focus_object_ids": ["project"],
                "source_entry_version_ids": ["observed"],
            }
        ]
    }
    fields = _learning_discovery_schema(request)["properties"]["seeds"]["items"]["properties"]
    assert "ordinal" not in fields
    direct = _learning_discovery_from_wire(payload)
    provider = CodexCliProvider(CodexCliConfig())
    provider._run_structured_stage = Mock(return_value=json.dumps(payload).encode())
    standalone = provider.discover_learning(request)
    assert standalone == direct and standalone.seeds[0].ordinal == 1


def test_wrong_kind_uses_native_frozen_repair_after_valid_related_context_binds():
    first = _question()
    history = first.initial.trajectories[0]
    selected = history.entries[1]
    current = [
        first.initial.model_copy(
            update={
                "seed_id": "later",
                "target_entry_version_id": None,
                "trajectories": (history.model_copy(update={"entries": history.entries[:1]}),),
                "working_explanation": "The report leaves a bounded open question.",
            }
        )
    ]
    bound, accepted = [], []

    def bind(ids):
        bound.append(ids)
        assert ids == (selected.entry_version_id,)
        current[0] = current[0].model_copy(
            update={
                "trajectories": (
                    history.model_copy(update={"entries": (*history.entries[:1], selected)}),
                )
            }
        )

    def submit(output):
        accepted.append(output)
        return {"status": "accepted", "outcome": {"disposition": "investigation"}}

    later = replace(
        first, initial=current[0], current=lambda: current[0], bind_material=bind, submit=submit
    )

    async def actor(sdk):
        full = (
            await sdk.call_tool(
                "select_learning_questions",
                {
                    "result": {"seeds": []},
                },
            )
        ).structured_content["prepared_question"]
        choice = [e["entry_version_id"] for e in full["index"] if e["kind"] == "observed"][1]
        read = await sdk.call_tool(
            "read_learning_material",
            {
                "seed_id": full["seed_id"],
                "entry_version_ids": [choice],
            },
        )
        assert not read.is_error, read
        view = (
            await sdk.call_tool(
                "prepare_learning_question",
                {
                    "seed_id": "later",
                },
            )
        ).structured_content
        effect = {
            "decision": "investigation",
            "reason": "The reported result needs follow-up.",
            "observations": [
                {
                    "entry_version_id": next(
                        entry["entry_version_id"]
                        for entry in full["index"]
                        if entry["kind"] == "synthesized"
                    ),
                    "quote": selected.statement,
                }
            ],
            "related_entry_version_ids": [choice],
            "next_needed": "Obtain a later observed result.",
            "novelty_reason": "The selected dated result remains unresolved.",
        }
        denied = (
            await sdk.call_tool(
                "submit_learning_result",
                {
                    "seed_id": view["seed_id"],
                    "result": effect,
                },
            )
        ).structured_content
        assert denied["remaining_repairs"] == 1, denied
        assert denied["repair"]["issues"][0]["path"] == "/observations/0/entry_version_id"
        assert bound == [(selected.entry_version_id,)] and not accepted
        effect["observations"][0]["entry_version_id"] = choice
        result = (
            await sdk.call_tool(
                "submit_learning_result",
                {
                    "seed_id": view["seed_id"],
                    "result": effect,
                },
            )
        ).structured_content
        assert result["status"] == "accepted", result
        assert len(bound) == 1 and len(accepted) == 1
        assert accepted[0].assessment.related_entry_version_ids == (selected.entry_version_id,)

    _drive(
        lambda tools: _through_sdk(tools, actor),
        Mock(return_value=("seed", "later")),
        Mock(side_effect=lambda seed: first if seed == "seed" else later),
    )


@pytest.mark.parametrize("withdraw_then_restore", [False, True])
@pytest.mark.parametrize("include_related", [False, True])
@pytest.mark.parametrize("whole_record", [False, True])
def test_chosen_read_observation_binds_only_it_before_effect_and_completes(
    withdraw_then_restore,
    include_related,
    whole_record,
):
    first = _question()
    history = first.initial.trajectories[0]
    selected = history.entries[1]
    related = history.entries[2]
    expected_binding = (selected.entry_version_id,) + (
        (related.entry_version_id,) if include_related else ()
    )
    current = [
        first.initial.model_copy(
            update={
                "seed_id": "later",
                "target_entry_version_id": None,
                "active_synthesized_entries": (),
                "trajectories": (history.model_copy(update={"entries": history.entries[:1]}),),
                "working_explanation": "The selected report is bounded; later outcomes are unknown.",
            }
        )
    ]
    bound, accepted = [], []
    allowed = [True]

    def bind(identifiers):
        if not allowed[0]:
            raise ValueError("Selected observed support was withdrawn")
        bound.append(identifiers)
        assert identifiers == expected_binding
        current[0] = current[0].model_copy(
            update={
                "trajectories": (
                    history.model_copy(
                        update={
                            "entries": (
                                *history.entries[:1],
                                selected,
                                *((related,) if include_related else ()),
                            )
                        }
                    ),
                )
            }
        )

    def submit(output):
        accepted.append(output)
        return {"status": "accepted", "outcome": {"disposition": "investigation"}}

    later = replace(
        first, initial=current[0], current=lambda: current[0], bind_material=bind, submit=submit
    )

    async def actor(sdk):
        full = (
            await sdk.call_tool(
                "select_learning_questions",
                {
                    "result": {"seeds": []},
                },
            )
        ).structured_content["prepared_question"]
        chosen = next(
            e["entry_version_id"]
            for e in full["index"]
            if e["entry_version_id"] != full["eligible_entry_version_ids"][0]
            and e["kind"] == "observed"
        )
        # A known index choice without its complete body is insufficient. Reading
        # neither endorses the observation nor expands another question's scope.
        view = (
            await sdk.call_tool(
                "prepare_learning_question",
                {
                    "seed_id": "later",
                },
            )
        ).structured_content
        effect = {
            "decision": "investigation",
            "reason": "The reported change needs follow-up.",
            "observations": [{"entry_version_id": chosen, "quote": selected.statement}],
            "next_needed": "Obtain a later observed result.",
            "novelty_reason": "This is the selected case-specific unresolved result.",
        }
        if whole_record:
            effect["observations"][0].pop("quote")
        if include_related:
            related_choice = [
                e["entry_version_id"] for e in full["index"] if e["kind"] == "observed"
            ][2]
            effect["related_entry_version_ids"] = [related_choice]
        needs = (
            await sdk.call_tool(
                "submit_learning_result",
                {
                    "seed_id": view["seed_id"],
                    "result": effect,
                },
            )
        ).structured_content
        assert needs["code"] == "observations_not_read", needs
        assert not bound and not accepted
        read = await sdk.call_tool(
            "read_learning_material",
            {
                "seed_id": full["seed_id"],
                "entry_version_ids": [chosen],
            },
        )
        assert not read.is_error, read
        body = read.structured_content
        assert body["entries"][0]["statement"] == selected.statement
        if include_related:
            read = await sdk.call_tool(
                "read_learning_material",
                {
                    "seed_id": full["seed_id"],
                    "entry_version_ids": [related_choice],
                },
            )
            assert not read.is_error, read
            assert read.structured_content["entries"][0]["statement"] == related.statement
        assert not bound and not accepted
        if withdraw_then_restore:
            allowed[0] = False
            denied = await sdk.call_tool(
                "submit_learning_result",
                {
                    "seed_id": view["seed_id"],
                    "result": effect,
                },
            )
            assert denied.structured_content["status"] == "rejected"
            assert "withdrawn" in denied.structured_content["reason"]
            assert not bound and not accepted
            allowed[0] = True
        result = (
            await sdk.call_tool(
                "submit_learning_result",
                {
                    "seed_id": view["seed_id"],
                    "result": effect,
                },
            )
        ).structured_content
        assert result["status"] == "accepted", result
        assert bound == [expected_binding]
        assert len(accepted) == 1
        observation = accepted[0].assessment.cases[0].observations[0]
        assert observation.entry_version_id == selected.entry_version_id
        assert selected.statement == observation.quote
        assert {
            ref.entry_version_id
            for case in accepted[0].assessment.cases
            for ref in case.observations
        } == {selected.entry_version_id}
        assert accepted[0].assessment.related_entry_version_ids == (
            (related.entry_version_id,) if include_related else ()
        )
        assert {e.entry_version_id for h in current[0].trajectories for e in h.entries} == {
            history.entries[0].entry_version_id,
            *expected_binding,
        }

    _drive(
        lambda tools: _through_sdk(tools, actor),
        Mock(return_value=("seed", "later")),
        Mock(side_effect=lambda seed: first if seed == "seed" else later),
    )
