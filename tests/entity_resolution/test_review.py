from collections.abc import Callable
from datetime import datetime

import pytest
from psycopg import Connection

from fyralis.entity_resolution import (
    BindMentionObservationRequest,
    CandidateGenerationService,
    CandidateSet,
    DecideReviewCaseRequest,
    EntityResolutionStore,
    ExactBindingService,
    ExtractEvidenceRequest,
    GenerateCandidatesRequest,
    MentionExtractionService,
    OpenReviewCaseRequest,
    ReviewDisposition,
    ReviewEffectKind,
    ReviewSelectionConflict,
    ReviewService,
    SearchReviewObjectsRequest,
    review_decision_id_for,
)
from fyralis.evidence import Evidence, EvidenceLedger, RevisionCapability
from fyralis.foundation import (
    FrozenClock,
    PrincipalContext,
    PrincipalId,
    SourceInstanceId,
    TenantId,
)
from fyralis.objects import (
    AddAliasRequest,
    BindingConflict,
    BindingDisposition,
    BindingResolutionBasis,
    ObjectKind,
    ObjectRegistry,
    RegisterObjectRequest,
    ResolutionKind,
    SourceReferenceInput,
)
from tests.evidence.conftest import candidate, source_descriptor


def _principal(tenant: TenantId, *compartments: str) -> PrincipalContext:
    return PrincipalContext(
        tenant_id=tenant,
        principal_id=PrincipalId("reviewer"),
        compartments=frozenset(compartments),
        policy_version=1,
    )


@pytest.fixture
def ledger(
    connection_factory: Callable[[], Connection[tuple[object, ...]]], instant: datetime
) -> EvidenceLedger:
    return EvidenceLedger(connection_factory, clock=FrozenClock(instant))


@pytest.fixture
def registry(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    ledger: EvidenceLedger,
    instant: datetime,
) -> ObjectRegistry:
    return ObjectRegistry(connection_factory, ledger, clock=FrozenClock(instant))


@pytest.fixture
def store(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    ledger: EvidenceLedger,
    instant: datetime,
) -> EntityResolutionStore:
    return EntityResolutionStore(
        connection_factory,
        ledger,
        ledger,
        clock=FrozenClock(instant),
    )


def _commit(
    ledger: EvidenceLedger,
    tenant: TenantId,
    *,
    item: str,
    content: str,
    source: str = "docs-acme",
    source_type: str = "document",
    compartments: frozenset[str] = frozenset(),
) -> Evidence:
    ledger.register_source(
        source_descriptor(
            tenant,
            source,
            RevisionCapability.IMMUTABLE_EVENT,
        ).model_copy(update={"source_type": source_type})
    )
    return ledger.append(
        candidate(
            tenant,
            source,
            item,
            "1",
            content=content,
            compartments=compartments,
        ),
        f"append-{item}",
    ).evidence


def _extract_and_generate(
    ledger: EvidenceLedger,
    store: EntityResolutionStore,
    registry: ObjectRegistry,
    evidence: Evidence,
    principal: PrincipalContext,
    *,
    profile_id: str = "generic-document",
) -> tuple[str, CandidateSet]:
    extraction = MentionExtractionService(ledger, store).extract(
        ExtractEvidenceRequest(
            tenant_id=evidence.candidate.tenant_id,
            evidence_id=evidence.evidence_id,
            source_profile_id=profile_id,
            source_profile_version=1,
            principal=principal,
        ),
        f"extract-{evidence.candidate.source_item_key}",
    )
    assert len(extraction.observations) == 1
    observation_id = str(extraction.observations[0].observation_id)
    candidate_set = CandidateGenerationService(store, registry, store).generate(
        GenerateCandidatesRequest(
            tenant_id=evidence.candidate.tenant_id,
            observation_id=observation_id,
            principal=principal,
        ),
        f"candidates-{evidence.candidate.source_item_key}",
    )
    return observation_id, candidate_set


