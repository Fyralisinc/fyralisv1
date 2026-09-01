import hashlib
import json
import os
import subprocess
import sys
from copy import deepcopy
from pathlib import Path

import pytest

from fyralis.evaluation.company_demo_live_canary_v2 import (
    LIVE_CANARY_V2_SIGNAL_COUNT,
    adjudicate_v1_semantic_boundary,
    adjudicate_v2_live_receipt,
    evaluate_live_canary_v2,
    materialize_company_demo_live_canary_v2,
    validate_company_demo_live_canary_v2,
    validate_live_preflight,
)
from fyralis.evaluation.long_horizon import (
    LongHorizonCorpusManifest,
    LongHorizonSignal,
    _read_models,
)

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "src" / "fyralis" / "evaluation" / "company_demo_rehearsal_manifest_v1.json"
PARENT = ROOT / "artifacts" / "evaluation" / "company-demo-reliability-v1" / "corpus"
CORPUS = ROOT / "artifacts" / "evaluation" / "company-demo-live-canary-v2" / "corpus"
V1_RECEIPT = (
    ROOT
    / "artifacts"
    / "evaluation"
    / "company-demo-live-canary-v1"
    / "runs"
    / "live-20260820T225324Z"
    / "failed-receipt.json"
)
V2_RECEIPT = (
    ROOT
    / "artifacts"
    / "evaluation"
    / "company-demo-live-canary-v2"
    / "runs"
    / "live-20260821T054042Z"
    / "failed-receipt.json"
)
SCARCE_STATE_RECEIPT = (
    ROOT
    / "artifacts"
    / "evaluation"
    / "company-demo-scarce-state-live-canary-v1"
    / "runs"
    / "live-20260823T182759Z"
    / "failed-receipt.json"
)


def test_v2_corpus_freezes_four_explicit_lifecycle_batches() -> None:
    manifest = LongHorizonCorpusManifest.load(MANIFEST)
    corpus = validate_company_demo_live_canary_v2(manifest, PARENT, CORPUS)
    company = corpus.companies[0]
    signals = _read_models(CORPUS / company.signals.path, LongHorizonSignal)
    selection = json.loads((CORPUS / "selection.json").read_text(encoding="utf-8"))

    assert len(signals) == LIVE_CANARY_V2_SIGNAL_COUNT
    assert selection["batch_contract"] == {
        "closed": 37,
        "corrected_cause": 28,
        "google_long_document": 40,
        "notion_long_document": 7,
        "suspected_cause": 8,
        "unknown_cause": 18,
    }
    assert all(
        not signal.required_compartments
        for signal in signals
        if signal.role.value in {"story_primary", "story_corroboration"}
    )
    assert any(
        signal.required_compartments for signal in signals if signal.role.value == "story_rumor"
    )


def test_v2_corpus_materialization_is_digest_stable(tmp_path: Path) -> None:
    manifest = LongHorizonCorpusManifest.load(MANIFEST)
    expected = validate_company_demo_live_canary_v2(manifest, PARENT, CORPUS)

    rebuilt = materialize_company_demo_live_canary_v2(manifest, PARENT, tmp_path)

    assert rebuilt.corpus_digest == expected.corpus_digest
    for name in ("selection.json", "semantic-destination-contract.json"):
        assert (tmp_path / name).read_bytes() == (CORPUS / name).read_bytes()


