"""Native contract: valid combined authoring applies once; genuine mistakes stay recoverable."""

import asyncio
import json
import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest
from jsonschema import Draft202012Validator

from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.capability_wire import (
    capability_publication_schema,
    inline_schema,
    project_capability_publication_schema,
)
from fyralis.providers.learning_handles import LearningHandles
from fyralis.providers.learning_wire import learning_effect_schema
from fyralis.semantic_loop import CapabilityNeed, CapabilityReference
from tests.semantic_loop.test_learning_publication_pending import restart
from tests.semantic_loop.test_learning_publication_prerequisites import _publication
from tests.support.capability_authoring import authored_capability_publication
from tests.support.learning_authored_replay import current_authored_arguments
from tests.support.native_mcp import client
from tests.support.providers_learning_material import request_with_entries
from tests.support.semantic_loop_native_learning_effect import native_effect
from tests.support.semantic_loop_scientific_learning import ScientificModel, _runtime


def _combined_native_scenario(
    connection_factory,
    instant,
    evidence_ledger,
    object_registry,
    tenant,
    *,
    malformed=False,
    capability_mode=None,
):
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
    account = "The complete qualified research account is retained before effect admission. " * 50
    discovery = question = None
    observations = []
    sessions = 0

    def runner(command, prompt, workspace, timeout, environment, abort=None):
        nonlocal sessions
        sessions += 1

        async def invoke():
            async with client(command, environment) as sdk:
                tools = {tool.name: tool for tool in (await sdk.list_tools()).tools}
                schema = tools["submit_learning_result"].input_schema
                assert "explanation" in schema["properties"]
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
                assert question is not None
                prepared_contract = selected.structured_content["prepared_question"]
                assert prepared_contract["publication_instructions"]
                applicable = prepared_contract["submission_schema"]
                for branch in applicable["anyOf"]:
                    assert "capability_review" in branch["required"]
                    assert "reviewed_without_change" not in branch["properties"]["decision"]["enum"]
                    assert "request_assessment" not in branch["properties"]
                    assert "human_question" not in branch["properties"]
                capability_steps = []
                if capability_mode is not None:
                    cap_schema = tools["publish_learning_capabilities"].input_schema
                    assert "explanation" in cap_schema["properties"]
                    assert "explanation" not in cap_schema["required"]
                    advertised = cap_schema["properties"]["publication"]
                    assert advertised["type"] == "object" and "properties" not in advertised
                    delivered = prepared_contract["capability_publication_schema"]
                    raw = question.capability_publication_schema
                    expanded = (
                        project_capability_publication_schema(raw)
                        if raw is not None
                        else capability_publication_schema()
                    )
                    assert inline_schema(delivered) == expanded
                    assert len(json.dumps(delivered)) < 0.65 * len(json.dumps(expanded))
                    Draft202012Validator.check_schema(delivered)
                    publication = handles.display(
                        authored_capability_publication(_publication(question.current()))
                    )
                    Draft202012Validator(delivered).validate(publication)
                    Draft202012Validator(cap_schema["properties"]["publication"]).validate(
                        publication
                    )
                    cap_payload = {
                        "seed_id": seed_id,
                        "publication": publication,
                        "explanation": account,
                    }
                    if capability_mode == "malformed":
                        cap_payload["extra"] = (
                            "Reject this unknown argument after saving the account."
                        )
                    if capability_mode in {"nested", "exhausted"}:
                        cap_payload = json.loads(json.dumps(cap_payload))
                        cap_payload["publication"]["changes"][0]["definition"]["steps"][0] = (
                            "An invalid nested string, matching the real failure family."
                        )
                    cap_first = await sdk.call_tool("publish_learning_capabilities", cap_payload)
                    with connection_factory() as connection:
                        capability_steps.append(
                            {
                                "reply": cap_first.structured_content,
                                "account": question.current().working_explanation,
                                "versions": connection.execute(
                                    "SELECT count(*) FROM semantic_runs.capability_versions"
                                ).fetchone()[0],
                            }
                        )
                    if capability_mode in {"malformed", "nested"}:
                        corrected = await sdk.call_tool(
                            "publish_learning_capabilities",
                            {"seed_id": seed_id, "publication": publication},
                        )
                        capability_steps.append({"reply": corrected.structured_content})
                    if capability_mode == "exhausted":
                        for _ in range(2):
                            failed = await sdk.call_tool(
                                "publish_learning_capabilities", cap_payload
                            )
                            capability_steps.append({"reply": failed.structured_content})
                        stopped = await sdk.call_tool(
                            "publish_learning_capabilities",
                            {"seed_id": seed_id, "publication": publication},
                        )
                        capability_steps.append({"reply": stopped.structured_content})
                if capability_steps and capability_steps[-1]["reply"]["status"] == "published":
                    # Publication already delivers the updated applicable contract.
                    applicable = capability_steps[-1]["reply"]["submission_schema"]
                effect = handles.issue(
                    native_effect(
                        model.test_learning_hypothesis(question.current()), question.current()
                    )
                )
                Draft202012Validator(applicable).validate(effect)
                if malformed:
                    # Optional checkpoints remain supported; they are not the required normal path.
                    saved = await sdk.call_tool(
                        "finish_learning_explanation",
                        {"seed_id": seed_id, "explanation": "An earlier provisional account."},
                    )
                    assert saved.structured_content["status"] == "explanation_saved"
                payload = {"seed_id": seed_id, "explanation": account, "result": effect}
                if malformed:
                    payload["extra"] = "Not an advertised argument."
                first = await sdk.call_tool("submit_learning_result", payload)
                observations.append(
                    {
                        "stage": "first",
                        "reply": first.structured_content,
                        "capability_steps": capability_steps,
                        "contract": prepared_contract,
                    }
                )
                with connection_factory() as connection:
                    observations.append(
                        {
                            "stage": "after_first",
                            "account": question.current().working_explanation,
                            "completed_attempts": connection.execute(
                                "SELECT count(*) FROM semantic_runs.attempts "
                                "WHERE status='completed'"
                            ).fetchone()[0],
                            "synthesized_entries": connection.execute(
                                "SELECT count(*) FROM "
                                "semantic_runs.object_local_state_entry_versions "
                                "WHERE formation_mode='synthesized'"
                            ).fetchone()[0],
                        }
                    )
                if malformed:
                    corrected = await sdk.call_tool(
                        "submit_learning_result", {"seed_id": seed_id, "result": effect}
                    )
                    observations.append(
                        {"stage": "corrected", "reply": corrected.structured_content}
                    )
                elif first.structured_content.get("status") == "needs_effect":
                    # Preserve a successful diagnostic tail on the current broken protocol.
                    # The product-law assertion below still fails on its FIRST response.
                    tail = await sdk.call_tool(
                        "submit_learning_result", {"seed_id": seed_id, "result": effect}
                    )
                    observations.append(
                        {"stage": "unnecessary_resubmit", "reply": tail.structured_content}
                    )
                observations.append({"stage": "driver_completed"})

        asyncio.run(invoke())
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
    ):
        result = loop.run_pass_with_tools(frontier, request)
    assert result.status == "completed" and result.outcomes[0].disposition == "learned_belief"
    fresh_model = ScientificModel()
    replay = restart(loop, fresh_model).run_pass_with_tools(frontier, request)
    assert replay.replayed and replay.outcomes == result.outcomes
    assert sessions == 1
    assert not fresh_model.discovery_requests and not fresh_model.hypothesis_requests
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.object_local_state_entry_versions "
            "WHERE formation_mode='synthesized'"
        ).fetchone() == (1,)
        assert connection.execute(
            "SELECT issued_context->>'working_explanation' "
            "FROM semantic_runs.learning_conversations"
        ).fetchone() == (account,)
        if capability_mode is not None:
            assert connection.execute(
                "SELECT count(*) FROM semantic_runs.capability_versions"
            ).fetchone() == (0 if capability_mode == "exhausted" else 1,)
            assert len(result.outcomes[0].capability_writes) == (
                0 if capability_mode == "exhausted" else 1
            )
    return observations, account


