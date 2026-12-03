"""Stateless exploration instructions, issued choices and parsing share one stage."""

import json
import subprocess
from pathlib import Path

import jsonschema
import pytest

from fyralis.foundation import ObjectId
from fyralis.providers import CodexCliConfig, CodexCliProtocolError, CodexCliProvider
from fyralis.providers.learning_wire import (
    learning_effect_schema,
    learning_hypothesis_schema,
    validate_learning_hypothesis_stage,
)
from fyralis.semantic_loop.scientific_learning import (
    LearningHypothesisOutput,
    LearningInvestigationContext,
    LearningProposal,
    LearningSearchRound,
)
from tests.providers.test_learning_effect_wire import _context
from tests.support.semantic_loop_learning_assessment import assessment, case


def _output(context, decision):
    if decision == "search":
        return LearningHypothesisOutput(
            decision="search",
            search_questions=("Which release record tests the review change?",),
            reason="Inspect the competing explanation before assessing a reusable claim.",
        )
    if decision == "no_candidate":
        return LearningHypothesisOutput(
            decision="no_candidate",
            reason="No further worthwhile question is warranted.",
        )
    entries = context.trajectories[0].entries
    positive = decision == "learned_belief"
    assessed = assessment(
        [
            case(
                entry=e.entry_version_id,
                quote=e.statement,
                grounding=positive,
                falsification_test=positive,
            )
            for e in (entries if positive else entries[:1])
        ],
        owner_object_id=ObjectId("company")
        if positive or decision == "reviewed_without_change"
        else None,
        claim_change="retained" if decision == "reviewed_without_change" else "new",
    )
    proposal = None
    if positive:
        proposal = LearningProposal(
            dimension="Review outcome contrast",
            text="The second recorded release cleared "
            "review sooner; the cause remains unestablished.",
        )
    elif decision == "investigation":
        proposal = LearningProposal(
            dimension="What explains the review contrast?",
            text=context.hypothesis,
            resolution_test="A future matched release with its recorded review conditions.",
        )
    return LearningHypothesisOutput(
        decision=decision,
        assessment=assessed,
        proposal=proposal,
        reason="The observed local condition is explicit; broader causal explanation is unknown.",
    )


def _stage_schema(context, *, exploratory):
    return learning_hypothesis_schema(
        exploratory=exploratory,
        has_investigation=context.investigation is not None,
        has_maintenance_target=context.target_entry_version_id is not None,
    )


def _wire(output):
    """Fill the existing strict wire's null branches from the typed fixture."""
    schema = learning_hypothesis_schema()
    raw = output.model_dump(mode="json")
    result = {
        name: raw.get(name)
        for name in schema["properties"]
        if name in schema["required"] or raw.get(name) is not None
    }
    if output.proposal is not None:
        properties = schema["properties"]["proposal"]["anyOf"][0]["properties"]
        result["proposal"] = {name: raw["proposal"].get(name) for name in properties}
    return result


@pytest.mark.parametrize(
    "decision",
    [
        "search",
        "no_candidate",
        "investigation",
        "resolve_investigation",
        "reject_investigation",
    ],
)
def test_initial_exploration_accepts_supported_local_choices_without_mandatory_search(decision):
    context = _context()
    if decision in {"resolve_investigation", "reject_investigation"}:
        context = context.model_copy(
            update={
                "investigation": LearningInvestigationContext(
                    investigation_id="inquiry",
                    question="Did the first release wait two days?",
                    resolution_need="Its recorded review outcome.",
                    focus_object_ids=(ObjectId("project"),),
                )
            }
        )
    expected = _output(context, decision)
    seen = []

    def runner(command, prompt, workspace, timeout):
        schema = json.loads(Path(command[command.index("--output-schema") + 1]).read_text())
        assert "A stateless exploration invocation" in prompt
        assert schema == _stage_schema(context, exploratory=True)
        assert "learned_belief" not in schema["properties"]["decision"]["enum"]
        raw = _wire(expected)
        jsonschema.validate(raw, schema)
        Path(command[command.index("--output-last-message") + 1]).write_text(json.dumps(raw))
        seen.append(schema)
        return subprocess.CompletedProcess(command, 0, "", "")

    actual = CodexCliProvider(CodexCliConfig(), runner=runner).test_learning_hypothesis(context)
    assert actual == expected and len(seen) == 1
    assert actual.decision == decision
    if decision == "investigation":
        assert "future" in actual.proposal.resolution_test
    if decision != "search":
        assert actual.search_questions == ()


