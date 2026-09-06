import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path

import pytest

from fyralis.foundation import HandleKind, RunHandle
from fyralis.providers import CodexCliConfig, CodexCliProtocolError, CodexCliProvider
from fyralis.providers.codex_cli import _parse_belief_reconciliation_response
from fyralis.semantic_loop.belief_reconciliation import (
    BeliefReconciliationRequest,
    ReconciliationBeliefContext,
    ReconciliationEvidence,
    ReconciliationIssuedObject,
    ReconciliationObjectContext,
    ReconciliationSignalType,
    ReconciliationSource,
    ReconciliationStableQuestion,
)
from fyralis.semantic_loop.object_states import (
    ObjectLocalStateEntryHandle,
    ObjectLocalStateLifecycle,
)
from fyralis.semantic_loop.types import (
    ActivatedInvestigation,
    InvestigationActivationRoute,
    InvestigationHandle,
    SemanticToolName,
)

NOW = datetime(2026, 9, 2, tzinfo=UTC)
SOURCE = RunHandle(kind=HandleKind.SOURCE_INSTANCE, token="jira")
ATLAS = RunHandle(kind=HandleKind.OBJECT, token="atlas")
ALICE = RunHandle(kind=HandleKind.OBJECT, token="alice")
EVIDENCE = RunHandle(kind=HandleKind.EVIDENCE, token="e2")
BELIEF = ObjectLocalStateEntryHandle(token="belief-1")
SIGNAL_TYPE = "issue_tracker.issue.fields.description"


def _request() -> BeliefReconciliationRequest:
    return BeliefReconciliationRequest(
        signal_type_catalog_version="test-v1",
        signal_types=(
            ReconciliationSignalType(
                signal_type=SIGNAL_TYPE,
                description="A Jira issue description; not an unseen structured status field.",

            ),
        ),
        sources=(
            ReconciliationSource(
                handle=SOURCE,
                source_type="issue_tracker",
                semantic_role="Project workflow records.",
                authority_notes="Authoritative for status.",
                freshness_notes="Source time is event time.",
            ),
        ),
        evidence=(
            ReconciliationEvidence(
                handle=EVIDENCE,
                content="Alice moves Atlas from queued to blocked.",
                source_handle=SOURCE,
                signal_type=SIGNAL_TYPE,
                recorded_at=NOW,
                source_updated_at=NOW,
                source_item_key="ATLAS-1",
                revision_key="2",
                predecessor_revision_key="1",
                bound_object_handles=(ATLAS, ALICE),
            ),
        ),
        trigger_evidence_handles=(EVIDENCE,),
        object_catalog=(
            ReconciliationIssuedObject(
                object=ATLAS,
                kind="project",
                canonical_name="Atlas",
            ),
            ReconciliationIssuedObject(
                object=ALICE,
                kind="person",
                canonical_name="Alice",
            ),
        ),
        objects=(
            ReconciliationObjectContext(
                object=ATLAS,
                kind="project",
                canonical_name="Atlas",
                write_scope="direct",
                beliefs=(
                    ReconciliationBeliefContext(
                        belief=BELIEF,
                        topic="execution status",
                        lifecycle=ObjectLocalStateLifecycle.CONTINUOUS,
                        statement="Atlas is currently queued.",
                        basis_evidence_handles=(EVIDENCE,),
                        support_evidence_count=16,
                    ),
                ),
            ),
        ),
        company_timeline_cutoff=NOW,
    )


def _output_path(command: tuple[str, ...]) -> Path:
    return Path(command[command.index("--output-last-message") + 1])


def _unaffected_belief() -> dict[str, object]:
    return {
        "belief": "belief-1",

        "decision": "unaffected",
        "stable_question": None,
        "current_answer": None,
        "retains_existing_meaning": False,
        "admission_path": None,
        "consequence": None,
        "basis_evidence_handles": [],
    }


def _unaffected_object() -> dict[str, object]:
    return {
        "object": "atlas",
        "beliefs": [_unaffected_belief()],
        "remove": [],
    }