def test_first_valid_combined_submission_publishes_without_schema_unlock_resubmission(
    connection_factory, instant, evidence_ledger, object_registry, tenant
):
    observations, account = _combined_native_scenario(
        connection_factory, instant, evidence_ledger, object_registry, tenant
    )
    # Assert outside accepted-tail recovery, so provider failures cannot mask the contract defect.
    assert observations[0]["reply"]["status"] == "accepted", (
        "A valid first combined account/effect must publish once; the host demanded an "
        "unnecessary schema-unlock resubmission: " + str(observations[0]["reply"].get("status"))
    )
    assert [row["stage"] for row in observations] == ["first", "after_first", "driver_completed"]
    assert observations[1]["account"] == account
    assert observations[1]["completed_attempts"] == observations[1]["synthesized_entries"] == 1


def test_malformed_combined_arguments_retain_account_and_correct_to_publication_and_cold_replay(
    connection_factory, instant, evidence_ledger, object_registry, tenant
):
    observations, account = _combined_native_scenario(
        connection_factory, instant, evidence_ledger, object_registry, tenant, malformed=True
    )
    assert [row["stage"] for row in observations] == [
        "first",
        "after_first",
        "corrected",
        "driver_completed",
    ]
    first, held, corrected = observations[:3]
    assert first["reply"]["status"] == "rejected"
    assert first["reply"]["code"] == "submission_format_invalid"
    assert first["reply"]["issues"][0]["path"] == "/extra"
    assert first["reply"]["remaining_corrections"] > 0
    assert held["account"] == account
    assert held["completed_attempts"] == held["synthesized_entries"] == 0
    assert corrected["reply"]["status"] == "accepted"