@pytest.mark.postgres
def test_reviewed_candidate_appends_expected_predecessor_correction_and_replays(
    ledger: EvidenceLedger,
    registry: ObjectRegistry,
    store: EntityResolutionStore,
    tenant: TenantId,
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
) -> None:
    principal = _principal(tenant)
    maya = registry.register(
        RegisterObjectRequest(
            tenant_id=tenant,
            kind=ObjectKind.PERSON,
            canonical_name="Maya Chen",
        ),
        "register-review-maya",
    )
    registry.register(
        RegisterObjectRequest(
            tenant_id=tenant,
            kind=ObjectKind.PERSON,
            canonical_name="Margo Chen",
        ),
        "register-review-margo",
    )
    evidence = _commit(
        ledger,
        tenant,
        item="review-candidate",
        content="M. Chen approved.",
    )
    observation_id, candidate_set = _extract_and_generate(
        ledger, store, registry, evidence, principal
    )
    unresolved = (
        ExactBindingService(store, registry)
        .bind(
            BindMentionObservationRequest(
                tenant_id=tenant,
                observation_id=observation_id,
                resolver_version="exact-before-review-v1",
                resolver_configuration_digest="a" * 64,
                principal=principal,
            ),
            "bind-unresolved-before-review",
        )
        .binding
    )
    service = ReviewService(store, registry)
    review_case = service.open_case(
        OpenReviewCaseRequest(
            tenant_id=tenant,
            candidate_set_id=candidate_set.candidate_set_id,
            principal=principal,
        ),
        "open-review-candidate",
    )
    request = DecideReviewCaseRequest(
        tenant_id=tenant,
        review_case_id=review_case.review_case_id,
        disposition=ReviewDisposition.SELECT_CANDIDATE,
        selected_object_id=maya.object.object_id,
        principal=principal,
    )

    outcome = service.decide(request, "decide-review-candidate")
    replay = service.decide(request, "decide-review-candidate")

    assert outcome == replay
    assert outcome.effect.effect_kind == ReviewEffectKind.BINDING
    assert outcome.effect.object_result is not None
    binding_result = outcome.effect.object_result
    assert binding_result.result == "binding_mutation"
    assert binding_result.disposition == BindingDisposition.CORRECTED
    binding = binding_result.binding
    assert binding.object_ids == (maya.object.object_id,)
    assert binding.supersedes_binding_id == unresolved.binding_id
    assert binding.resolution_basis == BindingResolutionBasis.REVIEWED_CONTEXTUAL
    assert binding.review_case_id == str(review_case.review_case_id)
    assert binding.review_decision_id == str(outcome.decision.review_decision_id)
    assert binding.candidate_set_digest == candidate_set.candidate_set_digest

    with connection_factory() as connection:
        counts = connection.execute(
            """
            SELECT
                (SELECT count(*) FROM entity_resolution.review_cases),
                (SELECT count(*) FROM entity_resolution.review_decisions),
                (SELECT count(*) FROM entity_resolution.review_effects),
                (SELECT count(*) FROM objects.evidence_binding_decisions),
                (SELECT count(*) FROM objects.evidence_object_postings
                 WHERE valid_until_binding_sequence IS NULL)
            """
        ).fetchone()
    assert counts == (1, 1, 1, 2, 1)


@pytest.mark.postgres
def test_review_search_can_select_typed_existing_object_outside_candidate_set(
    ledger: EvidenceLedger,
    registry: ObjectRegistry,
    store: EntityResolutionStore,
    tenant: TenantId,
) -> None:
    principal = _principal(tenant)
    target = registry.register(
        RegisterObjectRequest(
            tenant_id=tenant,
            kind=ObjectKind.PROJECT,
            canonical_name="Northstar Migration",
        ),
        "register-northstar-search",
    )
    evidence = _commit(
        ledger,
        tenant,
        item="review-search",
        content="Nova Bridge is delayed.",
    )
    _, candidate_set = _extract_and_generate(ledger, store, registry, evidence, principal)
    assert candidate_set.candidates == ()
    service = ReviewService(store, registry)
    review_case = service.open_case(
        OpenReviewCaseRequest(
            tenant_id=tenant,
            candidate_set_id=candidate_set.candidate_set_id,
            principal=principal,
        ),
        "open-review-search",
    )

    search = service.search(
        SearchReviewObjectsRequest(
            tenant_id=tenant,
            review_case_id=review_case.review_case_id,
            query="Northstar",
            principal=principal,
        )
    )
    outcome = service.decide(
        DecideReviewCaseRequest(
            tenant_id=tenant,
            review_case_id=review_case.review_case_id,
            disposition=ReviewDisposition.SELECT_EXISTING_OBJECT,
            selected_object_id=target.object.object_id,
            principal=principal,
        ),
        "decide-review-search",
    )

    assert tuple(item.object_id for item in search.hits) == (target.object.object_id,)
    assert outcome.effect.effect_kind == ReviewEffectKind.BINDING
    assert outcome.effect.object_result is not None
    assert outcome.effect.object_result.result == "binding_mutation"
    assert outcome.effect.object_result.binding.object_ids == (target.object.object_id,)