def test_reconciliation_prompt_is_compact_semantic_and_handle_only() -> None:
    provider = CodexCliProvider(CodexCliConfig())

    prompt = provider.render_belief_reconciliation_prompt(_request())
    payload = provider.render_belief_reconciliation_payload(_request())

    assert "REUSE BEFORE CREATE" in prompt
    assert "An assessment belongs to the\nObject being assessed" in prompt
    assert "ADD" not in prompt
    assert "REVISE" not in prompt
    assert "For a new belief set `belief` to null" in prompt
    assert "require `origin`" not in prompt
    assert "TOTAL ISSUED-BELIEF COVERAGE" in prompt
    assert "decide every issued `current_beliefs` row exactly once" in prompt
    assert "Return an Object row even when all of its issued beliefs are" in prompt
    assert "`unaffected`" in prompt
    assert "ISSUED QUESTION FIRST" in prompt
    assert "Closure and replacement admission are separate" in prompt
    assert "without authorizing unqualified completion State or replacement" in prompt
    assert "Forecasts, plans and readiness claims do not prove ending" in prompt
    assert "For `referenced_close_only`, judge only ending" in prompt
    assert prompt.index("ISSUED QUESTION FIRST") < prompt.index("EPISTEMIC CEILING")
    assert "Omission is not contradiction" in prompt
    assert "An execution-status answer does not disappear" in prompt
    assert "named metric, budget or policy Object does not own" in prompt
    assert "place that dependency on the Contract" in prompt
    assert "EPISTEMIC CEILING" in prompt
    assert "CROSS-SOURCE AUTHORITY" in prompt
    assert "Aggregate authority by topic" in prompt
    assert "trusted code obtains\nthe stable question" in prompt
    assert "Every belief is the current answer to one stable question" in prompt
    assert "LIFECYCLE" not in prompt
    assert "INSTITUTIONAL EVENT AND EMBEDDED CLAIM" in prompt
    assert "institutional event the Evidence itself establishes" in prompt
    assert "Preserve its actual modality" in prompt
    assert "Product has a documented migration proposal" in prompt
    assert "newsroom published that\nclaim" in prompt
    assert "are not inherently\nstronger State candidates" in prompt
    assert "existence of a\nrecord alone is not sufficient for State" in prompt
    assert "Keep beliefs complete and below limit" in prompt
    assert "quality/uncertainty through revisions" in prompt
    assert "Group redundant reports" in prompt
    assert "SEMANTIC FIXED POINT" in prompt
    assert "CONSEQUENTIAL ADMISSION" in prompt
    assert "Evidence only, State only, Investigation only, or" in prompt
    assert "`direct_durable`" in prompt
    assert "Evidence novelty is not State novelty" in prompt
    assert "“Another source disagrees”" in prompt
    assert "semantic envelope already captures the governing\nconclusion" in prompt
    assert "make no State change" in prompt
    assert "different label or attribution alone remains Evidence" in prompt
    assert "does not automatically change an Object's\nglobal status" in prompt
    assert "does not prove that a broader commitment was fulfilled" in prompt
    assert "Define sameness by the enduring operational question" in prompt
    assert "condition that can change or be acted on independently" in prompt
    assert "repeats an attributed position is\nno-change" in prompt
    assert "current_answer` null" in prompt
    assert "Never paraphrase or add reporter" in prompt
    assert "issued canonical names" in prompt
    assert "never use pronouns" in prompt
    assert payload["signal_type_catalog_version"] == "test-v1"
    assert payload["signal_types"] == [
        {
            "signal_type": SIGNAL_TYPE,
            "description": "A Jira issue description; not an unseen structured status field.",

        }
    ]
    assert payload["evidence"][0]["signal_type"] == SIGNAL_TYPE  # type: ignore[index]
    assert payload["trigger_evidence_handles"] == ["e2"]
    assert payload["activated_investigations"] == []
    assert payload["allowed_tools"] == ["update_object_state", "no_change"]
    assert payload["objects"][0]["current_beliefs"][0]["belief"] == "belief-1"  # type: ignore[index]
    assert payload["objects"][0]["current_beliefs"][0]["support_capacity"] == (  # type: ignore[index]
        "full: use current plus null answer for support, unaffected for no-change, "
        "or fully replace; never retain existing meaning"
    )
    assert payload["objects"][0]["current_beliefs"][0]["basis_evidence_handles"] == [  # type: ignore[index]
        "e2"
    ]
    assert payload["objects"][0]["current_beliefs"][0]["basis_preview"] == [  # type: ignore[index]
        {
            "handle": "e2",
            "source_handle": "jira",
            "signal_type": SIGNAL_TYPE,
            "content": "Alice moves Atlas from queued to blocked.",
            "event_time": NOW.isoformat(),
        }
    ]
    rendered = json.dumps(payload)
    assert "tenant" not in rendered
    assert "entry_version_id" not in rendered


