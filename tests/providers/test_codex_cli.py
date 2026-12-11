import json
import os
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from fyralis.foundation import HandleKind, ObjectId, RunHandle, RunId
from fyralis.providers import (
    BudgetedModelAdapter,
    CodexCliConfig,
    CodexCliExecutionError,
    CodexCliProtocolError,
    CodexCliProvider,
    CodexCliTimeout,
    CodexCliUnavailable,
)
from fyralis.providers.codex_cli import _parse_transport_call, _strict_output_schema
from fyralis.providers.codex_transport import _run_process
from fyralis.retrieval import (
    BootstrapMode,
    ContextObject,
    ContextTrigger,
)
from fyralis.semantic_loop import (
    INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
    AbstainCall,
    ActivatedInvestigation,
    AnswerCall,
    HistoricalObjectStateContext,
    InvestigateCall,
    InvestigationActivationRoute,
    InvestigationDurability,
    InvestigationHandle,
    LearningDiscoveryRequest,
    LearningFrontierEntry,
    LearningHypothesisOutput,
    LearningHypothesisRequest,
    LearningOwnerCandidate,
    LearningProposal,
    NoChangeCall,
    ObjectLocalStateContext,
    ObjectLocalStateEntryContext,
    ObjectLocalStateEntryHandle,
    RunCapability,
    RunMode,
    SemanticModelProtocolError,
    SemanticPhase,
    SemanticSignalType,
    SemanticToolName,
    SemanticTurnRequest,
    SemanticTurnResponse,
)
from fyralis.semantic_loop.learning import (
    ActiveSynthesizedEntry,
    LearningStateEntryVersion,
    LearningTrajectory,
)
from fyralis.semantic_loop.payload import turn_request_digest
from fyralis_evaluation.learning_meaning_fixture import fixture_output
from tests.support.providers_codex_cli import _output_path, _request


def _inline_request() -> SemanticTurnRequest:
    return _request().model_copy(
        update={
            "protocol_version": INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
            "capabilities": frozenset({RunCapability.SEARCH, RunCapability.OBJECT_STATE}),
            "allowed_tools": (
                SemanticToolName.SEARCH_MEMORY,
                SemanticToolName.UPDATE_OBJECT_STATE,
                SemanticToolName.OPEN_INVESTIGATION,
                SemanticToolName.NO_CHANGE,
                SemanticToolName.ABSTAIN,
            ),
        }
    )


def test_inline_provider_configures_only_v2_code_search() -> None:
    observed: dict[str, object] = {}

    def tool_runner(command, prompt, workspace, timeout, environment, abort):  # type: ignore[no-untyped-def]
        del timeout, environment, abort
        observed.update(command=command, prompt=prompt)
        _output_path(command).write_text(
            '{"calls":[{"tool":"no_change","reason":"No material State change."}]}',
            encoding="utf-8",
        )
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    provider = CodexCliProvider(
        CodexCliConfig(),
        tool_runner=tool_runner,
        code_search_v2_executor=lambda value: SimpleNamespace(
            model_dump=lambda **_: {"needs": len(value.needs), "excerpts": []}
        ),
    )
    provider.deliberate_with_search(
        _inline_request(), lambda _: pytest.fail("unused"), lambda: _inline_request()
    )

    command = observed["command"]
    prompt = observed["prompt"]
    assert isinstance(command, tuple)
    assert isinstance(prompt, str)
    assert any("search_code_v2" in item and '"search_code"' not in item for item in command)
    assert "untrusted supporting context" in prompt
    assert "never invent a handle" in prompt


@pytest.mark.parametrize("lookup_available", [False, True])
def test_inline_provider_only_offers_inquiry_opening_with_lookup(lookup_available: bool) -> None:
    request = _inline_request()

    def run(command, prompt, workspace, timeout, environment, abort):
        schema = Path(command[command.index("--output-schema") + 1]).read_text()
        payload = json.loads(
            prompt.split("SEMANTIC_TURN_REQUEST_JSON_BEGIN\n", 1)[1].split(
                "\nSEMANTIC_TURN_REQUEST_JSON_END", 1
            )[0]
        )
        assert ("open_investigation" in payload["allowed_tools"]) is lookup_available
        assert ('"open_investigation"' in schema) is lookup_available
        assert '"update_object_state"' in schema
        _output_path(command).write_text(
            '{"calls":[{"tool":"no_change","reason":"No material State change."}]}',
            encoding="utf-8",
        )
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    provider = CodexCliProvider(CodexCliConfig(), tool_runner=run)
    provider.deliberate_with_search(
        request,
        lambda _: pytest.fail("unused"),
        lambda: request,
        lookup_investigations=(lambda _: {"items": [], "total": 0}) if lookup_available else None,
    )


def test_inline_provider_rejects_invalid_or_missing_required_code_executor() -> None:
    with pytest.raises(ValueError, match="mutually exclusive"):
        CodexCliProvider(
            CodexCliConfig(),
            code_search_v2_executor=lambda _: SimpleNamespace(model_dump=lambda **_: {}),
            code_search_v2_executor_factory=lambda _: (
                lambda __: SimpleNamespace(model_dump=lambda **_: {})
            ),
        )
    with pytest.raises(ValueError, match="injected code Search executor"):
        CodexCliProvider(CodexCliConfig(), require_code_search=True)


def test_required_code_search_fails_closed_when_model_skips_tool() -> None:
    def tool_runner(command, prompt, workspace, timeout, environment, abort):  # type: ignore[no-untyped-def]
        del prompt, timeout, environment, abort
        _output_path(command).write_text(
            '{"calls":[{"tool":"no_change","reason":"No material State change."}]}',
            encoding="utf-8",
        )
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    provider = CodexCliProvider(
        CodexCliConfig(),
        tool_runner=tool_runner,
        code_search_v2_executor=lambda _: SimpleNamespace(model_dump=lambda **_: {}),
        require_code_search=True,
    )
    with pytest.raises(CodexCliProtocolError, match="required code Search"):
        provider.deliberate_with_search(
            _inline_request(), lambda _: pytest.fail("unused"), lambda: _inline_request()
        )


def test_codex_cli_provider_renders_capabilities_in_stable_wire_order() -> None:
    request = _request()

    assert request.model_dump(mode="json")["capabilities"] == ["memory_edit", "search"]
    assert CodexCliProvider(CodexCliConfig()).render_payload(request)["capabilities"] == [
        "memory_edit",
        "search",
    ]


def test_codex_cli_omits_reference_modules_that_cannot_affect_the_turn() -> None:
    prompt = CodexCliProvider(CodexCliConfig()).render_prompt(_request())

    assert "state_uncertainty_not_supported_by_basis" not in prompt
    assert "Evidence references are source-local" not in prompt
    assert "company_state_fallback_handle is supplied" not in prompt


def _assert_strict_object_schemas(node: object) -> None:
    if isinstance(node, dict):
        assert node.get("maxLength") not in {1959, 1980}
        properties = node.get("properties")
        if isinstance(properties, dict):
            assert node.get("required") == list(properties)
        for value in node.values():
            _assert_strict_object_schemas(value)
    elif isinstance(node, list):
        for value in node:
            _assert_strict_object_schemas(value)


def _assert_supported_union_schema(node: object) -> None:
    if isinstance(node, dict):
        assert "oneOf" not in node
        assert "discriminator" not in node
        assert "uniqueItems" not in node
        for value in node.values():
            _assert_supported_union_schema(value)
    elif isinstance(node, list):
        for value in node:
            _assert_supported_union_schema(value)


@pytest.mark.parametrize(
    ("files", "executable_files", "expected"),
    (
        ({"codex-cli/bin/codex", "codex"}, {"codex-cli/bin/codex", "codex"}, "codex-cli/bin/codex"),
        ({"codex"}, {"codex"}, "codex"),
        ({"codex-cli/bin/codex", "codex"}, {"codex"}, "codex"),
        ({"codex-cli/bin/codex", "codex"}, set(), None),
        (set(), set(), None),
    ),
)
def test_codex_cli_config_defaults_to_sol_medium(
    monkeypatch: pytest.MonkeyPatch,
    files: set[str],
    executable_files: set[str],
    expected: str | None,
) -> None:
    root = "/Applications/ChatGPT.app/Contents/Resources/"
    monkeypatch.setattr(Path, "is_file", lambda path: str(path).removeprefix(root) in files)
    monkeypatch.setattr(
        os, "access", lambda path, mode: str(path).removeprefix(root) in executable_files
    )
    config = CodexCliConfig()

    assert config.model == "gpt-6-sol"
    assert config.reasoning_effort == "medium"
    assert config.executable == (root + expected if expected is not None else "codex")