@pytest.mark.parametrize("capability_mode", ["valid", "malformed"])
def test_capability_first_combined_account_publishes_and_corrects_without_checkpoint(
    connection_factory, instant, evidence_ledger, object_registry, tenant, capability_mode
):
    observations, account = _combined_native_scenario(
        connection_factory,
        instant,
        evidence_ledger,
        object_registry,
        tenant,
        capability_mode=capability_mode,
    )
    assert observations[0]["reply"]["status"] == "accepted"
    steps = observations[0]["capability_steps"]
    assert steps[0]["account"] == account
    if capability_mode == "malformed":
        assert steps[0]["reply"]["status"] == "rejected"
        assert steps[0]["reply"]["issues"][0]["path"] == "/extra"
        assert steps[0]["versions"] == 0
        assert steps[1]["reply"]["status"] == "published"
    else:
        assert steps[0]["reply"]["status"] == "published"
        assert steps[0]["versions"] == 1


def test_nested_capability_error_delivers_schema_corrects_and_cold_replays(
    connection_factory, instant, evidence_ledger, object_registry, tenant
):
    observations, account = _combined_native_scenario(
        connection_factory,
        instant,
        evidence_ledger,
        object_registry,
        tenant,
        capability_mode="nested",
    )
    steps = observations[0]["capability_steps"]
    first = steps[0]["reply"]
    assert first["issues"] == [
        {"path": "/publication/changes/0/definition/steps/0", "code": "type", "expected": "object"}
    ]
    assert "publication" in first["input_schema"]["properties"]
    assert steps[0]["account"] == account and steps[0]["versions"] == 0
    assert steps[1]["reply"]["status"] == "published"
    assert observations[0]["reply"]["status"] == "accepted"


def test_capability_exhaustion_preserves_valid_scientific_publication_and_replay(
    connection_factory, instant, evidence_ledger, object_registry, tenant
):
    observations, account = _combined_native_scenario(
        connection_factory,
        instant,
        evidence_ledger,
        object_registry,
        tenant,
        capability_mode="exhausted",
    )
    steps = observations[0]["capability_steps"]
    assert [s["reply"]["remaining_corrections"] for s in steps] == [2, 1, 0, 0]
    assert steps[-1]["reply"]["code"] == "capability_submission_terminated"
    assert observations[0]["reply"]["status"] == "accepted"
    assert observations[1]["account"] == account


def test_capability_errors_do_not_grant_extra_scientific_corrections():
    context = request_with_entries()
    rejected = []
    provider = CodexCliProvider(CodexCliConfig())
    _learning_controls = provider._learning_question_tools(
        context,
        lambda *a, **k: {},
        lambda output: {"status": "accepted"},
        lambda: context,
        reject_result=lambda envelope, reason: rejected.append(reason) or {"status": "rejected"},
    )
    submit = _learning_controls.submit
    accepted = _learning_controls.accepted
    for remaining in (2, 1, 0):
        assert (
            _learning_controls.reject(
                {},
                [{"path": "/definition", "code": "required"}],
                operation="capability",
            )["remaining_corrections"]
            == remaining
        )
    assert not rejected and accepted() is None and _learning_controls.remaining_corrections() == 0
    failed = submit({})
    assert failed["remaining_corrections"] == 0 and len(rejected) == 1
    assert submit({})["code"] == "submission_terminated"
    assert accepted() is None


