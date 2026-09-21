from __future__ import annotations

from fyralis.entity_resolution.api import AmbiguityStore, EntityResolutionAdjudicator
from fyralis.entity_resolution.payload import ambiguity_case_id_for
from fyralis.entity_resolution.types import (
    AmbiguityCase,
    AmbiguityDispatchPolicy,
    AmbiguityDispatchReport,
    AmbiguityReason,
    LLMEntityCandidateAuthority,
    LLMEntityResolutionCategory,
    LLMEntityResolutionOutput,
    RecordAmbiguityCaseRequest,
    ResolutionState,
    ValidatedLLMResolution,
)
from fyralis.foundation import Clock, PrincipalContext, SystemClock, TenantId


class AmbiguityResolutionService:
    """Persists ambiguity and dispatches isolated, nonauthoritative LLM calls."""

    def __init__(
        self,
        store: AmbiguityStore,
        adjudicator: EntityResolutionAdjudicator,
        policy: AmbiguityDispatchPolicy,
        *,
        clock: Clock | None = None,
    ) -> None:
        self._store = store
        self._adjudicator = adjudicator
        self._policy = policy
        self._clock = clock or SystemClock()

    def open_case(
        self,
        request: RecordAmbiguityCaseRequest,
        command_id: str,
    ) -> AmbiguityCase:
        expected = ambiguity_case_id_for(
            str(request.tenant_id),
            str(request.observation_id),
            str(request.candidate_set_id),
            str(request.shadow_receipt_id),
        )
        if request.model_request.ambiguity_case_id != expected:
            raise ValueError("model request names the wrong deterministic ambiguity case")
        return self._store.record_ambiguity_case(request, command_id)

    def dispatch_due(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        *,
        force: bool = False,
    ) -> AmbiguityDispatchReport:
        read_limit = max(
            self._policy.minimum_pending_count,
            self._policy.maximum_batch_size,
        )
        pending = self._store.pending_ambiguity_cases(
            tenant_id,
            principal,
            self._adjudicator.model_digest,
            read_limit,
        )
        now = self._clock.now()
        age_reached = bool(pending) and (
            now - pending[0].created_at
        ).total_seconds() >= self._policy.maximum_oldest_age_seconds
        threshold_reached = force or (
            len(pending) >= self._policy.minimum_pending_count or age_reached
        )
        if not threshold_reached:
            return AmbiguityDispatchReport(
                considered=len(pending),
                attempted=0,
                resolved=0,
                ambiguous=0,
                threshold_reached=False,
            )
        attempts = []
        for case in pending[: self._policy.maximum_batch_size]:
            attempt, created = self._store.begin_ambiguity_attempt(
                case,
                self._adjudicator.model_id,
                self._adjudicator.model_version,
                self._adjudicator.model_digest,
            )
            if not created:
                continue
            output: LLMEntityResolutionOutput | None = None
            error_message: str | None = None
            if case.has_hard_conflict:
                decision = _ambiguous(
                    LLMEntityResolutionCategory.CONFLICT,
                    "authoritative conflict vetoed model dispatch",
                )
            elif not case.candidate_search_complete:
                decision = _ambiguous(
                    LLMEntityResolutionCategory.AMBIGUOUS,
                    "incomplete candidate search vetoed model dispatch",
                )
            else:
                try:
                    output = self._adjudicator.adjudicate(case.model_request)
                    decision = validate_llm_resolution(case, output)
                except Exception as error:
                    error_message = type(error).__name__
                    decision = _ambiguous(
                        LLMEntityResolutionCategory.AMBIGUOUS,
                        "LLM call or output validation failed closed",
                    )
            attempts.append(
                self._store.complete_ambiguity_attempt(
                    tenant_id,
                    str(attempt.ambiguity_attempt_id),
                    output,
                    decision,
                    error_message,
                )
            )
        resolved = sum(
            item.validated_resolution is not None
            and item.validated_resolution.state == ResolutionState.RESOLVED
            for item in attempts
        )
        return AmbiguityDispatchReport(
            considered=len(pending),
            attempted=len(attempts),
            resolved=resolved,
            ambiguous=len(attempts) - resolved,
            threshold_reached=True,
            attempts=tuple(attempts),
        )


