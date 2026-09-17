from __future__ import annotations

from datetime import UTC, datetime, timedelta

from fyralis.entity_resolution import (
    AmbiguityAttempt,
    AmbiguityAttemptId,
    AmbiguityAttemptStatus,
    AmbiguityCandidateReference,
    AmbiguityCase,
    AmbiguityCaseId,
    AmbiguityDispatchPolicy,
    AmbiguityReason,
    AmbiguityResolutionService,
    CandidateSetId,
    ContextualShadowReceiptId,
    LLMEntityCandidate,
    LLMEntityCandidateAuthority,
    LLMEntityResolutionCategory,
    LLMEntityResolutionOutput,
    LLMEntityResolutionRequest,
    MentionObservationId,
    ProvisionalIdentityId,
    ResolutionState,
    ambiguity_attempt_id_for,
    validate_llm_resolution,
)
from fyralis.foundation import (
    EvidenceId,
    FrozenClock,
    ObjectId,
    PrincipalContext,
    PrincipalId,
    TenantId,
)
from fyralis.objects import ObjectKind

_NOW = datetime(2026, 9, 17, 12, 0, tzinfo=UTC)
_TENANT = TenantId("tenant-a")
_PRINCIPAL = PrincipalContext(
    tenant_id=_TENANT,
    principal_id=PrincipalId("principal-a"),
    compartments=frozenset({"engineering"}),
    policy_version=1,
)


def _candidate(
    local_id: str,
    authority: LLMEntityCandidateAuthority,
) -> tuple[LLMEntityCandidate, AmbiguityCandidateReference]:
    candidate = LLMEntityCandidate(
        local_candidate_id=local_id,
        authority=authority,
        object_kind=ObjectKind.PROJECT,
        display_name="Fyralis",
        evidence_reasons=("name similarity",),
    )
    reference = AmbiguityCandidateReference(
        local_candidate_id=local_id,
        authority=authority,
        object_kind=ObjectKind.PROJECT,
        object_id=(
            ObjectId("object-fyralis")
            if authority == LLMEntityCandidateAuthority.CANONICAL_OBJECT
            else None
        ),
        provisional_identity_id=(
            ProvisionalIdentityId("provisional-fyralis")
            if authority == LLMEntityCandidateAuthority.PROVISIONAL_IDENTITY
            else None
        ),
    )
    return candidate, reference


def _case(
    *,
    case_id: str = "ambiguity-a",
    created_at: datetime = _NOW,
    reasons: tuple[AmbiguityReason, ...] = (AmbiguityReason.CANDIDATE_TIE,),
    authority: LLMEntityCandidateAuthority = LLMEntityCandidateAuthority.CANONICAL_OBJECT,
    candidate_search_complete: bool = True,
    has_hard_conflict: bool = False,
) -> AmbiguityCase:
    candidate, reference = _candidate("candidate-a", authority)
    return AmbiguityCase(
        ambiguity_case_id=AmbiguityCaseId(case_id),
        tenant_id=_TENANT,
        evidence_id=EvidenceId(f"evidence-{case_id}"),
        observation_id=MentionObservationId(f"observation-{case_id}"),
        candidate_set_id=CandidateSetId(f"candidate-set-{case_id}"),
        candidate_set_digest="a" * 64,
        shadow_receipt_id=ContextualShadowReceiptId(f"shadow-{case_id}"),
        context_digest="b" * 64,
        reasons=reasons,
        candidate_search_complete=candidate_search_complete,
        has_hard_conflict=has_hard_conflict,
        candidate_references=(reference,),
        model_request=LLMEntityResolutionRequest(
            ambiguity_case_id=AmbiguityCaseId(case_id),
            mention_text="Fyralis",
            local_context="The Fyralis project is tracked in Jira.",
            candidate_kinds=(ObjectKind.PROJECT,),
            candidates=(candidate,),
        ),
        command_id=f"command-{case_id}",
        request_digest="c" * 64,
        principal_id=_PRINCIPAL.principal_id,
        principal_compartments=_PRINCIPAL.compartments,
        access_policy_version=_PRINCIPAL.policy_version,
        created_at=created_at,
    )


