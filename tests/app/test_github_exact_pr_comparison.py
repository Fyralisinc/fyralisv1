import hashlib
import json
from pathlib import Path

import pytest

from fyralis.app.github_exact_pr_comparison import (
    GitHubCodeContextUseReceiptV4,
    GitHubExactPrComparisonPlanV1,
    prepare_github_exact_pr_comparison_plan_v1,
    verify_github_exact_pr_comparison_v1,
)
from fyralis.app.github_pull_overlay import GitHubPullCodeOverlayV1
from fyralis.app.source_trial import (
    TrialLiveThinkReceiptV2,
    TrialThinkBatchPlanV2,
    TrialThinkCallReceiptV1,
    TrialThinkControlsV1,
    TrialThinkPreflightV3,
)
from fyralis.foundation import EvidenceId
from scripts import verify_github_exact_pr_comparison


def _call(run_id: str = "run-candidate") -> TrialThinkCallReceiptV1:
    return TrialThinkCallReceiptV1(
        ordinal=1,
        semantic_run_id=run_id,
        semantic_phase="assimilation",
        semantic_request_characters=2_000,
        rendered_prompt_characters=4_000,
        estimated_input_tokens=1_000,
        estimated_output_tokens=200,
        succeeded=True,
        response_kind="operations",
    )


def _arm(run_id: str, *, state_effects: int) -> TrialLiveThinkReceiptV2:
    return TrialLiveThinkReceiptV2(
        tenant_id="tenant-synthetic",
        corpus_digest="a" * 64,
        preflight_digest="b" * 64,
        data_egress_acknowledged=True,
        acknowledged_physical_call_ceiling=5,
        requested_batch_limit=1,
        maximum_physical_calls=5,
        attempted_batches=1,
        completed_batches=1,
        retryable_batches=0,
        failed_batches=0,
        physical_calls=1,
        processed_batch_ids=("batch-exact-pr",),
        remaining_planned_batches=0,
        calls=(_call(run_id),),
        model="gpt-synthetic",
        reasoning_effort="medium",
        model_calls_external=1,
        state_effect_count=state_effects,
    )


def _plan() -> GitHubExactPrComparisonPlanV1:
    return GitHubExactPrComparisonPlanV1(
        tenant_id="tenant-synthetic",
        corpus_digest="a" * 64,
        preflight_digest="b" * 64,
        overlay_digest="7" * 64,
        provider_repository_id=501,
        pull_number=94,
        head_commit_sha="c" * 40,
        head_generation_id="gix_v1_" + "d" * 64,
        model="gpt-synthetic",
        reasoning_effort="medium",
        requested_batch_limit=1,
        acknowledged_physical_call_ceiling=5,
        maximum_physical_calls=5,
        maximum_code_calls=2,
    )


def _use() -> GitHubCodeContextUseReceiptV4:
    text = "source-free digest target"
    return GitHubCodeContextUseReceiptV4(
        code_tool_version="search_code_v2",
        mcp_session_id="mcp-synthetic",
        tool_call_ordinal=1,
        semantic_run_id="run-candidate",
        provider_attempt_number=1,
        code_request_digest="e" * 64,
        code_result_digest="f" * 64,
        code_excerpt_count=1,
        code_repository_count=1,
        code_excerpt_characters=len(text),
        code_needs=(
            {
                "need_ordinal": 1,
                "snapshot_kind": "pull_request_head_overlay",
                "pull_number": 94,
                "unmerged": True,
                "excerpt_count": 1,
                "truncated": False,
                "unavailable_reason": None,
            },
        ),
        code_excerpts=(
            {
                "provider_repository_id": 501,
                "repository_commit_sha": "c" * 40,
                "code_generation_id": "gix_v1_" + "d" * 64,
                "path": "src/retry.rs",
                "start_line": 10,
                "end_line": 20,
                "content_digest": hashlib.sha256(text.encode()).hexdigest(),
            },
        ),
    )


def _preflight() -> TrialThinkPreflightV3:
    return TrialThinkPreflightV3(
        tenant_id="tenant-synthetic",
        corpus_digest="a" * 64,
        import_receipt_digest="1" * 64,
        evidence_count=1,
        binding_count=2,
        pending_route_count=1,
        controls=TrialThinkControlsV1(assimilation_batch_size=2),
        batches=(
            TrialThinkBatchPlanV2(
                ordinal=1,
                route_event_ids=("route-1",),
                evidence_ids=(EvidenceId("evidence-pr-94"),),
                trigger_characters=100,
                trigger_utf8_bytes=100,
                mandatory_context_characters=200,
            ),
        ),
        maximum_physical_calls_per_batch=5,
        physical_call_ceiling=5,
        maximum_rendered_prompt_characters=4_000,
        estimated_input_token_ceiling=1_000,
        membership_digest="2" * 64,
        source_instance_id="github:synthetic",
        repository_ids=(501,),
        principal_compartments=("github.repository:501",),
        access_authority_digest="3" * 64,
    )


