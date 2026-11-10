"""Provider-free eligibility gate for one paired exact-PR Think comparison."""

from __future__ import annotations

import hashlib
import json
from typing import Annotated, Literal

from pydantic import Field, model_validator

from fyralis.app.github_pull_overlay import GitHubPullCodeOverlayV1
from fyralis.app.source_trial import TrialLiveThinkReceiptV2, TrialThinkPreflightV3
from fyralis.foundation import Contract, TenantId

PositiveInteger = Annotated[int, Field(ge=1)]
NonNegativeInteger = Annotated[int, Field(ge=0)]
Sha256Hex = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
CommitSha = Annotated[str, Field(pattern=r"^[a-f0-9]{40}$")]
GenerationId = Annotated[str, Field(pattern=r"^gix_v1_[a-f0-9]{64}$")]
NonEmpty = Annotated[str, Field(min_length=1)]


class GitHubExactPrComparisonPlanV1(Contract):
    schema_version: Literal["github-exact-pr-comparison-plan-v1"] = (
        "github-exact-pr-comparison-plan-v1"
    )
    tenant_id: TenantId
    corpus_digest: Sha256Hex
    preflight_digest: Sha256Hex
    overlay_digest: Sha256Hex
    provider_repository_id: PositiveInteger
    pull_number: PositiveInteger
    head_commit_sha: CommitSha
    head_generation_id: GenerationId
    model: NonEmpty
    reasoning_effort: NonEmpty
    requested_batch_limit: Literal[1] = 1
    acknowledged_physical_call_ceiling: Annotated[int, Field(ge=1, le=10)]
    maximum_physical_calls: Annotated[int, Field(ge=1, le=10)]
    maximum_code_calls: Annotated[int, Field(ge=1, le=2)] = 2

    @model_validator(mode="after")
    def call_budget_is_acknowledged(self) -> GitHubExactPrComparisonPlanV1:
        if self.acknowledged_physical_call_ceiling < self.maximum_physical_calls:
            raise ValueError("comparison call acknowledgment is below its maximum")
        return self


class GitHubCodeNeedUseV4(Contract):
    need_ordinal: PositiveInteger
    snapshot_kind: Literal["default_branch", "pull_request_head_overlay"]
    pull_number: PositiveInteger | None
    unmerged: bool
    excerpt_count: NonNegativeInteger
    truncated: bool
    unavailable_reason: Literal["no_match", "budget_exhausted"] | None

    @model_validator(mode="after")
    def snapshot_and_availability_are_coherent(self) -> GitHubCodeNeedUseV4:
        overlay = self.snapshot_kind == "pull_request_head_overlay"
        if overlay != self.unmerged or overlay != (self.pull_number is not None):
            raise ValueError("code-use need snapshot is incoherent")
        if self.excerpt_count and self.unavailable_reason is not None:
            raise ValueError("matched code-use need cannot be unavailable")
        if not self.excerpt_count and self.unavailable_reason is None:
            raise ValueError("empty code-use need requires an unavailable reason")
        return self


class GitHubCodeExcerptUseV4(Contract):
    provider_repository_id: PositiveInteger
    repository_commit_sha: CommitSha
    code_generation_id: GenerationId
    path: Annotated[str, Field(min_length=1, max_length=4_096)]
    start_line: PositiveInteger
    end_line: PositiveInteger
    content_digest: Sha256Hex

    @model_validator(mode="after")
    def line_range_is_ordered(self) -> GitHubCodeExcerptUseV4:
        if self.end_line < self.start_line:
            raise ValueError("code-use excerpt line range is invalid")
        return self


class GitHubCodeContextUseReceiptV4(Contract):
    schema_version: Literal["github-code-context-use-v4"] = "github-code-context-use-v4"
    code_tool_version: Literal["search_code_v2"]
    mcp_session_id: NonEmpty
    tool_call_ordinal: PositiveInteger
    semantic_run_id: NonEmpty
    provider_attempt_number: PositiveInteger
    code_request_digest: Sha256Hex
    code_result_digest: Sha256Hex
    code_excerpt_count: NonNegativeInteger
    code_repository_count: PositiveInteger
    code_excerpt_characters: NonNegativeInteger
    code_needs: Annotated[tuple[GitHubCodeNeedUseV4, ...], Field(min_length=1, max_length=4)]
    code_excerpts: tuple[GitHubCodeExcerptUseV4, ...]

    @model_validator(mode="after")
    def accounting_is_coherent(self) -> GitHubCodeContextUseReceiptV4:
        if tuple(item.need_ordinal for item in self.code_needs) != tuple(
            range(1, len(self.code_needs) + 1)
        ):
            raise ValueError("code-use need ordinals must be contiguous")
        if self.code_excerpt_count != len(self.code_excerpts):
            raise ValueError("code-use excerpt count does not balance")
        if bool(self.code_excerpts) != bool(self.code_excerpt_characters):
            raise ValueError("code-use excerpt character accounting is incoherent")
        repositories = {item.provider_repository_id for item in self.code_excerpts}
        if repositories and self.code_repository_count != len(repositories):
            raise ValueError("code-use Repository count does not balance")
        return self