def _output(
    category: LLMEntityResolutionCategory,
    *,
    selected: str | None = None,
) -> LLMEntityResolutionOutput:
    return LLMEntityResolutionOutput(
        category=category,
        selected_local_candidate_id=selected,
        possible_kinds=(ObjectKind.PROJECT,),
        rationale="The local evidence supports this category.",
    )


def test_deterministic_gate_accepts_only_matching_frozen_targets() -> None:
    canonical = validate_llm_resolution(
        _case(),
        _output(LLMEntityResolutionCategory.EXISTING_OBJECT, selected="candidate-a"),
    )
    assert canonical.state == ResolutionState.RESOLVED
    assert canonical.selected_object_id == ObjectId("object-fyralis")

    wrong_authority = validate_llm_resolution(
        _case(authority=LLMEntityCandidateAuthority.PROVISIONAL_IDENTITY),
        _output(LLMEntityResolutionCategory.EXISTING_OBJECT, selected="candidate-a"),
    )
    assert wrong_authority.state == ResolutionState.AMBIGUOUS


def test_deterministic_gate_accepts_new_identity_only_from_complete_negative_search() -> None:
    accepted = validate_llm_resolution(
        _case(reasons=(AmbiguityReason.NO_QUALIFIED_CANDIDATE,)),
        _output(LLMEntityResolutionCategory.NEW_IDENTITY),
    )
    assert accepted.state == ResolutionState.RESOLVED
    assert accepted.resolved_kind == ObjectKind.PROJECT

    incomplete = validate_llm_resolution(
        _case(
            reasons=(AmbiguityReason.NO_QUALIFIED_CANDIDATE,),
            candidate_search_complete=False,
        ),
        _output(LLMEntityResolutionCategory.NEW_IDENTITY),
    )
    assert incomplete.state == ResolutionState.AMBIGUOUS

    conflict = validate_llm_resolution(
        _case(
            reasons=(AmbiguityReason.HARD_CONFLICT,),
            has_hard_conflict=True,
        ),
        _output(LLMEntityResolutionCategory.EXISTING_OBJECT, selected="candidate-a"),
    )
    assert conflict.state == ResolutionState.AMBIGUOUS


class _Adjudicator:
    model_id = "test-model"
    model_version = "1"
    model_digest = "d" * 64

    def __init__(self) -> None:
        self.requests: list[LLMEntityResolutionRequest] = []

    def adjudicate(
        self,
        request: LLMEntityResolutionRequest,
    ) -> LLMEntityResolutionOutput:
        self.requests.append(request)
        return _output(
            LLMEntityResolutionCategory.EXISTING_OBJECT,
            selected="candidate-a",
        )


