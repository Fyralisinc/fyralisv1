from collections.abc import Callable
from datetime import datetime

import pytest
from psycopg import Connection

from fyralis.entity_resolution import (
    DEFAULT_CONTEXTUAL_CALIBRATION,
    DEFAULT_CONTEXTUAL_POLICY,
    AmbiguityCandidateReference,
    AmbiguityEffectKind,
    AmbiguityEffectResult,
    AmbiguityReason,
    ContextualShadowService,
    EntityResolutionStore,
    ExtractEvidenceRequest,
    GenerateCandidatesRequest,
    LLMEntityCandidate,
    LLMEntityCandidateAuthority,
    LLMEntityResolutionCategory,
    LLMEntityResolutionOutput,
    LLMEntityResolutionRequest,
    MentionExtractionService,
    PostgresAmbiguityStore,
    RecordAmbiguityCaseRequest,
    ResolutionState,
    ScoreCandidateSetRequest,
    ValidatedLLMResolution,
    ambiguity_case_id_for,
)
from fyralis.entity_resolution.candidates import CandidateGenerationService
from fyralis.evidence import EvidenceLedger, RevisionCapability
from fyralis.foundation import FrozenClock, PrincipalContext, PrincipalId, TenantId
from fyralis.objects import ObjectKind, ObjectRegistry, RegisterObjectRequest
from tests.evidence.conftest import candidate, source_descriptor