def test_reconciliation_prompt_includes_every_visible_source_and_signal_description() -> None:
    press_source = RunHandle(kind=HandleKind.SOURCE_INSTANCE, token="press-room")
    press_evidence = RunHandle(kind=HandleKind.EVIDENCE, token="e3")
    press_signal_type = "press_room.article.body"
    base = _request()
    data = base.model_dump(mode="python")
    data.update(
        {
            "signal_types": (
                *base.signal_types,
                ReconciliationSignalType(
                    signal_type=press_signal_type,

                    description=(
                        "A corporate newsroom article records the published statement, not "
                        "privileged internal execution truth."
                    ),
                ),
            ),
            "sources": (
                *base.sources,
                ReconciliationSource(
                    handle=press_source,
                    source_type="press_room",
                    semantic_role="Public company statements.",
                    authority_notes="Authoritative only for what the company published.",
                    freshness_notes="Publication time is event time.",
                ),
            ),
            "evidence": (
                *base.evidence,
                ReconciliationEvidence(
                    handle=press_evidence,
                    content="The company publicly reports Atlas as complete.",
                    source_handle=press_source,
                    signal_type=press_signal_type,
                    recorded_at=NOW,
                    source_updated_at=NOW,
                    source_item_key="ATLAS-PUBLIC-1",
                    bound_object_handles=(ATLAS,),
                ),
            ),
            "trigger_evidence_handles": (EVIDENCE, press_evidence),
        }
    )
    request = BeliefReconciliationRequest.model_validate(data)
    provider = CodexCliProvider(CodexCliConfig())

    payload = provider.render_belief_reconciliation_payload(request)
    prompt = provider.render_belief_reconciliation_prompt(request)
    rendered_payload = json.loads(
        prompt.split("BELIEF_RECONCILIATION_REQUEST_JSON_BEGIN", maxsplit=1)[1]
        .split("BELIEF_RECONCILIATION_REQUEST_JSON_END", maxsplit=1)[0]
        .strip()
    )

    assert rendered_payload == payload
    assert {item["handle"] for item in payload["source_descriptors"]} == {  # type: ignore[index]
        "jira",
        "press-room",
    }
    assert {item["signal_type"] for item in payload["signal_types"]} == {  # type: ignore[index]
        SIGNAL_TYPE,
        press_signal_type,
    }
    assert {
        (item["source_handle"], item["signal_type"])
        for item in payload["evidence"]  # type: ignore[union-attr]
    } == {
        ("jira", SIGNAL_TYPE),
        ("press-room", press_signal_type),
    }


def test_width_twenty_worst_shape_reconciliation_prompt_stays_under_hard_limit() -> None:
    evidence = tuple(
        ReconciliationEvidence(
            handle=RunHandle(kind=HandleKind.EVIDENCE, token=f"evidence-{ordinal}"),
            content=(
                "Atlas remains in review; this exact source record preserves the current "
                f"decision-relevant context for signal {ordinal}."
            ),
            source_handle=SOURCE,
            signal_type=SIGNAL_TYPE,
            recorded_at=NOW,
            source_updated_at=NOW,
            source_item_key=f"ATLAS-{ordinal}",
            revision_key=str(ordinal),
            bound_object_handles=(ATLAS,),
        )
        for ordinal in range(1, 21)
    )
    request = _request().model_copy(
        update={
            "evidence": evidence,
            "trigger_evidence_handles": tuple(item.handle for item in evidence),
            "objects": (
                _request()
                .objects[0]
                .model_copy(
                    update={
                        "beliefs": (
                            _request()
                            .objects[0]
                            .beliefs[0]
                            .model_copy(
                                update={
                                    "statement": "x" * 1_980,
                                    "basis_evidence_handles": (),
                                    "support_evidence_count": 16,
                                }
                            ),
                        )
                    }
                ),
            ),
        }
    )

    prompt = CodexCliProvider(CodexCliConfig()).render_belief_reconciliation_prompt(request)

    assert len(request.trigger_evidence_handles) == 20
    assert len(prompt) < 100_000