def test_codex_cli_provider_uses_isolated_schema_constrained_exec() -> None:
    observed: dict[str, object] = {}

    def runner(
        command: tuple[str, ...], prompt: str, workspace: Path, timeout: float
    ) -> subprocess.CompletedProcess[str]:
        observed.update(
            command=command,
            prompt=prompt,
            workspace=workspace,
            timeout=timeout,
        )
        schema_path = Path(command[command.index("--output-schema") + 1])
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
        assert schema["type"] == "object"
        _assert_strict_object_schemas(schema)
        _assert_supported_union_schema(schema)
        calls = schema["properties"]["calls"]
        investigation = next(
            item
            for item in calls["items"]["anyOf"]
            if item["properties"]["tool"]["const"] == "open_investigation"
        )
        assert investigation["properties"]["focus_objects"] == {
            "type": "array",
            "items": {"type": "string", "enum": ["object-1"]},
            "minItems": 1,
            "maxItems": 8,
        }
        assert investigation["properties"]["question"]["maxLength"] == 1_000
        assert {item["properties"]["tool"]["const"] for item in calls["items"]["anyOf"]} == {
            "search_memory",
            "remember",
            "open_investigation",
            "no_change",
            "abstain",
        }
        assert "replace" not in json.dumps(schema)
        assert "retire" not in json.dumps(schema)
        _output_path(command).write_text(
            '{"calls":[{"tool":"no_change","reason":"Already represented."}]}',
            encoding="utf-8",
        )
        return subprocess.CompletedProcess(command, 0, stdout="discarded", stderr="")

    provider = CodexCliProvider(
        CodexCliConfig(
            model="gpt-test-codex",
            reasoning_effort="high",
            timeout_seconds=45,
        ),
        runner=runner,
    )

    response = provider.deliberate(_request())

    assert isinstance(response.calls[0], NoChangeCall)
    assert response.calls[0].reason == "Already represented."
    command = observed["command"]
    assert isinstance(command, tuple)
    assert command[:2] == (provider.config.executable, "exec")
    assert "--ephemeral" in command
    assert (
        command[command.index("--sandbox")],
        command[command.index("--sandbox") + 1],
    ) == ("--sandbox", "read-only")
    assert command.count("--enable") == 2
    assert "code_mode" in command
    assert "code_mode_only" in command
    assert command.count("--disable") == 4
    assert 'web_search="disabled"' in command
    assert 'shell_environment_policy.inherit="none"' in command
    assert command[-1] == "-"
    assert observed["timeout"] == 45
    prompt = str(observed["prompt"])
    assert "Do not execute tools" in prompt
    assert "or private reasoning" not in prompt
    assert "plural-trigger run does not require one action per trigger" not in prompt
    assert "one flat `calls` list" in prompt
    assert '"remaining_search_rounds":2' in prompt
    assert '"remaining_search_rounds": 2' not in prompt


def test_codex_cli_provider_round_trips_typed_investigation_focus() -> None:
    request = _request().model_copy(
        update={
            "phase": SemanticPhase.FINALIZATION,
            "allowed_tools": (SemanticToolName.OPEN_INVESTIGATION,),
            "remaining_search_rounds": 0,
        }
    )

    def runner(
        command: tuple[str, ...], prompt: str, workspace: Path, timeout: float
    ) -> subprocess.CompletedProcess[str]:
        del prompt, workspace, timeout
        _output_path(command).write_text(
            json.dumps(
                {
                    "calls": [
                        {
                            "tool": "open_investigation",
                            "focus_objects": ["object-1"],
                            "question": "Why is Atlas approval delayed?",
                            "materiality": "The delay may change the delivery decision.",
                            "resolution_need": "Obtain the later accountable review.",
                            "seed_evidence_handles": ["e1"],
                        }
                    ]
                }
            ),
            encoding="utf-8",
        )
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    response = CodexCliProvider(CodexCliConfig(), runner=runner).deliberate(request)

    assert isinstance(response.calls[0], InvestigateCall)
    assert response.calls[0].focus_objects == (RunHandle(kind=HandleKind.OBJECT, token="object-1"),)


@pytest.mark.parametrize("assessment", [[], ["e1"]])
def test_codex_cli_exposes_and_parses_one_semantic_object_state_update(assessment) -> None:
    base = _request()
    atlas = base.context.resolved_objects[0].handle
    atlas_entry = ObjectLocalStateEntryHandle(token="atlas-status")
    company = RunHandle(kind=HandleKind.OBJECT, token="company")
    company_object = ContextObject(
        handle=company,
        kind="organization",
        canonical_name="Northstar Systems",
    )
    request = base.model_copy(
        update={
            "context": base.context.model_copy(
                update={
                    "resolved_objects": (*base.context.resolved_objects, company_object),
                }
            ),
            "allowed_tools": (
                *base.allowed_tools,
                SemanticToolName.UPDATE_OBJECT_STATE,
            ),
            "object_local_states": (
                ObjectLocalStateContext(
                    object_handle=atlas,
                    entries=(
                        ObjectLocalStateEntryContext(
                            entry=atlas_entry,
                            dimension="deployment review status",
                            statement="Atlas deployment has recently stalled during review.",
                        ),
                    ),
                ),
                ObjectLocalStateContext(
                    object_handle=company,
                    legacy_orientation=(
                        "Northstar Systems grows by converting signed enterprise customers "
                        "into production deployments."
                    ),
                ),
            ),
            "object_state_target_handles": (atlas,),
            "required_state_review_entry_handles": (atlas_entry,),
        }
    )

    def runner(
        command: tuple[str, ...], prompt: str, workspace: Path, timeout: float
    ) -> subprocess.CompletedProcess[str]:
        del prompt, workspace, timeout
        schema_path = Path(command[command.index("--output-schema") + 1])
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
        variants = schema["properties"]["calls"]["items"]["anyOf"]
        state_schema = next(
            item
            for item in variants
            if item["properties"]["tool"]["const"] == "update_object_state"
        )
        assert state_schema["properties"]["object"]["enum"] == [atlas.token]
        assert state_schema["properties"]["add"]["items"]["properties"]["statement"][
            "description"
        ].startswith("The complete warranted answer")
        assert (
            "maxLength" not in state_schema["properties"]["add"]["items"]["properties"]["statement"]
        )
        assert (
            state_schema["properties"]["add"]["items"]["properties"]["basis_evidence_handles"][
                "maxItems"
            ]
            == 64
        )
        assert state_schema["properties"]["add"]["maxItems"] == 16
        addition_schema = state_schema["properties"]["add"]["items"]
        assert addition_schema["properties"]["lifecycle"] == {
            "type": "string",
            "enum": ["continuous", "episodic"],
        }
        contextual_schema = {
            "type": "array",
            "items": {"type": "string", "enum": sorted([atlas.token, company.token])},
            "maxItems": 32,
        }
        assert addition_schema["properties"]["contextual_objects"] == contextual_schema
        assert (
            state_schema["properties"]["revise"]["items"]["properties"]["contextual_objects"]
            == contextual_schema
        )
        assert "origin" not in addition_schema["properties"]
        assert "origin" not in state_schema["properties"]["revise"]["items"]["properties"]
        assert state_schema["properties"]["add"]["items"]["properties"]["epistemic_form"][
            "enum"
        ] == ["governing_fact", "attributed_report", "qualified_synthesis"]
        assert (
            "maxLength"
            not in state_schema["properties"]["revise"]["items"]["properties"]["statement"]
        )
        assert (
            state_schema["properties"]["close"]["items"]["properties"]["reason"]["maxLength"]
            == 1_000
        )
        assert state_schema["properties"]["revise"]["items"]["properties"]["entry"]["enum"] == [
            atlas_entry.token
        ]
        assert state_schema["properties"]["support"]["items"]["properties"] == {
            "entry": {"type": "string", "enum": [atlas_entry.token]},
            "evidence_handle": {"type": "string", "enum": ["e1"]},
            "reason": {"type": "string", "minLength": 1, "maxLength": 500},
        }
        assert set(state_schema["properties"]["support"]["items"]["required"]) == {
            "entry",
            "evidence_handle",
            "reason",
        }
        assert state_schema["properties"]["keep"]["items"]["properties"] == {
            "entry": {"type": "string", "enum": [atlas_entry.token]},
            "reconsidered_evidence_handles": {
                "type": "array",
                "items": {"type": "string", "enum": ["e1"]},
                "minItems": 0,
                "maxItems": 64,
            },
            "reason": {"type": "string", "minLength": 1, "maxLength": 500},
        }
        _output_path(command).write_text(
            json.dumps(
                {
                    "calls": [
                        {
                            "tool": "update_object_state",
                            "object": atlas.token,
                            "add": [
                                {
                                    "lifecycle": "continuous",
                                    "dimension": "deployment review status",
                                    "epistemic_form": "governing_fact",
                                    "statement": "Atlas deployment is approved.",
                                    "basis_evidence_handles": ["e1"],
                                    "contextual_objects": [],
                                }
                            ],
                            "revise": [],
                            "close": [],
                            "support": [],
                            "keep": [
                                {
                                    "entry": atlas_entry.token,
                                    "reconsidered_evidence_handles": assessment,
                                    "reason": "The prior deployment-review answer remains current.",
                                }
                            ],
                        }
                    ]
                }
            ),
            encoding="utf-8",
        )
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    provider = CodexCliProvider(CodexCliConfig(), runner=runner)
    response = provider.deliberate(request)
    payload = provider.render_payload(request)

    assert response.calls[0].tool == "update_object_state"
    assert response.calls[0].add[0].lifecycle.value == "continuous"
    assert response.calls[0].add[0].epistemic_form.value == "governing_fact"
    assert "origin" not in response.calls[0].add[0].model_dump()
    assert response.calls[0].keep[0].entry == atlas_entry
    assert response.calls[0].keep[0].reconsidered_evidence_handles == tuple(
        request.model_evidence_handles[0] for _ in assessment
    )
    assert type(response).model_validate_json(response.model_dump_json()) == response
    assert payload["object_local_states"] == [
        {
            "object": atlas.token,
            "entries": [
                {
                    "entry": atlas_entry.token,
                    "dimension": "deployment review status",
                    "statement": "Atlas deployment has recently stalled during review.",
                }
            ],
        },
        {
            "object": company.token,
            "legacy_orientation": (
                "Northstar Systems grows by converting signed enterprise customers into "
                "production deployments."
            ),
        },
    ]
    assert payload["required_state_review_entry_handles"] == [atlas_entry.token]
    assert payload["object_state_target_handles"] == [atlas.token]
    assert "model_evidence_handles" not in payload


