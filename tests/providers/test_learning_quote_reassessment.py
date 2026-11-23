"""Real rejected Rook submission: bounded full correction, unchanged authority."""

import copy
import json
from pathlib import Path

import pytest

from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.semantic_loop.learning_assessment import resolve_learning_quote
from fyralis.semantic_loop.scientific_learning import (
    LearningHypothesisRequest,
    validate_learning_assessment_references,
)

FIXTURE = (
    Path(__file__).parents[1]
    / "semantic_loop/fixtures/rook_learning_repair/quote-reassessment.json"
)


def packet():
    data = json.loads(FIXTURE.read_text())
    request = LearningHypothesisRequest.model_validate_json(json.dumps(data["request"]))
    wire = {k: data["output"][k] for k in ("decision", "reason", "proposal", "assessment")}
    return request, wire


def corrected(request, wire):
    wire = copy.deepcopy(wire)
    source = {e.entry_version_id: e.statement for t in request.trajectories for e in t.entries}
    for case in wire["assessment"]["cases"]:
        for ref in case["observations"]:
            if resolve_learning_quote(ref["quote"], source[ref["entry_version_id"]]) is None:
                ref["quote"] = source[ref["entry_version_id"]]
    wire["proposal"]["text"] += " This comparison is limited to these two observed assignments."
    return wire


@pytest.mark.parametrize("second", ["correct", "unsupported", "owner", "format", "withdraw"])
def test_captured_reassessment_one_attempt_with_fixed_sources_and_normal_checks(second):
    request, original = packet()
    published, rejected = [], []

    def publish(output):
        validate_learning_assessment_references(request, output)
        published.append(output)
        return {"status": "accepted"}

    def reject(output, reason):
        rejected.append((output, reason))
        return {"disposition": "admission_rejected"}

    provider = CodexCliProvider(CodexCliConfig())
    _learning_controls = provider._learning_question_tools(
        request,
        lambda _: pytest.fail("Search reopened"),
        publish,
        lambda: request,
        reject_result=reject,
    )
    search = _learning_controls.search
    submit = _learning_controls.submit
    accepted = _learning_controls.accepted
    feedback = submit({"result": original})
    assert feedback["code"] == "learning_quote_reassessment_required"
    assert feedback["remaining_repairs"] == 1
    assert _learning_controls.support_frozen()
    assert len(feedback["quote_issues"]) == 3
    assert not published and not rejected
    sources = {e.entry_version_id: e.statement for t in request.trajectories for e in t.entries}
    for issue in feedback["quote_issues"]:
        assert issue["source_statement"] == sources[issue["entry_version_id"]]
    with pytest.raises(ValueError, match="Exploration closed"):
        search(("new evidence",))
    wire = corrected(request, original)
    if second == "unsupported":
        wire["assessment"]["cases"][0]["observations"][0]["quote"] = "Still fabricated."
    elif second == "owner":
        wire["assessment"]["owner_object_id"] = "unissued-company"
    elif second == "format":
        wire = {}
    elif second == "withdraw":
        wire = {"decision": "no_candidate", "reason": "The sources do not warrant a new claim."}
    outcome = submit({"result": wire})
    if second in {"correct", "withdraw"}:
        assert outcome["status"] == "accepted"
        assert accepted() is not None and len(published) == 1 and not rejected
        assert submit({"result": wire}) == outcome
        assert len(published) == 1
        if second == "correct":
            assert published[0].proposal.text != original["proposal"]["text"]
    else:
        assert outcome["status"] == "rejected"
        assert outcome["disposition"] == "admission_rejected"
        assert len(rejected) == 1 and not published
        again = submit({"result": corrected(request, original)})
        assert again["code"] == "submission_terminated"
        assert len(rejected) == 1 and accepted() is None