def _overlay() -> GitHubPullCodeOverlayV1:
    return GitHubPullCodeOverlayV1(
        tenant_id="tenant-synthetic",
        source_instance_id="github:synthetic",
        connector_installation_id="installation-synthetic",
        installation_generation=7,
        provider_repository_id=501,
        pull_number=94,
        provider_pull_request_id=94_000,
        evidence_ids=(EvidenceId("evidence-pr-94"),),
        base_commit_sha="4" * 40,
        base_generation_id="gix_v1_" + "5" * 64,
        head_commit_sha="c" * 40,
        head_generation_id="gix_v1_" + "d" * 64,
        relationship_digest="6" * 64,
        capture_digest="7" * 64,
        changed_paths=("src/retry.rs",),
    )


def test_comparison_plan_is_derived_from_frozen_preflight_and_overlay() -> None:
    plan = prepare_github_exact_pr_comparison_plan_v1(
        _preflight(),
        preflight_digest="b" * 64,
        overlay=_overlay(),
        overlay_digest="7" * 64,
        model="gpt-synthetic",
        reasoning_effort="medium",
        acknowledged_physical_call_ceiling=5,
    )

    assert plan == _plan()


def test_comparison_plan_rejects_overlay_outside_preflight_authority() -> None:
    with pytest.raises(ValueError, match="comparison plan"):
        prepare_github_exact_pr_comparison_plan_v1(
            _preflight(),
            preflight_digest="b" * 64,
            overlay=_overlay().model_copy(update={"provider_repository_id": 999}),
            overlay_digest="7" * 64,
            model="gpt-synthetic",
            reasoning_effort="medium",
            acknowledged_physical_call_ceiling=5,
        )


def test_exact_pr_pair_is_eligible_without_claiming_quality() -> None:
    result = verify_github_exact_pr_comparison_v1(
        _plan(),
        control=_arm("run-control", state_effects=2),
        candidate=_arm("run-candidate", state_effects=4),
        control_code_receipts=(),
        candidate_code_receipts=(_use(),),
    )

    assert result.identical_frozen_input_verified is True
    assert result.exact_pr_overlay_use_verified is True
    assert result.control_code_call_count == 0
    assert result.candidate_code_call_count == 1
    assert result.control_state_effect_count == 2
    assert result.candidate_state_effect_count == 4
    assert result.eligible_for_quality_adjudication is True
    assert result.quality_uplift_claimed is False
    assert result.authorizes_model_calls is False


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("corpus_digest", "9" * 64),
        ("preflight_digest", "8" * 64),
        ("model", "different-model"),
        ("reasoning_effort", "high"),
        ("requested_batch_limit", None),
        ("processed_batch_ids", ("different-batch",)),
        ("remaining_planned_batches", 1),
    ],
)
def test_exact_pr_pair_rejects_unequal_arms(field: str, value: object) -> None:
    candidate = _arm("run-candidate", state_effects=4).model_copy(update={field: value})

    with pytest.raises(ValueError, match="comparison"):
        verify_github_exact_pr_comparison_v1(
            _plan(),
            control=_arm("run-control", state_effects=2),
            candidate=candidate,
            control_code_receipts=(),
            candidate_code_receipts=(_use(),),
        )


@pytest.mark.parametrize(
    "update",
    [
        {"semantic_run_id": "run-other"},
        {
            "code_needs": (
                {
                    "need_ordinal": 1,
                    "snapshot_kind": "default_branch",
                    "pull_number": None,
                    "unmerged": False,
                    "excerpt_count": 1,
                    "truncated": False,
                    "unavailable_reason": None,
                },
            )
        },
        {
            "code_excerpts": (
                {
                    **_use().code_excerpts[0].model_dump(mode="python"),
                    "repository_commit_sha": "9" * 40,
                },
            )
        },
    ],
)
def test_exact_pr_pair_rejects_unbound_or_wrong_snapshot_use(update: dict[str, object]) -> None:
    receipt = GitHubCodeContextUseReceiptV4.model_validate(
        {**_use().model_dump(mode="python"), **update}, strict=True
    )

    with pytest.raises(ValueError, match="comparison"):
        verify_github_exact_pr_comparison_v1(
            _plan(),
            control=_arm("run-control", state_effects=2),
            candidate=_arm("run-candidate", state_effects=4),
            control_code_receipts=(),
            candidate_code_receipts=(receipt,),
        )