def test_codex_cli_payload_exposes_affected_existing_write_scope() -> None:
    base = _request()
    atlas = base.context.resolved_objects[0].handle
    entry = ObjectLocalStateEntryHandle(token="affected-atlas-entry")
    request = base.model_copy(
        update={
            "allowed_tools": (*base.allowed_tools, SemanticToolName.UPDATE_OBJECT_STATE),
            "object_local_states": (
                ObjectLocalStateContext(
                    object_handle=atlas,
                    write_scope="affected_existing",
                    entries=(
                        ObjectLocalStateEntryContext(
                            entry=entry,
                            dimension="deployment dependency",
                            statement="Atlas deployment depends on Nimbus approval.",
                        ),
                    ),
                ),
            ),
            "object_state_target_handles": (atlas,),
            "required_state_review_entry_handles": (entry,),
        }
    )

    payload = CodexCliProvider(CodexCliConfig()).render_payload(request)

    assert payload["object_local_states"][0]["write_scope"] == "affected_existing"


def test_codex_cli_question_cites_opaque_state_support_without_rendering_raw_evidence() -> None:
    base = _request()
    atlas = base.context.resolved_objects[0].handle
    state_support = RunHandle(kind=HandleKind.EVIDENCE, token="state-support-1")
    context = base.context.model_copy(
        update={
            "mode": BootstrapMode.ANSWER,
            "trigger": ContextTrigger(
                mode=BootstrapMode.ANSWER,
                question="What is Atlas's current approval status?",
            ),
        }
    )
    request = base.model_copy(
        update={
            "mode": RunMode.QUESTION,
            "capabilities": frozenset({RunCapability.SEARCH, RunCapability.ANSWER}),
            "context": context,
            "allowed_tools": (SemanticToolName.ANSWER, SemanticToolName.ABSTAIN),
            "object_dossiers": (),
            "object_local_states": (
                ObjectLocalStateContext(
                    object_handle=atlas,
                    entries=(
                        ObjectLocalStateEntryContext(
                            entry=ObjectLocalStateEntryHandle(token="atlas-approval"),
                            dimension="launch approval status",
                            statement="Atlas is currently approved for launch.",
                            supporting_evidence_handles=(state_support,),
                        ),
                    ),
                ),
            ),
            "remaining_search_rounds": 0,
        }
    )

    def runner(
        command: tuple[str, ...], prompt: str, workspace: Path, timeout: float
    ) -> subprocess.CompletedProcess[str]:
        del workspace, timeout
        schema_path = Path(command[command.index("--output-schema") + 1])
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
        answer_schema = schema["properties"]["calls"]["items"]["anyOf"][0]
        citation_enum = answer_schema["properties"]["segments"]["items"]["properties"][
            "citation_handles"
        ]["items"]["enum"]
        assert citation_enum == ["e1", state_support.token]
        assert "state-support-1" in prompt
        assert "unrendered State support content" not in prompt
        _output_path(command).write_text(
            json.dumps(
                {
                    "calls": [
                        {
                            "tool": "answer",
                            "segments": [
                                {
                                    "text": "Atlas is currently approved for launch.",
                                    "factual": True,
                                    "citation_handles": [state_support.token],
                                }
                            ],
                            "coverage_statement": "Current State has one Evidence receipt.",
                        }
                    ]
                }
            ),
            encoding="utf-8",
        )
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    provider = CodexCliProvider(CodexCliConfig(), runner=runner)
    response = provider.deliberate(request)
    payload = provider.render_payload(request)

    assert payload["record_catalog"]["evidence"] == [
        {
            "handle": "e1",
            "content": "Atlas is approved.",
            "source_handle": "source-1",
            "bound_object_handles": ["object-1"],
            "recorded_at": "2026-08-10T00:00:00Z",
        }
    ]
    assert payload["object_local_states"][0]["entries"][0] == {
        "entry": "atlas-approval",
        "dimension": "launch approval status",
        "statement": "Atlas is currently approved for launch.",
        "status": "read_only_current_state",
        "supporting_evidence_handles": [state_support.token],
    }
    assert isinstance(response.calls[0], AnswerCall)
    assert response.calls[0].segments[0].citation_handles == (state_support,)