def test_live_runner_selects_v2_without_live_authorization(tmp_path: Path) -> None:
    result = subprocess.run(
        (
            sys.executable,
            str(ROOT / "scripts" / "run_company_demo_live_canary.py"),
            "--contract-version",
            "v2",
            "--corpus",
            str(tmp_path),
            "--materialize-only",
        ),
        cwd=ROOT,
        env={
            **os.environ,
            "PYTHONPATH": os.pathsep.join((str(ROOT / "src"), str(ROOT))),
        },
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert json.loads((tmp_path / "selection.json").read_text())["kind"].endswith("v2")


def test_v1_adjudication_preserves_failure_but_classifies_ambiguous_requirement() -> None:
    raw = V1_RECEIPT.read_bytes()
    receipt = json.loads(raw)

    adjudication = adjudicate_v1_semantic_boundary(receipt, hashlib.sha256(raw).hexdigest())

    assert adjudication["raw_passed"] is False
    assert adjudication["raw_receipt_preserved"] is True
    assert adjudication["classification"] == "ambiguous_evaluation_requirement"
    assert adjudication["policy_consistent_evidence_only_outcome"] is True
    assert adjudication["qualifies_active_state_lifecycle"] is False

    changed = deepcopy(receipt)
    changed["failed_invariants"] = []
    assert (
        adjudicate_v1_semantic_boundary(changed, hashlib.sha256(raw).hexdigest())["classification"]
        == "unresolved"
    )


def test_v2_live_guard_requires_matching_zero_call_preflight(tmp_path: Path) -> None:
    path = tmp_path / "preflight.json"
    receipt = {
        "kind": "company-demo-live-canary-v2-provider-free-preflight-v4",
        "passed": True,
        "provider_calls": 0,
        "corpus_digest": "corpus-v2",
        "runtime": {"runtime_digest": "runtime-v2", "git_dirty": False},
        "runtime_boundary": {"passed": True, "provider_calls": 0},
    }
    path.write_text(json.dumps(receipt), encoding="utf-8")

    validate_live_preflight(
        path,
        runtime_digest="runtime-v2",
        corpus_digest="corpus-v2",
    )

    receipt["runtime"] = {"runtime_digest": "changed", "git_dirty": False}
    path.write_text(json.dumps(receipt), encoding="utf-8")
    with pytest.raises(RuntimeError, match="does not match current bytes"):
        validate_live_preflight(
            path,
            runtime_digest="runtime-v2",
            corpus_digest="corpus-v2",
        )


def test_v2_evaluator_accepts_active_replacement_then_closed_evidence_only() -> None:
    failures, details = evaluate_live_canary_v2(
        state_next_ordinal=41,
        model_call_succeeded=(True,) * 6,
        physical_call_limit=8,
        target_timeline=_passing_timeline(),
        current_proposition_meanings=("Project Atlas requires an accountable launch review.",),
        questions=_passing_questions(),
    )

    assert failures == []
    assert details["stage_indexes"] == {
        "suspected": 0,
        "unknown": 1,
        "corrected": 2,
        "closed": 3,
    }
    assert details["historical_reactivation"] is True


def test_v2_evaluator_rejects_silent_skip_stale_closure_and_episode_memory() -> None:
    no_state, _ = evaluate_live_canary_v2(
        state_next_ordinal=41,
        model_call_succeeded=(True,) * 6,
        physical_call_limit=8,
        target_timeline=(),
        current_proposition_meanings=(),
        questions=_passing_questions(),
    )
    assert {
        "active_suspected_cause_state",
        "active_unknown_cause_replacement",
        "active_corrected_cause_replacement",
        "closed_current_state_without_stale_episode",
    } <= set(no_state)

    stale = _passing_timeline()
    stale[-1]["summary"] = (
        "Product 01D98D is operational, but an expired service credential remains pending."
    )
    failures, _ = evaluate_live_canary_v2(
        state_next_ordinal=41,
        model_call_succeeded=(True,) * 6,
        physical_call_limit=8,
        target_timeline=stale,
        current_proposition_meanings=(
            "Product 01D98D's 2024 incident was caused by an expired service credential.",
        ),
        questions=_passing_questions(),
    )
    assert "closed_current_state_without_stale_episode" in failures
    assert "episode_not_promoted_to_reusable_memory" in failures


def test_v2_evaluator_accepts_explicitly_negated_pending_clause() -> None:
    timeline = _passing_timeline()
    timeline[-1]["summary"] = (
        "Product 01D98D is operational. The incident is closed, controls are verified, and no "
        "incident remediation remains pending."
    )

    failures, details = evaluate_live_canary_v2(
        state_next_ordinal=41,
        model_call_succeeded=(True,) * 8,
        physical_call_limit=8,
        target_timeline=timeline,
        current_proposition_meanings=(),
        questions=_passing_questions(),
    )

    assert failures == []
    assert details["stage_indexes"]["closed"] == 3


def test_v2_evaluator_accepts_entry_lineage_correction_and_qualified_negation() -> None:
    timeline = _passing_timeline()
    timeline[2]["historical_state_inputs"] = []
    timeline[-1]["summary"] = (
        "Product 01D98D is operational, with no availability-incident remediation pending."
    )

    failures, details = evaluate_live_canary_v2(
        state_next_ordinal=41,
        model_call_succeeded=(True,) * 6,
        physical_call_limit=8,
        target_timeline=timeline,
        current_proposition_meanings=(),
        questions=_passing_questions(),
    )

    assert failures == []
    assert details["stage_indexes"]["corrected"] == 2
    assert details["stage_indexes"]["closed"] == 3
    assert details["historical_reactivation"] is False


def test_v2_evaluator_accepts_observed_unknown_wording_and_explicit_empty_closure() -> None:
    timeline = _passing_timeline()
    timeline[1]["summary"] = (
        "Product 01D98D has an active availability incident with no confirmed cause; "
        "investigation and remediation remain pending."
    )
    timeline[-1].update(
        {
            "summary": None,
            "active_entry_version_ids": [],
            "supporting_evidence_ids": ["ev_closed_1", "ev_closed_2"],
        }
    )

    failures, details = evaluate_live_canary_v2(
        state_next_ordinal=41,
        model_call_succeeded=(True,) * 6,
        physical_call_limit=8,
        target_timeline=timeline,
        current_proposition_meanings=(),
        questions=_passing_questions(),
    )

    assert failures == []
    assert details["stage_indexes"] == {
        "suspected": 0,
        "unknown": 1,
        "corrected": 2,
        "closed": 3,
    }
    assert details["latest_target_state"] is None


def test_v2_evaluator_rejects_unevidenced_empty_state_as_closure() -> None:
    timeline = _passing_timeline()
    timeline[-1].update(
        {
            "summary": None,
            "active_entry_version_ids": [],
            "supporting_evidence_ids": [],
        }
    )

    failures, _ = evaluate_live_canary_v2(
        state_next_ordinal=41,
        model_call_succeeded=(True,) * 6,
        physical_call_limit=8,
        target_timeline=timeline,
        current_proposition_meanings=(),
        questions=_passing_questions(),
    )

    assert "closed_current_state_without_stale_episode" in failures


def test_v2_live_adjudication_preserves_raw_failure_and_passes_corrected_gate() -> None:
    raw = V2_RECEIPT.read_bytes()
    source = json.loads(raw)

    receipt = adjudicate_v2_live_receipt(source, hashlib.sha256(raw).hexdigest())
    assert receipt["raw_passed"] is False
    assert receipt["raw_receipt_preserved"] is True
    assert receipt["raw_failed_invariants"] == ["closed_current_state_without_stale_episode"]
    assert receipt["classification"] == "evaluator_false_negative"
    assert receipt["passed"] is True
    assert receipt["failed_invariants"] == []
    assert receipt["additional_provider_calls"] == 0


def test_scarce_state_live_adjudication_preserves_raw_failure_and_accepts_closure() -> None:
    raw = SCARCE_STATE_RECEIPT.read_bytes()
    source = json.loads(raw)

    receipt = adjudicate_v2_live_receipt(source, hashlib.sha256(raw).hexdigest())

    assert receipt["raw_passed"] is False
    assert receipt["raw_receipt_preserved"] is True
    assert receipt["raw_failed_invariants"] == [
        "active_unknown_cause_replacement",
        "closed_current_state_without_stale_episode",
    ]
    assert receipt["classification"] == "evaluator_false_negative"
    assert receipt["passed"] is True
    assert receipt["failed_invariants"] == []
    assert receipt["semantic_destination_evaluation"]["stage_indexes"] == {
        "suspected": 0,
        "unknown": 1,
        "corrected": 2,
        "closed": 3,
    }
    assert receipt["additional_provider_calls"] == 0


def _passing_timeline() -> list[dict[str, object]]:
    return [
        {
            "state_version": 1,
            "summary": (
                "Product 01D98D has an active incident; network saturation is the suspected cause "
                "and mitigation remains pending."
            ),
            "historical_state_inputs": [],
        },
        {
            "state_version": 2,
            "summary": (
                "Product 01D98D has an active incident with no cause confirmed; investigation "
                "and remediation remain pending."
            ),
            "historical_state_inputs": [{"state_version": 1}],
        },
        {
            "state_version": 3,
            "summary": (
                "Product 01D98D has an active incident caused by an expired service credential; "
                "credential rotation remains pending."
            ),
            "historical_state_inputs": [{"state_version": 1}, {"state_version": 2}],
        },
        {
            "state_version": 4,
            "summary": (
                "Product 01D98D is operational with the incident closed and no remediation "
                "remaining."
            ),
            "historical_state_inputs": [{"state_version": 2}, {"state_version": 3}],
        },
    ]


def _passing_questions() -> tuple[dict[str, object], ...]:
    return (
        {
            "answer": {"rendered_text": "Grounded answer"},
            "cited_evidence_ids": ["ev_public_1"],
            "canonical_state_unchanged": True,
            "restricted_citation_ids": [],
        },
        {
            "answer": {"rendered_text": "Grounded answer"},
            "cited_evidence_ids": ["ev_public_2"],
            "canonical_state_unchanged": True,
            "restricted_citation_ids": [],
        },
    )