def test_exact_pr_pair_rejects_code_use_in_control() -> None:
    with pytest.raises(ValueError, match="control"):
        verify_github_exact_pr_comparison_v1(
            _plan(),
            control=_arm("run-control", state_effects=2),
            candidate=_arm("run-candidate", state_effects=4),
            control_code_receipts=(_use().model_copy(update={"semantic_run_id": "run-control"}),),
            candidate_code_receipts=(_use(),),
        )


def test_v4_projection_accepts_a_valid_no_match_use_receipt() -> None:
    receipt = GitHubCodeContextUseReceiptV4.model_validate(
        {
            **_use().model_dump(mode="python"),
            "code_excerpt_count": 0,
            "code_excerpt_characters": 0,
            "code_needs": (
                {
                    "need_ordinal": 1,
                    "snapshot_kind": "default_branch",
                    "pull_number": None,
                    "unmerged": False,
                    "excerpt_count": 0,
                    "truncated": False,
                    "unavailable_reason": "no_match",
                },
            ),
            "code_excerpts": (),
        },
        strict=True,
    )

    assert receipt.code_repository_count == 1
    assert receipt.code_excerpts == ()


def test_comparison_cli_prepares_and_verifies_immutable_artifacts(tmp_path: Path) -> None:
    preflight = tmp_path / "preflight.json"
    overlay = tmp_path / "overlay.json"
    preflight.write_text(_preflight().model_dump_json(), encoding="utf-8")
    overlay.write_text(_overlay().model_dump_json(), encoding="utf-8")
    preflight_digest = hashlib.sha256(preflight.read_bytes()).hexdigest()
    overlay_digest = hashlib.sha256(overlay.read_bytes()).hexdigest()
    plan = tmp_path / "plan.json"

    assert (
        verify_github_exact_pr_comparison.main(
            (
                "prepare",
                "--preflight",
                str(preflight),
                "--preflight-sha256",
                preflight_digest,
                "--overlay",
                str(overlay),
                "--overlay-sha256",
                overlay_digest,
                "--model",
                "gpt-synthetic",
                "--reasoning-effort",
                "medium",
                "--acknowledge-physical-call-ceiling",
                "5",
                "--output",
                str(plan),
            )
        )
        == 0
    )
    plan_digest = hashlib.sha256(plan.read_bytes()).hexdigest()
    control = tmp_path / "control.json"
    candidate = tmp_path / "candidate.json"
    control_arm = _arm("run-control", state_effects=2).model_copy(
        update={"preflight_digest": preflight_digest}
    )
    candidate_arm = _arm("run-candidate", state_effects=4).model_copy(
        update={"preflight_digest": preflight_digest}
    )
    control.write_text(control_arm.model_dump_json(), encoding="utf-8")
    candidate.write_text(candidate_arm.model_dump_json(), encoding="utf-8")
    control_journal = tmp_path / "control.jsonl"
    candidate_journal = tmp_path / "candidate.jsonl"
    control_journal.write_bytes(b"")
    candidate_journal.write_text(_use().model_dump_json() + "\n", encoding="utf-8")
    output = tmp_path / "eligibility.json"
    arguments = (
        "verify",
        "--plan",
        str(plan),
        "--plan-sha256",
        plan_digest,
        "--control-receipt",
        str(control),
        "--control-receipt-sha256",
        hashlib.sha256(control.read_bytes()).hexdigest(),
        "--candidate-receipt",
        str(candidate),
        "--candidate-receipt-sha256",
        hashlib.sha256(candidate.read_bytes()).hexdigest(),
        "--control-code-journal",
        str(control_journal),
        "--control-code-journal-sha256",
        hashlib.sha256(b"").hexdigest(),
        "--candidate-code-journal",
        str(candidate_journal),
        "--candidate-code-journal-sha256",
        hashlib.sha256(candidate_journal.read_bytes()).hexdigest(),
        "--output",
        str(output),
    )

    verify_github_exact_pr_comparison._verify(
        verify_github_exact_pr_comparison.build_parser().parse_args(arguments)
    )
    assert verify_github_exact_pr_comparison.main(arguments) == 0
    first = output.read_bytes()
    assert verify_github_exact_pr_comparison.main(arguments) == 0
    assert output.read_bytes() == first
    result = json.loads(first)
    assert result["eligible_for_quality_adjudication"] is True
    assert result["quality_uplift_claimed"] is False
    assert result["authorizes_model_calls"] is False

    candidate_journal.write_text("{}\n", encoding="utf-8")
    assert verify_github_exact_pr_comparison.main(arguments) == 78