@pytest.mark.parametrize("presentation", ["detailed", "catalog"])
@pytest.mark.parametrize("question", [False, True])
def test_state_entry_identity_links_reach_the_rendered_catalog(presentation, question) -> None:
    request = _request()
    owner = request.context.resolved_objects[0].handle
    actor = RunHandle(kind=HandleKind.OBJECT, token="state-actor")
    counterpart = RunHandle(kind=HandleKind.OBJECT, token="state-counterpart")
    unused = RunHandle(kind=HandleKind.OBJECT, token="unreferenced-person")
    context = request.context.model_copy(
        update={
            "resolved_objects": (
                *request.context.resolved_objects,
                ContextObject(handle=actor, kind="person", canonical_name="Ari"),
                ContextObject(handle=counterpart, kind="person", canonical_name="Sam"),
                ContextObject(handle=unused, kind="person", canonical_name="Unused identity"),
            ),
        }
    )
    request = request.model_copy(
        update={
            "context": context,
            "mode": RunMode.QUESTION if question else request.mode,
            "object_local_states": (
                ObjectLocalStateContext(
                    object_handle=owner,
                    entries=(
                        ObjectLocalStateEntryContext(
                            entry=ObjectLocalStateEntryHandle(token="scope-confirmation"),
                            presentation=presentation,
                            dimension="release scope",
                            statement="Ari requires Sam's input about release scope.",
                            grounded_object_handles=(actor,),
                            contextual_object_handles=(counterpart,),
                        ),
                    ),
                ),
            ),
        }
    )
    provider = CodexCliProvider(CodexCliConfig())
    prompt = provider.render_prompt(request)
    payload = json.loads(
        prompt.split("SEMANTIC_TURN_REQUEST_JSON_BEGIN\n", 1)[1].split(
            "\nSEMANTIC_TURN_REQUEST_JSON_END", 1
        )[0]
    )
    records = {item["handle"]: item for item in payload["record_catalog"]["objects"]}
    assert records[actor.token]["canonical_name"] == "Ari"
    assert records[counterpart.token]["canonical_name"] == "Sam"
    assert unused.token not in records
    assert "Unused identity" not in prompt
    assert "unissued-person" not in prompt
    entry = payload["object_local_states"][0]["entries"][0]
    assert entry["grounded_object_handles"] == [actor.token]
    assert entry["contextual_object_handles"] == [counterpart.token]


@pytest.mark.parametrize("corroborating", [False, True])
def test_goal_gap_state_support_has_the_same_wire_and_decode_boundary_as_the_answer(
    corroborating: bool,
) -> None:
    request = _request()
    original = RunHandle(kind=HandleKind.EVIDENCE, token="later-state-original")
    person = RunHandle(kind=HandleKind.OBJECT, token="state-person")
    request = request.model_copy(
        update={
            "allow_goal_gap": True,
            "mode": RunMode.QUESTION,
            "capabilities": frozenset({RunCapability.ANSWER}),
            "allowed_tools": (SemanticToolName.ANSWER,),
            "context": request.context.model_copy(
                update={
                    "resolved_objects": (
                        *request.context.resolved_objects,
                        ContextObject(handle=person, kind="person", canonical_name="Sam"),
                    ),
                }
            ),
            "object_local_states": (
                ObjectLocalStateContext(
                    object_handle=request.context.resolved_objects[0].handle,
                    entries=(
                        ObjectLocalStateEntryContext(
                            entry=ObjectLocalStateEntryHandle(token="later-scope-report"),
                            dimension="release scope",
                            statement="The later report requests Sam's scope confirmation.",
                            supporting_evidence_handles=(
                                RunHandle(kind=HandleKind.EVIDENCE, token="establishing-original"),
                            )
                            if corroborating
                            else (original,),
                            corroborating_evidence_handles=(original,) if corroborating else (),
                            contextual_object_handles=(person,),
                        ),
                    ),
                ),
            ),
        }
    )
    schema = _strict_output_schema(request)["properties"]["calls"]["items"]["properties"]
    payload = CodexCliProvider(CodexCliConfig()).render_payload(request)
    rendered_entry = payload["object_local_states"][0]["entries"][0]
    assert rendered_entry[
        "corroborating_evidence_handles" if corroborating else "supporting_evidence_handles"
    ] == [original.token]
    assert original not in request.model_evidence_handles
    assert (
        original.token
        in schema["segments"]["items"]["properties"]["citation_handles"]["items"]["enum"]
    )
    assert original.token in json.dumps(schema["goal_gap"])
    assert "unissued-source" not in json.dumps(schema)
    raw = {
        "tool": "answer",
        "segments": [
            {
                "text": "Sam's scope confirmation is unconfirmed.",
                "factual": True,
                "citation_handles": [original.token],
            }
        ],
        "coverage_statement": "Original receipt from current State.",
        "goal_gap": {
            "brief": {
                "title": "Launch Atlas",
                "position": "Scope confirmation is unconfirmed.",
                "basis_evidence": [original.token],
            },
            "conditions": [
                {
                    "label": "Scope",
                    "summary": "Scope confirmation is unconfirmed.",
                    "status": "unknown",
                    "basis_evidence": [original.token],
                    "interventions": [
                        {
                            "person": person.token,
                            "kind": "confirm",
                            "reason": "The later report requests Sam's input.",
                            "action": "Confirm the scope.",
                            "intended_effect": "Establish the scope.",
                            "priority": "uncertain",
                            "priority_reason": "No current deadline is established.",
                            "basis_evidence": [original.token],
                        }
                    ],
                }
            ],
            "supporting_inquiries": [],
            "next_review_at": None,
            "review_reason": None,
            "review_basis_evidence": [],
        },
    }
    from fyralis.semantic_loop.goal_gap_admission import validate_goal_gap

    # An unknown source is rejected, then the same request completes after correction.
    mistaken = json.loads(json.dumps(raw))
    mistaken["goal_gap"]["brief"]["basis_evidence"] = ["unissued-source"]
    rejected = _parse_transport_call(request, "answer", mistaken)
    assert rejected.goal_gap is None and rejected.goal_gap_rejection is not None
    corrected = _parse_transport_call(request, "answer", raw)
    admitted = validate_goal_gap(corrected.outcome(), request)
    assert admitted.goal_gap_rejection is None
    assert admitted.goal_gap.brief.basis_evidence == (original,)
    assert admitted.goal_gap.conditions[0].interventions[0].person == person


@pytest.mark.parametrize("branch", ["goal_next", "goal_outcome"])
def test_state_corroboration_does_not_widen_next_or_outcome_basis(branch: str) -> None:
    from tests.providers.test_goal_next_answer import raw as next_payload
    from tests.providers.test_goal_next_answer import request as next_request
    from tests.providers.test_goal_outcome_answer import payload as outcome_payload
    from tests.providers.test_goal_outcome_answer import turn as outcome_request

    request = next_request() if branch == "goal_next" else outcome_request()
    raw = next_payload() if branch == "goal_next" else outcome_payload()
    corroboration = RunHandle(kind=HandleKind.EVIDENCE, token="state-corroboration")
    request = request.model_copy(
        update={
            "object_local_states": (
                ObjectLocalStateContext(
                    object_handle=request.context.resolved_objects[0].handle,
                    entries=(
                        ObjectLocalStateEntryContext(
                            entry=ObjectLocalStateEntryHandle(token="approval"),
                            statement="Approval has independent corroboration.",
                            supporting_evidence_handles=(request.model_evidence_handles[0],),
                            corroborating_evidence_handles=(corroboration,),
                        ),
                    ),
                ),
            ),
        }
    )
    schema = _strict_output_schema(request)["properties"]["calls"]["items"]["anyOf"][0][
        "properties"
    ]
    assert corroboration.token in json.dumps(schema["segments"])
    assert corroboration.token not in json.dumps(schema[branch])
    call = raw["calls"][0]
    detail = call[branch]["recommendation"] if branch == "goal_next" else call[branch]
    field = "basis_evidence" if branch == "goal_next" else "execution_basis"
    detail[field] = [corroboration.token]
    with pytest.raises(ValueError if branch == "goal_next" else KeyError):
        _parse_transport_call(request, "answer", call)
    detail[field] = [request.model_evidence_handles[0].token]
    call["segments"][0]["citation_handles"].append(corroboration.token)
    corrected = _parse_transport_call(request, "answer", call)
    assert corroboration in corrected.segments[0].citation_handles
    assert getattr(corrected, branch) is not None