def test_reconciliation_transport_round_trips_strict_response() -> None:
    captured_schema: dict[str, object] = {}

    def runner(
        command: tuple[str, ...], prompt: str, workspace: Path, timeout: float
    ) -> subprocess.CompletedProcess[str]:
        del prompt, workspace, timeout
        schema_path = Path(command[command.index("--output-schema") + 1])
        captured_schema.update(json.loads(schema_path.read_text()))
        _output_path(command).write_text(
            json.dumps(
                {
                    "response": {
                        "kind": "finalize",
                        "objects": [
                            {
                                "object": "atlas",
                                "beliefs": [
                                    {
                                        "belief": "belief-1",

                                        "decision": "current",
                                        "stable_question": None,
                                        "current_answer": "Atlas is currently blocked.",
                                        "retains_existing_meaning": False,
                                        "admission_path": "existing_consequence",
                                        "consequence": (
                                            "Atlas can no longer proceed under its current "
                                            "workflow."
                                        ),
                                        "basis_evidence_handles": ["e2"],
                                    }
                                ],
                                "remove": [],
                            }
                        ],
                        "open_investigations": [],
                        "investigation_decisions": [],
                        "no_change_evidence_handles": [],
                    }
                }
            ),
            encoding="utf-8",
        )
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    output = CodexCliProvider(
        CodexCliConfig(model="gpt-test-codex"), runner=runner
    ).reconcile_beliefs(_request())

    assert output.objects[0].object == ATLAS
    assert output.objects[0].beliefs[0].belief == BELIEF
    assert output.objects[0].beliefs[0].topic is None
    assert output.objects[0].beliefs[0].lifecycle is None
    assert output.objects[0].beliefs[0].basis_evidence_handles == (EVIDENCE,)
    assert output.objects[0].beliefs[0].admission_path == "existing_consequence"
    assert captured_schema["additionalProperties"] is False
    variants = captured_schema["properties"]["response"]["anyOf"]
    finalization = next(
        item for item in variants if item["properties"]["kind"]["const"] == "finalize"
    )
    belief_schema = finalization["properties"]["objects"]["items"]["properties"]["beliefs"]["items"]
    assert finalization["properties"]["objects"]["items"]["properties"]["beliefs"]["maxItems"] == 17
    assert belief_schema["properties"]["stable_question"] == {
        "anyOf": [
            {"type": "string", "minLength": 1, "maxLength": 200},
            {"type": "null"},
        ]
    }
    assert "lifecycle" not in belief_schema["properties"]
    assert "origin" not in belief_schema["properties"]
    assert belief_schema["properties"]["decision"] == {
        "type": "string",
        "enum": ["current", "unaffected"],
    }
    assert belief_schema["properties"]["current_answer"] == {
        "anyOf": [
            {"type": "string", "minLength": 1, "maxLength": 1_980},
            {"type": "null"},
        ]
    }
    assert belief_schema["properties"]["basis_evidence_handles"]["maxItems"] == 16
    assert "minItems" not in belief_schema["properties"]["basis_evidence_handles"]
    assert belief_schema["properties"]["admission_path"]["anyOf"][-1] == {"type": "null"}
    assert belief_schema["properties"]["consequence"]["anyOf"][-1] == {"type": "null"}
    removal_schema = finalization["properties"]["objects"]["items"]["properties"]["remove"]["items"]
    assert removal_schema["properties"]["reason"]["maxLength"] == 1_000
    assert (
        finalization["properties"]["open_investigations"]["items"]["properties"]["question"][
            "maxLength"
        ]
        == 1_000
    )


def test_reconciliation_transport_drops_explicit_unaffected_decision() -> None:
    def runner(
        command: tuple[str, ...], prompt: str, workspace: Path, timeout: float
    ) -> subprocess.CompletedProcess[str]:
        del prompt, workspace, timeout
        _output_path(command).write_text(
            json.dumps(
                {
                    "response": {
                        "kind": "finalize",
                        "objects": [_unaffected_object()],
                        "open_investigations": [],
                        "investigation_decisions": [],
                        "no_change_evidence_handles": ["e2"],
                    }
                }
            ),
            encoding="utf-8",
        )
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    output = CodexCliProvider(CodexCliConfig(), runner=runner).reconcile_beliefs(_request())

    assert output.objects == ()
    assert output.no_change_evidence_handles == (EVIDENCE,)


@pytest.mark.parametrize(
    "objects",
    (
        [],
        [
            {
                "object": "atlas",
                "beliefs": [_unaffected_belief(), _unaffected_belief()],
                "remove": [],
            }
        ],
        [
            {
                "object": "atlas",
                "beliefs": [
                    {
                        **_unaffected_belief(),
                        "basis_evidence_handles": ["e2"],
                    }
                ],
                "remove": [],
            }
        ],
    ),
    ids=("missing", "duplicate", "malformed-unaffected"),
)
def test_reconciliation_transport_rejects_invalid_total_belief_decisions(
    objects: list[dict[str, object]],
) -> None:
    def runner(
        command: tuple[str, ...], prompt: str, workspace: Path, timeout: float
    ) -> subprocess.CompletedProcess[str]:
        del prompt, workspace, timeout
        _output_path(command).write_text(
            json.dumps(
                {
                    "response": {
                        "kind": "finalize",
                        "objects": objects,
                        "open_investigations": [],
                        "investigation_decisions": [],
                        "no_change_evidence_handles": ["e2"],
                    }
                }
            ),
            encoding="utf-8",
        )
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    with pytest.raises(CodexCliProtocolError) as caught:
        CodexCliProvider(CodexCliConfig(), runner=runner).reconcile_beliefs(_request())

    assert caught.value.failure_category == "protocol_belief_reconciliation_response_invalid"


def test_reconciliation_transport_rejects_belief_decision_on_wrong_owner() -> None:
    request = _request().model_copy(
        update={
            "objects": (
                *_request().objects,
                ReconciliationObjectContext(
                    object=ALICE,
                    kind="person",
                    canonical_name="Alice",
                    write_scope="direct",
                ),
            )
        }
    )

    def runner(
        command: tuple[str, ...], prompt: str, workspace: Path, timeout: float
    ) -> subprocess.CompletedProcess[str]:
        del prompt, workspace, timeout
        _output_path(command).write_text(
            json.dumps(
                {
                    "response": {
                        "kind": "finalize",
                        "objects": [
                            {
                                "object": "alice",
                                "beliefs": [_unaffected_belief()],
                                "remove": [],
                            }
                        ],
                        "open_investigations": [],
                        "investigation_decisions": [],
                        "no_change_evidence_handles": ["e2"],
                    }
                }
            ),
            encoding="utf-8",
        )
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    with pytest.raises(CodexCliProtocolError) as caught:
        CodexCliProvider(CodexCliConfig(), runner=runner).reconcile_beliefs(request)

    assert caught.value.failure_category == "protocol_belief_reconciliation_response_invalid"