class GitHubExactPrComparisonEligibilityV1(Contract):
    schema_version: Literal["github-exact-pr-comparison-eligibility-v1"] = (
        "github-exact-pr-comparison-eligibility-v1"
    )
    plan_digest: Sha256Hex
    control_receipt_digest: Sha256Hex
    candidate_receipt_digest: Sha256Hex
    candidate_code_receipts_digest: Sha256Hex
    identical_frozen_input_verified: Literal[True]
    exact_pr_overlay_use_verified: Literal[True]
    control_code_call_count: Literal[0]
    candidate_code_call_count: Annotated[int, Field(ge=1, le=2)]
    control_physical_calls: NonNegativeInteger
    candidate_physical_calls: NonNegativeInteger
    control_state_effect_count: NonNegativeInteger
    candidate_state_effect_count: NonNegativeInteger
    eligible_for_quality_adjudication: Literal[True]
    quality_uplift_claimed: Literal[False] = False
    authorizes_model_calls: Literal[False] = False
    comparison_digest: Sha256Hex


def prepare_github_exact_pr_comparison_plan_v1(
    preflight: TrialThinkPreflightV3,
    *,
    preflight_digest: str,
    overlay: GitHubPullCodeOverlayV1,
    overlay_digest: str,
    model: str,
    reasoning_effort: str,
    acknowledged_physical_call_ceiling: int,
) -> GitHubExactPrComparisonPlanV1:
    """Freeze a one-batch pair from trusted preflight and exact overlay artifacts."""

    preflight = TrialThinkPreflightV3.model_validate(
        preflight.model_dump(mode="python"), strict=True
    )
    overlay = GitHubPullCodeOverlayV1.model_validate(overlay.model_dump(mode="python"), strict=True)
    planned_evidence = {
        evidence_id for batch in preflight.batches for evidence_id in batch.evidence_ids
    }
    if (
        overlay.tenant_id != preflight.tenant_id
        or str(overlay.source_instance_id) != preflight.source_instance_id
        or overlay.provider_repository_id not in preflight.repository_ids
        or not set(overlay.evidence_ids).issubset(planned_evidence)
    ):
        raise ValueError("comparison plan overlay is outside the frozen preflight authority")
    return GitHubExactPrComparisonPlanV1(
        tenant_id=preflight.tenant_id,
        corpus_digest=preflight.corpus_digest,
        preflight_digest=preflight_digest,
        overlay_digest=overlay_digest,
        provider_repository_id=overlay.provider_repository_id,
        pull_number=overlay.pull_number,
        head_commit_sha=overlay.head_commit_sha,
        head_generation_id=overlay.head_generation_id,
        model=model,
        reasoning_effort=reasoning_effort,
        requested_batch_limit=1,
        acknowledged_physical_call_ceiling=acknowledged_physical_call_ceiling,
        maximum_physical_calls=preflight.maximum_physical_calls_per_batch,
        maximum_code_calls=2,
    )