class _Store:
    def __init__(self, cases: tuple[AmbiguityCase, ...]) -> None:
        self.cases = cases
        self.attempted: set[tuple[str, str]] = set()

    def pending_ambiguity_cases(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        model_digest: str,
        limit: int,
    ) -> tuple[AmbiguityCase, ...]:
        assert tenant_id == principal.tenant_id
        return tuple(
            case
            for case in self.cases
            if (str(case.ambiguity_case_id), model_digest) not in self.attempted
        )[:limit]

    def begin_ambiguity_attempt(
        self,
        ambiguity_case: AmbiguityCase,
        model_id: str,
        model_version: str,
        model_digest: str,
    ) -> tuple[AmbiguityAttempt, bool]:
        key = (str(ambiguity_case.ambiguity_case_id), model_digest)
        attempt = AmbiguityAttempt(
            ambiguity_attempt_id=AmbiguityAttemptId(
                ambiguity_attempt_id_for(
                    str(ambiguity_case.tenant_id),
                    ambiguity_case.ambiguity_case_id,
                    ambiguity_case.context_digest,
                    model_digest,
                )
            ),
            tenant_id=ambiguity_case.tenant_id,
            ambiguity_case_id=ambiguity_case.ambiguity_case_id,
            context_digest=ambiguity_case.context_digest,
            model_id=model_id,
            model_version=model_version,
            model_digest=model_digest,
            status=AmbiguityAttemptStatus.RUNNING,
            started_at=_NOW,
        )
        if key in self.attempted:
            return attempt, False
        self.attempted.add(key)
        return attempt, True

    def complete_ambiguity_attempt(
        self,
        tenant_id: TenantId,
        ambiguity_attempt_id: str,
        output: LLMEntityResolutionOutput | None,
        validated_resolution: object,
        error_message: str | None,
    ) -> AmbiguityAttempt:
        from fyralis.entity_resolution import ValidatedLLMResolution

        assert isinstance(validated_resolution, ValidatedLLMResolution)
        case = next(
            item
            for item in self.cases
            if ambiguity_attempt_id_for(
                str(item.tenant_id),
                item.ambiguity_case_id,
                item.context_digest,
                "d" * 64,
            )
            == ambiguity_attempt_id
        )
        return AmbiguityAttempt(
            ambiguity_attempt_id=AmbiguityAttemptId(ambiguity_attempt_id),
            tenant_id=tenant_id,
            ambiguity_case_id=case.ambiguity_case_id,
            context_digest=case.context_digest,
            model_id="test-model",
            model_version="1",
            model_digest="d" * 64,
            status=AmbiguityAttemptStatus.COMPLETE,
            output=output,
            validated_resolution=validated_resolution,
            error_message=error_message,
            started_at=_NOW,
            completed_at=_NOW,
        )


def test_batch_threshold_schedules_isolated_calls_and_does_not_repeat_context() -> None:
    store = _Store((_case(case_id="a"), _case(case_id="b")))
    adjudicator = _Adjudicator()
    service = AmbiguityResolutionService(
        store,  # type: ignore[arg-type]
        adjudicator,
        AmbiguityDispatchPolicy(
            policy_id="bounded-ambiguity",
            policy_version="1",
            minimum_pending_count=2,
            maximum_oldest_age_seconds=300,
            maximum_batch_size=10,
        ),
        clock=FrozenClock(_NOW),
    )

    report = service.dispatch_due(_TENANT, _PRINCIPAL)

    assert report.attempted == 2
    assert report.resolved == 2
    assert len(adjudicator.requests) == 2
    assert all(len(request.candidates) == 1 for request in adjudicator.requests)
    assert service.dispatch_due(_TENANT, _PRINCIPAL).attempted == 0


def test_oldest_age_threshold_dispatches_a_single_isolated_case() -> None:
    store = _Store((_case(created_at=_NOW - timedelta(minutes=6)),))
    adjudicator = _Adjudicator()
    service = AmbiguityResolutionService(
        store,  # type: ignore[arg-type]
        adjudicator,
        AmbiguityDispatchPolicy(
            policy_id="bounded-ambiguity",
            policy_version="1",
            minimum_pending_count=5,
            maximum_oldest_age_seconds=300,
            maximum_batch_size=10,
        ),
        clock=FrozenClock(_NOW),
    )

    report = service.dispatch_due(_TENANT, _PRINCIPAL)

    assert report.threshold_reached is True
    assert report.attempted == 1
    assert len(adjudicator.requests) == 1


def test_authoritative_conflict_is_receipted_without_spending_an_llm_call() -> None:
    store = _Store(
        (
            _case(
                reasons=(AmbiguityReason.HARD_CONFLICT,),
                has_hard_conflict=True,
            ),
        )
    )
    adjudicator = _Adjudicator()
    service = AmbiguityResolutionService(
        store,  # type: ignore[arg-type]
        adjudicator,
        AmbiguityDispatchPolicy(
            policy_id="bounded-ambiguity",
            policy_version="1",
            minimum_pending_count=1,
            maximum_oldest_age_seconds=300,
            maximum_batch_size=10,
        ),
        clock=FrozenClock(_NOW),
    )

    report = service.dispatch_due(_TENANT, _PRINCIPAL)

    assert report.attempted == 1
    assert report.ambiguous == 1
    assert adjudicator.requests == []