def test_reconciliation_transport_accepts_new_belief_without_lifecycle() -> None:
    def runner(
        command: tuple[str, ...], prompt: str, workspace: Path, timeout: float
    ) -> subprocess.CompletedProcess[str]:
        del prompt, workspace, timeout
        _output_path(command).write_text(
            json.dumps(
                {
                    "response": {
                        "kind": "finalize",
                        "objects": [
                            {
                                "object": "atlas",
                                "beliefs": [
                                    {
                                        "belief": None,

                                        "decision": "current",
                                        "stable_question": "deployment blocker",
                                        "current_answer": (
                                            "Atlas deployment is blocked by its workflow state."
                                        ),
                                        "retains_existing_meaning": False,
                                        "admission_path": "direct_durable",
                                        "consequence": (
                                            "The trigger establishes Atlas's current deployment "
                                            "blocker."
                                        ),
                                        "basis_evidence_handles": ["e2"],
                                    },
                                    _unaffected_belief(),
                                ],
                                "remove": [],
                            }
                        ],
                        "open_investigations": [],
                        "investigation_decisions": [],
                        "no_change_evidence_handles": [],
                    }
                }
            ),
            encoding="utf-8",
        )
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    output = CodexCliProvider(CodexCliConfig(), runner=runner).reconcile_beliefs(_request())

    belief = output.objects[0].beliefs[0]
    assert belief.belief is None
    assert belief.topic == "deployment blocker"
    assert belief.lifecycle is None

    assert belief.statement == "Atlas deployment is blocked by its workflow state."


@pytest.mark.parametrize("origin", ("native_fact", "unrestricted"))
def test_reconciliation_transport_rejects_origin_on_existing_belief(origin: str) -> None:
    raw_belief = _unaffected_belief()
    raw_belief["origin"] = origin
    payload = {
        "response": {
            "kind": "finalize",
            "objects": [{"object": "atlas", "beliefs": [raw_belief], "remove": []}],
            "open_investigations": [],
            "investigation_decisions": [],
            "no_change_evidence_handles": ["e2"],
        }
    }
    with pytest.raises(ValueError):
        _parse_belief_reconciliation_response(_request(), json.dumps(payload).encode())


def test_reconciliation_transport_rejects_null_answer_for_new_belief() -> None:
    def runner(
        command: tuple[str, ...], prompt: str, workspace: Path, timeout: float
    ) -> subprocess.CompletedProcess[str]:
        del prompt, workspace, timeout
        _output_path(command).write_text(
            json.dumps(
                {
                    "response": {
                        "kind": "finalize",
                        "objects": [
                            {
                                "object": "atlas",
                                "beliefs": [
                                    {
                                        "belief": None,

                                        "decision": "current",
                                        "stable_question": "What currently blocks Atlas?",
                                        "current_answer": None,
                                        "retains_existing_meaning": False,
                                        "admission_path": "existing_consequence",
                                        "consequence": "The trigger establishes a current blocker.",
                                        "basis_evidence_handles": ["e2"],
                                    },
                                    _unaffected_belief(),
                                ],
                                "remove": [],
                            }
                        ],
                        "open_investigations": [],
                        "investigation_decisions": [],
                        "no_change_evidence_handles": [],
                    }
                }
            ),
            encoding="utf-8",
        )
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    with pytest.raises(CodexCliProtocolError) as caught:
        CodexCliProvider(CodexCliConfig(), runner=runner).reconcile_beliefs(_request())

    assert caught.value.failure_category == "protocol_belief_reconciliation_response_invalid"


def test_reconciliation_transport_derives_unchanged_existing_answer_from_null() -> None:
    def runner(
        command: tuple[str, ...], prompt: str, workspace: Path, timeout: float
    ) -> subprocess.CompletedProcess[str]:
        del prompt, workspace, timeout
        _output_path(command).write_text(
            json.dumps(
                {
                    "response": {
                        "kind": "finalize",
                        "objects": [
                            {
                                "object": "atlas",
                                "beliefs": [
                                    {
                                        "belief": "belief-1",

                                        "decision": "current",
                                        "stable_question": None,
                                        "current_answer": None,
                                        "retains_existing_meaning": False,
                                        "admission_path": "existing_consequence",
                                        "consequence": (
                                            "The trigger independently supports Atlas's current "
                                            "execution status."
                                        ),
                                        "basis_evidence_handles": ["e2"],
                                    }
                                ],
                                "remove": [],
                            }
                        ],
                        "open_investigations": [],
                        "investigation_decisions": [],
                        "no_change_evidence_handles": [],
                    }
                }
            ),
            encoding="utf-8",
        )
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    output = CodexCliProvider(CodexCliConfig(), runner=runner).reconcile_beliefs(_request())

    belief = output.objects[0].beliefs[0]
    assert belief.belief == BELIEF
    assert belief.topic is None
    assert belief.statement == "Atlas is currently queued."
    assert belief.retains_existing_meaning is False