def verify_github_exact_pr_comparison_v1(
    plan: GitHubExactPrComparisonPlanV1,
    *,
    control: TrialLiveThinkReceiptV2,
    candidate: TrialLiveThinkReceiptV2,
    control_code_receipts: tuple[GitHubCodeContextUseReceiptV4, ...],
    candidate_code_receipts: tuple[GitHubCodeContextUseReceiptV4, ...],
) -> GitHubExactPrComparisonEligibilityV1:
    """Verify pair fairness and exact PR use without judging semantic quality."""

    plan = GitHubExactPrComparisonPlanV1.model_validate(plan.model_dump(mode="python"), strict=True)
    control = TrialLiveThinkReceiptV2.model_validate(control.model_dump(mode="python"), strict=True)
    candidate = TrialLiveThinkReceiptV2.model_validate(
        candidate.model_dump(mode="python"), strict=True
    )
    control_code_receipts = tuple(
        GitHubCodeContextUseReceiptV4.model_validate(item.model_dump(mode="python"), strict=True)
        for item in control_code_receipts
    )
    candidate_code_receipts = tuple(
        GitHubCodeContextUseReceiptV4.model_validate(item.model_dump(mode="python"), strict=True)
        for item in candidate_code_receipts
    )
    if control_code_receipts:
        raise ValueError("comparison control must not use code Search")

    expected = (
        plan.tenant_id,
        plan.corpus_digest,
        plan.preflight_digest,
        plan.requested_batch_limit,
        plan.acknowledged_physical_call_ceiling,
        plan.maximum_physical_calls,
        plan.model,
        plan.reasoning_effort,
    )
    arm_values = tuple(
        (
            arm.tenant_id,
            arm.corpus_digest,
            arm.preflight_digest,
            arm.requested_batch_limit,
            arm.acknowledged_physical_call_ceiling,
            arm.maximum_physical_calls,
            arm.model,
            arm.reasoning_effort,
        )
        for arm in (control, candidate)
    )
    if any(value != expected for value in arm_values):
        raise ValueError("comparison arms do not match the frozen plan")
    if control.processed_batch_ids != candidate.processed_batch_ids:
        raise ValueError("comparison arms processed different batches")
    if control.remaining_planned_batches != candidate.remaining_planned_batches:
        raise ValueError("comparison arms report different remaining frozen work")
    for arm in (control, candidate):
        if (
            arm.attempted_batches != 1
            or arm.completed_batches != 1
            or arm.retryable_batches
            or arm.failed_batches
            or len(arm.processed_batch_ids) != 1
            or not arm.calls
            or any(not call.succeeded for call in arm.calls)
        ):
            raise ValueError("comparison arm did not complete one clean batch")

    if not 1 <= len(candidate_code_receipts) <= plan.maximum_code_calls:
        raise ValueError("comparison candidate code-call count is outside the frozen budget")
    candidate_run_ids = {item.semantic_run_id for item in candidate.calls}
    identities: set[tuple[str, int, int]] = set()
    for receipt in candidate_code_receipts:
        identity = (
            receipt.semantic_run_id,
            receipt.provider_attempt_number,
            receipt.tool_call_ordinal,
        )
        if identity in identities or receipt.semantic_run_id not in candidate_run_ids:
            raise ValueError("comparison candidate code use is not bound to its Think call")
        identities.add(identity)
        if any(
            need.snapshot_kind != "pull_request_head_overlay"
            or need.pull_number != plan.pull_number
            or not need.unmerged
            or need.excerpt_count < 1
            or need.unavailable_reason is not None
            for need in receipt.code_needs
        ):
            raise ValueError("comparison candidate did not use the exact PR overlay")
        if not receipt.code_excerpts or any(
            excerpt.provider_repository_id != plan.provider_repository_id
            or excerpt.repository_commit_sha != plan.head_commit_sha
            or excerpt.code_generation_id != plan.head_generation_id
            for excerpt in receipt.code_excerpts
        ):
            raise ValueError("comparison candidate excerpts do not match the exact PR head")

    body = {
        "plan_digest": _digest(plan.model_dump(mode="json")),
        "control_receipt_digest": _digest(control.model_dump(mode="json")),
        "candidate_receipt_digest": _digest(candidate.model_dump(mode="json")),
        "candidate_code_receipts_digest": _digest(
            [item.model_dump(mode="json") for item in candidate_code_receipts]
        ),
        "identical_frozen_input_verified": True,
        "exact_pr_overlay_use_verified": True,
        "control_code_call_count": 0,
        "candidate_code_call_count": len(candidate_code_receipts),
        "control_physical_calls": control.physical_calls,
        "candidate_physical_calls": candidate.physical_calls,
        "control_state_effect_count": control.state_effect_count,
        "candidate_state_effect_count": candidate.state_effect_count,
        "eligible_for_quality_adjudication": True,
        "quality_uplift_claimed": False,
        "authorizes_model_calls": False,
    }
    return GitHubExactPrComparisonEligibilityV1.model_validate(
        {**body, "comparison_digest": _digest(body)},
        strict=True,
    )


def _digest(value: object) -> str:
    return hashlib.sha256(
        json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        ).encode()
    ).hexdigest()
