import asyncio
import hashlib
import json
import os
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import httpx2
import pytest
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client
from pydantic import ValidationError

from fyralis.evaluation import EvaluationOnlyModelAdapter
from fyralis.foundation import HandleKind, ObjectId, RunHandle, RunId, TenantId
from fyralis.providers import (
    CodexCliConfig,
    CodexCliExecutionError,
    CodexCliProtocolError,
    CodexCliProvider,
    CodexCliTimeout,
    CodexCliUnavailable,
)
from fyralis.providers.codex_cli import (
    _parse_transport_call,
    _parse_transport_response,
    _run_process,
    _strict_output_schema,
)
from fyralis.retrieval import (
    BootstrapMode,
    BudgetReport,
    ContextBundle,
    ContextEvidence,
    ContextObject,
    ContextSource,
    ContextTrigger,
    CoverageLimitations,
    ReconciliationCoverage,
    RetrievalSnapshot,
)
from fyralis.semantic_loop import (
    INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
    ActivatedInvestigation,
    HistoricalObjectStateContext,
    InlineSearchQuestions,
    InvestigateCall,
    InvestigationActivationRoute,
    InvestigationDurability,
    InvestigationHandle,
    LearningDiscoveryRequest,
    LearningFrontierEntry,
    LearningHypothesisOutput,
    LearningHypothesisRequest,
    LearningModelOutput,
    LearningModelRequest,
    LearningOwnerCandidate,
    LearningProposal,
    NoChangeCall,
    ObjectDossier,
    ObjectLocalStateContext,
    ObjectLocalStateEntryContext,
    ObjectLocalStateEntryHandle,
    ProtocolIssue,
    RunCapability,
    RunMode,
    SemanticIssue,
    SemanticModelProtocolError,
    SemanticPhase,
    SemanticRepairScope,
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


def _request() -> SemanticTurnRequest:
    evidence = RunHandle(kind=HandleKind.EVIDENCE, token="e1")
    object_handle = RunHandle(kind=HandleKind.OBJECT, token="object-1")
    source = RunHandle(kind=HandleKind.SOURCE_INSTANCE, token="source-1")
    snapshot = RetrievalSnapshot(
        scope_id=RunId("provider-test"),
        frozen_at=datetime(2026, 8, 10, tzinfo=UTC),
        evidence_cutoff_sequence=1,
        semantic_cutoff_version=0,
        object_cutoff_version=0,
        binding_cutoff_sequence=0,
        access_policy_version=1,
        access_scope_digest="0" * 64,
    )
    return SemanticTurnRequest(
        mode=RunMode.ASSIMILATE,
        phase=SemanticPhase.INVESTIGATION,
        capabilities=frozenset({RunCapability.SEARCH, RunCapability.MEMORY_EDIT}),
        allowed_tools=(
            SemanticToolName.SEARCH_MEMORY,
            SemanticToolName.REMEMBER,
            SemanticToolName.OPEN_INVESTIGATION,
            SemanticToolName.NO_CHANGE,
            SemanticToolName.ABSTAIN,
        ),
        instructions="Maintain grounded company understanding.",
        context=ContextBundle(
            tenant_id=TenantId("tenant-a"),
            mode=BootstrapMode.ASSIMILATION,
            snapshot=snapshot,
            trigger=ContextTrigger(
                mode=BootstrapMode.ASSIMILATION,
                evidence_handle=evidence,
            ),
            resolved_objects=(
                ContextObject(
                    handle=object_handle,
                    kind="project",
                    canonical_name="Atlas",
                ),
            ),
            source_context=(
                ContextSource(
                    handle=source,
                    source_type="synthetic",
                    semantic_role="provider contract fixture",
                    authority_notes="authoritative fixture",
                    freshness_notes="frozen fixture",
                    descriptor_version=1,
                ),
            ),
            current_propositions=(),
            historical_predecessors=(),
            directly_affected_propositions=(),
            counterevidence_candidates=(),
            visible_evidence=(
                ContextEvidence(
                    handle=evidence,
                    content="Atlas is approved.",
                    source_handle=source,
                    source_locator="synthetic://provider/e1",
                    recorded_at=snapshot.frozen_at,
                    bound_object_handles=(object_handle,),
                ),
            ),
            unsettled_reconciliation_coverage=ReconciliationCoverage(
                note="No reconciliation is pending."
            ),
            retrieval_coverage=CoverageLimitations(
                searched_sources=(),
                evidence_cutoff_sequence=1,
                semantic_cutoff_version=0,
                object_cutoff_version=0,
                binding_cutoff_sequence=0,
                access_policy_version=1,
                access_scope_digest="0" * 64,
            ),
            budget_report=BudgetReport(
                max_results=20,
                max_characters=20_000,
                consumed_results=0,
                consumed_characters=0,
            ),
            why_retrieved=(),
        ),
        model_evidence_handles=(evidence,),
        object_dossiers=(
            ObjectDossier(
                object_handle=object_handle,
                trigger_evidence_handles=(evidence,),
                relevant_evidence_handles=(evidence,),
            ),
        ),
        remaining_search_rounds=2,
    )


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


def test_v35_schema_requires_exact_trigger_coverage_and_forbids_terminal_search() -> None:
    request = _inline_request()
    schema = _strict_output_schema(request)
    assert "search_memory" not in json.dumps(schema)
    assert schema["required"] == ["calls", "considered_evidence_handles"]
    coverage = schema["properties"]["considered_evidence_handles"]
    assert coverage == {
        "type": "array",
        "items": {"type": "string", "enum": ["e1"]},
        "minItems": 1,
        "maxItems": 1,
    }
    with pytest.raises(ValueError, match="not allowed"):
        _parse_transport_response(
            request,
            b'{"calls":[{"tool":"search_memory","questions":["missing fact"]}],'
            b'"considered_evidence_handles":["e1"]}',
        )


@pytest.mark.parametrize(
    "payload",
    [
        {"calls": [{"tool": "no_change", "reason": "reviewed"}]},
        {
            "calls": [{"tool": "no_change", "reason": "reviewed"}],
            "considered_evidence_handles": [],
        },
        {
            "calls": [{"tool": "no_change", "reason": "reviewed"}],
            "considered_evidence_handles": ["e1", "e1"],
        },
        {
            "calls": [{"tool": "no_change", "reason": "reviewed"}],
            "considered_evidence_handles": ["invented"],
        },
    ],
)
def test_v35_parser_rejects_missing_duplicate_or_invented_trigger_coverage(
    payload: dict[str, object],
) -> None:
    with pytest.raises(SemanticModelProtocolError, match="evidence_coverage_incomplete"):
        _parse_transport_response(_inline_request(), json.dumps(payload).encode())


def test_v35_parser_accepts_complete_trigger_coverage() -> None:
    response = _parse_transport_response(
        _inline_request(),
        b'{"calls":[{"tool":"no_change","reason":"reviewed"}],'
        b'"considered_evidence_handles":["e1"]}',
    )

    assert isinstance(response.calls[0], NoChangeCall)


def test_v35_rejects_trigger_coverage_outside_model_visible_authority() -> None:
    request = _inline_request().model_copy(update={"model_evidence_handles": ()})

    with pytest.raises(ValueError, match="outside the model-visible authority"):
        _strict_output_schema(request)
    with pytest.raises(ValueError, match="outside the model-visible authority"):
        CodexCliProvider(CodexCliConfig()).render_payload(request)


def test_v35_protocol_correction_still_requires_complete_trigger_coverage() -> None:
    request = _inline_request().model_copy(
        update={
            "phase": SemanticPhase.PROTOCOL_CORRECTION,
            "protocol_issues": (ProtocolIssue(code="evidence_coverage_incomplete"),),
        }
    )

    with pytest.raises(SemanticModelProtocolError, match="evidence_coverage_incomplete"):
        _parse_transport_response(
            request,
            b'{"calls":[{"tool":"no_change","reason":"reviewed"}]}',
        )

    response = _parse_transport_response(
        request,
        b'{"calls":[{"tool":"no_change","reason":"reviewed"}],'
        b'"considered_evidence_handles":["e1"]}',
    )
    assert isinstance(response.calls[0], NoChangeCall)


def test_v35_partial_semantic_repair_is_exempt_from_full_batch_coverage() -> None:
    invalid = NoChangeCall(reason="needs bounded correction")
    request = _inline_request().model_copy(
        update={
            "phase": SemanticPhase.SEMANTIC_REPAIR,
            "capabilities": frozenset({RunCapability.OBJECT_STATE}),
            "allowed_tools": (SemanticToolName.NO_CHANGE,),
            "remaining_search_rounds": 0,
            "repair_scope": SemanticRepairScope(
                original_ordinals=(1,),
                invalid_calls=(invalid,),
                issues=(SemanticIssue(code="synthetic_repair"),),
                allowed_replacement_tools=(SemanticToolName.NO_CHANGE,),
            ),
        }
    )

    schema = _strict_output_schema(request)
    assert schema["required"] == ["calls"]
    assert "considered_evidence_handles" not in schema["properties"]
    assert "required_evidence_coverage_handles" not in CodexCliProvider(
        CodexCliConfig()
    ).render_payload(request)
    rendered = CodexCliProvider(
        CodexCliConfig(),
        code_search_v2_executor=lambda value: SimpleNamespace(
            model_dump=lambda **_: {"needs": len(value.needs), "excerpts": []}
        ),
    ).render_prompt(request)
    assert "bounded semantic repair replaces only rejected calls" in rendered
    assert "Copy `required_evidence_coverage_handles` exactly" not in rendered
    response = _parse_transport_response(
        request,
        b'{"calls":[{"tool":"no_change","reason":"bounded correction"}]}',
    )
    assert isinstance(response.calls[0], NoChangeCall)


def test_v35_parser_requires_canonical_coverage_order_for_plural_triggers() -> None:
    request = _inline_request()
    second = RunHandle(kind=HandleKind.EVIDENCE, token="e2")
    source = request.context.visible_evidence[0]
    context = request.context.model_copy(
        update={
            "trigger": request.context.trigger.model_copy(
                update={"evidence_handles": (second, *request.context.trigger.evidence_handles)}
            ),
            "visible_evidence": (
                *request.context.visible_evidence,
                source.model_copy(update={"handle": second, "source_locator": "synthetic://e2"}),
            ),
        }
    )
    plural = request.model_copy(
        update={
            "context": context,
            "model_evidence_handles": (second, *request.model_evidence_handles),
        }
    )

    with pytest.raises(SemanticModelProtocolError, match="evidence_coverage_incomplete"):
        _parse_transport_response(
            plural,
            b'{"calls":[{"tool":"no_change","reason":"reviewed"}],'
            b'"considered_evidence_handles":["e2","e1"]}',
        )

    response = _parse_transport_response(
        plural,
        b'{"calls":[{"tool":"no_change","reason":"reviewed"}],'
        b'"considered_evidence_handles":["e1","e2"]}',
    )
    assert isinstance(response.calls[0], NoChangeCall)


def test_v35_structurally_accepts_dynamic_evidence_but_parser_keeps_it_untrusted() -> None:
    request = _inline_request()
    assert CodexCliProvider(CodexCliConfig()).render_payload(request)[
        "required_evidence_coverage_handles"
    ] == ["e1"]
    discovered = "h_0123456789abcdef01234567"
    call = _parse_transport_call(
        request,
        SemanticToolName.OPEN_INVESTIGATION,
        {
            "tool": "open_investigation",
            "focus_objects": ["h_abcdef0123456789abcdef01"],
            "question": "Who owns the dependency?",
            "materiality": "Ownership controls delivery.",
            "resolution_need": "An authoritative ownership record.",
            "seed_evidence_handles": [discovered],
        },
    )
    assert isinstance(call, InvestigateCall)
    assert call.seed_evidence_handles[0] == RunHandle(kind=HandleKind.EVIDENCE, token=discovered)


def test_inline_provider_uses_invocation_local_private_mcp_without_leaking_token() -> None:
    observed: dict[str, object] = {}

    def tool_runner(
        command: tuple[str, ...],
        prompt: str,
        workspace: Path,
        timeout: float,
        environment: dict[str, str],
    ) -> subprocess.CompletedProcess[str]:
        del workspace, timeout
        observed.update(command=command, prompt=prompt, environment=environment)
        _output_path(command).write_text(
            '{"calls":[{"tool":"no_change","reason":"No material State change."}],'
            '"considered_evidence_handles":["e1"]}',
            encoding="utf-8",
        )
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    provider = CodexCliProvider(CodexCliConfig(), tool_runner=tool_runner)
    request = _inline_request()
    response = provider.deliberate_with_search(
        request,
        lambda _: pytest.fail("the fake final response must not Search"),
    )

    assert isinstance(response.calls[0], NoChangeCall)
    command = observed["command"]
    prompt = observed["prompt"]
    environment = observed["environment"]
    assert isinstance(command, tuple)
    assert isinstance(prompt, str)
    assert isinstance(environment, dict)
    assert "--ignore-user-config" in command
    assert any("enabled_tools" in item and "search_memory" in item for item in command)
    assert any("required=true" in item for item in command)
    assert any("approval_mode" in item and "approve" in item for item in command)
    token = next(iter(environment.values()))
    assert token not in prompt
    assert all(token not in item for item in command)
    assert "private read-only `search_memory`" in prompt


def test_inline_provider_selects_only_evidence_scoped_v2_code_tool() -> None:
    observed: dict[str, object] = {}

    def tool_runner(command, prompt, workspace, timeout, environment):  # type: ignore[no-untyped-def]
        del timeout, environment
        observed.update(command=command, prompt=prompt)
        _output_path(command).write_text(
            '{"calls":[{"tool":"no_change","reason":"No material State change."}],'
            '"considered_evidence_handles":["e1"]}',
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
    provider.deliberate_with_search(_inline_request(), lambda _: pytest.fail("unused"))

    command = observed["command"]
    prompt = observed["prompt"]
    assert isinstance(command, tuple)
    assert isinstance(prompt, str)
    assert any(
        "enabled_tools" in item and "search_code_v2" in item and '"search_code"' not in item
        for item in command
    )
    assert "`search_code_v2` returns non-canonical implementation context" in prompt
    assert "include the smallest relevant set of Evidence handle tokens" in prompt
    assert "never invent a handle" in prompt


def test_inline_provider_builds_v2_code_executor_from_the_exact_turn() -> None:
    observed: dict[str, object] = {}
    request = _inline_request()

    def executor_factory(turn: SemanticTurnRequest):
        observed["turn"] = turn
        return lambda value: SimpleNamespace(
            model_dump=lambda **_: {"needs": len(value.needs), "excerpts": []}
        )

    def tool_runner(command, prompt, workspace, timeout, environment):  # type: ignore[no-untyped-def]
        del prompt, timeout, environment
        observed["command"] = command
        _output_path(command).write_text(
            '{"calls":[{"tool":"no_change","reason":"No material State change."}],'
            '"considered_evidence_handles":["e1"]}',
            encoding="utf-8",
        )
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    provider = CodexCliProvider(
        CodexCliConfig(),
        tool_runner=tool_runner,
        code_search_v2_executor_factory=executor_factory,
        require_code_search=False,
    )

    provider.deliberate_with_search(request, lambda _: pytest.fail("unused"))

    assert observed["turn"] is request
    command = observed["command"]
    assert isinstance(command, tuple)
    assert any(
        "enabled_tools" in item and "search_code_v2" in item and '"search_code"' not in item
        for item in command
    )


def test_inline_provider_rejects_competing_fixed_and_per_turn_v2_executors() -> None:
    with pytest.raises(ValueError, match="mutually exclusive"):
        CodexCliProvider(
            CodexCliConfig(),
            code_search_v2_executor=lambda _: SimpleNamespace(model_dump=lambda **_: {}),
            code_search_v2_executor_factory=lambda _: (
                lambda __: SimpleNamespace(model_dump=lambda **_: {})
            ),
        )


def test_required_code_search_fails_closed_when_model_skips_tool() -> None:
    def tool_runner(command, prompt, workspace, timeout, environment):  # type: ignore[no-untyped-def]
        del prompt, timeout, environment
        _output_path(command).write_text(
            '{"calls":[{"tool":"no_change","reason":"No material State change."}],'
            '"considered_evidence_handles":["e1"]}',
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
        provider.deliberate_with_search(_inline_request(), lambda _: pytest.fail("unused"))


def test_required_code_search_needs_trusted_executor() -> None:
    with pytest.raises(ValueError, match="injected code Search executor"):
        CodexCliProvider(CodexCliConfig(), require_code_search=True)


def test_inline_provider_model_can_request_code_and_receive_exact_context() -> None:
    observed_questions: list[str] = []
    source_text = "fn restore_checkpoint() {}"

    def execute_code(value):  # type: ignore[no-untyped-def]
        observed_questions.extend(item.question for item in value.needs)
        return SimpleNamespace(
            model_dump=lambda **_: {
                "schema_version": "github-effective-code-context-v2",
                "repository_ids_searched": [501],
                "needs": [
                    {
                        "need_ordinal": 1,
                        "question": "Where is checkpoint recovery implemented?",
                        "evidence_count": 1,
                        "snapshot_kind": "default_branch",
                        "pull_number": None,
                        "unmerged": False,
                        "excerpt_count": 1,
                        "truncated": False,
                        "unavailable_reason": None,
                    }
                ],
                "excerpts": [
                    {
                        "provider_repository_id": 501,
                        "repository_commit_sha": "a" * 40,
                        "code_generation_id": "gix_v1_" + "b" * 64,
                        "path": "src/checkpoint.rs",
                        "start_line": 10,
                        "end_line": 18,
                        "content_digest": hashlib.sha256(source_text.encode()).hexdigest(),
                        "text": source_text,
                        "matched_question_ordinals": [1],
                    }
                ],
                "total_excerpt_characters": len(source_text),
                "request_digest": "1" * 64,
                "result_digest": "2" * 64,
            }
        )

    async def request_code(url: str, token: str) -> None:
        async with (
            httpx2.AsyncClient(headers={"Authorization": f"Bearer {token}"}) as client,
            streamable_http_client(url, http_client=client) as streams,
            ClientSession(*streams) as session,
        ):
            await session.initialize()
            result = await session.call_tool(
                "search_code_v2",
                {
                    "needs": [
                        {
                            "question": "Where is checkpoint recovery implemented?",
                            "evidence_handles": ["ev-pr-94"],
                        }
                    ]
                },
            )
            assert not result.is_error
            assert "restore_checkpoint" in str(result.content)

    def tool_runner(command, prompt, workspace, timeout, environment):  # type: ignore[no-untyped-def]
        del prompt, timeout
        url = (
            next(item for item in command if item.startswith("mcp_servers.fyralis_search.url="))
            .split("=", 1)[1]
            .strip('"')
        )
        asyncio.run(request_code(url, next(iter(environment.values()))))
        _output_path(command).write_text(
            '{"calls":[{"tool":"no_change","reason":"No material State change."}],'
            '"considered_evidence_handles":["e1"]}',
            encoding="utf-8",
        )
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    provider = CodexCliProvider(
        CodexCliConfig(),
        tool_runner=tool_runner,
        code_search_v2_executor=execute_code,
        require_code_search=True,
    )

    response = provider.deliberate_with_search(_inline_request(), lambda _: pytest.fail("unused"))

    assert isinstance(response.calls[0], NoChangeCall)
    assert observed_questions == ["Where is checkpoint recovery implemented?"]


def test_inline_provider_keeps_one_private_server_alive_for_repeated_search_calls() -> None:
    callback_questions: list[tuple[str, ...]] = []

    def execute_search(value: InlineSearchQuestions) -> object:
        questions = value.questions
        callback_questions.append(questions)
        return SimpleNamespace(
            model_dump=lambda **_: {
                "ordinal": len(callback_questions),
                "questions": list(questions),
                "remaining_search_rounds": 2 - len(callback_questions),
            }
        )

    async def call_twice(url: str, token: str) -> None:
        async with (
            httpx2.AsyncClient(headers={"Authorization": f"Bearer {token}"}) as client,
            streamable_http_client(url, http_client=client) as streams,
            ClientSession(*streams) as session,
        ):
            await session.initialize()
            for question in ("What establishes Atlas?", "Who governs Atlas approval?"):
                result = await session.call_tool("search_memory", {"questions": [question]})
                assert not result.is_error

    def tool_runner(
        command: tuple[str, ...],
        prompt: str,
        workspace: Path,
        timeout: float,
        environment: dict[str, str],
    ) -> subprocess.CompletedProcess[str]:
        del prompt, timeout
        url_setting = next(
            item for item in command if item.startswith("mcp_servers.fyralis_search.url=")
        )
        url = url_setting.split("=", 1)[1].strip('"')
        asyncio.run(call_twice(url, next(iter(environment.values()))))
        _output_path(command).write_text(
            '{"calls":[{"tool":"no_change","reason":"No material State change."}],'
            '"considered_evidence_handles":["e1"]}',
            encoding="utf-8",
        )
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    response = CodexCliProvider(CodexCliConfig(), tool_runner=tool_runner).deliberate_with_search(
        _inline_request(),
        execute_search,  # type: ignore[arg-type]
    )

    assert isinstance(response.calls[0], NoChangeCall)
    assert callback_questions == [
        ("What establishes Atlas?",),
        ("Who governs Atlas approval?",),
    ]


@pytest.mark.parametrize(
    ("error", "shutdown_reason"),
    [
        (RuntimeError("provider failed"), "provider_failure"),
        (CodexCliTimeout("provider timed out"), "provider_timeout"),
    ],
)
def test_inline_provider_records_mcp_shutdown_on_failure_and_timeout(
    error: Exception, shutdown_reason: str
) -> None:
    events: list[dict[str, object]] = []

    def tool_runner(
        command: tuple[str, ...],
        prompt: str,
        workspace: Path,
        timeout: float,
        environment: dict[str, str],
    ) -> subprocess.CompletedProcess[str]:
        del command, prompt, workspace, timeout, environment
        raise error

    provider = CodexCliProvider(
        CodexCliConfig(), tool_runner=tool_runner, mcp_event_sink=events.append
    )
    with pytest.raises(type(error)):
        provider.deliberate_with_search(_inline_request(), lambda _: None)  # type: ignore[arg-type]

    assert events[-2]["event"] == "server_stopping"
    assert events[-1]["event"] == "server_stopped"
    assert events[-1]["shutdown_reason"] == shutdown_reason


def test_codex_cli_provider_renders_capabilities_in_stable_wire_order() -> None:
    request = _request()

    assert request.model_dump(mode="json")["capabilities"] == ["memory_edit", "search"]
    assert CodexCliProvider(CodexCliConfig()).render_payload(request)["capabilities"] == [
        "memory_edit",
        "search",
    ]


def _output_path(command: tuple[str, ...]) -> Path:
    return Path(command[command.index("--output-last-message") + 1])


def _assert_strict_object_schemas(node: object) -> None:
    if isinstance(node, dict):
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


def test_codex_cli_config_defaults_to_sol_medium() -> None:
    config = CodexCliConfig()

    assert config.model == "gpt-5.6-sol"
    assert config.reasoning_effort == "medium"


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

    assert response.finalization is not None
    assert response.finalization.no_change is not None
    assert response.finalization.no_change.reason == "Already represented."
    command = observed["command"]
    assert isinstance(command, tuple)
    assert command[:2] == ("codex", "exec")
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
    assert "Do not use tools" in prompt
    assert "plural-trigger run does not require one action per trigger" in prompt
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


def test_codex_cli_exposes_and_parses_one_semantic_object_state_update() -> None:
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
        ].startswith("The single fused current answer")
        assert (
            state_schema["properties"]["add"]["items"]["properties"]["statement"]["maxLength"]
            == 1_980
        )
        assert (
            state_schema["properties"]["add"]["items"]["properties"]["basis_evidence_handles"][
                "maxItems"
            ]
            == 16
        )
        assert state_schema["properties"]["add"]["maxItems"] == 16
        assert "lifecycle" not in state_schema["properties"]["add"]["items"]["properties"]
        addition_schema = state_schema["properties"]["add"]["items"]
        assert "origin" not in addition_schema["properties"]
        assert "origin" not in state_schema["properties"]["revise"]["items"]["properties"]
        assert state_schema["properties"]["add"]["items"]["properties"]["epistemic_form"][
            "enum"
        ] == ["governing_fact", "attributed_report", "qualified_synthesis"]
        assert (
            state_schema["properties"]["revise"]["items"]["properties"]["statement"]["maxLength"]
            == 1_980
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
                                    "dimension": "deployment review status",
                                    "epistemic_form": "governing_fact",
                                    "statement": "Atlas deployment is approved.",
                                    "basis_evidence_handles": ["e1"],
                                }
                            ],
                            "revise": [],
                            "close": [],
                            "support": [],
                            "keep": [
                                {
                                    "entry": atlas_entry.token,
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
    assert payload["object_local_states"] == [
        {
            "object": atlas.token,
            "entries": [
                {
                    "entry": atlas_entry.token,
                    "presentation": "detailed",
                    "dimension": "deployment review status",
                    "statement": "Atlas deployment has recently stalled during review.",
                    "status": "writable_observed_state",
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
    assert payload["model_evidence_handles"] == ["e1"]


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
        "presentation": "detailed",
        "dimension": "launch approval status",
        "statement": "Atlas is currently approved for launch.",
        "status": "read_only_current_state",
        "supporting_evidence_handles": [state_support.token],
    }
    assert response.finalization.answer is not None
    assert response.finalization.answer.segments[0].citation_handles == (state_support,)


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
                    "presentation": "detailed",
                    "dimension": "launch approval status",
                    "statement": "Atlas is currently approved for launch.",
                    "status": "writable_observed_state",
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
    assert payload["model_evidence_handles"] == ["e1"]
    assert payload["mutable_proposition_handles"] == []
    assert payload["corroboration_proposition_handles"] == []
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
            "current_proposition_handles": [],
            "historical_proposition_handles": [],
            "lifecycle_target_handles": [],
            "trigger_evidence_handles": ["e1"],
            "relevant_evidence_handles": ["e1"],
            "source_groups": [],
            "investigation_handles": [],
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

    adapter = EvaluationOnlyModelAdapter(ProjectedScript(), physical_call_limit=1)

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
            "working_state": None,
            "next_needed": None,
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
    decision = response.finalization.investigation_decisions[0]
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
    assert response.finalization is not None
    assert response.finalization.abstain is not None


def test_codex_cli_provider_runs_one_strict_learning_decision() -> None:
    owner = ObjectId("workflow")
    trajectories = tuple(
        LearningTrajectory(
            trajectory_id=f"trajectory-{ordinal}",
            episode_id=f"episode-{ordinal}",
            access_scope_digest="0" * 64,
            entries=(
                LearningStateEntryVersion(
                    object_id=ObjectId(f"project-{ordinal}"),
                    state_version=1,
                    state_effect_digest=str(ordinal) * 64,
                    entry_version_id=f"entry-{ordinal}-v1",
                    dimension="workflow approval status",
                    statement=f"Project {ordinal} is blocked on workflow approval.",
                ),
            ),
        )
        for ordinal in range(1, 4)
    )
    request = LearningModelRequest(
        learning_run_id=RunId("learning-provider-test"),
        trajectories=trajectories,
        eligible_owner_ids_nearest_first=(owner,),
    )

    def runner(
        command: tuple[str, ...], prompt: str, workspace: Path, timeout: float
    ) -> subprocess.CompletedProcess[str]:
        del workspace, timeout
        assert "FROZEN INPUT" in prompt
        schema = json.loads(
            Path(command[command.index("--output-schema") + 1]).read_text(encoding="utf-8")
        )
        assert schema["required"] == list(schema["properties"])
        assert schema["properties"]["basis_trajectory_ids"]["maxItems"] == 12
        _output_path(command).write_text(
            json.dumps(
                {
                    "decision": "no_candidate",
                    "operation": None,
                    "dimension": None,
                    "statement": None,
                    "owner_object_id": None,
                    "target_entry_version_id": None,
                    "basis_trajectory_ids": [],
                    "basis_entry_version_ids": [],
                    "counterexample_trajectory_ids": [],
                    "close_disposition": None,
                    "close_reason": None,
                    "reason": "No stable cross-episode structure is established.",
                }
            ),
            encoding="utf-8",
        )
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    output = CodexCliProvider(CodexCliConfig(), runner=runner).learn(request)

    assert output == LearningModelOutput(
        decision="no_candidate",
        reason="No stable cross-episode structure is established.",
    )


def test_codex_cli_provider_attributes_learning_cross_field_failure_safely() -> None:
    owner = ObjectId("workflow")
    request = LearningModelRequest(
        learning_run_id=RunId("learning-provider-invalid"),
        trajectories=tuple(
            LearningTrajectory(
                trajectory_id=f"trajectory-{ordinal}",
                episode_id=f"episode-{ordinal}",
                access_scope_digest="0" * 64,
                entries=(
                    LearningStateEntryVersion(
                        object_id=ObjectId(f"project-{ordinal}"),
                        state_version=1,
                        state_effect_digest=str(ordinal) * 64,
                        entry_version_id=f"entry-{ordinal}-v1",
                        dimension="current state",
                        statement=f"Project {ordinal} State.",
                    ),
                ),
            )
            for ordinal in range(1, 4)
        ),
        eligible_owner_ids_nearest_first=(owner,),
    )

    def runner(
        command: tuple[str, ...], prompt: str, workspace: Path, timeout: float
    ) -> subprocess.CompletedProcess[str]:
        del prompt, workspace, timeout
        _output_path(command).write_text(
            json.dumps(
                {
                    "decision": "no_candidate",
                    "operation": None,
                    "dimension": None,
                    "statement": None,
                    "owner_object_id": None,
                    "target_entry_version_id": None,
                    "basis_trajectory_ids": [],
                    "basis_entry_version_ids": [],
                    "counterexample_trajectory_ids": ["trajectory-3"],
                    "close_disposition": None,
                    "close_reason": None,
                    "reason": "No candidate, but a counterexample was reviewed.",
                }
            ),
            encoding="utf-8",
        )
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    provider = CodexCliProvider(CodexCliConfig(), runner=runner)
    with pytest.raises(CodexCliProtocolError) as caught:
        provider.learn(request)

    assert "response:no_candidate_fields_nonempty" in str(caught.value)
    assert caught.value.failure_category == "protocol_learning_response_invalid"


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
            assert "never raw Evidence" in prompt
            assert "Unreferenced issued cases are\nneutral" in prompt
            properties = schema["properties"]
            assert set(properties) == {
                "decision",
                "reason",
                "search_questions",
                "grounding_trajectory_ids",
                "falsification_trajectory_ids",
                "counterexample_trajectory_ids",
                "proposal",
            }
            payload = {
                "decision": "learned_belief",
                "reason": "Two histories establish the narrow pattern and one tests it.",
                "search_questions": [],
                "grounding_trajectory_ids": ["trajectory-1", "trajectory-2"],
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
        _output_path(command).write_text(json.dumps(payload), encoding="utf-8")
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    provider = CodexCliProvider(CodexCliConfig(), runner=runner)
    discovery = provider.discover_learning(discovery_request)
    hypothesis = provider.test_learning_hypothesis(hypothesis_request)

    assert discovery.seeds[0].focus_object_ids == (ObjectId("companyyear"),)
    assert discovery.seeds[0].target_entry_version_id == "learned-readiness-v1"
    assert hypothesis == LearningHypothesisOutput(
        decision="learned_belief",
        grounding_trajectory_ids=("trajectory-1", "trajectory-2"),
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