def test_reconciliation_prompt_derives_existing_question_and_omits_lifecycle() -> None:
    prompt = CodexCliProvider(CodexCliConfig()).render_belief_reconciliation_prompt(_request())

    assert "set `decision` to `current` and `stable_question` to null" in " ".join(prompt.split())
    assert "trusted code obtains\nthe stable question" in prompt
    assert "`lifecycle`" not in prompt


def test_reconciliation_transport_rejects_unissued_handle() -> None:
    def runner(
        command: tuple[str, ...], prompt: str, workspace: Path, timeout: float
    ) -> subprocess.CompletedProcess[str]:
        del prompt, workspace, timeout
        _output_path(command).write_text(
            json.dumps(
                {
                    "response": {
                        "kind": "finalize",
                        "objects": [
                            {
                                "object": "invented-object",
                                "beliefs": [],
                                "remove": [],
                            }
                        ],
                        "open_investigations": [],
                        "investigation_decisions": [],
                        "no_change_evidence_handles": [],
                    }
                }
            ),
            encoding="utf-8",
        )
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    provider = CodexCliProvider(CodexCliConfig(model="gpt-test-codex"), runner=runner)

    with pytest.raises(CodexCliProtocolError) as caught:
        provider.reconcile_beliefs(_request())
    assert caught.value.failure_category == "protocol_belief_reconciliation_response_invalid"
    assert caught.value.diagnostic_response_bytes is not None
    assert b"invented-object" in caught.value.diagnostic_response_bytes
    assert "invented-object" not in str(caught.value)


def test_reconciliation_transport_renders_exact_schema_for_receipts() -> None:
    provider = CodexCliProvider(CodexCliConfig(model="gpt-test-codex"))

    schema = provider.render_belief_reconciliation_schema(_request())

    assert schema["additionalProperties"] is False
    assert tuple(schema["properties"]) == ("response",)
    variants = schema["properties"]["response"]["anyOf"]
    assert [item["properties"]["kind"]["const"] for item in variants] == ["finalize"]


def test_stable_question_catalog_constrains_new_belief_identity_and_owner_kind() -> None:
    request = _request().model_copy(
        update={
            "stable_questions": (
                ReconciliationStableQuestion(
                    stable_question_id="person_availability",
                    question="What is this person's current availability?",
                    applicable_object_kinds=("person",),
                ),
            )
        }
    )
    provider = CodexCliProvider(CodexCliConfig())
    payload = provider.render_belief_reconciliation_payload(request)
    schema = provider.render_belief_reconciliation_schema(request)
    finalize = schema["properties"]["response"]["anyOf"][0]
    stable_question = finalize["properties"]["objects"]["items"]["properties"]["beliefs"][
        "items"
    ]["properties"]["stable_question"]

    assert payload["stable_question_catalog"] == [
        {
            "stable_question_id": "person_availability",
            "question": "What is this person's current availability?",
            "applicable_object_kinds": ["person"],
        }
    ]
    assert stable_question["anyOf"][0]["enum"] == ["person_availability"]

    def runner(
        command: tuple[str, ...],
        _: str,
        __: Path,
        ___: float,
    ) -> subprocess.CompletedProcess[str]:
        _output_path(command).write_text(
            json.dumps(
                {
                    "response": {
                        "kind": "finalize",
                        "objects": [
                            {
                                "object": "atlas",
                                "beliefs": [
                                    _unaffected_belief(),
                                    {
                                        "belief": None,

                                        "decision": "current",
                                        "stable_question": "person_availability",
                                        "current_answer": "Alice is currently available.",
                                        "retains_existing_meaning": False,
                                        "admission_path": "direct_durable",
                                        "consequence": "Availability changes current staffing.",
                                        "basis_evidence_handles": ["e2"],
                                    },
                                ],
                                "remove": [],
                            }
                        ],
                        "open_investigations": [],
                        "investigation_decisions": [],
                        "no_change_evidence_handles": [],
                    }
                }
            ),
            encoding="utf-8",
        )
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    with pytest.raises(CodexCliProtocolError) as caught:
        CodexCliProvider(CodexCliConfig(), runner=runner).reconcile_beliefs(request)
    assert caught.value.failure_category == "protocol_belief_reconciliation_response_invalid"


