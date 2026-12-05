"""Only lookup tools and the versioned direct wire are exposed to the atomic model."""

import asyncio
import copy
import json
import subprocess
from pathlib import Path

import jsonschema
import pytest

from fyralis.providers import CodexCliConfig, CodexCliProvider, CodexCliTimeout
from fyralis.providers.codex_cli import (
    _atomic_joint_prompt,
    _atomic_joint_repair_payload,
    _atomic_joint_repair_prompt,
    _atomic_joint_target_payload,
    _atomic_joint_target_prompt,
    _belief_reconciliation_output_schema,
    _belief_reconciliation_payload,
    _mcp_command_config,
    _native_joint_payload,
)
from fyralis.providers.identity_batch import joint_identity_schema
from fyralis.providers.native_joint_repair import apply as apply_context_repair
from fyralis.providers.native_joint_repair import apply_targets, target_schema
from fyralis.providers.native_joint_repair import schema as context_repair_schema
from fyralis.semantic_loop import RunCapability, SemanticToolName, reconciliation_request
from fyralis.semantic_loop.question_review import direct_schema
from tests.providers.shared_identity_fixture import SharedFixture
from tests.providers.test_goal_reconciliation import request as goal_request
from tests.support.draft_edit_choices import assess_fixture_support, draft_choice
from tests.support.native_mcp import client, reference_choices
from tests.support.providers_question_review import fixture
from tests.support.providers_shared_identity_core import final


def _issued_fixture():
    """The old contract fake used h_created_1 without ever issuing it."""
    from tests.support.providers_native_belief_search import native_turn

    shared = SharedFixture()
    owner = (
        native_turn()
        .context.resolved_objects[0]
        .model_copy(
            update={
                "handle": shared.object.model_copy(update={"token": "h_created_1"}),
                "canonical_name": "Project Lantern",
            }
        )
    )
    evidence = shared.turn.context.visible_evidence[0].model_copy(
        update={"bound_object_handles": (owner.handle,)}
    )
    shared.turn = shared.turn.model_copy(
        update={
            "object_state_target_handles": (owner.handle,),
            "context": shared.turn.context.model_copy(
                update={
                    "resolved_objects": (owner,),
                    "visible_evidence": (evidence,),
                }
            ),
        }
    )
    assert tuple(item.object for item in reconciliation_request(shared.turn).objects) == (
        owner.handle,
    )
    return shared


def test_atomic_tool_configuration_has_lookup_without_identity_write() -> None:
    config = _mcp_command_config(
        "http://localhost/search",
        "TOKEN",
        600,
        identity_lookup_enabled=True,
        goal_lookup_enabled=True,
        evidence_read_enabled=True,
    )
    rendered = " ".join(config)
    assert "lookup_objects" in rendered
    assert "lookup_goals" in rendered
    assert "read_evidence" in rendered
    assert "apply_identity_decisions" not in rendered
    assert "stage_state_changes" not in rendered


def test_exhausted_search_budget_removes_callable_search() -> None:
    config = _mcp_command_config(
        "http://localhost/search",
        "TOKEN",
        600,
        identity_lookup_enabled=True,
        evidence_read_enabled=True,
        search_enabled=False,
    )
    assert "search_memory" not in " ".join(config)
    prompt = _atomic_joint_prompt(
        reconciliation_request(SharedFixture().turn, identity_pending=True),
        [{"source": "S1", "passages": []}],
        goal_lookup_enabled=False,
        investigation_lookup_enabled=False,
        repair_feedback={"code": "proposal_review_requires_full_repair"},
        search_enabled=False,
    )
    assert "Callable tools: read_evidence, lookup_objects, stage_state_changes," in prompt


def test_native_prompt_has_one_tool_inventory_and_correct_basis_contract() -> None:
    request = reconciliation_request(SharedFixture().turn, identity_pending=True)
    prompt = _atomic_joint_prompt(
        request,
        [{"source": "S1", "passages": [{"handle": "S1/P1", "text": "Lantern"}]}],
        goal_lookup_enabled=True,
        investigation_lookup_enabled=True,
        repair_feedback=None,
    )
    assert "Use no tools" not in prompt
    assert "PURSUITS BEFORE STAGING" not in prompt
    assert (
        "Callable tools: search_memory, read_evidence, lookup_objects, stage_state_changes, "
        "amend_state_changes, read_state_draft, lookup_goals, lookup_investigations." in prompt
    )
    assert "State and Goal basis fields cite issued Evidence handles, not passage handles" in prompt
    assert "identity_sources=" in prompt
    assert "## Investigations" in prompt
    assert "select_investigation_id" in prompt
    assert "evidence_handles:[<issued trigger Evidence>]" in prompt
    assert "Never convert an inv_ ID into an ih_ handle" in prompt
    assert "Selection uses the existing activation budget" in prompt
    assert (
        "Staging checks the unpublished draft's structure, issued references and required "
        "source reads." in prompt
    )
    assert "one fresh atomic canonical admission and publication" in prompt
    assert "with all writes rolled back" not in prompt


def test_complete_investigation_catalog_is_available_on_first_joint_call() -> None:
    request = reconciliation_request(SharedFixture().turn, identity_pending=True)
    catalog = {
        "complete": True,
        "total": 1,
        "items": [
            {
                "investigation_id": "inquiry-existing",
                "question": "What blocks access?",
                "resolution_need": "An access decision",
                "access_compartments": (),
            }
        ],
    }
    prompt = _atomic_joint_prompt(
        request,
        [{"source": "S1", "passages": []}],
        goal_lookup_enabled=False,
        investigation_lookup_enabled=True,
        initial_investigation_catalog=catalog,
        repair_feedback=None,
    )
    assert "OPEN_INVESTIGATION_CATALOG_JSON_BEGIN" in prompt
    assert '"investigation_id":"inquiry-existing"' in prompt


def test_native_payload_defines_each_object_and_evidence_once() -> None:
    request, _ = fixture()
    original = _belief_reconciliation_payload(request)
    native = _native_joint_payload(request)
    definitions = {item["handle"]: item for item in native["object_catalog"]}
    assert definitions
    assert native["evidence"] == original["evidence"]
    for owner in native["objects"]:
        assert owner["object"] in definitions
        assert not {"kind", "canonical_name", "aliases"} & owner.keys()
        for belief in owner["current_beliefs"]:
            assert "basis_preview" not in belief
            assert set(belief.get("basis_evidence_handles", ())) <= {
                item["handle"] for item in native["evidence"]
            }


def test_atomic_wire_requires_passage_and_contextual_fields() -> None:
    request = reconciliation_request(SharedFixture().turn, identity_pending=True)
    schema = direct_schema(
        joint_identity_schema(
            _belief_reconciliation_output_schema(
                request, dynamic_identity=True, contextual_participants=True
            ),
            selector_mode=True,
            passage_mode=True,
        ),
        request,
    )
    mention = schema["$defs"]["IdentityWireMention"]
    assert "passage" in mention["properties"]
    assert mention["properties"]["passage"] == {"type": "string", "minLength": 1}
    assert mention["properties"]["quote"] == {"type": "null"}
    response = next(
        item
        for item in schema["properties"]["response"]["anyOf"]
        if "objects" in item["properties"]
    )
    belief = response["properties"]["objects"]["items"]["properties"]["beliefs"]["items"]
    assert "contextual_objects" in belief["properties"]


