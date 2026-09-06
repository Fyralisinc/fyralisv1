from __future__ import annotations

import hashlib
import json
from typing import Protocol

from fyralis.entity_resolution.api import (
    CandidateSetReader,
    ExtractionReader,
    ReviewStore,
)
from fyralis.entity_resolution.errors import (
    EvidenceNotAccessible,
    ReviewCommandConflict,
    ReviewSelectionConflict,
)
from fyralis.entity_resolution.payload import (
    open_review_case_request_digest,
    review_decision_request_digest,
)
from fyralis.entity_resolution.types import (
    CandidateSet,
    DecideReviewCaseRequest,
    MentionObservation,
    OpenReviewCaseRequest,
    RecordReviewCaseRequest,
    RecordReviewEffectRequest,
    ReviewCase,
    ReviewDecision,
    ReviewDecisionId,
    ReviewDecisionOutcome,
    ReviewDisposition,
    ReviewEffect,
    ReviewEffectKind,
    ReviewEffectRecoveryReport,
    ReviewObjectSearchHit,
    ReviewObjectSearchResult,
    SearchReviewObjectsRequest,
)
from fyralis.foundation import PrincipalContext, TenantId
from fyralis.objects import (
    BindEvidenceRequest,
    BindingConflict,
    BindingExplanationInput,
    EvidenceObjectBinder,
    ObjectAliasStatus,
    ObjectCommandResult,
    ObjectIdentitySnapshotReader,
    ObjectReader,
    ObjectWriter,
    SetAliasStatusRequest,
    normalize_alias,
)


class _ReviewBackend(CandidateSetReader, ExtractionReader, ReviewStore, Protocol):
    pass


class _ReviewObjectRegistry(
    EvidenceObjectBinder,
    ObjectIdentitySnapshotReader,
    ObjectReader,
    ObjectWriter,
    Protocol,
):
    pass