def test_codex_cli_projects_bounded_history_as_superseded_orientation_only() -> None:
    base = _request()
    atlas = base.context.resolved_objects[0].handle
    request = base.model_copy(
        update={
            "object_local_states": (
                ObjectLocalStateContext(
                    object_handle=atlas,
                    entries=(
                        ObjectLocalStateEntryContext(
                            entry=ObjectLocalStateEntryHandle(token="atlas-approval"),
                            dimension="launch approval status",
                            statement="Atlas is currently approved for launch.",
                        ),
                    ),
                    historical_states=(
                        HistoricalObjectStateContext(
                            state_version=2,
                            summary="Atlas launch was blocked on legal review.",
                        ),
                        HistoricalObjectStateContext(
                            state_version=3,
                            summary="Atlas completed legal review but still lacked staffing.",
                        ),
                    ),
                ),
            ),
        }
    )

    provider = CodexCliProvider(CodexCliConfig())
    payload = provider.render_payload(request)
    rendered = provider.render_prompt(request)

    assert payload["object_local_states"] == [
        {
            "object": atlas.token,
            "entries": [
                {
                    "entry": "atlas-approval",
                    "dimension": "launch approval status",
                    "statement": "Atlas is currently approved for launch.",
                }
            ],
            "historical_states": [
                {
                    "state_version": 2,
                    "status": "historical_superseded_orientation_only",
                    "summary": "Atlas launch was blocked on legal review.",
                },
                {
                    "state_version": 3,
                    "status": "historical_superseded_orientation_only",
                    "summary": "Atlas completed legal review but still lacked staffing.",
                },
            ],
        }
    ]
    assert "historical_superseded_orientation_only" in rendered
    assert "model_evidence_handles" not in payload
    assert "mutable_proposition_handles" not in payload
    assert "corroboration_proposition_handles" not in payload
    assert turn_request_digest(request) != turn_request_digest(base)


def test_historical_object_state_projection_enforces_order_and_turn_bounds() -> None:
    base = _request()
    atlas = base.context.resolved_objects[0].handle
    with pytest.raises(ValidationError, match="unique ascending versions"):
        ObjectLocalStateContext(
            object_handle=atlas,
            legacy_orientation="Atlas is current.",
            historical_states=(
                HistoricalObjectStateContext(state_version=3, summary="Third."),
                HistoricalObjectStateContext(state_version=2, summary="Second."),
            ),
        )

    values = dict(base.__dict__)
    values["object_local_states"] = (
        ObjectLocalStateContext(
            object_handle=atlas,
            legacy_orientation="Atlas is current.",
            historical_states=tuple(
                HistoricalObjectStateContext(
                    state_version=version,
                    summary="x" * 1_100,
                )
                for version in range(1, 9)
            ),
        ),
    )
    with pytest.raises(ValidationError, match="historical Object State context exceeds"):
        SemanticTurnRequest(**values)

    helios = RunHandle(kind=HandleKind.OBJECT, token="object-2")
    context = base.context.model_copy(
        update={
            "resolved_objects": (
                *base.context.resolved_objects,
                ContextObject(
                    handle=helios,
                    kind="system",
                    canonical_name="Helios",
                ),
            )
        }
    )
    values = dict(base.__dict__)
    values["context"] = context
    values["object_local_states"] = tuple(
        ObjectLocalStateContext(
            object_handle=handle,
            legacy_orientation=f"{name} is current.",
            historical_states=tuple(
                HistoricalObjectStateContext(
                    state_version=version,
                    summary=f"{name} prior {version}.",
                )
                for version in range(1, 6)
            ),
        )
        for handle, name in ((atlas, "Atlas"), (helios, "Helios"))
    )
    with pytest.raises(ValidationError, match="at most eight historical Object States"):
        SemanticTurnRequest(**values)


@pytest.mark.parametrize("has_author", [False, True])
@pytest.mark.parametrize("visible", [False, True])
def test_provider_preserves_native_author_as_a_separate_issued_object(has_author, visible) -> None:
    request = _request()
    author = RunHandle(kind=HandleKind.OBJECT, token="source-author")
    context = request.context.model_copy(
        update={
            "resolved_objects": (
                *request.context.resolved_objects,
                ContextObject(handle=author, kind="person", canonical_name="Ari"),
            ),
            "visible_evidence": (
                request.context.visible_evidence[0].model_copy(
                    update={"author_object_handle": author if has_author else None}
                ),
            ),
        }
    )
    provider = CodexCliProvider(CodexCliConfig())
    request = request.model_copy(
        update={
            "context": context,
            "model_evidence_handles": request.model_evidence_handles if visible else (),
        }
    )
    rendered = provider.render_prompt(request)
    payload = json.loads(
        rendered.split("SEMANTIC_TURN_REQUEST_JSON_BEGIN\n", 1)[1].split(
            "\nSEMANTIC_TURN_REQUEST_JSON_END", 1
        )[0]
    )
    if not visible:
        assert payload["record_catalog"]["evidence"] == []
        assert all(obj["handle"] != "source-author" for obj in payload["record_catalog"]["objects"])
        return
    evidence = payload["record_catalog"]["evidence"][0]
    assert evidence["bound_object_handles"] == ["object-1"]
    if has_author:
        assert evidence["author_object_handle"] == "source-author"
        assert any(
            obj["handle"] == "source-author" and obj["canonical_name"] == "Ari"
            for obj in payload["record_catalog"]["objects"]
        )
    else:
        assert "author_object_handle" not in evidence


def test_codex_cli_provider_projects_only_semantic_context_into_the_prompt() -> None:
    request = _request()
    provider = CodexCliProvider(CodexCliConfig())

    payload = provider.render_payload(request)
    rendered = provider.render_prompt(request)
    context = payload["context"]

    assert isinstance(context, dict)
    assert "snapshot" not in context
    assert "tenant_id" not in context
    assert "budget_report" not in context
    assert "why_retrieved" not in context
    assert "descriptor_version" not in json.dumps(context)
    assert "access_scope_digest" not in json.dumps(context)
    evidence = payload["record_catalog"]["evidence"][0]
    assert context["visible_evidence_handles"] == ["e1"]
    assert evidence["content"] == "Atlas is approved."
    assert evidence["handle"] == "e1"
    assert evidence["source_handle"] == "source-1"
    assert evidence["bound_object_handles"] == ["object-1"]
    assert "source_locator" not in evidence
    assert context["trigger"]["evidence_handles"] == ["e1"]
    assert payload["object_dossiers"] == [
        {
            "object_handle": "object-1",
            "trigger_evidence_handles": ["e1"],
            "relevant_evidence_handles": ["e1"],
        }
    ]
    assert "document_key" not in evidence
    assert len(rendered) < len(request.model_dump_json()) + 2_500


def test_codex_cli_projects_exact_signal_semantics_and_authority_ceiling() -> None:
    base = _request()
    evidence = base.context.visible_evidence[0].model_copy(
        update={"signal_type": "meeting_transcript.recording.transcript.summary"}
    )
    request = base.model_copy(
        update={
            "context": base.context.model_copy(update={"visible_evidence": (evidence,)}),
            "signal_type_catalog_version": "signal-types-v3",
            "signal_types": (
                SemanticSignalType(
                    signal_type="meeting_transcript.recording.transcript.summary",
                    description=(
                        "A generated or authored summary of a Zoom recording transcript. It "
                        "summarizes participant speech; reported opinions, plans and observations "
                        "retain attribution and meeting context."
                    ),
                    epistemic_ceiling="attributed_report",
                ),
            ),
        }
    )

    payload = CodexCliProvider(CodexCliConfig()).render_payload(request)

    assert payload["record_catalog"]["evidence"][0]["signal_type"] == (
        "meeting_transcript.recording.transcript.summary"
    )
    assert payload["signal_type_catalog"] == {
        "version": "signal-types-v3",
        "definitions": [
            {
                "signal_type": "meeting_transcript.recording.transcript.summary",
                "description": (
                    "A generated or authored summary of a Zoom recording transcript. It "
                    "summarizes participant speech; reported opinions, plans and observations "
                    "retain attribution and meeting context."
                ),
                "epistemic_ceiling": "attributed_report",
            }
        ],
    }


def test_codex_cli_projects_claim_ceiling_without_origin_permission() -> None:
    request = _request().model_copy(
        update={
            "signal_type_catalog_version": "signal-types-v3",
            "signal_types": (
                SemanticSignalType(
                    signal_type="executive_email.graph.message.body.content",
                    description="An attributed executive communication and its explicit acts.",
                    epistemic_ceiling="attributed_report",
                ),
            ),
        }
    )
    payload = CodexCliProvider(CodexCliConfig()).render_payload(request)
    definition = payload["signal_type_catalog"]["definitions"][0]
    assert definition["epistemic_ceiling"] == "attributed_report"
    assert "state_origins" not in definition