@pytest.mark.postgres
def test_review_alias_approval_uses_public_object_command_and_provisional_is_no_effect(
    ledger: EvidenceLedger,
    registry: ObjectRegistry,
    store: EntityResolutionStore,
    tenant: TenantId,
) -> None:
    principal = _principal(tenant)
    maya = registry.register(
        RegisterObjectRequest(
            tenant_id=tenant,
            kind=ObjectKind.PERSON,
            canonical_name="Maya Chen",
        ),
        "register-alias-review",
    )
    alias_evidence = _commit(
        ledger,
        tenant,
        item="review-alias",
        content="M. Chen approved.",
    )
    _, alias_candidates = _extract_and_generate(ledger, store, registry, alias_evidence, principal)
    service = ReviewService(store, registry)
    alias_case = service.open_case(
        OpenReviewCaseRequest(
            tenant_id=tenant,
            candidate_set_id=alias_candidates.candidate_set_id,
            principal=principal,
        ),
        "open-review-alias",
    )
    alias_outcome = service.decide(
        DecideReviewCaseRequest(
            tenant_id=tenant,
            review_case_id=alias_case.review_case_id,
            disposition=ReviewDisposition.APPROVE_ALIAS,
            selected_object_id=maya.object.object_id,
            alias_value="M.C.",
            principal=principal,
        ),
        "decide-review-alias",
    )
    assert alias_outcome.effect.effect_kind == ReviewEffectKind.ALIAS
    alias_resolution = registry.resolve(tenant, "M.C.", principal)
    assert alias_resolution.kind == ResolutionKind.RESOLVED
    assert alias_resolution.object_handles[0].token == str(maya.object.object_id)

    provisional_evidence = _commit(
        ledger,
        tenant,
        item="review-provisional",
        content="Nova Bridge is delayed.",
    )
    _, provisional_candidates = _extract_and_generate(
        ledger, store, registry, provisional_evidence, principal
    )
    provisional_case = service.open_case(
        OpenReviewCaseRequest(
            tenant_id=tenant,
            candidate_set_id=provisional_candidates.candidate_set_id,
            principal=principal,
        ),
        "open-review-provisional",
    )
    provisional = service.decide(
        DecideReviewCaseRequest(
            tenant_id=tenant,
            review_case_id=provisional_case.review_case_id,
            disposition=ReviewDisposition.RECOMMEND_PROVISIONAL,
            principal=principal,
        ),
        "decide-review-provisional",
    )
    assert provisional.effect.effect_kind == ReviewEffectKind.NO_CANONICAL_EFFECT


@pytest.mark.postgres
def test_review_cannot_select_hard_conflicted_candidate_and_access_is_reapplied(
    ledger: EvidenceLedger,
    registry: ObjectRegistry,
    store: EntityResolutionStore,
    tenant: TenantId,
) -> None:
    writer = _principal(tenant, "security")
    hidden = _principal(tenant)
    reference = SourceReferenceInput(
        source_instance_id=SourceInstanceId("slack-acme"),
        namespace="user_id",
        value="U123",
    )
    registry.register(
        RegisterObjectRequest(
            tenant_id=tenant,
            kind=ObjectKind.PERSON,
            canonical_name="Maya Chen",
            source_reference=reference,
        ),
        "register-native-review",
    )
    maya_singh = registry.register(
        RegisterObjectRequest(
            tenant_id=tenant,
            kind=ObjectKind.PERSON,
            canonical_name="Maya Singh",
        ),
        "register-display-review",
    )
    evidence = _commit(
        ledger,
        tenant,
        item="review-conflict",
        content="<@U123|Maya Singh> approved.",
        source="slack-acme",
        source_type="slack",
        compartments=frozenset({"security"}),
    )
    _, candidate_set = _extract_and_generate(
        ledger,
        store,
        registry,
        evidence,
        writer,
        profile_id="slack-user",
    )
    service = ReviewService(store, registry)
    review_case = service.open_case(
        OpenReviewCaseRequest(
            tenant_id=tenant,
            candidate_set_id=candidate_set.candidate_set_id,
            principal=writer,
        ),
        "open-review-conflict",
    )

    with pytest.raises(ReviewSelectionConflict, match="hard conflict"):
        service.decide(
            DecideReviewCaseRequest(
                tenant_id=tenant,
                review_case_id=review_case.review_case_id,
                disposition=ReviewDisposition.SELECT_CANDIDATE,
                selected_object_id=maya_singh.object.object_id,
                principal=writer,
            ),
            "decide-hard-conflict",
        )
    assert store.get_review_case(tenant, review_case.review_case_id, hidden) is None


