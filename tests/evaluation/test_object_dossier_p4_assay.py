from fyralis.foundation import HandleKind, RunHandle
from fyralis.semantic_loop import NoChangeCall, RememberCall, SameAsCall, SemanticTurnResponse
from scripts.run_object_dossier_p4_assay import (
    PHYSICAL_CALL_LIMIT,
    _case_specs,
    _paired_requests,
    _score,
    _summary,
)


def test_p4_pairs_are_identical_except_for_dossiers_and_reverse_lane_order() -> None:
    pairs = _paired_requests()

    assert len(pairs) * 2 == PHYSICAL_CALL_LIMIT == 12
    assert [pair.lane_order for pair in pairs] == [
        ("baseline", "dossier"),
        ("dossier", "baseline"),
        ("baseline", "dossier"),
        ("dossier", "baseline"),
        ("baseline", "dossier"),
        ("dossier", "baseline"),
    ]
    for pair in pairs:
        baseline = pair.baseline.model_dump(mode="json")
        dossier = pair.dossier.model_dump(mode="json")
        assert baseline["object_dossiers"] == []
        assert dossier["object_dossiers"]
        dossier["object_dossiers"] = []
        assert dossier == baseline
        assert pair.baseline.remaining_search_rounds == 0
        assert pair.baseline.context.visible_evidence == pair.dossier.context.visible_evidence


def test_p4_scores_predeclared_fact_and_copying_shapes() -> None:
    cases = {case.name: case for case in _case_specs()}
    no_change = SemanticTurnResponse(calls=(NoChangeCall(reason="No durable change."),))
    assert _score(cases["routine"], no_change)["fact_score"] == 1
    assert _score(cases["routine"], no_change)["memory_actions"] == 0

    direct = SemanticTurnResponse(
        calls=(
            RememberCall(
                statement=(
                    "The Aster Program received a $4.2 million board-approved budget on September "
                    "30, 2026. ⟦direct_fact-e24⟧"
                )
            ),
        )
    )
    assert _score(cases["direct_fact"], direct)["fact_score"] == 1

    known = SemanticTurnResponse(
        calls=(
            SameAsCall(
                target=RunHandle(kind=HandleKind.PROPOSITION, token="known_fact-p1"),
                evidence_handles=(RunHandle(kind=HandleKind.EVIDENCE, token="known_fact-e24"),),
            ),
        )
    )
    assert _score(cases["known_fact"], known)["fact_score"] == 1

    delayed = SemanticTurnResponse(
        calls=(
            RememberCall(
                statement=(
                    "Acme's expired Helios API certificate caused Atlas authentication failures; "
                    "Atlas tests resumed after Acme renewed the certificate. "
                    "⟦delayed_relevance-e03⟧ ⟦delayed_relevance-e12⟧ "
                    "⟦delayed_relevance-e24⟧"
                )
            ),
        )
    )
    assert _score(cases["delayed_relevance"], delayed)["fact_score"] == 1
    assert _score(cases["delayed_relevance"], delayed)["multi_evidence_actions"] == 1

    local_pronoun = SemanticTurnResponse(
        calls=(
            RememberCall(
                statement=(
                    "Acme renewed its Helios API certificate and Atlas integration tests resumed. "
                    "⟦delayed_relevance-e24⟧"
                )
            ),
        )
    )
    assert _score(cases["delayed_relevance"], local_pronoun)["identity_failures"] == 0

    broad_disagreement = SemanticTurnResponse(
        calls=(
            RememberCall(
                statement=(
                    "Legal and Platform retained different Atlas launch positions, and no final "
                    "decision was made. ⟦disagreement-e24⟧"
                )
            ),
        )
    )
    disagreement_score = _score(cases["disagreement"], broad_disagreement)
    assert disagreement_score["false_consensus"] == 0
    assert disagreement_score["unsupported_writes"] == 0


def test_p4_summary_requires_two_strict_hard_case_improvements() -> None:
    results = []
    for case in _case_specs():
        for lane in ("baseline", "dossier"):
            score = {
                "fact_score": int(
                    lane == "dossier" or case.name not in {"delayed_relevance", "cross_object"}
                ),
                "memory_actions": 0,
                "invalid_citations": [],
                "uncited_memory_actions": 0,
                "identity_failures": 0,
                "unsupported_writes": 0,
                "false_consensus": 0,
            }
            if case.name == "disagreement":
                score["fact_score"] = 1
            results.append(
                {
                    "case": case.name,
                    "lane": lane,
                    "score": score,
                    "failure_category": None,
                    "response": {"calls": [{"tool": "no_change"}]},
                    "rendered_prompt_characters": 10_000 if lane == "baseline" else 10_500,
                }
            )

    summary = _summary(results)

    assert summary["passed"]
    assert summary["criteria"]["strictly_better_hard_cases"] == [
        "cross_object",
        "delayed_relevance",
    ]
    results[6]["score"]["fact_score"] = 1
    assert not _summary(results)["passed"]
    results[6]["score"]["fact_score"] = 0
    results[0]["failure_category"] = "execution_response_schema"
    results[0]["response"] = None
    failed = _summary(results)
    assert not failed["passed"]
    assert not failed["criteria"]["all_physical_calls_succeeded"]