def test_reconciliation_finalization_requires_curiosity_when_opening_is_available() -> None:
    request = _request().model_copy(
        update={
            "allowed_tools": (
                SemanticToolName.SEARCH_MEMORY,
                SemanticToolName.UPDATE_OBJECT_STATE,
                SemanticToolName.OPEN_INVESTIGATION,
                SemanticToolName.NO_CHANGE,
            ),
            "remaining_search_rounds": 1,
        }
    )

    provider = CodexCliProvider(CodexCliConfig())
    schema = provider.render_belief_reconciliation_schema(request)
    prompt = provider.render_belief_reconciliation_prompt(request)
    variants = schema["properties"]["response"]["anyOf"]
    by_kind = {item["properties"]["kind"]["const"]: item for item in variants}
    assessment = by_kind["finalize"]["properties"]["investigation_assessment"]

    assert "investigation_assessment" in by_kind["finalize"]["required"]
    assert assessment["properties"]["disposition"]["enum"] == ["open", "none"]
    assert "investigation_assessment" not in by_kind["search"]["properties"]
    assert "Every finalization that permits opening must explicitly return" in prompt
    assert "smallest highest-consequence unknown" in prompt
    assert "direct gating power" in prompt
    assert "upstream gating unknown" in prompt
    assert "strongest alternative" in prompt


def test_reconciliation_transport_schema_separates_search_from_finalization() -> None:
    request = _request().model_copy(
        update={
            "allowed_tools": (
                SemanticToolName.SEARCH_MEMORY,
                SemanticToolName.UPDATE_OBJECT_STATE,
                SemanticToolName.NO_CHANGE,
            ),
            "remaining_search_rounds": 1,
            "max_questions_per_search": 2,
        }
    )

    schema = CodexCliProvider(CodexCliConfig()).render_belief_reconciliation_schema(request)
    prompt = CodexCliProvider(CodexCliConfig()).render_belief_reconciliation_prompt(request)
    variants = schema["properties"]["response"]["anyOf"]
    by_kind = {item["properties"]["kind"]["const"]: item for item in variants}

    assert set(by_kind) == {"search", "finalize"}
    assert by_kind["search"]["properties"]["kind"] == {
        "type": "string",
        "const": "search",
    }
    assert by_kind["finalize"]["properties"]["kind"] == {
        "type": "string",
        "const": "finalize",
    }
    assert set(by_kind["search"]["properties"]) == {"kind", "search_questions"}
    assert by_kind["search"]["properties"]["search_questions"]["minItems"] == 1
    assert by_kind["search"]["properties"]["search_questions"]["maxItems"] == 2
    assert "search_questions" not in by_kind["finalize"]["properties"]
    assert "Search before persisting its\nabsence" in prompt


@pytest.mark.parametrize(
    "response",
    (
        {"kind": "search", "search_questions": ["Missing record?"], "objects": []},
        {
            "kind": "search",
            "search_questions": ["Missing record?"],
            "open_investigations": [],
        },
        {
            "kind": "search",
            "search_questions": ["Missing record?"],
            "investigation_decisions": [],
        },
        {
            "kind": "search",
            "search_questions": ["Missing record?"],
            "no_change_evidence_handles": [],
        },
        {
            "kind": "finalize",
            "objects": [],
            "open_investigations": [],
            "investigation_decisions": [],
            "investigation_assessment": {
                "disposition": "open",
                "reason": "The delivery dependency exposes a resolvable question.",
                "covered_investigation": None,
            },
            "no_change_evidence_handles": ["e2"],
            "search_questions": ["Missing record?"],
        },
    ),
)
def test_reconciliation_transport_rejects_mixed_response_phases(
    response: dict[str, object],
) -> None:
    def runner(
        command: tuple[str, ...], prompt: str, workspace: Path, timeout: float
    ) -> subprocess.CompletedProcess[str]:
        del prompt, workspace, timeout
        _output_path(command).write_text(
            json.dumps({"response": response}),
            encoding="utf-8",
        )
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    provider = CodexCliProvider(CodexCliConfig(), runner=runner)

    with pytest.raises(CodexCliProtocolError) as caught:
        provider.reconcile_beliefs(_request())
    assert caught.value.failure_category == "protocol_belief_reconciliation_response_invalid"


def test_reconciliation_transport_round_trips_investigation_only() -> None:
    request = _request().model_copy(
        update={
            "allowed_tools": (
                SemanticToolName.UPDATE_OBJECT_STATE,
                SemanticToolName.OPEN_INVESTIGATION,
                SemanticToolName.NO_CHANGE,
            )
        }
    )

    def runner(
        command: tuple[str, ...], prompt: str, workspace: Path, timeout: float
    ) -> subprocess.CompletedProcess[str]:
        del prompt, workspace, timeout
        _output_path(command).write_text(
            json.dumps(
                {
                    "response": {
                        "kind": "finalize",
                        "objects": [_unaffected_object()],
                        "open_investigations": [
                            {
                                "focus_objects": ["atlas"],
                                "question": "Will security approval block Atlas delivery?",
                                "materiality": "The answer determines the delivery commitment.",
                                "resolution_need": "An authoritative security decision.",
                                "seed_evidence_handles": ["e2"],
                            }
                        ],
                        "investigation_decisions": [],
                        "investigation_assessment": {
                            "disposition": "open",
                            "reason": "The delivery dependency exposes a resolvable question.",
                            "covered_investigation": None,
                        },
                        "no_change_evidence_handles": ["e2"],
                    }
                }
            ),
            encoding="utf-8",
        )
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    output = CodexCliProvider(CodexCliConfig(), runner=runner).reconcile_beliefs(request)

    assert output.open_investigations[0].focus_objects == (ATLAS,)
    assert output.no_change_evidence_handles == (EVIDENCE,)