@pytest.mark.postgres
def test_stale_review_selection_records_intent_without_overwriting_new_binding(
    ledger: EvidenceLedger,
    registry: ObjectRegistry,
    store: EntityResolutionStore,
    tenant: TenantId,
) -> None:
    principal = _principal(tenant)
    maya = registry.register(
        RegisterObjectRequest(
            tenant_id=tenant,
            kind=ObjectKind.PERSON,
            canonical_name="Maya Chen",
        ),
        "register-stale-review-maya",
    )
    margo = registry.register(
        RegisterObjectRequest(
            tenant_id=tenant,
            kind=ObjectKind.PERSON,
            canonical_name="Margo Chen",
        ),
        "register-stale-review-margo",
    )
    evidence = _commit(
        ledger,
        tenant,
        item="review-stale",
        content="M. Chen approved.",
    )
    observation_id, candidate_set = _extract_and_generate(
        ledger, store, registry, evidence, principal
    )
    exact = ExactBindingService(store, registry)
    unresolved = exact.bind(
        BindMentionObservationRequest(
            tenant_id=tenant,
            observation_id=observation_id,
            resolver_version="stale-before-v1",
            resolver_configuration_digest="b" * 64,
            principal=principal,
        ),
        "bind-stale-unresolved",
    ).binding
    service = ReviewService(store, registry)
    review_case = service.open_case(
        OpenReviewCaseRequest(
            tenant_id=tenant,
            candidate_set_id=candidate_set.candidate_set_id,
            principal=principal,
        ),
        "open-stale-review",
    )
    registry.add_alias(
        AddAliasRequest(
            tenant_id=tenant,
            object_id=margo.object.object_id,
            alias="M. Chen",
        ),
        "add-competing-alias",
    )
    competing = exact.bind(
        BindMentionObservationRequest(
            tenant_id=tenant,
            observation_id=observation_id,
            resolver_version="stale-after-v2",
            resolver_configuration_digest="c" * 64,
            expected_current_binding_id=unresolved.binding_id,
            principal=principal,
        ),
        "bind-competing-review",
    ).binding
    request = DecideReviewCaseRequest(
        tenant_id=tenant,
        review_case_id=review_case.review_case_id,
        disposition=ReviewDisposition.SELECT_CANDIDATE,
        selected_object_id=maya.object.object_id,
        principal=principal,
    )

    with pytest.raises(BindingConflict, match="must name the current"):
        service.decide(request, "decide-stale-review")

    decision = store.review_decision_for_command(
        tenant,
        "decide-stale-review",
        principal,
    )
    assert decision is not None
    assert store.get_review_effect(tenant, decision.review_decision_id, principal) is None
    recovery = service.recover_pending_effects(tenant, principal)
    assert recovery.completed_decision_ids == ()
    assert recovery.stale_decision_ids == (decision.review_decision_id,)
    stale_effect = store.get_review_effect(
        tenant,
        decision.review_decision_id,
        principal,
    )
    assert stale_effect is not None
    assert stale_effect.effect_kind == ReviewEffectKind.STALE_PREDECESSOR
    assert service.recover_pending_effects(tenant, principal).stale_decision_ids == ()
    current = registry.current_binding_for_mention(
        tenant,
        evidence.evidence_id,
        competing.mention,
        principal,
    )
    assert current == competing
    assert current.object_ids == (margo.object.object_id,)