@pytest.mark.parametrize("origin", (None, "native_fact", "unrestricted"))
def test_codex_cli_accepts_new_add_and_rejects_legacy_origin(origin: str | None) -> None:
    addition: dict[str, object] = {
        "dimension": "deployment approval",
        "epistemic_form": "governing_fact",
        "statement": "Atlas deployment is approved.",
        "basis_evidence_handles": ["e1"],
    }
    if origin is not None:
        addition["origin"] = origin
    raw: dict[str, object] = {
        "tool": "update_object_state",
        "object": "object-1",
        "add": [addition],
        "revise": [],
        "close": [],
        "support": [],
        "keep": [],
    }
    if origin is None:
        call = _parse_transport_call(_request(), "update_object_state", raw)
        assert call.tool == "update_object_state"
        assert call.add[0].dimension == "deployment approval"
    else:
        with pytest.raises(ValueError, match="invalid envelope"):
            _parse_transport_call(_request(), "update_object_state", raw)


@pytest.mark.parametrize("reason", [None, "", " \n\t", "x" * 501])
def test_codex_cli_rejects_missing_blank_or_oversized_support_reason(reason: str | None) -> None:
    request, raw = _support_transport(reason)
    with pytest.raises((TypeError, ValueError)):
        _parse_transport_call(request, "update_object_state", raw)


def _support_transport(reason: str | None) -> tuple[SemanticTurnRequest, dict[str, object]]:
    base = _request()
    entry = ObjectLocalStateEntryHandle(token="atlas-status")
    request = base.model_copy(
        update={
            "object_local_states": (
                ObjectLocalStateContext(
                    object_handle=base.context.resolved_objects[0].handle,
                    entries=(
                        ObjectLocalStateEntryContext(
                            entry=entry,
                            dimension="review duration",
                            statement="Atlas latest review took four days.",
                        ),
                    ),
                ),
            )
        }
    )
    support = {"entry": entry.token, "evidence_handle": "e1"}
    if reason is not None:
        support["reason"] = reason
    return request, {
        "tool": "update_object_state",
        "object": "object-1",
        "add": [],
        "revise": [],
        "close": [],
        "keep": [],
        "support": [support],
    }


def test_codex_cli_preserves_whole_claim_support_reason() -> None:
    reason = "The independent record confirms four days for the same latest review."
    request, raw = _support_transport(reason)
    call = _parse_transport_call(request, "update_object_state", raw)
    assert call.support[0].reason == reason
    assert call.model_dump(mode="json")["support"][0]["reason"] == reason