def test_reconciliation_transport_rejects_finalization_that_omits_curiosity() -> None:
    request = _request().model_copy(
        update={
            "allowed_tools": (
                SemanticToolName.UPDATE_OBJECT_STATE,
                SemanticToolName.OPEN_INVESTIGATION,
                SemanticToolName.NO_CHANGE,
            )
        }
    )

    def runner(
        command: tuple[str, ...], prompt: str, workspace: Path, timeout: float
    ) -> subprocess.CompletedProcess[str]:
        del prompt, workspace, timeout
        _output_path(command).write_text(
            json.dumps(
                {
                    "response": {
                        "kind": "finalize",
                        "objects": [],
                        "open_investigations": [],
                        "investigation_decisions": [],
                        "no_change_evidence_handles": ["e2"],
                    }
                }
            ),
            encoding="utf-8",
        )
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    with pytest.raises(CodexCliProtocolError) as caught:
        CodexCliProvider(CodexCliConfig(), runner=runner).reconcile_beliefs(request)

    assert caught.value.failure_category == "protocol_belief_reconciliation_response_invalid"


def test_reconciliation_transport_round_trips_search_and_investigation_resolution() -> None:
    investigation = ActivatedInvestigation(
        handle=InvestigationHandle(token="investigation-1"),
        focus_object_handles=(ATLAS,),
        question="Why is Atlas blocked?",
        materiality="The blocker changes delivery risk.",
        resolution_need="An authoritative dependency record.",
        created_at=NOW,
        created_evidence_sequence=1,
        last_evaluated_evidence_sequence=1,
        matching_evidence_handles=(EVIDENCE,),
        activation_routes=(InvestigationActivationRoute.EXACT_FOCUS,),
    )
    search_request = _request().model_copy(
        update={
            "allowed_tools": (
                SemanticToolName.SEARCH_MEMORY,
                SemanticToolName.UPDATE_OBJECT_STATE,
                SemanticToolName.NO_CHANGE,
            ),
            "remaining_search_rounds": 1,
        }
    )

    responses = iter(
        (
            {
                "response": {
                    "kind": "search",
                    "search_questions": ["What authoritative record explains Atlas's blocker?"],
                }
            },
            {
                "response": {
                    "kind": "finalize",
                    "objects": [_unaffected_object()],
                    "open_investigations": [],
                    "investigation_decisions": [
                        {
                            "investigation": "investigation-1",
                            "disposition": "resolved",
                            "reason": "The authoritative dependency record resolves the question.",
                            "evidence_handles": ["e2"],
                            "working_state": None,
                            "next_needed": None,
                            "durability": "local_only",
                        }
                    ],
                    "no_change_evidence_handles": ["e2"],
                }
            },
        )
    )

    def runner(
        command: tuple[str, ...], prompt: str, workspace: Path, timeout: float
    ) -> subprocess.CompletedProcess[str]:
        del prompt, workspace, timeout
        _output_path(command).write_text(json.dumps(next(responses)), encoding="utf-8")
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    provider = CodexCliProvider(CodexCliConfig(), runner=runner)
    search = provider.reconcile_beliefs(search_request)
    decision_request = _request().model_copy(
        update={
            "activated_investigations": (investigation,),
            "allowed_tools": (
                SemanticToolName.UPDATE_OBJECT_STATE,
                SemanticToolName.RESOLVE_INVESTIGATION,
                SemanticToolName.NO_CHANGE,
            ),
        }
    )
    decision = provider.reconcile_beliefs(decision_request)

    assert search.search_questions == ("What authoritative record explains Atlas's blocker?",)
    assert decision.investigation_decisions[0].tool == "resolve_investigation"


def test_reconciliation_transport_preserves_missing_response_category() -> None:
    def runner(
        command: tuple[str, ...], prompt: str, workspace: Path, timeout: float
    ) -> subprocess.CompletedProcess[str]:
        del prompt, workspace, timeout
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    provider = CodexCliProvider(CodexCliConfig(model="gpt-test-codex"), runner=runner)

    with pytest.raises(CodexCliProtocolError) as caught:
        provider.reconcile_beliefs(_request())
    assert caught.value.failure_category == "protocol_missing_belief_reconciliation_response"