@pytest.mark.postgres
def test_review_replay_completes_effect_after_persisted_intent(
    ledger: EvidenceLedger,
    registry: ObjectRegistry,
    store: EntityResolutionStore,
    tenant: TenantId,
) -> None:
    principal = _principal(tenant)
    maya = registry.register(
        RegisterObjectRequest(
            tenant_id=tenant,
            kind=ObjectKind.PERSON,
            canonical_name="Maya Chen",
        ),
        "register-resume-review",
    )
    evidence = _commit(
        ledger,
        item="review-resume",
        tenant=tenant,
        content="M. Chen approved.",
    )
    _, candidate_set = _extract_and_generate(ledger, store, registry, evidence, principal)
    service = ReviewService(store, registry)
    review_case = service.open_case(
        OpenReviewCaseRequest(
            tenant_id=tenant,
            candidate_set_id=candidate_set.candidate_set_id,
            principal=principal,
        ),
        "open-resume-review",
    )
    request = DecideReviewCaseRequest(
        tenant_id=tenant,
        review_case_id=review_case.review_case_id,
        disposition=ReviewDisposition.APPROVE_ALIAS,
        selected_object_id=maya.object.object_id,
        alias_value="M.C.",
        principal=principal,
    )
    persisted = store.record_review_decision(request, "decide-resume-review")

    recovery = service.recover_pending_effects(tenant, principal)
    outcome = service.decide(request, "decide-resume-review")

    assert recovery.completed_decision_ids == (persisted.review_decision_id,)
    assert recovery.stale_decision_ids == ()
    assert outcome.decision == persisted
    assert outcome.effect.effect_kind == ReviewEffectKind.ALIAS
    assert outcome.effect.object_result is not None
    assert service.decide(request, "decide-resume-review") == outcome


@pytest.mark.postgres
def test_pending_review_limit_is_applied_after_evidence_access(
    ledger: EvidenceLedger,
    registry: ObjectRegistry,
    store: EntityResolutionStore,
    tenant: TenantId,
) -> None:
    public = _principal(tenant)
    privileged = _principal(tenant, "secret")
    hidden_evidence = _commit(
        ledger,
        tenant,
        item="review-hidden-first",
        content="Hidden Person joined.",
        source="docs-hidden-review",
        compartments=frozenset({"secret"}),
    )
    visible_evidence = _commit(
        ledger,
        tenant,
        item="review-visible-second",
        content="Visible Person joined.",
        source="docs-visible-review",
    )
    _, hidden_candidates = _extract_and_generate(
        ledger,
        store,
        registry,
        hidden_evidence,
        privileged,
    )
    _, visible_candidates = _extract_and_generate(
        ledger,
        store,
        registry,
        visible_evidence,
        public,
    )
    review = ReviewService(store, registry)
    hidden_case = review.open_case(
        OpenReviewCaseRequest(
            tenant_id=tenant,
            candidate_set_id=hidden_candidates.candidate_set_id,
            principal=privileged,
        ),
        "open-hidden-review-limit",
    )
    visible_case = review.open_case(
        OpenReviewCaseRequest(
            tenant_id=tenant,
            candidate_set_id=visible_candidates.candidate_set_id,
            principal=public,
        ),
        "open-visible-review-limit",
    )
    command_ids = tuple(f"review-limit-{index:03d}" for index in range(100))
    hidden_command = min(
        command_ids,
        key=lambda item: str(review_decision_id_for(str(tenant), item)),
    )
    visible_command = max(
        command_ids,
        key=lambda item: str(review_decision_id_for(str(tenant), item)),
    )
    hidden = store.record_review_decision(
        DecideReviewCaseRequest(
            tenant_id=tenant,
            review_case_id=hidden_case.review_case_id,
            disposition=ReviewDisposition.LEAVE_UNRESOLVED,
            principal=privileged,
        ),
        hidden_command,
    )
    visible = store.record_review_decision(
        DecideReviewCaseRequest(
            tenant_id=tenant,
            review_case_id=visible_case.review_case_id,
            disposition=ReviewDisposition.LEAVE_UNRESOLVED,
            principal=public,
        ),
        visible_command,
    )
    assert str(hidden.review_decision_id) < str(visible.review_decision_id)

    pending = store.pending_review_decisions(tenant, public, limit=1)

    assert pending == (visible,)