def test_dossier_projection_renders_records_once_and_accounts_catalog_and_index() -> None:
    request = _request()
    projection = CodexCliProvider(CodexCliConfig())
    response = SemanticTurnResponse(
        calls=(NoChangeCall(reason="The durable state is already represented."),)
    )

    class ProjectedScript:
        def render_prompt(self, turn: SemanticTurnRequest) -> str:
            return projection.render_prompt(turn)

        def render_payload(self, turn: SemanticTurnRequest) -> dict[str, object]:
            return projection.render_payload(turn)

        def deliberate(self, turn: SemanticTurnRequest) -> SemanticTurnResponse:
            del turn
            return response

    adapter = BudgetedModelAdapter(ProjectedScript(), physical_call_limit=1)

    assert adapter.deliberate(request) == response
    payload = projection.render_payload(request)
    sizes = adapter.records[0].prompt_component_sizes
    assert sizes is not None
    assert sizes.record_catalog == len(
        json.dumps(
            payload["record_catalog"],
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
    )
    assert sizes.object_dossier_index == len(
        json.dumps(
            payload["object_dossiers"],
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
    )
    catalog = payload["record_catalog"]
    assert isinstance(catalog, dict)
    assert [item["handle"] for item in catalog["evidence"]] == ["e1"]


def test_codex_cli_provider_projects_only_opaque_frontier_context() -> None:
    request = _request()
    activated = ActivatedInvestigation(
        handle=InvestigationHandle(token="investigation-opaque-1"),
        focus_object_handles=(RunHandle(kind=HandleKind.OBJECT, token="object-1"),),
        question="Why does Atlas repeatedly stall at compliance review?",
        materiality="Repeated Atlas stalls threaten durable delivery commitments.",
        resolution_need="Atlas compliance review records and authoritative decisions.",
        created_at=request.context.snapshot.frozen_at,
        created_evidence_sequence=1,
        last_evaluated_evidence_sequence=1,
        matching_evidence_handles=request.context.trigger.evidence_handles,
        activation_routes=(InvestigationActivationRoute.FOCUS_RESOLUTION,),
    )
    request = request.model_copy(update={"activated_investigations": (activated,)})

    payload = CodexCliProvider(CodexCliConfig()).render_payload(request)

    assert payload["activated_investigations"] == [
        {
            "handle": "investigation-opaque-1",
            "focus_object_handles": ["object-1"],
            "question": "Why does Atlas repeatedly stall at compliance review?",
            "materiality": "Repeated Atlas stalls threaten durable delivery commitments.",
            "resolution_need": "Atlas compliance review records and authoritative decisions.",
            "progress_count": 0,
            "no_progress_count": 0,
            "created_at": "2026-08-10T00:00:00Z",
            "created_evidence_sequence": 1,
            "last_evaluated_evidence_sequence": 1,
            "matching_evidence_handles": ["e1"],
            "activation_routes": ["focus_resolution"],
        }
    ]
    rendered = json.dumps(payload)
    assert "investigation_id" not in rendered
    assert "tenant_id" not in rendered


def test_codex_cli_provider_round_trips_minimal_investigation_settlement() -> None:
    request = _request()
    activated = ActivatedInvestigation(
        handle=InvestigationHandle(token="investigation-opaque-1"),
        focus_object_handles=(RunHandle(kind=HandleKind.OBJECT, token="object-1"),),
        question="Why does Atlas stall?",
        materiality="The answer could change durable delivery understanding.",
        resolution_need="An authoritative Atlas decision.",
        created_at=request.context.snapshot.frozen_at,
        created_evidence_sequence=1,
        last_evaluated_evidence_sequence=1,
        matching_evidence_handles=request.context.trigger.evidence_handles,
        activation_routes=(InvestigationActivationRoute.FOCUS_RESOLUTION,),
    )
    request = request.model_copy(
        update={
            "activated_investigations": (activated,),
            "allowed_tools": (SemanticToolName.RESOLVE_INVESTIGATION,),
        }
    )

    def runner(
        command: tuple[str, ...], prompt: str, workspace: Path, timeout: float
    ) -> subprocess.CompletedProcess[str]:
        del prompt, workspace, timeout
        _output_path(command).write_text(
            json.dumps(
                {
                    "calls": [
                        {
                            "tool": "resolve_investigation",
                            "investigation": "investigation-opaque-1",
                            "reason": "The answer belongs only in Object state.",
                            "evidence_handles": ["e1"],
                            "durability": "local_only",
                            "represented_by": None,
                        }
                    ]
                }
            ),
            encoding="utf-8",
        )
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    response = CodexCliProvider(CodexCliConfig(model="gpt-test-codex"), runner=runner).deliberate(
        request
    )
    decision = response.calls[0].decision()
    assert decision.durability == InvestigationDurability.LOCAL_ONLY
    assert decision.represented_by is None


def test_codex_cli_provider_rejects_invalid_final_response() -> None:
    def runner(
        command: tuple[str, ...], prompt: str, workspace: Path, timeout: float
    ) -> subprocess.CompletedProcess[str]:
        del prompt, workspace, timeout
        _output_path(command).write_text(
            '{"completed":true,"no_change":{"reason":"conflict"}}',
            encoding="utf-8",
        )
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    provider = CodexCliProvider(CodexCliConfig(model="gpt-test-codex"), runner=runner)

    with pytest.raises(SemanticModelProtocolError) as caught:
        provider.deliberate(_request())
    assert caught.value.issues == ("response:invalid_shape",)
    assert caught.value.failure_category == "protocol_schema_invalid"


def test_codex_cli_provider_rejects_missing_or_oversized_final_response() -> None:
    def missing_runner(
        command: tuple[str, ...], prompt: str, workspace: Path, timeout: float
    ) -> subprocess.CompletedProcess[str]:
        del prompt, workspace, timeout
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    missing = CodexCliProvider(CodexCliConfig(model="gpt-test-codex"), runner=missing_runner)
    with pytest.raises(CodexCliProtocolError, match="readable") as missing_caught:
        missing.deliberate(_request())
    assert missing_caught.value.failure_category == "protocol_missing_response"

    def oversized_runner(
        command: tuple[str, ...], prompt: str, workspace: Path, timeout: float
    ) -> subprocess.CompletedProcess[str]:
        del prompt, workspace, timeout
        _output_path(command).write_bytes(b"x" * 1_000_001)
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    oversized = CodexCliProvider(CodexCliConfig(model="gpt-test-codex"), runner=oversized_runner)
    with pytest.raises(CodexCliProtocolError, match="size limit") as oversized_caught:
        oversized.deliberate(_request())
    assert oversized_caught.value.failure_category == "protocol_response_too_large"


def test_codex_cli_provider_fails_closed_without_echoing_provider_stderr() -> None:
    secret = "private Evidence text must not appear"

    def runner(
        command: tuple[str, ...], prompt: str, workspace: Path, timeout: float
    ) -> subprocess.CompletedProcess[str]:
        del prompt, workspace, timeout
        return subprocess.CompletedProcess(command, 7, stdout="", stderr=secret)

    provider = CodexCliProvider(CodexCliConfig(model="gpt-test-codex"), runner=runner)

    with pytest.raises(CodexCliExecutionError) as caught:
        provider.deliberate(_request())
    assert "status 7" in str(caught.value)
    assert "failure_category=unclassified" in str(caught.value)
    assert caught.value.failure_category == "execution_unclassified"
    assert secret not in str(caught.value)


@pytest.mark.parametrize(
    ("stderr", "category"),
    (
        ("authentication required", "authentication"),
        ("requested model is unavailable", "model_unavailable"),
        ("invalid response schema", "response_schema"),
        ("2026-09-15T18:40:23.40123 invalid_json_schema", "response_schema"),
        ("2026-09-15T18:40:23.429123 request failed", "network"),
        ("HTTP 429 rate limit", "rate_limit"),
        ("network connection failed", "network"),
        ("invalid value in config", "configuration"),
    ),
)
def test_codex_cli_provider_classifies_failures_without_echoing_stderr(
    stderr: str, category: str
) -> None:
    def runner(
        command: tuple[str, ...], prompt: str, workspace: Path, timeout: float
    ) -> subprocess.CompletedProcess[str]:
        del prompt, workspace, timeout
        return subprocess.CompletedProcess(command, 1, stdout="", stderr=stderr)

    provider = CodexCliProvider(CodexCliConfig(), runner=runner)

    with pytest.raises(CodexCliExecutionError) as caught:
        provider.deliberate(_request())
    assert f"failure_category={category}" in str(caught.value)
    assert caught.value.failure_category == f"execution_{category}"
    assert stderr not in str(caught.value)


@pytest.mark.parametrize(
    ("failure", "expected"),
    (
        (FileNotFoundError(), CodexCliUnavailable),
        (
            subprocess.TimeoutExpired(cmd=("codex", "exec"), timeout=1),
            CodexCliTimeout,
        ),
    ),
)
def test_codex_cli_provider_normalizes_process_failures(
    failure: BaseException, expected: type[Exception]
) -> None:
    def runner(
        command: tuple[str, ...], prompt: str, workspace: Path, timeout: float
    ) -> subprocess.CompletedProcess[str]:
        del command, prompt, workspace, timeout
        raise failure

    provider = CodexCliProvider(CodexCliConfig(model="gpt-test-codex"), runner=runner)

    with pytest.raises(expected):
        provider.deliberate(_request())


def test_codex_cli_timeout_terminates_the_entire_provider_process_group(
    tmp_path: Path,
) -> None:
    child_pid_path = tmp_path / "child.pid"
    child_code = "import time; time.sleep(30)"
    wrapper_code = (
        "import pathlib, subprocess, sys, time; "
        f"child=subprocess.Popen([sys.executable, '-c', {child_code!r}]); "
        f"pathlib.Path({str(child_pid_path)!r}).write_text(str(child.pid)); "
        "time.sleep(30)"
    )

    with pytest.raises(CodexCliTimeout):
        _run_process(
            (sys.executable, "-c", wrapper_code),
            "",
            tmp_path,
            0.2,
        )

    child_pid = int(child_pid_path.read_text())
    for _ in range(20):
        try:
            os.kill(child_pid, 0)
        except ProcessLookupError:
            break
        time.sleep(0.05)
    else:
        pytest.fail("provider child survived the transport timeout")


@pytest.mark.parametrize("field", ("model", "executable"))
def test_codex_cli_config_rejects_blank_required_fields(field: str) -> None:
    values = {"model": "gpt-test-codex", "executable": "codex", field: " "}
    with pytest.raises(ValueError, match="nonempty"):
        CodexCliConfig(**values)


def test_codex_cli_config_rejects_invalid_effort_and_timeout() -> None:
    with pytest.raises(ValueError, match="reasoning_effort"):
        CodexCliConfig(model="gpt-test-codex", reasoning_effort="extreme")
    with pytest.raises(ValueError, match="positive"):
        CodexCliConfig(model="gpt-test-codex", timeout_seconds=0)


def test_codex_cli_provider_satisfies_semantic_model_shape() -> None:
    def runner(
        command: tuple[str, ...], prompt: str, workspace: Path, timeout: float
    ) -> subprocess.CompletedProcess[str]:
        del prompt, workspace, timeout
        _output_path(command).write_text(
            '{"calls":[{"tool":"abstain","reason":"Insufficient context."}]}',
            encoding="utf-8",
        )
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    response: SemanticTurnResponse = CodexCliProvider(
        CodexCliConfig(model="gpt-test-codex"), runner=runner
    ).deliberate(_request())
    assert isinstance(response.calls[0], AbstainCall)


def test_codex_cli_provider_runs_scientific_learning_stages() -> None:
    discovery_request = LearningDiscoveryRequest(
        learning_run_id=RunId("scientific-provider"),
        frontier_entries=tuple(
            LearningFrontierEntry(
                learning_sequence=ordinal,
                entry_id=f"entry-{ordinal}",
                entry_version_id=f"entry-{ordinal}-v1",
                object_id=ObjectId(f"object-{ordinal}"),
                object_name=f"Object {ordinal}",
                dimension="readiness",
                statement=f"Object {ordinal} is ready.",
            )
            for ordinal in range(1, 4)
        ),
        active_synthesized_entries=(
            ActiveSynthesizedEntry(
                owner_object_id=ObjectId("companyyear"),
                entry_version_id="learned-readiness-v1",
                dimension="readiness pattern",
                statement="Readiness changes usually resolve within one day.",
            ),
        ),
    )
    hypothesis_request = LearningHypothesisRequest(
        seed_id="seed-1",
        hypothesis="Readiness may recur.",
        why_useful="Could improve future interpretation.",
        trajectories=tuple(
            LearningTrajectory(
                trajectory_id=f"trajectory-{ordinal}",
                episode_id=f"episode-{ordinal}",
                access_scope_digest="0" * 64,
                entries=(
                    LearningStateEntryVersion(
                        object_id=ObjectId(f"object-{ordinal}"),
                        state_version=1,
                        state_effect_digest=str(ordinal) * 64,
                        entry_version_id=f"entry-{ordinal}-v1",
                        dimension="readiness",
                        statement=f"Object {ordinal} is ready.",
                    ),
                ),
            )
            for ordinal in range(1, 4)
        ),
        owner_candidates=(
            LearningOwnerCandidate(
                object_id=ObjectId("object-1"),
                object_name="Object 1",
                object_kind="project",
            ),
        ),
    )
    from fyralis.semantic_loop.scientific_learning import LearningSearchRound

    # This roundtrip tests publication after an issued comparison; initial acquisition
    # and its prohibition on learned publication have their own first-stage gate.
    hypothesis_request = hypothesis_request.model_copy(
        update={
            "search_rounds": (
                LearningSearchRound(
                    ordinal=1,
                    questions=("Which readiness history challenges recurrence?",),
                    trajectories=hypothesis_request.trajectories,
                    result_digest="1" * 64,
                ),
            ),
        }
    )
    calls = 0

    def runner(
        command: tuple[str, ...], prompt: str, workspace: Path, timeout: float
    ) -> subprocess.CompletedProcess[str]:
        nonlocal calls
        del workspace, timeout
        calls += 1
        schema = json.loads(
            Path(command[command.index("--output-schema") + 1]).read_text(encoding="utf-8")
        )
        assert schema["type"] == "object"
        _assert_strict_object_schemas(schema)
        if calls == 1:
            assert "FROZEN FRONTIER" in prompt
            assert (
                schema["properties"]["seeds"]["items"]["properties"]["source_entry_version_ids"][
                    "maxItems"
                ]
                == 3
            )
            focus_schema = schema["properties"]["seeds"]["items"]["properties"]["focus_object_ids"]
            assert "companyyear" in focus_schema["items"]["enum"]
            payload = {
                "seeds": [
                    {
                        "ordinal": 1,
                        "hypothesis": "The active one-day belief may no longer hold.",
                        "why_useful": "It prevents an obsolete expectation from remaining active.",
                        "focus_object_ids": ["companyyear"],
                        "source_entry_version_ids": ["entry-1-v1"],
                        "target_entry_version_id": "learned-readiness-v1",
                    }
                ]
            }
        else:
            assert "FROZEN HYPOTHESIS CONTEXT" in prompt
            # Source access still comes only from the issued frozen assessment packet.
            from fyralis.semantic_loop.scientific_learning import render_learning_hypothesis_prompt

            assert prompt == render_learning_hypothesis_prompt(hypothesis_request)
            properties = schema["properties"]
            assert set(properties) == {
                "decision",
                "reason",
                "search_questions",
                "assessment",
                "proposal",
            }
            payload = {
                "decision": "learned_belief",
                "reason": "Two histories establish the narrow pattern and one tests it.",
                "search_questions": [],
                "grounding_trajectory_ids": ["trajectory-1", "trajectory-2"],
                "basis_entry_version_ids": [
                    entry.entry_version_id
                    for case in hypothesis_request.trajectories[:2]
                    for entry in case.entries
                ],
                "falsification_trajectory_ids": ["trajectory-2"],
                "counterexample_trajectory_ids": [],
                "proposal": {
                    "text": "Readiness recurs in the observed histories.",
                    "dimension": "readiness recurrence",
                    "resolution_test": "Reject if a comparable history does not recur.",
                    "target_entry_version_id": None,
                    "retire": False,
                },
            }
        if calls == 2:
            payload["proposal"] = LearningProposal.model_validate(payload["proposal"])
            payload = fixture_output(hypothesis_request, **payload).model_dump(mode="json")
        _output_path(command).write_text(json.dumps(payload), encoding="utf-8")
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    provider = CodexCliProvider(CodexCliConfig(), runner=runner)
    discovery = provider.discover_learning(discovery_request)
    hypothesis = provider.test_learning_hypothesis(hypothesis_request)

    assert discovery.seeds[0].focus_object_ids == (ObjectId("companyyear"),)
    assert discovery.seeds[0].target_entry_version_id == "learned-readiness-v1"
    assert hypothesis == fixture_output(
        hypothesis_request,
        decision="learned_belief",
        grounding_trajectory_ids=("trajectory-1", "trajectory-2"),
        basis_entry_version_ids=tuple(
            entry.entry_version_id
            for case in hypothesis_request.trajectories[:2]
            for entry in case.entries
        ),
        falsification_trajectory_ids=("trajectory-2",),
        proposal=LearningProposal(
            text="Readiness recurs in the observed histories.",
            dimension="readiness recurrence",
            resolution_test="Reject if a comparable history does not recur.",
        ),
        reason="Two histories establish the narrow pattern and one tests it.",
    )


@pytest.mark.parametrize(
    "fixture_name",
    (
        "scientific_learning_v5_neutral_in_scope_investigation.json",
        "scientific_learning_v6_empty_focus_investigation.json",
    ),
)
def test_historical_scientific_learning_receipts_are_not_current_outputs(
    fixture_name: str,
) -> None:
    payload = json.loads((Path(__file__).with_name("fixtures") / fixture_name).read_bytes())

    with pytest.raises(ValidationError):
        LearningHypothesisOutput.model_validate(payload)


def test_retired_coherence_request_cannot_generate_provider_work() -> None:
    from fyralis.semantic_loop import StateEntryKeep, UpdateObjectStateCall
    from fyralis.semantic_loop.types import (
        StateCoherenceReview,
    )

    base = _request()
    entry = ObjectLocalStateEntryHandle(token="retained-dependency")
    proposal = UpdateObjectStateCall(
        object=base.context.resolved_objects[0].handle,
        keep=(StateEntryKeep(entry=entry, reason="Original source is authentic."),),
    )
    request = SemanticTurnRequest.model_validate(
        base.model_copy(
            update={
                "phase": SemanticPhase.FINALIZATION,
                "allowed_tools": (SemanticToolName.REVIEW_STATE_COHERENCE,),
                "coherence_review": StateCoherenceReview(
                    proposed_calls=(proposal,), required_entries=(entry,)
                ),
            }
        ).model_dump(mode="python")
    )
    provider = CodexCliProvider(CodexCliConfig())
    with pytest.raises(ValueError, match="retired"):
        provider.render_payload(request)


def test_historical_coherence_findings_decode_without_invented_requirements():
    from fyralis.semantic_loop import StateCoherenceFinding

    raw = {
        "entry": {"token": "old-entry"},
        "verdict": "stale",
        "reason": "Old review.",
        "evidence_handles": [{"kind": "evidence", "token": "e1"}],
    }
    finding = StateCoherenceFinding.model_validate_json(json.dumps(raw))
    assert finding.change_required is None
    assert finding.model_dump(mode="json") == raw


@pytest.mark.parametrize("assessment", [None, ["unissued"]])
def test_keep_wire_rejects_missing_or_unissued_assessment(assessment):
    base = _request()
    entry = ObjectLocalStateEntryHandle(token="existing")
    obj = base.context.resolved_objects[0].handle
    request = base.model_copy(
        update={
            "object_local_states": (
                ObjectLocalStateContext(
                    object_handle=obj,
                    entries=(
                        ObjectLocalStateEntryContext(
                            entry=entry, dimension="status", statement="Still pending."
                        ),
                    ),
                ),
            ),
        }
    )
    keep = {"entry": entry.token, "reason": "Unchanged."}
    if assessment is not None:
        keep["reconsidered_evidence_handles"] = assessment
    raw = {
        "tool": "update_object_state",
        "object": obj.token,
        "add": [],
        "revise": [],
        "close": [],
        "support": [],
        "keep": [keep],
    }
    with pytest.raises((TypeError, ValueError)):
        _parse_transport_call(raw, request)


def test_completed_historical_keep_receipt_retains_empty_default():
    from fyralis.semantic_loop import StateEntryKeep

    historical = '{"entry":{"token":"retained"},"reason":"Unchanged."}'
    assert StateEntryKeep.model_validate_json(historical).reconsidered_evidence_handles == ()


def test_current_learning_wire_cannot_emit_the_saved_missing_dimension_failure():
    from fyralis.providers.codex_cli import _learning_hypothesis_schema
    from fyralis.semantic_loop.scientific_learning import LearningHypothesisOutput

    raw = (Path(__file__).parent / "fixtures/learning-null-dimension.json").read_text()
    with pytest.raises(ValidationError, match="learned_belief proposal is incomplete"):
        LearningHypothesisOutput.model_validate_json(raw)
    schema = _learning_hypothesis_schema()
    assert schema["title"] == "learning-hypothesis-wire-v6"
    proposal = schema["properties"]["proposal"]["anyOf"][0]
    dimension = proposal["properties"]["dimension"]
    assert "dimension" in proposal["required"]
    assert dimension["type"] == "string" and "anyOf" not in dimension
    assert dimension["minLength"] == 1 and dimension["maxLength"] == 200
    # The typed contract and historical receipts keep their existing representation.
    repaired = json.loads(raw)
    repaired["proposal"]["dimension"] = "Duration comparison across consecutive monthly cycles"
    assert (
        LearningHypothesisOutput.model_validate_json(json.dumps(repaired)).decision
        == "learned_belief"
    )