@pytest.mark.parametrize(
    "mutation,expected",
    [
        ("operation", "/publication/changes/0/operation"),
        ("step", "/publication/changes/0/definition/steps/0"),
        ("role", "/publication/changes/0/definition/steps/0/role"),
        ("basis", "/publication/changes/0/assessment/basis"),
    ],
)
def test_nested_feedback_names_compatible_contract_branch_without_echoing_values(
    mutation, expected
):
    from fyralis.providers.capability_wire import capability_publication_schema
    from fyralis.providers.codex_search_mcp import _learning_argument_issues

    schema = {"type": "object", "properties": {"publication": capability_publication_schema()}}
    observation = {"entry_version_id": "State 1"}
    change = {
        "operation": "create",
        "key": "reported-work",
        "provider_object_id": "Object 1",
        "definition": {
            "name": "Reported work",
            "outcome": "Reported output",
            "steps": [
                {"key": "step", "action": "Report", "role": "Owner", "support": [observation]}
            ],
        },
        "assessment": {
            "basis": "reported_action",
            "scope": "Bounded report",
            "observations": [observation],
            "limits": ["Unproven reliability"],
        },
    }
    if mutation == "operation":
        del change["operation"]
        change["action"] = "private-rejected-value"
    elif mutation == "step":
        change["definition"]["steps"][0] = "private-rejected-value"
    elif mutation == "role":
        del change["definition"]["steps"][0]["role"]
    else:
        change["assessment"]["basis"] = "private-rejected-value"
    payload = {"publication": {"changes": [change]}}
    errors = list(Draft202012Validator(schema).iter_errors(payload))
    assert errors
    issues = _learning_argument_issues(errors, [])
    assert expected in [item["path"] for item in issues]
    assert "private-rejected-value" not in json.dumps(issues)
    assert not any("/selected_record" in item["path"] for item in issues)


@pytest.mark.parametrize("targeted", [False, True])
@pytest.mark.parametrize("has_need", [False, True])
@pytest.mark.parametrize("review_required", [False, True])
def test_applicable_effect_schema_only_offers_current_target_and_need_contract(
    targeted, has_need, review_required
):
    context = request_with_entries()
    context = context.model_copy(
        update={
            "target_entry_version_id": context.target_entry_version_id if targeted else None,
            "capability_review_required": review_required,
            "capability_need": CapabilityNeed(
                capability=CapabilityReference(capability_id="requested-capability", version=1),
                requested_outcome="A bounded compatibility assessment",
                materiality="The compatibility result changes the commitment",
            )
            if has_need
            else None,
        }
    )
    schema = learning_effect_schema(context=context)
    Draft202012Validator.check_schema(schema)
    learned = []
    decisions = set()
    for branch in schema["anyOf"]:
        properties = branch["properties"]
        alternatives = properties["decision"]["enum"]
        decisions.update(alternatives)
        assert ("capability_review" in branch["required"]) == review_required
        assert ("request_assessment" in properties) == has_need
        assert ("request_assessment" in branch["required"]) == has_need
        assert ("human_question" in properties) == (has_need and alternatives == ["investigation"])
        if alternatives == ["learned_belief"]:
            learned.append(properties)
    assert len(learned) == 1
    assessment = learned[0]["assessment"]["properties"]
    assert ("owner_object_id" in assessment) == (not targeted)
    assert ("dimension" in learned[0]["proposal"]["properties"]) == (not targeted)
    if targeted:
        assert assessment["claim_change"]["enum"] == [
            "retained",
            "narrowed",
            "strengthened",
            "retired",
        ]
    else:
        assert "claim_change" not in assessment
    assert ("reviewed_without_change" in decisions) == targeted
    assert not {"resolve_investigation", "reject_investigation"} & decisions