@pytest.mark.parametrize("search_rounds", [0, 1])
def test_atomic_provider_stages_in_one_native_author_turn(search_rounds) -> None:
    fixture = _issued_fixture()
    turn = fixture.turn.model_copy(
        update={
            "remaining_search_rounds": search_rounds,
            "allowed_tools": tuple(
                tool
                for tool in fixture.turn.allowed_tools
                if search_rounds or tool is not SemanticToolName.SEARCH_MEMORY
            ),
        }
    )
    calls = []

    def runner(command, prompt, workspace, timeout, environment, abort=None):
        calls.append((command, prompt))
        assert "mcp_servers.fyralis_search.tool_timeout_sec=96.0" in command
        assert timeout == (216 if search_rounds else 120)
        assert "A Done ticket does not settle a wider pursuit" in prompt
        assert "missing raw test logs do not undo the source's reported scoped completion" in prompt
        assert "the original passage must attribute a consequential role" in prompt
        assert "without inventing a personal role" in prompt
        visible_schema = json.loads(
            prompt.split("NATIVE_STAGE_SUBMISSION_SCHEMA_JSON_BEGIN\n")[1].split(
                "\nNATIVE_STAGE_SUBMISSION_SCHEMA_JSON_END"
            )[0]
        )
        final_variant = next(
            item
            for item in visible_schema["properties"]["response"]["anyOf"]
            if "objects" in item["properties"]
        )
        assert final_variant["properties"]["kind"]["const"] == "finalize"
        submission = {"identity_batch": None, **final()}
        submission["response"].pop("no_change_evidence_handles")
        submission["response"].pop("investigation_assessment")
        belief = submission["response"]["objects"][0]["beliefs"][0]
        belief.pop("belief")
        belief.pop("inherit_prior_support")
        belief["contextual_objects"] = []
        submission = reference_choices(reconciliation_request(turn, identity_pending=True)).display(
            submission
        )
        jsonschema.validate(submission, visible_schema)

        async def stage():
            async with client(command, environment) as sdk:
                tools = await sdk.list_tools()
                tool = next(item for item in tools.tools if item.name == "stage_state_changes")
                assert tool.input_schema["properties"]["submission"] == visible_schema
                receipt = await assess_fixture_support(
                    sdk, await sdk.call_tool("stage_state_changes", {"submission": submission})
                )
                assert receipt.structured_content.get("settled"), receipt.structured_content
                return {"result": {"done": True}}

        Path(command[command.index("--output-last-message") + 1]).write_text(
            json.dumps(asyncio.run(stage()))
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    provider = CodexCliProvider(CodexCliConfig(), tool_runner=runner)
    result = provider.propose_atomic_joint_batch(
        turn,
        [{"source": "S1", "passages": [{"handle": "S1/P1", "start": 0, "end": 20}]}],
        fixture.search,
        lambda _: {},
        lambda: turn,
        validate_atomic_joint=lambda value: None,
    )
    assert result["identity_batch"] is None
    assert len(calls) == 1
    command, prompt = calls[0]
    enabled = next(part for part in command if "enabled_tools=" in part)
    assert "lookup_objects" in enabled
    assert ("search_memory" in enabled) is bool(search_rounds)
    assert "apply_identity_decisions" not in enabled + prompt
    assert "stage_state_changes" in enabled and "amend_state_changes" in enabled
    assert "identity_sources=" in prompt


def test_atomic_corrector_exposes_the_selected_goal_replacement_schema() -> None:
    shared = _issued_fixture()
    turn = shared.turn.model_copy(
        update={
            "capabilities": shared.turn.capabilities | {RunCapability.GOAL},
            "allowed_tools": (*shared.turn.allowed_tools, SemanticToolName.UPDATE_GOAL),
            "state_discovery_omissions": (
                "additional_authorized_state_scopes_not_in_current_mutation_head",
            ),
        }
    )
    goal = {
        "operation": "add",
        "goal": None,
        "owner": "h_created_1",
        "desired_state": "Deliver the Lantern checkpoint by August 7.",
        "standing": "inferred",
        "grounded_objects": [],
        "contextual_objects": [],
        "basis_evidence": ["h_trigger"],
        "inherit_prior_support": False,
        "close_reason": None,
        "reason": "The source describes the delivery pursuit.",
    }
    previous = {
        "identity_batch": None,
        "response": {
            "kind": "finalize",
            "objects": [],
            "open_investigations": [],
            "investigation_decisions": [],
            "goal_updates": [goal],
        },
    }
    feedback = {
        "code": "core_goal_participation_gap",
        "targets": [
            {"path": "/response/goal_updates/0", "kind": "goal_row"},
        ],
    }
    repair = {
        "full_repair_required": False,
        "edits": [
            {
                "path": "/response/goal_updates/0",
                "replacement": {
                    **goal,
                    "reason": "The original milestone requires continuing delivery work.",
                },
            },
        ],
    }
    calls = []

    def runner(command, prompt, workspace, timeout, environment, abort=None):
        calls.append(prompt)
        packet = json.loads(
            prompt.split("PROPOSAL_TARGET_REVIEW_JSON_BEGIN\n")[1].split(
                "\nPROPOSAL_TARGET_REVIEW_JSON_END"
            )[0]
        )
        assert packet["state_discovery_omissions"] == list(turn.state_discovery_omissions)
        assert "only changed current_beliefs entries" in prompt
        visible_schema = json.loads(
            prompt.split("NATIVE_STAGE_SUBMISSION_SCHEMA_JSON_BEGIN\n")[1].split(
                "\nNATIVE_STAGE_SUBMISSION_SCHEMA_JSON_END"
            )[0]
        )
        # The current initial schema still carries semantic Goal content, while
        # correction selects the issued draft entry instead of a positional path.
        final_schema = next(
            branch
            for branch in visible_schema["properties"]["response"]["anyOf"]
            if "goal_updates" in branch["properties"]
        )
        add = next(
            row
            for row in final_schema["properties"]["goal_updates"]["items"]["anyOf"]
            if row["properties"]["operation"]["const"] == "add"
        )
        assert {"owner", "desired_state", "basis_evidence"} <= set(add["required"])
        assert "edits" not in visible_schema["properties"]

        async def stage():
            async with client(command, environment) as sdk:
                tools = await sdk.list_tools()
                tool = next(item for item in tools.tools if item.name == "stage_state_changes")
                assert tool.input_schema["properties"]["submission"] == visible_schema
                draft = (await sdk.call_tool("read_state_draft", {"query": {}})).structured_content
                receipt = await assess_fixture_support(
                    sdk,
                    await sdk.call_tool(
                        "amend_state_changes",
                        {
                            "amendment": {
                                "updates": [
                                    {
                                        "target": draft_choice(draft, fields=("desired_state",)),
                                        "fields": {
                                            "reason": repair["edits"][0]["replacement"]["reason"]
                                        },
                                    }
                                ],
                            }
                        },
                    ),
                )
                assert receipt.structured_content["settled"], receipt
                return {"result": {"done": True}}

        Path(command[command.index("--output-last-message") + 1]).write_text(
            json.dumps(asyncio.run(stage()))
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    provider = CodexCliProvider(CodexCliConfig(), tool_runner=runner)
    corrected = provider.review_atomic_joint_proposal(
        turn,
        previous,
        feedback,
        validate_atomic_joint=lambda _: None,
        current_turn=lambda: turn,
    )
    assert corrected["response"]["goal_updates"][0] == repair["edits"][0]["replacement"]
    assert len(calls) == 1


@pytest.mark.parametrize("corrector", [False, True], ids=["author", "corrector"])
@pytest.mark.parametrize(
    "historical",
    [False, "full-wire", "direct-defaults"],
    ids=["current-wire", "saved-full-wire", "saved-direct-defaults"],
)
def test_atomic_saved_checkpoint_is_automatically_delivered_and_revalidated(corrector, historical):
    shared = _issued_fixture()
    previous = {"identity_batch": None, **final()}
    if historical != "full-wire":
        previous["response"].pop("no_change_evidence_handles")
        previous["response"].pop("investigation_assessment")
    previous["response"]["objects"][0]["beliefs"][0]["contextual_objects"] = []
    if historical:
        # Earlier full-wire drafts used the decoder's empty participant default.
        previous["response"]["objects"][0]["beliefs"][0].pop("contextual_objects")
    submission = copy.deepcopy(previous)
    belief = submission["response"]["objects"][0]["beliefs"][0]
    belief.pop("belief")
    belief.pop("inherit_prior_support")
    if not corrector and not historical:
        belief["current_answer"] += " Preserve the complete draft across restart." * 715
    # A new author still uses the strict current tool. Historical bytes enter
    # only through the existing saved-draft or selected-correction readers.
    submission["response"].pop("no_change_evidence_handles", None)
    submission["response"].pop("investigation_assessment", None)
    if historical and not corrector:
        submission["response"]["objects"][0]["beliefs"][0]["contextual_objects"] = []
    feedback = {
        "code": "joint_response_invalid",
        "targets": [
            {"path": "/response/objects/0/object", "kind": "object_owner"},
        ],
    }
    if corrector:
        submission = {
            "full_repair_required": False,
            "edits": [
                {"path": "/response/objects/0/object", "replacement": "S1/N1"},
            ],
        }
    checkpoints, validations = [], []

    def validate(payload):
        validations.append(copy.deepcopy(payload))

    def invoke(runner, restored=None):
        provider = CodexCliProvider(CodexCliConfig(), tool_runner=runner)
        options = {
            "validate_atomic_joint": validate,
            "state_checkpoint": checkpoints.append,
            "restored_state": restored,
        }
        if corrector:
            return provider.review_atomic_joint_proposal(
                shared.turn,
                previous,
                feedback,
                current_turn=lambda: shared.turn,
                **options,
            )
        return provider.propose_atomic_joint_batch(
            shared.turn,
            [{"source": "S1", "passages": []}],
            shared.search,
            lambda _: {},
            lambda: shared.turn,
            **options,
        )

    def lost_terminal(command, prompt, workspace, timeout, environment, abort=None):
        assert ("NATIVE DRAFT RECOVERY" in prompt) is corrector
        choices = reference_choices(reconciliation_request(shared.turn, identity_pending=True))

        async def stage():
            async with client(command, environment) as sdk:
                if corrector:
                    draft = (
                        await sdk.call_tool("read_state_draft", {"query": {}})
                    ).structured_content
                    assert draft["edit_targets"]
                    receipt = await assess_fixture_support(
                        sdk,
                        await sdk.call_tool("amend_state_changes", {"amendment": {"updates": []}}),
                    )
                else:
                    receipt = await assess_fixture_support(
                        sdk,
                        await sdk.call_tool(
                            "stage_state_changes", {"submission": choices.display(submission)}
                        ),
                    )
                assert receipt.structured_content["settled"], receipt

        asyncio.run(stage())
        raise subprocess.TimeoutExpired(command, timeout)

    with pytest.raises(CodexCliTimeout):
        invoke(lost_terminal)
    saved = copy.deepcopy(checkpoints[-1])
    assert saved == checkpoints[-1]
    if historical and not corrector:
        from fyralis.providers.state_review_session import StateReviewSession

        old_checkpoints = []
        old_session = StateReviewSession(
            lambda: reconciliation_request(shared.turn, identity_pending=True),
            checkpoint=old_checkpoints.append,
        )
        assert old_session.stage(previous)["settled"]
        saved = copy.deepcopy(old_checkpoints[-1])
    old_digest = saved["feedback"]["draft_digest"]
    before = len(validations)
    assert before > 0

    def premature_terminal(command, prompt, workspace, timeout, environment, abort=None):
        assert "NATIVE DRAFT RECOVERY" in prompt
        Path(command[command.index("--output-last-message") + 1]).write_text(
            json.dumps({"result": {"reviewed_draft": old_digest}})
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    with pytest.raises(ValueError, match="not issued in this conversation"):
        invoke(premature_terminal, saved)
    # The old digest cannot acknowledge the draft, even though reopening now
    # revalidates it automatically before the author receives the full packet.
    assert len(validations) > before
    before = len(validations)

    def recover(command, prompt, workspace, timeout, environment, abort=None):
        packet = json.loads(
            prompt.split("NATIVE DRAFT RECOVERY JSON BEGIN\n")[1].split(
                "\nNATIVE DRAFT RECOVERY JSON END"
            )[0]
        )
        choices = reference_choices(reconciliation_request(shared.turn, identity_pending=True))
        assert choices.decode(packet["submission"]) == saved["payload"]
        if not corrector:
            assert "BELIEF_RECONCILIATION_REQUEST_JSON_BEGIN" not in prompt
            checks = packet.get("source_support_checks", [])
            if checks:
                allowed = json.loads(
                    prompt.split("ALLOWED_ORIGINALS_BY_CHECK\n", 1)[1].splitlines()[0]
                )
                originals = json.loads(
                    prompt.split("ISSUED_SOURCE_ORIGINALS\n", 1)[1].splitlines()[0]
                )
                issued = {row["handle"] for row in originals}
                assert issued == {row["evidence"] for row in packet["source_support_originals"]}
                assert all(row["content"] for row in originals)
                assert allowed == {
                    row["target"]: sorted(set(row["basis_evidence_handles"]) & issued)
                    for row in checks
                }
                assert all(allowed.values())
        if historical and not corrector:
            # Old drafts lacked the current source support decisions. Recovery
            # must deliver the whole draft with the current unmet requirements.
            assert packet["feedback"]["settled"] is False
            assert packet["requires_validation"]

            async def correct():
                async with client(command, environment) as sdk:
                    receipt = await assess_fixture_support(
                        sdk,
                        await sdk.call_tool("amend_state_changes", {"amendment": {"updates": []}}),
                    )
                    assert receipt.structured_content["settled"], receipt

            asyncio.run(correct())
        else:
            assert packet["settled"] is True
        if not corrector and not historical:
            assert len(json.dumps(packet).encode()) > 31_000
        Path(command[command.index("--output-last-message") + 1]).write_text(
            json.dumps({"result": {"done": True}})
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    result = invoke(recover, saved)
    assert len(validations) > before
    from fyralis.providers.native_joint_wire import expand

    assert validations[-1] == result == expand(saved["payload"])
    if historical and not corrector:
        assert saved == {
            k: v for k, v in checkpoints[-1].items() if k != "source_support_assessments"
        }
    else:
        assert saved == checkpoints[-1]
    assert checkpoints[-1]["source_support_assessments"]


def test_context_review_keeps_unchanged_rows_and_rejects_bad_edits() -> None:
    previous = {"identity_batch": None, **final()}
    first = previous["response"]["objects"][0]["beliefs"][0]
    first["contextual_objects"] = []
    previous["response"]["objects"][0]["beliefs"].append(
        {**first, "stable_question": "Who owns the rollout?", "current_answer": "Nora."}
    )
    previous["response"]["objects"].append(
        {"object": "h_unrelated", "beliefs": [{**first}], "remove": []}
    )
    feedback = {
        "new_state": [{"object": "h_created_1", "topic": first["stable_question"]}],
        "new_goals": [],
    }
    read = {"h_trigger"}
    assert (
        apply_context_repair(
            previous,
            {
                "full_repair_required": False,
                "identity_edits": [],
                "state_edits": [],
                "goal_edits": [],
            },
            feedback=feedback,
            readable_evidence=read,
        )
        == previous
    )
    assert (
        apply_context_repair(
            previous,
            {
                "full_repair_required": True,
                "identity_edits": [],
                "state_edits": [],
                "goal_edits": [],
            },
            feedback=feedback,
            readable_evidence=read,
        )
        is None
    )
    replacement = {**first, "current_answer": "Project Lantern's milestone is August 9."}
    repair = {
        "full_repair_required": False,
        "identity_edits": [],
        "state_edits": [{"object_index": 0, "belief_index": 0, "replacement": replacement}],
        "goal_edits": [],
    }
    changed = apply_context_repair(previous, repair, feedback=feedback, readable_evidence=read)
    assert changed is not None
    assert changed["response"]["objects"][0]["beliefs"][0]["current_answer"].endswith("August 9.")
    assert previous["response"]["objects"][0]["beliefs"][0]["current_answer"].endswith("August 7.")
    assert (
        changed["response"]["objects"][0]["beliefs"][1]
        == previous["response"]["objects"][0]["beliefs"][1]
    )
    assert changed["response"]["objects"][1] == previous["response"]["objects"][1]
    revealed_feedback = {
        **feedback,
        "new_state": [{**feedback["new_state"][0], "belief": "h_existing_belief"}],
    }
    revision = {**replacement, "belief": "h_existing_belief"}
    revised = apply_context_repair(
        previous,
        {
            **repair,
            "state_edits": [{"object_index": 0, "belief_index": 0, "replacement": revision}],
        },
        feedback=revealed_feedback,
        readable_evidence=read,
    )
    assert revised is not None
    assert revised["response"]["objects"][0]["beliefs"][0]["belief"] == "h_existing_belief"
    for bad, message in (
        (
            {
                **repair,
                "state_edits": [{"object_index": 0, "belief_index": 1, "replacement": replacement}],
            },
            "unrelated",
        ),
        (
            {
                **repair,
                "state_edits": [{"object_index": 1, "belief_index": 0, "replacement": replacement}],
            },
            "unrelated",
        ),
        ({**repair, "state_edits": [repair["state_edits"][0]] * 2}, "repeated"),
        (
            {
                **repair,
                "state_edits": [{"object_index": 0, "belief_index": 0, "replacement": None}],
            },
            "complete replacement",
        ),
        (
            {
                **repair,
                "state_edits": [
                    {
                        "object_index": 0,
                        "belief_index": 0,
                        "replacement": {**replacement, "basis_evidence_handles": ["h_unread"]},
                    }
                ],
            },
            "not delivered",
        ),
        (
            {
                **repair,
                "state_edits": [
                    {
                        "object_index": 0,
                        "belief_index": 0,
                        "replacement": {**replacement, "belief": "h_other"},
                    }
                ],
            },
            "revealed belief",
        ),
        ({"full_repair_required": False, "object_edits": [], "goal_edits": []}, "invalid shape"),
    ):
        with pytest.raises(ValueError, match=message):
            apply_context_repair(previous, bad, feedback=feedback, readable_evidence=read)


def test_context_review_goal_edits_are_scoped_and_keep_siblings() -> None:
    previous = {"identity_batch": None, **final()}
    goal = {
        "operation": "add",
        "goal": None,
        "owner": "h_created_1",
        "desired_state": "Complete the Lantern checkpoint.",
        "standing": "declared",
        "grounded_objects": ["h_created_1"],
        "contextual_objects": [],
        "basis_evidence": ["h_trigger"],
        "inherit_prior_support": False,
        "close_reason": None,
        "reason": "The source names this pursuit.",
    }
    unrelated = {**goal, "owner": "h_unrelated", "desired_state": "Ship another project."}
    previous["response"]["goal_updates"] = [goal, unrelated]
    feedback = {
        "new_state": [],
        "new_goals": [
            {
                "handle": "h_existing_goal",
                "owner": "h_created_1",
                "desired_state": "Complete the Lantern checkpoint.",
            }
        ],
    }
    replacement = {
        **goal,
        "operation": "revise",
        "goal": "h_existing_goal",
        "owner": None,
    }
    request = goal_request()
    joint = direct_schema(
        joint_identity_schema(
            _belief_reconciliation_output_schema(
                request, dynamic_identity=True, contextual_participants=True
            ),
            selector_mode=True,
            passage_mode=True,
        ),
        request,
    )
    goal_schema = context_repair_schema(joint, previous, feedback)["properties"]["goal_edits"]
    assert goal_schema["maxItems"] == 1
    for canonical_row in (goal, replacement):
        jsonschema.validate(canonical_row, goal_schema["items"]["properties"]["replacement"])
    repair = {
        "full_repair_required": False,
        "identity_edits": [],
        "state_edits": [],
        "goal_edits": [{"index": 0, "replacement": replacement}],
    }
    changed = apply_context_repair(
        previous, repair, feedback=feedback, readable_evidence={"h_trigger"}
    )
    assert changed is not None
    assert changed["response"]["goal_updates"] == [replacement, unrelated]
    assert previous["response"]["goal_updates"][0] == goal
    with pytest.raises(ValueError, match="unrelated"):
        apply_context_repair(
            previous,
            {**repair, "goal_edits": [{"index": 1, "replacement": replacement}]},
            feedback=feedback,
            readable_evidence={"h_trigger"},
        )
    with pytest.raises(ValueError, match="revealed Goal"):
        apply_context_repair(
            previous,
            {**repair, "goal_edits": [{"index": 0, "replacement": goal}]},
            feedback=feedback,
            readable_evidence={"h_trigger"},
        )
    wrong_goal_feedback = {
        **feedback,
        "new_goals": [
            *feedback["new_goals"],
            {
                "handle": "h_wrong_goal",
                "owner": "h_unrelated",
                "desired_state": "Ship another project.",
            },
        ],
    }
    with pytest.raises(ValueError, match="revealed Goal"):
        apply_context_repair(
            previous,
            {
                **repair,
                "goal_edits": [
                    {
                        "index": 0,
                        "replacement": {
                            **replacement,
                            "goal": "h_wrong_goal",
                        },
                    }
                ],
            },
            feedback=wrong_goal_feedback,
            readable_evidence={"h_trigger"},
        )


def test_atomic_provider_reviews_new_context_without_resending_batch() -> None:
    fixture = SharedFixture()
    calls = []
    previous = {"identity_batch": None, **final()}
    feedback = {
        "code": "new_context_requires_review",
        "new_state": [{"object": "h_created_1", "topic": "What changed?"}],
        "new_goals": [],
    }

    def runner(command, prompt, workspace, timeout):
        schema_path = Path(command[command.index("--output-schema") + 1])
        calls.append((prompt, json.loads(schema_path.read_text())))
        Path(command[command.index("--output-last-message") + 1]).write_text(
            json.dumps(
                {
                    "full_repair_required": False,
                    "identity_edits": [],
                    "state_edits": [],
                    "goal_edits": [],
                }
            )
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    provider = CodexCliProvider(CodexCliConfig(), runner=runner)
    provider.supports_atomic_joint_staging = False  # Historical patch codec component.
    assert provider.review_atomic_joint_proposal(fixture.turn, previous, feedback) == previous
    assert len(calls) == 1
    prompt, schema = calls[0]
    assert "PROPOSAL_REVIEW_JSON_BEGIN" in prompt
    assert "BELIEF_RECONCILIATION_REQUEST_JSON_BEGIN" not in prompt
    assert "identity_sources=" not in prompt
    assert "full_repair_required" in schema["properties"]
    assert "editable_rows" in prompt
    assert len(prompt) < len(
        _atomic_joint_prompt(
            reconciliation_request(fixture.turn, identity_pending=True),
            [{"source": "S1", "passages": []}],
            goal_lookup_enabled=False,
            investigation_lookup_enabled=False,
            repair_feedback=feedback,
        )
    )


def test_atomic_provider_reviews_exact_path_without_resending_batch() -> None:
    fixture = SharedFixture()
    previous = {"identity_batch": None, **final("unissued_local")}
    feedback = {
        "code": "joint_response_invalid",
        "error": "joint State requires an accepted new Object with empty State",
        "targets": [{"path": "/response/objects/0/object", "kind": "object_owner"}],
    }
    answer = {
        "full_repair_required": False,
        "edits": [
            {
                "path": "/response/objects/0/object",
                "replacement": "S1/N1",
            }
        ],
    }
    calls = []

    def runner(command, prompt, workspace, timeout):
        schema_path = Path(command[command.index("--output-schema") + 1])
        calls.append((prompt, json.loads(schema_path.read_text())))
        Path(command[command.index("--output-last-message") + 1]).write_text(json.dumps(answer))
        return subprocess.CompletedProcess(command, 0, "", "")

    provider = CodexCliProvider(CodexCliConfig(), runner=runner)
    provider.supports_atomic_joint_staging = False  # Historical patch codec component.
    changed = provider.review_atomic_joint_proposal(fixture.turn, previous, feedback)
    assert changed is not None
    assert changed["response"]["objects"][0]["object"] == "S1/N1"
    assert previous["response"]["objects"][0]["object"] == "unissued_local"
    assert len(calls) == 1
    prompt, schema = calls[0]
    assert "PROPOSAL_TARGET_REVIEW_JSON_BEGIN" in prompt
    assert "BELIEF_RECONCILIATION_REQUEST_JSON_BEGIN" not in prompt
    assert "edits" in schema["properties"]
    answer = {
        "full_repair_required": False,
        "edits": [
            {
                "path": "/response/objects/1/object",
                "replacement": "S1/N1",
            }
        ],
    }
    assert provider.review_atomic_joint_proposal(fixture.turn, previous, feedback) is None


def test_context_review_schema_reuses_active_native_row_contract() -> None:
    request = reconciliation_request(SharedFixture().turn, identity_pending=True)
    joint = direct_schema(
        joint_identity_schema(
            _belief_reconciliation_output_schema(
                request, dynamic_identity=True, contextual_participants=True
            ),
            selector_mode=True,
            passage_mode=True,
        ),
        request,
    )
    previous = {"identity_batch": None, **final()}
    previous["response"]["objects"][0]["beliefs"][0]["contextual_objects"] = []
    feedback = {
        "code": "new_context_requires_review",
        "new_state": [{"object": "h_created_1", "topic": "What is the checkpoint milestone?"}],
        "new_goals": [],
    }
    schema = context_repair_schema(joint, previous, feedback)
    row = schema["properties"]["state_edits"]["items"]["properties"]["replacement"]
    jsonschema.validate(previous["response"]["objects"][0]["beliefs"][0], row)
    assert schema["properties"]["state_edits"]["maxItems"] == 1
    assert schema["properties"]["goal_edits"]["maxItems"] == 0
    invalid_compact = copy.deepcopy(previous["response"]["objects"][0]["beliefs"][0])
    del invalid_compact["contextual_objects"]
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(invalid_compact, row)
    prompt = _atomic_joint_repair_prompt(
        request,
        previous,
        feedback,
    )
    assert "Return only the specified response schema" in prompt


def test_atomic_provider_context_review_applies_valid_row_and_falls_back_on_unread_basis() -> None:
    fixture = SharedFixture()
    previous = {"identity_batch": None, **final()}
    row = previous["response"]["objects"][0]["beliefs"][0]
    row["contextual_objects"] = []
    feedback = {
        "code": "new_context_requires_review",
        "new_state": [
            {
                "object": "h_created_1",
                "topic": row["stable_question"],
                "belief": {"token": "h_existing_belief"},
            }
        ],
        "new_goals": [],
    }
    replacement = {
        **row,
        "belief": "h_existing_belief",
        "stable_question": None,
        "current_answer": "The checkpoint is August 9.",
    }
    proposed_edit = {
        "full_repair_required": False,
        "identity_edits": [],
        "state_edits": [{"object_index": 0, "belief_index": 0, "replacement": replacement}],
        "goal_edits": [],
    }
    result = proposed_edit

    def runner(command, prompt, workspace, timeout):
        Path(command[command.index("--output-last-message") + 1]).write_text(json.dumps(result))
        return subprocess.CompletedProcess(command, 0, "", "")

    provider = CodexCliProvider(CodexCliConfig(), runner=runner)
    provider.supports_atomic_joint_staging = False  # Historical patch codec component.
    amended = provider.review_atomic_joint_proposal(fixture.turn, previous, feedback)
    assert amended is not None
    assert amended["response"]["objects"][0]["beliefs"][0] == replacement
    assert previous["response"]["objects"][0]["beliefs"][0] == row
    result = {
        **proposed_edit,
        "state_edits": [
            {
                "object_index": 0,
                "belief_index": 0,
                "replacement": {**replacement, "basis_evidence_handles": ["h_unread"]},
            }
        ],
    }
    assert provider.review_atomic_joint_proposal(fixture.turn, previous, feedback) is None


def test_context_review_sources_include_contextual_participants_and_predecessors() -> None:
    request = reconciliation_request(SharedFixture().turn, identity_pending=True)
    previous = {"identity_batch": None, **final()}
    previous["response"]["objects"][0]["beliefs"][0]["basis_evidence_handles"] = []
    previous["response"]["goal_updates"] = [
        {
            "operation": "add",
            "goal": None,
            "owner": "h_other",
            "desired_state": "Complete the launch.",
            "basis_evidence": ["h_trigger"],
            "grounded_objects": [],
            "contextual_objects": ["h_context"],
        }
    ]
    feedback = {
        "new_state": [
            {
                "object": "h_created_1",
                "contextual_object_handles": ["h_context"],
                "basis_evidence_handles": [],
            }
        ],
        "new_goals": [],
    }
    payload = _atomic_joint_repair_payload(request, previous, feedback)
    assert [item["handle"] for item in payload["affected_source_evidence"]] == ["h_trigger"]
    previous["response"]["goal_updates"] = []
    feedback["new_state"][0]["basis_evidence_handles"] = ["h_trigger"]
    payload = _atomic_joint_repair_payload(request, previous, feedback)
    assert [item["handle"] for item in payload["affected_source_evidence"]] == ["h_trigger"]
    feedback["new_state"][0]["basis_evidence_handles"] = []
    previous["response"]["objects"][0]["object"] = "h_other"
    previous["response"]["objects"][0]["beliefs"][0]["contextual_objects"] = ["h_context"]
    previous["response"]["objects"][0]["beliefs"][0]["basis_evidence_handles"] = ["h_trigger"]
    payload = _atomic_joint_repair_payload(request, previous, feedback)
    assert [item["handle"] for item in payload["affected_source_evidence"]] == ["h_trigger"]


def test_identity_locator_repair_changes_only_one_issued_mention() -> None:
    previous = {
        "identity_batch": {
            "sources": [
                {
                    "source": "S3",
                    "decisions": {
                        "proposals": [
                            {
                                "action": "match",
                                "mention": {
                                    "text": "Alpen",
                                    "passage": "S3/P1",
                                    "quote": None,
                                    "occurrence": None,
                                },
                                "targets": ["S3/C1"],
                                "support": [],
                                "reason": "The chain.",
                                "author_fallback": False,
                            },
                            {
                                "action": "match",
                                "mention": {
                                    "text": "Other",
                                    "passage": "S3/P1",
                                    "quote": None,
                                    "occurrence": 1,
                                },
                                "targets": ["S3/C2"],
                                "support": [],
                                "reason": "Another subject.",
                                "author_fallback": False,
                            },
                        ]
                    },
                }
            ],
            "finish": True,
        },
        **final(),
    }
    feedback = {
        "code": "identity_rejected",
        "issues": [
            {
                "source": "S3",
                "path": ["identity_batch", "sources", 0, "decisions", "proposals", 0, "mention"],
                "text": "Alpen",
                "error": "surface ambiguous; choose occurrence 1..2",
            }
        ],
    }
    payload = _atomic_joint_repair_payload(
        reconciliation_request(SharedFixture().turn, identity_pending=True), previous, feedback
    )
    assert payload["editable_rows"]["identity_rows"] == [{"source_index": 0, "proposal_index": 0}]
    assert "response" not in payload
    repair = {
        "full_repair_required": False,
        "identity_edits": [
            {
                "source_index": 0,
                "proposal_index": 0,
                "mention": {"text": "Alpen", "passage": "S3/P1", "quote": None, "occurrence": 2},
            }
        ],
        "state_edits": [],
        "goal_edits": [],
    }
    changed = apply_context_repair(previous, repair, feedback=feedback, readable_evidence=set())
    assert changed is not None
    assert (
        changed["identity_batch"]["sources"][0]["decisions"]["proposals"][0]["mention"][
            "occurrence"
        ]
        == 2
    )
    assert (
        changed["identity_batch"]["sources"][0]["decisions"]["proposals"][1]
        == (previous["identity_batch"]["sources"][0]["decisions"]["proposals"][1])
    )
    assert changed["response"] == previous["response"]
    with pytest.raises(ValueError, match="subject"):
        apply_context_repair(
            previous,
            {
                **repair,
                "identity_edits": [
                    {
                        **repair["identity_edits"][0],
                        "mention": {**repair["identity_edits"][0]["mention"], "text": "Other"},
                    }
                ],
            },
            feedback=feedback,
            readable_evidence=set(),
        )


def test_goal_owner_repair_keeps_sibling_goal_and_requires_delivered_evidence() -> None:
    previous = {"identity_batch": None, **final()}
    goal = {
        "operation": "add",
        "goal": None,
        "owner": "h_unbound",
        "desired_state": "Ship the system.",
        "standing": "inferred",
        "grounded_objects": ["h_system"],
        "contextual_objects": [],
        "basis_evidence": ["h_trigger"],
        "inherit_prior_support": False,
        "close_reason": None,
        "reason": "The source describes the outcome.",
    }
    sibling = {**goal, "owner": "h_company", "desired_state": "Support partners."}
    previous["response"]["goal_updates"] = [goal, sibling]
    feedback = {
        "code": "canonical_admission_rejected",
        "errors": ["goal_object_not_grounded"],
        "goal_rows": [
            {
                "index": 0,
                "owner": "h_unbound",
                "basis_evidence": ["h_trigger"],
                "source_bound_objects": ["h_company"],
            }
        ],
    }
    repair = {
        "full_repair_required": False,
        "identity_edits": [],
        "state_edits": [],
        "goal_edits": [{"index": 0, "replacement": {**goal, "owner": "h_company"}}],
    }
    changed = apply_context_repair(
        previous, repair, feedback=feedback, readable_evidence={"h_trigger"}
    )
    assert changed is not None
    assert changed["response"]["goal_updates"][0]["owner"] == "h_company"
    assert changed["response"]["goal_updates"][1] == sibling
    with pytest.raises(ValueError, match="not delivered"):
        apply_context_repair(
            previous,
            {
                **repair,
                "goal_edits": [
                    {
                        "index": 0,
                        "replacement": {
                            **goal,
                            "owner": "h_company",
                            "basis_evidence": ["h_unread"],
                        },
                    }
                ],
            },
            feedback=feedback,
            readable_evidence={"h_trigger"},
        )


@pytest.mark.parametrize("targeted", [False, True])
def test_goal_participant_correction_receives_exact_predecessor_originals(targeted) -> None:
    from fyralis.foundation import HandleKind, RunHandle

    request = goal_request(existing=True)
    current = request.goals[0]
    old = next(e for e in request.evidence if e.handle == current.basis_evidence[0])
    new = old.model_copy(
        update={
            "handle": RunHandle(kind=HandleKind.EVIDENCE, token="new-role-source"),
            "content": "The reporter did not implement the launch.",
        }
    )
    unrelated = old.model_copy(
        update={
            "handle": RunHandle(kind=HandleKind.EVIDENCE, token="unrelated-source"),
            "content": "Unrelated company context.",
        }
    )
    request = request.model_copy(update={"evidence": (*request.evidence, new, unrelated)})
    row = {
        "operation": "revise",
        "goal": current.handle.token,
        "basis_evidence": [new.handle.token],
        "inherit_prior_support": False,
    }
    previous = {"identity_batch": None, "response": {"goal_updates": [row]}}
    feedback = {
        "code": "canonical_admission_rejected",
        "errors": ["goal_closed_revision_requires_prior_support"],
        "goal_rows": [{"index": 0}],
    }
    if targeted:
        feedback["targets"] = [{"path": "/response/goal_updates/0", "kind": "goal_row"}]
    payload = (_atomic_joint_target_payload if targeted else _atomic_joint_repair_payload)(
        request, previous, feedback
    )
    delivered = {e["handle"] for e in payload["affected_source_evidence"]}
    assert delivered == {new.handle.token, *(h.token for h in current.basis_evidence)}
    if targeted:
        assert payload["current_goals"] == [current.model_dump(mode="json")]
    replacement = {**row, "basis_evidence": sorted(delivered)}
    repair = (
        {
            "full_repair_required": False,
            "edits": [{"path": "/response/goal_updates/0", "replacement": replacement}],
        }
        if targeted
        else {
            "full_repair_required": False,
            "identity_edits": [],
            "state_edits": [],
            "goal_edits": [{"index": 0, "replacement": replacement}],
        }
    )
    changed = (apply_targets if targeted else apply_context_repair)(
        previous, repair, feedback=feedback, readable_evidence=delivered
    )
    assert changed["response"]["goal_updates"] == [replacement]
    assert previous["response"]["goal_updates"] == [row]


def test_path_repair_changes_only_selected_state_owner() -> None:
    request = reconciliation_request(SharedFixture().turn, identity_pending=True)
    previous = {"identity_batch": None, **final("N1")}
    previous["response"]["objects"].append(
        {
            "object": "h_sibling",
            "beliefs": [copy.deepcopy(previous["response"]["objects"][0]["beliefs"][0])],
            "remove": [],
        }
    )
    feedback = {
        "code": "joint_response_invalid",
        "error": "joint State requires an accepted new Object with empty State",
        "targets": [{"path": "/response/objects/0/object", "kind": "object_owner"}],
    }
    joint = direct_schema(
        joint_identity_schema(
            _belief_reconciliation_output_schema(
                request, dynamic_identity=True, contextual_participants=True
            ),
            selector_mode=True,
            passage_mode=True,
        ),
        request,
    )
    repair = {
        "full_repair_required": False,
        "edits": [
            {
                "path": "/response/objects/0/object",
                "replacement": "S1/N1",
            }
        ],
    }
    jsonschema.validate(repair, target_schema(joint, feedback))
    payload = _atomic_joint_target_payload(request, previous, feedback)
    assert [item["handle"] for item in payload["affected_source_evidence"]] == ["h_trigger"]
    assert "saved atomic proposal" in _atomic_joint_target_prompt(payload)
    changed = apply_targets(previous, repair, feedback=feedback, readable_evidence={"h_trigger"})
    assert changed is not None
    assert changed["response"]["objects"][0]["object"] == "S1/N1"
    assert changed["response"]["objects"][1] == previous["response"]["objects"][1]
    assert previous["response"]["objects"][0]["object"] == "N1"
    with pytest.raises(ValueError, match="unrelated"):
        apply_targets(
            previous,
            {
                **repair,
                "edits": [
                    {
                        "path": "/response/objects/1/object",
                        "replacement": "S1/N1",
                    }
                ],
            },
            feedback=feedback,
            readable_evidence={"h_trigger"},
        )
    assert (
        apply_targets(
            previous,
            {"full_repair_required": True, "edits": []},
            feedback=feedback,
            readable_evidence={"h_trigger"},
        )
        is None
    )


def test_path_repair_opening_keeps_sibling_and_rejects_unread_support() -> None:
    previous = {"identity_batch": None, **final()}
    opening = {
        "focus_objects": ["h_created_1"],
        "question": "What blocks access?",
        "materiality": "Access matters.",
        "resolution_need": "A partner decision.",
        "reviewed_investigation_ids": [],
        "novelty_reason": "Distinct decision.",
        "reuse_investigation_id": None,
        "seed_evidence_handles": ["h_trigger"],
    }
    previous["response"]["open_investigations"] = [opening, {**opening, "question": "Other?"}]
    feedback = {
        "code": "canonical_admission_rejected",
        "targets": [
            {
                "path": "/response/open_investigations/0",
                "kind": "opening_row",
            }
        ],
    }
    repair = {
        "full_repair_required": False,
        "edits": [
            {
                "path": "/response/open_investigations/0",
                "replacement": {
                    **opening,
                    "novelty_reason": "Unlike the existing question, this needs access.",
                },
            }
        ],
    }
    changed = apply_targets(previous, repair, feedback=feedback, readable_evidence={"h_trigger"})
    assert changed is not None
    assert (
        changed["response"]["open_investigations"][1]
        == previous["response"]["open_investigations"][1]
    )
    with pytest.raises(ValueError, match="not delivered"):
        apply_targets(
            previous,
            {
                **repair,
                "edits": [
                    {
                        **repair["edits"][0],
                        "replacement": {**opening, "seed_evidence_handles": ["h_unread"]},
                    }
                ],
            },
            feedback=feedback,
            readable_evidence={"h_trigger"},
        )
    with pytest.raises(ValueError, match="changed the question"):
        apply_targets(
            previous,
            {
                **repair,
                "edits": [
                    {
                        **repair["edits"][0],
                        "replacement": {**opening, "question": "A shorter question?"},
                    }
                ],
            },
            feedback=feedback,
            readable_evidence={"h_trigger"},
        )


def test_path_repair_object_row_cannot_drop_sibling_belief() -> None:
    previous = {"identity_batch": None, **final()}
    owner = previous["response"]["objects"][0]
    owner["beliefs"].append(
        {
            **owner["beliefs"][0],
            "stable_question": "Who owns the work?",
            "current_answer": "Nora owns the work.",
        }
    )
    feedback = {"targets": [{"path": "/response/objects/0", "kind": "object_row"}]}
    repair = {
        "full_repair_required": False,
        "edits": [
            {
                "path": "/response/objects/0",
                "replacement": {
                    **owner,
                    "beliefs": [
                        {**owner["beliefs"][0], "current_answer": "August 9."},
                        owner["beliefs"][1],
                    ],
                },
            }
        ],
    }
    changed = apply_targets(previous, repair, feedback=feedback, readable_evidence={"h_trigger"})
    assert changed is not None
    assert changed["response"]["objects"][0]["beliefs"][1] == owner["beliefs"][1]
    with pytest.raises(ValueError, match="sibling"):
        apply_targets(
            previous,
            {
                **repair,
                "edits": [
                    {
                        **repair["edits"][0],
                        "replacement": {**owner, "beliefs": [owner["beliefs"][0]]},
                    }
                ],
            },
            feedback=feedback,
            readable_evidence={"h_trigger"},
        )


def test_native_packet_omits_unselected_state_and_unreferenced_catalog_without_losing_candidates():
    from fyralis.foundation import HandleKind, RunHandle
    from fyralis.semantic_loop.belief_reconciliation import (
        ReconciliationIssuedObject,
        ReconciliationObjectContext,
    )

    request, _ = fixture()
    extras = tuple(
        ReconciliationIssuedObject(
            object=RunHandle(kind=HandleKind.OBJECT, token=f"h_unrelated_{i}"),
            kind="project",
            canonical_name=f"Unrelated project {i}",
        )
        for i in range(100)
    )
    hidden = tuple(
        ReconciliationObjectContext(
            object=item.object,
            kind=item.kind,
            canonical_name=item.canonical_name,
            write_scope="affected_existing",
            beliefs=(),
        )
        for item in extras
    )
    request = request.model_copy(
        update={
            "object_catalog": (*request.object_catalog, *extras),
            "objects": (*request.objects, *hidden),
        }
    )
    before = request.model_dump_json()
    cards = [
        {
            "source": "S1",
            "candidate_links": [
                {"selector": "S1/C1", "object": extras[-1].object.token},
            ],
        }
    ]
    native = _native_joint_payload(request, source_cards=cards)
    definitions = {item["handle"]: item for item in native["object_catalog"]}
    assert extras[-1].object.token in definitions
    assert not {item.object.token for item in extras[:-1]} & set(definitions)
    assert not {item.object.token for item in extras} & {
        owner["object"] for owner in native["objects"]
    }
    assert native["evidence"] == _belief_reconciliation_payload(request)["evidence"]
    original = _native_joint_payload(fixture()[0])
    for key in ("objects", "goals", "activated_investigations"):
        assert native.get(key) == original.get(key)
    assert len(json.dumps(native)) < len(before) / 2
    assert request.model_dump_json() == before  # Host targets and admission remain complete.


def test_core_participation_packet_keeps_people_and_all_referenced_goal_owners():
    from fyralis.foundation import HandleKind, RunHandle
    from fyralis.providers.goal_participation_review import packet
    from fyralis.semantic_loop.belief_reconciliation import ReconciliationIssuedObject

    request, _ = fixture()
    extras = tuple(
        ReconciliationIssuedObject(
            object=RunHandle(kind=HandleKind.OBJECT, token=f"h_extra_{i}"),
            kind="person" if i == 0 else "project",
            canonical_name=f"Extra {i}",
        )
        for i in range(100)
    )
    request = request.model_copy(update={"object_catalog": (*request.object_catalog, *extras)})
    proposal = {
        "identity_batch": None,
        "response": {
            "goal_updates": [
                {
                    "operation": "add",
                    "owner": extras[-1].object.token,
                    "desired_state": "A pursuit.",
                },
            ]
        },
    }
    before = request.model_dump_json()
    inputs = packet(request, proposal)
    handles = {item["handle"] for item in inputs["objects"]}
    assert extras[0].object.token in handles  # Missing/omitted participation can still be found.
    assert extras[-1].object.token in handles
    assert not {item.object.token for item in extras[1:-1]} & handles
    assert inputs["proposal"] == proposal
    assert len(inputs["evidence"]) == len(request.evidence)
    assert len(inputs["current_goals"]) == len(request.goals)
    assert request.model_dump_json() == before


@pytest.mark.parametrize("known_usage", [True, False])
def test_atomic_author_recovers_saved_search_before_staging(known_usage):
    fixture = _issued_fixture()
    fixture.scenario = "match"
    launches = []

    def run(command, prompt, workspace, timeout, environment, abort=None):
        launches.append(prompt)

        async def interact():
            async with client(command, environment) as sdk:
                enabled = next(part for part in command if "enabled_tools=" in part)
                assert "search_memory" not in enabled
                assert "checkpoint milestone was previously August 1" in prompt
                assert "NATIVE DRAFT RECOVERY JSON BEGIN" not in prompt
                submission = {"identity_batch": None, **final()}
                submission["response"].pop("no_change_evidence_handles")
                submission["response"].pop("investigation_assessment")
                belief = submission["response"]["objects"][0]["beliefs"][0]
                belief.pop("belief")
                belief.pop("inherit_prior_support")
                belief["contextual_objects"] = []
                choices = reference_choices(
                    reconciliation_request(fixture.turn, identity_pending=True)
                )
                receipt = await assess_fixture_support(
                    sdk,
                    await sdk.call_tool(
                        "stage_state_changes", {"submission": choices.display(submission)}
                    ),
                )
                assert receipt.structured_content.get("settled"), receipt

        if len(launches) == 1:
            # Raise outside the SDK context so transport receives the original typed timeout.
            async def search():
                async with client(command, environment) as sdk:
                    result = await sdk.call_tool(
                        "search_memory",
                        {"questions": ["Find Lantern's release register"]},
                    )
                    assert not result.is_error

            asyncio.run(search())
            failure = CodexCliTimeout("Author timed out before staging")
            failure.usage_settled = known_usage
            raise failure
        asyncio.run(interact())
        Path(command[command.index("--output-last-message") + 1]).write_text(
            json.dumps({"result": {"done": True}})
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    provider = CodexCliProvider(CodexCliConfig(), tool_runner=run)

    def invoke():
        return provider.propose_atomic_joint_batch(
            fixture.turn,
            [{"source": "S1", "passages": []}],
            fixture.search,
            lambda _: {},
            lambda: fixture.turn,
            validate_atomic_joint=lambda _: None,
        )

    if known_usage:
        assert invoke()["response"]["kind"] == "finalize"
        assert len(launches) == 2
    else:
        with pytest.raises(CodexCliTimeout):
            invoke()
        assert len(launches) == 1
    assert fixture.searches == [("Find Lantern's release register",)]


@pytest.mark.parametrize("corrector", [False, True], ids=["author", "corrector"])
@pytest.mark.parametrize(
    "historical",
    [False, "full-wire", "direct-defaults"],
    ids=["current-wire", "saved-full-wire", "saved-direct-defaults"],
)
def test_atomic_saved_checkpoint_recovers_through_native_read_and_empty_amendment(
    corrector, historical
):
    shared = _issued_fixture()
    previous = {"identity_batch": None, **final()}
    if historical != "full-wire":
        previous["response"].pop("no_change_evidence_handles")
        previous["response"].pop("investigation_assessment")
    previous["response"]["objects"][0]["beliefs"][0]["contextual_objects"] = []
    if historical:
        # Earlier full-wire drafts used the decoder's empty participant default.
        previous["response"]["objects"][0]["beliefs"][0].pop("contextual_objects")
    submission = copy.deepcopy(previous)
    belief = submission["response"]["objects"][0]["beliefs"][0]
    belief.pop("belief")
    belief.pop("inherit_prior_support")
    # A new author still uses the strict current tool. Historical bytes enter
    # only through the existing saved-draft or selected-correction readers.
    submission["response"].pop("no_change_evidence_handles", None)
    submission["response"].pop("investigation_assessment", None)
    if historical and not corrector:
        submission["response"]["objects"][0]["beliefs"][0]["contextual_objects"] = []
    feedback = {
        "code": "joint_response_invalid",
        "targets": [
            {"path": "/response/objects/0/object", "kind": "object_owner"},
        ],
    }
    if corrector:
        submission = {
            "full_repair_required": False,
            "edits": [
                {"path": "/response/objects/0/object", "replacement": "S1/N1"},
            ],
        }
    checkpoints, validations = [], []

    def validate(payload):
        validations.append(copy.deepcopy(payload))

    def invoke(runner, restored=None):
        provider = CodexCliProvider(CodexCliConfig(), tool_runner=runner)
        options = {
            "validate_atomic_joint": validate,
            "state_checkpoint": checkpoints.append,
            "restored_state": restored,
        }
        if corrector:
            return provider.review_atomic_joint_proposal(
                shared.turn,
                previous,
                feedback,
                current_turn=lambda: shared.turn,
                **options,
            )
        return provider.propose_atomic_joint_batch(
            shared.turn,
            [{"source": "S1", "passages": []}],
            shared.search,
            lambda _: {},
            lambda: shared.turn,
            **options,
        )

    def lost_terminal(command, prompt, workspace, timeout, environment, abort=None):
        assert ("NATIVE DRAFT RECOVERY" in prompt) is corrector
        choices = reference_choices(reconciliation_request(shared.turn, identity_pending=True))

        async def stage():
            async with client(command, environment) as sdk:
                if corrector:
                    draft = (
                        await sdk.call_tool("read_state_draft", {"query": {}})
                    ).structured_content
                    assert draft["edit_targets"]
                    receipt = await assess_fixture_support(
                        sdk,
                        await sdk.call_tool("amend_state_changes", {"amendment": {"updates": []}}),
                    )
                else:
                    receipt = await assess_fixture_support(
                        sdk,
                        await sdk.call_tool(
                            "stage_state_changes", {"submission": choices.display(submission)}
                        ),
                    )
                assert receipt.structured_content["settled"], receipt

        asyncio.run(stage())
        raise subprocess.TimeoutExpired(command, timeout)

    with pytest.raises(CodexCliTimeout):
        invoke(lost_terminal)
    saved = copy.deepcopy(checkpoints[-1])
    if historical and not corrector:
        from fyralis.providers.state_review_session import StateReviewSession

        old_checkpoints = []
        old_session = StateReviewSession(
            lambda: reconciliation_request(shared.turn, identity_pending=True),
            checkpoint=old_checkpoints.append,
        )
        assert old_session.stage(previous)["settled"]
        saved = copy.deepcopy(old_checkpoints[-1])
    old_digest = saved["feedback"]["draft_digest"]
    before = len(validations)
    assert before > 0

    def premature_terminal(command, prompt, workspace, timeout, environment, abort=None):
        assert "NATIVE DRAFT RECOVERY" in prompt
        Path(command[command.index("--output-last-message") + 1]).write_text(
            json.dumps({"result": {"reviewed_draft": old_digest}})
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    with pytest.raises(ValueError, match="not issued in this conversation"):
        invoke(premature_terminal, saved)
    # The current host revalidates the retained draft once before model contact.
    # An unissued terminal response still cannot publish or alter that draft.
    assert len(validations) == before + 1
    operations = []

    def recover(command, prompt, workspace, timeout, environment, abort=None):
        assert "NATIVE DRAFT RECOVERY" in prompt
        assert "Use this complete packet and its issued edit targets" in prompt
        assert "host still checks current admission before publication" in prompt
        choices = reference_choices(reconciliation_request(shared.turn, identity_pending=True))
        packet = json.JSONDecoder().raw_decode(
            prompt.partition("NATIVE DRAFT RECOVERY JSON BEGIN\n")[2]
        )[0]
        assert choices.decode(packet["submission"]) == saved["payload"]

        async def finish():
            async with client(command, environment) as sdk:
                operations.append("read")
                read = await sdk.call_tool("read_state_draft", {"query": {}})
                pending = read.structured_content
                if "submission" in pending:
                    assert choices.decode(pending["submission"]) == saved["payload"]
                else:
                    assert pending["edit_targets"]
                operations.append("amend")
                receipt = await assess_fixture_support(
                    sdk,
                    await sdk.call_tool(
                        "amend_state_changes",
                        {
                            "amendment": {
                                "updates": [],
                            }
                        },
                    ),
                )
                assert receipt.structured_content["settled"], receipt
                return {"result": {"done": True}}

        Path(command[command.index("--output-last-message") + 1]).write_text(
            json.dumps(asyncio.run(finish()))
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    result = invoke(recover, saved)
    assert operations == ["read", "amend"]
    assert len(validations) > before
    from fyralis.providers.native_joint_wire import expand

    assert validations[-1] == result == expand(saved["payload"])
    if historical and not corrector:
        assert saved == {
            k: v for k, v in checkpoints[-1].items() if k != "source_support_assessments"
        }
    else:
        assert saved == checkpoints[-1]
    assert checkpoints[-1]["source_support_assessments"]