def test_initial_exploration_schema_and_actual_parser_both_reject_early_learned_publication():
    context = _context()
    output = _output(context, "learned_belief")
    raw = _wire(output)
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(raw, learning_hypothesis_schema(exploratory=True))
    with pytest.raises(ValueError, match="initial stateless exploration"):
        validate_learning_hypothesis_stage(output, exploratory=True)

    def runner(command, prompt, workspace, timeout):
        emitted = json.loads(Path(command[command.index("--output-schema") + 1]).read_text())
        assert emitted == _stage_schema(context, exploratory=True)
        # A transport that bypasses constrained decoding still cannot bypass the stage.
        Path(command[command.index("--output-last-message") + 1]).write_text(json.dumps(raw))
        return subprocess.CompletedProcess(command, 0, "", "")

    provider = CodexCliProvider(CodexCliConfig(), runner=runner)
    with pytest.raises(CodexCliProtocolError, match="initial stateless exploration") as rejected:
        provider.test_learning_hypothesis(context)
    assert rejected.value.failure_category == "protocol_learning_hypothesis_response_invalid"


def test_acquisition_then_issued_assessment_can_publish_the_same_qualified_learning_output():
    context = _context()
    search = _output(context, "search")
    later = context.model_copy(
        update={
            "search_rounds": (
                LearningSearchRound(
                    ordinal=1,
                    questions=search.search_questions,
                    trajectories=context.trajectories,
                    result_digest="1" * 64,
                ),
            )
        }
    )
    learned = _output(later, "learned_belief")
    outputs = [search, learned]
    stages = []

    def runner(command, prompt, workspace, timeout):
        stage = len(stages)
        schema = json.loads(Path(command[command.index("--output-schema") + 1]).read_text())
        exploratory = stage == 0
        assert schema == _stage_schema(context if exploratory else later, exploratory=exploratory)
        assert ("A stateless exploration invocation" in prompt) == exploratory
        raw = _wire(outputs[stage])
        jsonschema.validate(raw, schema)
        Path(command[command.index("--output-last-message") + 1]).write_text(json.dumps(raw))
        stages.append(stage)
        return subprocess.CompletedProcess(command, 0, "", "")

    provider = CodexCliProvider(CodexCliConfig(), runner=runner)
    assert provider.test_learning_hypothesis(context) == search
    assert provider.test_learning_hypothesis(later) == learned
    assert stages == [0, 1]
    assert "cause remains unestablished" in learned.proposal.text


def test_targeted_assessment_and_native_conversation_keep_publication_available():
    context = _context(target=True)
    expected = _output(context, "learned_belief")

    def runner(command, prompt, workspace, timeout):
        schema = json.loads(Path(command[command.index("--output-schema") + 1]).read_text())
        assert "A stateless exploration invocation" not in prompt
        assert "learned_belief" in schema["properties"]["decision"]["enum"]
        jsonschema.validate(_wire(expected), schema)
        Path(command[command.index("--output-last-message") + 1]).write_text(
            json.dumps(_wire(expected))
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    assert (
        CodexCliProvider(CodexCliConfig(), runner=runner).test_learning_hypothesis(context)
        == expected
    )
    assert learning_hypothesis_schema() == learning_hypothesis_schema(exploratory=False)
    assert any(
        "learned_belief" in branch["properties"]["decision"]["enum"]
        for branch in learning_effect_schema()["anyOf"]
    )


@pytest.mark.parametrize(
    "decision",
    [
        "resolve_investigation",
        "reject_investigation",
        "reviewed_without_change",
    ],
)
def test_later_stateless_schema_and_parser_reject_decisions_without_the_issued_prerequisite(
    decision,
):
    context = _context()
    context = context.model_copy(
        update={
            "search_rounds": (
                LearningSearchRound(
                    ordinal=1,
                    questions=("Inspect the review contrast.",),
                    trajectories=context.trajectories,
                    result_digest="2" * 64,
                ),
            )
        }
    )
    raw = _wire(_output(context, decision))
    schema = _stage_schema(context, exploratory=False)
    assert decision not in schema["properties"]["decision"]["enum"]
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(raw, schema)

    def runner(command, prompt, workspace, timeout):
        emitted = json.loads(Path(command[command.index("--output-schema") + 1]).read_text())
        assert emitted == schema
        Path(command[command.index("--output-last-message") + 1]).write_text(json.dumps(raw))
        return subprocess.CompletedProcess(command, 0, "", "")

    missing = "maintenance target" if decision == "reviewed_without_change" else "investigation"
    with pytest.raises(CodexCliProtocolError, match="requires an issued " + missing):
        CodexCliProvider(CodexCliConfig(), runner=runner).test_learning_hypothesis(context)


def test_targeted_stateless_assessment_can_retain_without_change_without_search():
    context = _context(target=True)
    expected = _output(context, "reviewed_without_change")

    def runner(command, prompt, workspace, timeout):
        schema = json.loads(Path(command[command.index("--output-schema") + 1]).read_text())
        assert schema == _stage_schema(context, exploratory=False)
        assert "reviewed_without_change" in schema["properties"]["decision"]["enum"]
        jsonschema.validate(_wire(expected), schema)
        Path(command[command.index("--output-last-message") + 1]).write_text(
            json.dumps(_wire(expected))
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    assert (
        CodexCliProvider(CodexCliConfig(), runner=runner).test_learning_hypothesis(context)
        == expected
    )
    assert expected.search_questions == ()
    assert context.target_entry_version_id == "learned"
