"""Actual stateless batch issuance/parser obey each seed's existing stage contract."""

import json
import subprocess
from pathlib import Path

import jsonschema
import pytest

from fyralis.foundation import ObjectId
from fyralis.providers import CodexCliConfig, CodexCliProtocolError, CodexCliProvider
from fyralis.providers.learning_wire import learning_hypothesis_schema
from fyralis.semantic_loop.scientific_learning import (
    LearningHypothesisBatchOutput,
    LearningHypothesisBatchResult,
    LearningInvestigationContext,
    LearningSearchRound,
    batch_learning_hypothesis_requests,
    learning_hypothesis_stage,
)
from tests.providers.test_learning_effect_wire import _context
from tests.providers.test_learning_exploration_stage import _output, _wire


def inquiry(context, *, status="open"):
    return context.model_copy(
        update={
            "investigation": LearningInvestigationContext(
                investigation_id="inquiry",
                status=status,
                question=context.hypothesis,
                resolution_need="A dated review record.",
                focus_object_ids=(ObjectId("project"),),
            )
        }
    )


def later(context):
    return context.model_copy(
        update={
            "search_rounds": (
                LearningSearchRound(
                    ordinal=1,
                    questions=("Which review conditions changed?",),
                    trajectories=context.trajectories,
                    result_digest="2" * 64,
                ),
            )
        }
    )


def test_mixed_batch_issues_and_accepts_each_seeds_legal_first_pass_and_retains_unknowns():
    contexts = (_context(), _context(target=True), later(_context()), inquiry(_context()))
    contexts = tuple(c.model_copy(update={"seed_id": f"seed-{i}"}) for i, c in enumerate(contexts))
    decisions = (
        "investigation",
        "reviewed_without_change",
        "learned_belief",
        "resolve_investigation",
    )
    outputs = tuple(_output(c, decision) for c, decision in zip(contexts, decisions, strict=True))
    batch = batch_learning_hypothesis_requests(contexts)
    raw = {
        "results": [
            {"seed_id": c.seed_id, "output": _wire(value)}
            for c, value in zip(contexts, outputs, strict=True)
        ]
    }
    contacts = []

    def runner(command, prompt, workspace, timeout):
        contacts.append(prompt)
        schema = json.loads(Path(command[command.index("--output-schema") + 1]).read_text())
        jsonschema.validate(raw, schema)
        variants = schema["properties"]["results"]["items"]["anyOf"]
        for c, variant in zip(contexts, variants, strict=True):
            assert variant["properties"]["seed_id"]["const"] == c.seed_id
            assert variant["properties"]["output"] == learning_hypothesis_schema(
                **learning_hypothesis_stage(c)
            )
        Path(command[command.index("--output-last-message") + 1]).write_text(json.dumps(raw))
        return subprocess.CompletedProcess(command, 0, "", "")

    result = CodexCliProvider(CodexCliConfig(), runner=runner).test_learning_hypotheses(batch)
    assert result == LearningHypothesisBatchOutput(
        results=tuple(
            LearningHypothesisBatchResult(seed_id=c.seed_id, output=value)
            for c, value in zip(contexts, outputs, strict=True)
        )
    )
    assert len(contacts) == 1
    assert all("unknown" in result.output.reason for result in result.results)
    assert "cause remains unestablished" in result.results[2].output.proposal.text


@pytest.mark.parametrize("fault", ["early_learning", "no_target", "targeted_settlement", "closed"])
def test_batch_wrong_stage_is_rejected_and_explicit_corrected_same_request_completes(fault):
    context = _context()
    wrong = "learned_belief" if fault == "early_learning" else "reviewed_without_change"
    if fault == "targeted_settlement":
        context, wrong = inquiry(_context(target=True)), "resolve_investigation"
    elif fault == "closed":
        context, wrong = inquiry(context, status="resolved"), "reject_investigation"
    wrong_output = _output(context, wrong)
    corrected = _output(context, "investigation")
    batch = batch_learning_hypothesis_requests((context,))
    contacts = []

    def runner(command, prompt, workspace, timeout):
        schema = json.loads(Path(command[command.index("--output-schema") + 1]).read_text())
        output = wrong_output if not contacts else corrected
        contacts.append(prompt)
        raw = {"results": [{"seed_id": context.seed_id, "output": _wire(output)}]}
        if len(contacts) == 1:
            with pytest.raises(jsonschema.ValidationError):
                jsonschema.validate(raw, schema)
        else:
            jsonschema.validate(raw, schema)
        Path(command[command.index("--output-last-message") + 1]).write_text(json.dumps(raw))
        return subprocess.CompletedProcess(command, 0, "", "")

    provider = CodexCliProvider(CodexCliConfig(), runner=runner)
    with pytest.raises(CodexCliProtocolError) as rejected:
        provider.test_learning_hypotheses(batch)
    assert any(term in str(rejected.value) for term in ("stage", "requires", "unavailable"))
    result = provider.test_learning_hypotheses(batch)
    assert result.results[0].output == corrected and len(contacts) == 2
    assert contacts[0] == contacts[1] and "unknown" in corrected.reason
    # Generic/native dynamic compatibility issuance retains its historical broad defaults.
    assert "resolve_investigation" in learning_hypothesis_schema()["properties"]["decision"]["enum"]