def validate_llm_resolution(
    case: AmbiguityCase,
    output: LLMEntityResolutionOutput,
) -> ValidatedLLMResolution:
    """Convert one model category to a two-state decision under deterministic invariants."""

    allowed_kinds = set(case.model_request.candidate_kinds)
    if not set(output.possible_kinds) <= allowed_kinds:
        return _ambiguous(
            LLMEntityResolutionCategory.AMBIGUOUS,
            "LLM proposed an Object kind outside the extracted mention kinds",
        )
    if case.has_hard_conflict:
        return _ambiguous(
            LLMEntityResolutionCategory.CONFLICT,
            "authoritative conflict vetoed the LLM output",
        )
    if not case.candidate_search_complete:
        return _ambiguous(
            LLMEntityResolutionCategory.AMBIGUOUS,
            "incomplete candidate search cannot authorize an LLM resolution",
        )
    if output.category == LLMEntityResolutionCategory.AMBIGUOUS:
        return _ambiguous(output.category, "LLM retained ambiguity")
    if output.category == LLMEntityResolutionCategory.CONFLICT:
        return _ambiguous(output.category, "LLM identified an identity conflict")
    if output.category == LLMEntityResolutionCategory.NEW_IDENTITY:
        if AmbiguityReason.NO_QUALIFIED_CANDIDATE not in case.reasons:
            return _ambiguous(
                LLMEntityResolutionCategory.AMBIGUOUS,
                "new identity requires a deterministic no-qualified-candidate basis",
            )
        if len(output.possible_kinds) != 1:
            return _ambiguous(
                LLMEntityResolutionCategory.AMBIGUOUS,
                "new identity requires one stable Object kind",
            )
        return ValidatedLLMResolution(
            state=ResolutionState.RESOLVED,
            category=output.category,
            resolved_kind=output.possible_kinds[0],
            reason="deterministic gate accepted a new provisional identity",
        )
    selected = next(
        (
            item
            for item in case.candidate_references
            if item.local_candidate_id == output.selected_local_candidate_id
        ),
        None,
    )
    if selected is None or selected.object_kind not in output.possible_kinds:
        return _ambiguous(
            LLMEntityResolutionCategory.AMBIGUOUS,
            "LLM selection is absent from the frozen local candidates or kind set",
        )
    if (
        output.category == LLMEntityResolutionCategory.EXISTING_OBJECT
        and selected.authority != LLMEntityCandidateAuthority.CANONICAL_OBJECT
    ):
        return _ambiguous(
            LLMEntityResolutionCategory.AMBIGUOUS,
            "existing-Object output selected a provisional candidate",
        )
    if (
        output.category == LLMEntityResolutionCategory.SAME_PROVISIONAL
        and selected.authority != LLMEntityCandidateAuthority.PROVISIONAL_IDENTITY
    ):
        return _ambiguous(
            LLMEntityResolutionCategory.AMBIGUOUS,
            "same-provisional output selected a canonical candidate",
        )
    return ValidatedLLMResolution(
        state=ResolutionState.RESOLVED,
        category=output.category,
        selected_object_id=selected.object_id,
        selected_provisional_identity_id=selected.provisional_identity_id,
        resolved_kind=selected.object_kind,
        reason="deterministic gate accepted one frozen local candidate",
    )


def _ambiguous(
    category: LLMEntityResolutionCategory,
    reason: str,
) -> ValidatedLLMResolution:
    return ValidatedLLMResolution(
        state=ResolutionState.AMBIGUOUS,
        category=category,
        reason=reason,
    )