class ReviewService:
    """Persists review intent before invoking idempotent public Object commands."""

    def __init__(
        self,
        store: _ReviewBackend,
        object_registry: _ReviewObjectRegistry,
        *,
        resolver_version: str = "reviewed-binding-v1",
        search_scan_limit: int = 512,
    ) -> None:
        if not resolver_version.strip():
            raise ValueError("resolver_version cannot be blank")
        if not 1 <= search_scan_limit <= 10_000:
            raise ValueError("search_scan_limit must be between 1 and 10000")
        self._store = store
        self._objects = object_registry
        self._resolver_version = resolver_version
        self._search_scan_limit = search_scan_limit
        self._configuration_digest = _digest(
            {
                "resolver_version": resolver_version,
                "selection": "reviewed-object-with-exact-predecessor-v1",
            }
        )

    def open_case(self, request: OpenReviewCaseRequest, command_id: str) -> ReviewCase:
        open_digest = open_review_case_request_digest(request)
        replay = self._store.review_case_for_command(
            request.tenant_id,
            command_id,
            request.principal,
        )
        if replay is not None:
            if replay.open_request_digest != open_digest:
                raise ReviewCommandConflict("review-case command replay changed its request")
            return replay
        candidate_set = self._store.get_candidate_set(
            request.tenant_id,
            request.candidate_set_id,
            request.principal,
        )
        if candidate_set is None:
            raise EvidenceNotAccessible("candidate set is absent or its Evidence is not visible")
        observation = self._store.get_observation(
            request.tenant_id,
            str(candidate_set.observation_id),
            request.principal,
        )
        if observation is None:
            raise EvidenceNotAccessible("candidate mention observation is not visible")
        current = self._objects.current_binding_for_mention(
            request.tenant_id,
            candidate_set.evidence_id,
            observation.mention,
            request.principal,
        )
        return self._store.record_review_case(
            RecordReviewCaseRequest(
                tenant_id=request.tenant_id,
                candidate_set_id=request.candidate_set_id,
                open_request_digest=open_digest,
                expected_current_binding_id=(None if current is None else current.binding_id),
                principal=request.principal,
            ),
            command_id,
        )

    def decide(
        self,
        request: DecideReviewCaseRequest,
        command_id: str,
    ) -> ReviewDecisionOutcome:
        request_digest = review_decision_request_digest(request)
        replay = self._store.review_decision_for_command(
            request.tenant_id,
            command_id,
            request.principal,
        )
        if replay is not None:
            if replay.request_digest != request_digest:
                raise ReviewCommandConflict("review decision replay changed its request")
            return ReviewDecisionOutcome(
                decision=replay,
                effect=self._complete_effect(replay, request.principal),
            )
        review_case, candidate_set, observation = self._review_context(request)
        selected = request.selected_object_id
        if selected is not None:
            selected_object = self._objects.get(
                request.tenant_id,
                selected,
                request.principal,
            )
            if selected_object is None:
                raise ReviewSelectionConflict("selected Object does not exist in this tenant")
            if selected_object.kind not in observation.candidate_kinds:
                raise ReviewSelectionConflict(
                    "selected Object kind is outside the mention observation"
                )
        if request.disposition == ReviewDisposition.SELECT_CANDIDATE:
            candidate = next(
                (
                    item
                    for item in candidate_set.candidates
                    if item.object_id == request.selected_object_id
                ),
                None,
            )
            if candidate is None:
                raise ReviewSelectionConflict("selected Object is not in the candidate set")
            if candidate.hard_conflicts:
                raise ReviewSelectionConflict("selected candidate has an unresolved hard conflict")
        decision = self._store.record_review_decision(request, command_id)
        if decision.review_case_id != review_case.review_case_id:
            raise ReviewCommandConflict("review decision belongs to another review case")
        return ReviewDecisionOutcome(
            decision=decision,
            effect=self._complete_effect(decision, request.principal),
        )

    def search(self, request: SearchReviewObjectsRequest) -> ReviewObjectSearchResult:
        review_case = self._store.get_review_case(
            request.tenant_id,
            request.review_case_id,
            request.principal,
        )
        if review_case is None:
            raise EvidenceNotAccessible("review case is absent or its Evidence is not visible")
        observation = self._store.get_observation(
            request.tenant_id,
            str(review_case.observation_id),
            request.principal,
        )
        if observation is None:
            raise EvidenceNotAccessible("review mention observation is not visible")
        snapshot = self._objects.identity_snapshot(
            request.tenant_id,
            request.query,
            None,
            observation.candidate_kinds,
            self._search_scan_limit,
            request.principal,
        )
        query = normalize_alias(request.query)
        representative_items = {
            str(item.object_id): item
            for item in snapshot.objects
            if item.object_id == item.representative_object_id
        }
        by_representative: dict[str, tuple[int, ReviewObjectSearchHit]] = {}
        for item in snapshot.objects:
            values = (item.canonical_name, *(alias.value for alias in item.aliases))
            normalized_values = tuple(normalize_alias(value) for value in values)
            matching = tuple(value for value in normalized_values if query in value)
            if not matching:
                continue
            representative_id = str(item.representative_object_id)
            representative = representative_items.get(representative_id, item)
            score = 0 if query in normalized_values else 1
            if score and any(value.startswith(query) for value in normalized_values):
                score = 1
            elif score:
                score = 2
            hit = ReviewObjectSearchHit(
                object_id=representative.object_id,
                object_kind=representative.kind,
                canonical_name=representative.canonical_name,
                aliases=tuple(alias.value for alias in representative.aliases),
                exact_match=score == 0,
            )
            previous = by_representative.get(representative_id)
            if previous is None or score < previous[0]:
                by_representative[representative_id] = (score, hit)
        ordered = tuple(
            item[1]
            for item in sorted(
                by_representative.values(),
                key=lambda pair: (
                    pair[0],
                    pair[1].object_kind.value,
                    str(pair[1].object_id),
                ),
            )[: request.limit]
        )
        return ReviewObjectSearchResult(
            review_case_id=request.review_case_id,
            query=request.query,
            object_registry_version=snapshot.object_registry_version,
            truncated=(snapshot.object_scan_truncated or len(by_representative) > request.limit),
            hits=ordered,
        )

    def recover_pending_effects(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        *,
        limit: int = 25,
    ) -> ReviewEffectRecoveryReport:
        """Replay visible effectless decisions without overruling stale binding review."""

        completed: list[ReviewDecisionId] = []
        stale: list[ReviewDecisionId] = []
        for decision in self._store.pending_review_decisions(
            tenant_id,
            principal,
            limit,
        ):
            try:
                self._complete_effect(decision, principal)
            except BindingConflict:
                if decision.disposition not in {
                    ReviewDisposition.SELECT_CANDIDATE,
                    ReviewDisposition.SELECT_EXISTING_OBJECT,
                }:
                    raise
                self._store.record_review_effect(
                    RecordReviewEffectRequest(
                        tenant_id=decision.tenant_id,
                        review_decision_id=decision.review_decision_id,
                        effect_kind=ReviewEffectKind.STALE_PREDECESSOR,
                        principal=principal,
                    )
                )
                stale.append(decision.review_decision_id)
            else:
                completed.append(decision.review_decision_id)
        return ReviewEffectRecoveryReport(
            tenant_id=tenant_id,
            completed_decision_ids=tuple(completed),
            stale_decision_ids=tuple(stale),
        )

    def _review_context(
        self,
        request: DecideReviewCaseRequest,
    ) -> tuple[ReviewCase, CandidateSet, MentionObservation]:
        review_case = self._store.get_review_case(
            request.tenant_id,
            request.review_case_id,
            request.principal,
        )
        if review_case is None:
            raise EvidenceNotAccessible("review case is absent or its Evidence is not visible")
        candidate_set = self._store.get_candidate_set(
            request.tenant_id,
            review_case.candidate_set_id,
            request.principal,
        )
        observation = self._store.get_observation(
            request.tenant_id,
            str(review_case.observation_id),
            request.principal,
        )
        if candidate_set is None or observation is None:
            raise EvidenceNotAccessible("review candidate context is absent or not visible")
        return review_case, candidate_set, observation

    def _complete_effect(
        self,
        decision: ReviewDecision,
        principal: PrincipalContext,
    ) -> ReviewEffect:
        existing = self._store.get_review_effect(
            decision.tenant_id,
            decision.review_decision_id,
            principal,
        )
        if existing is not None:
            return existing
        review_case = self._store.get_review_case(
            decision.tenant_id,
            decision.review_case_id,
            principal,
        )
        if review_case is None:
            raise EvidenceNotAccessible("review case is absent or its Evidence is not visible")
        candidate_set = self._store.get_candidate_set(
            decision.tenant_id,
            decision.candidate_set_id,
            principal,
        )
        observation = self._store.get_observation(
            decision.tenant_id,
            str(review_case.observation_id),
            principal,
        )
        if candidate_set is None or observation is None:
            raise EvidenceNotAccessible("review candidate context is absent or not visible")
        object_command_id = f"review-object-{decision.review_decision_id}"
        object_result: ObjectCommandResult
        if decision.disposition in {
            ReviewDisposition.SELECT_CANDIDATE,
            ReviewDisposition.SELECT_EXISTING_OBJECT,
        }:
            if decision.selected_object_id is None:
                raise ReviewSelectionConflict("reviewed binding lacks a selected Object")
            receipt = self._store.get_extraction(
                decision.tenant_id,
                observation.extraction_id,
                principal,
            )
            if receipt is None:
                raise EvidenceNotAccessible("review extraction receipt is not visible")
            object_result = self._objects.bind(
                BindEvidenceRequest(
                    tenant_id=decision.tenant_id,
                    evidence_id=observation.evidence_id,
                    mention=observation.mention,
                    resolver_version=self._resolver_version,
                    principal=principal,
                    reviewed_object_id=decision.selected_object_id,
                    expected_current_binding_id=review_case.expected_current_binding_id,
                    explanation=BindingExplanationInput(
                        mention_observation_id=str(observation.observation_id),
                        extraction_id=str(observation.extraction_id),
                        extractor_id=observation.extractor_id,
                        extractor_version=observation.extractor_version,
                        normalizer_version=candidate_set.normalizer_version,
                        source_profile_digest=observation.source_profile_digest,
                        resolver_configuration_digest=self._configuration_digest,
                        candidate_set_digest=candidate_set.candidate_set_digest,
                        review_case_id=str(review_case.review_case_id),
                        review_decision_id=str(decision.review_decision_id),
                    ),
                ),
                object_command_id,
            )
            effect_request = RecordReviewEffectRequest(
                tenant_id=decision.tenant_id,
                review_decision_id=decision.review_decision_id,
                effect_kind=ReviewEffectKind.BINDING,
                object_command_id=object_command_id,
                object_result=object_result,
                principal=principal,
            )
        elif decision.disposition in {
            ReviewDisposition.APPROVE_ALIAS,
            ReviewDisposition.REJECT_ALIAS,
        }:
            if decision.selected_object_id is None or decision.alias_value is None:
                raise ReviewSelectionConflict("alias review is incomplete")
            object_result = self._objects.set_alias_status(
                SetAliasStatusRequest(
                    tenant_id=decision.tenant_id,
                    object_id=decision.selected_object_id,
                    alias=decision.alias_value,
                    status=(
                        ObjectAliasStatus.APPROVED
                        if decision.disposition == ReviewDisposition.APPROVE_ALIAS
                        else ObjectAliasStatus.REJECTED
                    ),
                    evidence_id=observation.evidence_id,
                    provenance_id=str(decision.review_decision_id),
                ),
                object_command_id,
            )
            effect_request = RecordReviewEffectRequest(
                tenant_id=decision.tenant_id,
                review_decision_id=decision.review_decision_id,
                effect_kind=ReviewEffectKind.ALIAS,
                object_command_id=object_command_id,
                object_result=object_result,
                principal=principal,
            )
        else:
            effect_request = RecordReviewEffectRequest(
                tenant_id=decision.tenant_id,
                review_decision_id=decision.review_decision_id,
                effect_kind=ReviewEffectKind.NO_CANONICAL_EFFECT,
                principal=principal,
            )
        return self._store.record_review_effect(effect_request)


def _digest(value: object) -> str:
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()
