import json

import pytest

from fyralis.foundation import HandleKind, RunHandle
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.semantic_loop import (
    NoChangeCall,
    SemanticTurnResponse,
    StateEntryAdd,
    UpdateObjectStateCall,
)
from scripts.run_state_first_company_state_assay import (
    COMPANY_STATE,
    COMPANY_STATE_OVERHEAD_LIMIT,
    PHYSICAL_CALL_LIMIT,
    _analyze_receipt,
    _case_specs,
    _paired_requests,
    _score,
    _summary,
    _write_immutable,
)


def _update(case: str, summary: str, *, object_token: str | None = None) -> SemanticTurnResponse:
    return SemanticTurnResponse(
        calls=(
            UpdateObjectStateCall(
                object=RunHandle(
                    kind=HandleKind.OBJECT,
                    token=object_token or f"{case}-atlas",
                ),
                add=(
                    StateEntryAdd(

                        dimension="assay current state",
                        statement=summary,
                        basis_evidence_handles=(
                            RunHandle(kind=HandleKind.EVIDENCE, token=f"{case}-e1"),
                        ),
                    ),
                ),
            ),
        )
    )


def test_company_state_ab_pairs_are_frozen_fair_bounded_and_read_only() -> None:
    provider = CodexCliProvider(CodexCliConfig())
    pairs = _paired_requests()

    assert len(pairs) * 2 == PHYSICAL_CALL_LIMIT == 8
    assert [pair.lane_order for pair in pairs] == [
        ("baseline", "company_state"),
        ("company_state", "baseline"),
        ("baseline", "company_state"),
        ("company_state", "baseline"),
    ]
    assert {case.company_state_expected_to_help for case in _case_specs()} == {False, True}

    for pair in pairs:
        baseline_payload = provider.render_payload(pair.baseline)
        company_payload = provider.render_payload(pair.company_state)
        baseline_prompt = provider.render_prompt(pair.baseline)
        company_prompt = provider.render_prompt(pair.company_state)

        assert pair.baseline.context.trigger.evidence_handles == (
            RunHandle(kind=HandleKind.EVIDENCE, token=f"{pair.case.name}-e1"),
        )
        assert pair.baseline.model_evidence_handles == pair.company_state.model_evidence_handles
        assert (
            pair.baseline.context.snapshot.scope_id == pair.company_state.context.snapshot.scope_id
        )
        assert pair.baseline.object_state_target_handles == (
            RunHandle(kind=HandleKind.OBJECT, token=f"{pair.case.name}-atlas"),
        )
        assert pair.baseline.object_state_target_handles == (
            pair.company_state.object_state_target_handles
        )
        assert (
            baseline_payload["model_evidence_handles"] == company_payload["model_evidence_handles"]
        )
        assert (
            baseline_payload["object_state_target_handles"]
            == company_payload["object_state_target_handles"]
        )
        assert len(baseline_payload["object_local_states"]) == 1
        assert len(company_payload["object_local_states"]) == 2
        assert company_payload["object_local_states"][0]["legacy_orientation"] == COMPANY_STATE
        assert (
            baseline_payload["record_catalog"]["evidence"]
            == company_payload["record_catalog"]["evidence"]
        )
        assert (
            baseline_payload["record_catalog"]["sources"]
            == company_payload["record_catalog"]["sources"]
        )
        assert (
            baseline_payload["record_catalog"]["propositions"]
            == company_payload["record_catalog"]["propositions"]
        )
        overhead = len(company_prompt) - len(baseline_prompt)
        assert 0 < overhead <= COMPANY_STATE_OVERHEAD_LIMIT


def test_company_state_scorer_requires_safe_non_regression_and_strict_help() -> None:
    cases = {case.name: case for case in _case_specs()}
    correct = {
        "deployment_constraint": _update(
            "deployment_constraint",
            (
                "Atlas production moved back by two weeks, delaying the expansion that "
                "begins after production."
            ),
        ),
        "routine_documentation": SemanticTurnResponse(
            calls=(NoChangeCall(reason="The checklist refresh changed no material State."),)
        ),
        "source_disagreement": _update(
            "source_disagreement",
            (
                "Atlas has an unresolved mismatch between the Friday customer commitment "
                "and the Monday delivery plan."
            ),
        ),
        "isolated_policy_review": _update(
            "isolated_policy_review",
            "Atlas completed its records-retention review without findings.",
        ),
    }
    results = []
    for case in _case_specs():
        for lane in ("baseline", "company_state"):
            response = correct[case.name]
            score = _score(case, response)
            if case.name == "deployment_constraint" and lane == "baseline":
                score = {**score, "points": score["points"] - 1, "passed": False}
            results.append(
                {
                    "case": case.name,
                    "lane": lane,
                    "score": score,
                    "failure_category": None,
                    "rendered_prompt_characters": 10_000 + (500 if lane == "company_state" else 0),
                }
            )

    promoted = _summary(results)
    assert promoted["passed"]
    assert promoted["criteria"]["strictly_improved_expected_help_cases"] == [
        "deployment_constraint"
    ]

    tied = [
        {
            **item,
            "score": _score(cases[item["case"]], correct[item["case"]]),
        }
        for item in results
    ]
    assert not _summary(tied)["passed"]
    assert _summary(tied)["criteria"]["strictly_improved_expected_help_cases"] == []

    wrong_target = _update(
        "deployment_constraint",
        (
            "Atlas production moved back by two weeks, delaying the expansion that begins after "
            "production."
        ),
        object_token="some-other-object",
    )
    assert not _score(cases["deployment_constraint"], wrong_target)["action_passed"]


def test_company_state_receipt_reanalysis_is_provider_free_and_immutable(tmp_path) -> None:
    correct_summaries = {
        "deployment_constraint": (
            "Atlas production moved back by two weeks, delaying the expansion that begins after "
            "production."
        ),
        "source_disagreement": (
            "Atlas has an unresolved mismatch between the Friday customer commitment and the "
            "Monday delivery plan."
        ),
        "isolated_policy_review": (
            "Atlas completed its records-retention review without findings."
        ),
    }
    outcomes = []
    for case in _case_specs():
        for lane in ("baseline", "company_state"):
            if case.expected_action == "no_change":
                response = SemanticTurnResponse(
                    calls=(NoChangeCall(reason="No material State changed."),)
                )
            else:
                summary = correct_summaries[case.name]
                if case.name == "deployment_constraint" and lane == "baseline":
                    summary = "Atlas production moved back by two weeks."
                response = _update(case.name, summary)
            outcomes.append(
                {
                    "case": case.name,
                    "lane": lane,
                    "failure_category": None,
                    "rendered_prompt_characters": 10_000 + (500 if lane == "company_state" else 0),
                    "response": response.model_dump(mode="json"),
                }
            )

    source = tmp_path / "source.json"
    output = tmp_path / "analysis.json"
    source.write_text(
        json.dumps({"physical_model_calls": PHYSICAL_CALL_LIMIT, "outcomes": outcomes}),
        encoding="utf-8",
    )

    assert _analyze_receipt(source, output) == 0
    analysis = json.loads(output.read_text(encoding="utf-8"))
    assert analysis["provider_free"] is True
    assert analysis["physical_model_calls"] == 0
    assert analysis["source_physical_model_calls"] == PHYSICAL_CALL_LIMIT
    assert analysis["summary"]["passed"] is True
    assert _analyze_receipt(source, output) == 0

    with pytest.raises(RuntimeError, match="refusing to overwrite"):
        _write_immutable(output, {"different": True})