@pytest.mark.postgres
def test_ambiguity_store_freezes_context_and_suppresses_same_model_retry(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    tenant: TenantId,
    instant: datetime,
) -> None:
    clock = FrozenClock(instant)
    ledger = EvidenceLedger(connection_factory, clock=clock)
    registry = ObjectRegistry(connection_factory, ledger, clock=clock)
    resolution_store = EntityResolutionStore(
        connection_factory,
        ledger,
        ledger,
        clock=clock,
    )
    ambiguity_store = PostgresAmbiguityStore(connection_factory, ledger, clock=clock)
    principal = PrincipalContext(
        tenant_id=tenant,
        principal_id=PrincipalId("ambiguity-test"),
        compartments=frozenset(),
        policy_version=1,
    )
    ledger.register_source(
        source_descriptor(
            tenant,
            "docs-acme",
            RevisionCapability.IMMUTABLE_EVENT,
        ).model_copy(update={"source_type": "document"})
    )
    evidence = ledger.append(
        candidate(
            tenant,
            "docs-acme",
            "ambiguity-item",
            "1",
            content="Maya Chen approved.",
        ),
        "append-ambiguity-item",
    ).evidence
    registered = registry.register(
        RegisterObjectRequest(
            tenant_id=tenant,
            kind=ObjectKind.PERSON,
            canonical_name="Maya Chen",
        ),
        "register-ambiguity-maya",
    )
    extraction = MentionExtractionService(ledger, resolution_store).extract(
        ExtractEvidenceRequest(
            tenant_id=tenant,
            evidence_id=evidence.evidence_id,
            source_profile_id="generic-document",
            source_profile_version=1,
            principal=principal,
        ),
        "extract-ambiguity-item",
    )
    observation = extraction.observations[0]
    candidate_set = CandidateGenerationService(
        resolution_store,
        registry,
        resolution_store,
    ).generate(
        GenerateCandidatesRequest(
            tenant_id=tenant,
            observation_id=str(observation.observation_id),
            principal=principal,
        ),
        "candidates-ambiguity-item",
    )
    shadow = ContextualShadowService(
        resolution_store,
        calibration=DEFAULT_CONTEXTUAL_CALIBRATION,
        policy=DEFAULT_CONTEXTUAL_POLICY,
    ).score(
        ScoreCandidateSetRequest(
            tenant_id=tenant,
            candidate_set_id=candidate_set.candidate_set_id,
            principal=principal,
        ),
        "shadow-ambiguity-item",
    )
    case_id = ambiguity_case_id_for(
        str(tenant),
        str(observation.observation_id),
        str(candidate_set.candidate_set_id),
        str(shadow.shadow_receipt_id),
    )
    model_candidate = LLMEntityCandidate(
        local_candidate_id="candidate-001",
        authority=LLMEntityCandidateAuthority.CANONICAL_OBJECT,
        object_kind=ObjectKind.PERSON,
        display_name="Maya Chen",
        evidence_reasons=("lexical match",),
    )
    request = RecordAmbiguityCaseRequest(
        tenant_id=tenant,
        evidence_id=evidence.evidence_id,
        observation_id=observation.observation_id,
        candidate_set_id=candidate_set.candidate_set_id,
        candidate_set_digest=candidate_set.candidate_set_digest,
        shadow_receipt_id=shadow.shadow_receipt_id,
        reasons=(AmbiguityReason.CANDIDATE_TIE,),
        candidate_search_complete=True,
        has_hard_conflict=False,
        candidate_references=(
            AmbiguityCandidateReference(
                local_candidate_id="candidate-001",
                authority=LLMEntityCandidateAuthority.CANONICAL_OBJECT,
                object_kind=ObjectKind.PERSON,
                object_id=registered.object.object_id,
            ),
        ),
        model_request=LLMEntityResolutionRequest(
            ambiguity_case_id=case_id,
            mention_text=observation.mention.text,
            local_context=evidence.candidate.content,
            candidate_kinds=(ObjectKind.PERSON,),
            candidates=(model_candidate,),
        ),
        principal=principal,
    )

    case = ambiguity_store.record_ambiguity_case(request, "open-ambiguity-item")
    replay = ambiguity_store.record_ambiguity_case(request, "open-ambiguity-item")

    assert replay == case
    assert ambiguity_store.pending_ambiguity_cases(
        tenant, principal, "d" * 64, 10
    ) == (case,)

    attempt, created = ambiguity_store.begin_ambiguity_attempt(
        case,
        "test-model",
        "1",
        "d" * 64,
    )
    repeated, repeated_created = ambiguity_store.begin_ambiguity_attempt(
        case,
        "test-model",
        "1",
        "d" * 64,
    )
    assert created is True
    assert repeated_created is False
    assert repeated == attempt

    output = LLMEntityResolutionOutput(
        category=LLMEntityResolutionCategory.EXISTING_OBJECT,
        selected_local_candidate_id="candidate-001",
        possible_kinds=(ObjectKind.PERSON,),
        rationale="The frozen candidate is the same person.",
    )
    resolution = ValidatedLLMResolution(
        state=ResolutionState.RESOLVED,
        category=LLMEntityResolutionCategory.EXISTING_OBJECT,
        selected_object_id=registered.object.object_id,
        resolved_kind=ObjectKind.PERSON,
        reason="accepted by deterministic validation",
    )
    completed = ambiguity_store.complete_ambiguity_attempt(
        tenant,
        str(attempt.ambiguity_attempt_id),
        output,
        resolution,
        None,
    )
    assert completed.validated_resolution == resolution
    assert ambiguity_store.pending_ambiguity_effects(tenant, principal, 10) == (
        (case, completed),
    )
    effect = ambiguity_store.record_ambiguity_effect(
        tenant,
        str(attempt.ambiguity_attempt_id),
        AmbiguityEffectResult(
            state=ResolutionState.RESOLVED,
            effect_kind=AmbiguityEffectKind.CANONICAL_BINDING,
            binding_id="binding-a",
            object_ids=(registered.object.object_id,),
            reason="test effect",
        ),
    )
    assert ambiguity_store.ambiguity_effect_for_case(
        tenant, str(case.ambiguity_case_id), principal
    ) == effect
    assert ambiguity_store.pending_ambiguity_effects(tenant, principal, 10) == ()
    assert ambiguity_store.pending_ambiguity_cases(
        tenant, principal, "d" * 64, 10
    ) == ()
    assert ambiguity_store.pending_ambiguity_cases(
        tenant, principal, "e" * 64, 10
    ) == ()
