from collections.abc import Callable
from datetime import datetime, timedelta

import pytest
from psycopg import Connection

from fyralis.entity_resolution import (
    AliasAssertionStatus,
    BindMentionObservationRequest,
    CandidateGenerationService,
    CandidateGeneratorKind,
    EntityResolutionStore,
    ExactBindingService,
    ExtractEvidenceRequest,
    GenerateCandidatesRequest,
    IdentityConstraintKind,
    IdentityDependencyKind,
    IdentityLifecycleService,
    MentionExtractionService,
    ObserveSourceIdentifierRequest,
    PostgresIdentityLifecycleStore,
    ProposeAliasAssertionRequest,
    ReassignSourceIdentifierRequest,
    RecordIdentityConstraintRequest,
    SelectCanonicalNameRequest,
    SourceIdentifierVerification,
)
from fyralis.entity_resolution.types import DecideAliasAssertionRequest
from fyralis.evidence import Evidence, EvidenceLedger, RevisionCapability
from fyralis.foundation import (
    FrozenClock,
    PrincipalContext,
    PrincipalId,
    SourceInstanceId,
    TenantId,
)
from fyralis.objects import (
    BindingResolutionBasis,
    ObjectKind,
    ObjectRegistry,
    RegisterObjectRequest,
    ResolutionKind,
    SourceReferenceInput,
)
from tests.evidence.conftest import candidate, source_descriptor


def _principal(tenant: TenantId) -> PrincipalContext:
    return PrincipalContext(
        tenant_id=tenant,
        principal_id=PrincipalId("identity-lifecycle-reviewer"),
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
def er_store(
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


@pytest.fixture
def lifecycle_store(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    ledger: EvidenceLedger,
    instant: datetime,
) -> PostgresIdentityLifecycleStore:
    return PostgresIdentityLifecycleStore(
        connection_factory,
        ledger,
        clock=FrozenClock(instant),
    )


def _commit(
    ledger: EvidenceLedger,
    tenant: TenantId,
    *,
    source: str,
    source_type: str,
    item: str,
    content: str,
    source_created_at: datetime | None = None,
) -> Evidence:
    ledger.register_source(
        source_descriptor(
            tenant,
            source,
            RevisionCapability.IMMUTABLE_EVENT,
        ).model_copy(update={"source_type": source_type})
    )
    evidence_candidate = candidate(
        tenant,
        source,
        item,
        "1",
        content=content,
    )
    if source_created_at is not None:
        evidence_candidate = evidence_candidate.model_copy(
            update={"source_created_at": source_created_at}
        )
    return ledger.append(evidence_candidate, f"append-{item}").evidence


def _extract(
    ledger: EvidenceLedger,
    store: EntityResolutionStore,
    evidence: Evidence,
    principal: PrincipalContext,
    *,
    profile: str,
) -> str:
    receipt = MentionExtractionService(ledger, store).extract(
        ExtractEvidenceRequest(
            tenant_id=evidence.candidate.tenant_id,
            evidence_id=evidence.evidence_id,
            source_profile_id=profile,
            source_profile_version=1,
            principal=principal,
        ),
        f"extract-{evidence.candidate.source_item_key}",
    )
    assert len(receipt.observations) == 1
    return str(receipt.observations[0].observation_id)


@pytest.mark.postgres
def test_alias_rejection_reconsiders_only_direct_candidates_and_binding(
    ledger: EvidenceLedger,
    registry: ObjectRegistry,
    er_store: EntityResolutionStore,
    lifecycle_store: PostgresIdentityLifecycleStore,
    tenant: TenantId,
) -> None:
    principal = _principal(tenant)
    maya = registry.register(
        RegisterObjectRequest(
            tenant_id=tenant,
            kind=ObjectKind.PERSON,
            canonical_name="Maya Chen",
        ),
        "register-maya-lifecycle",
    )
    evidence = _commit(
        ledger,
        tenant,
        source="docs-lifecycle",
        source_type="document",
        item="alias-lifecycle",
        content="M. Chen approved.",
    )
    observation_id = _extract(
        ledger, er_store, evidence, principal, profile="generic-document"
    )
    lifecycle = IdentityLifecycleService(lifecycle_store, er_store, registry)
    assertion = lifecycle.propose_alias(
        ProposeAliasAssertionRequest(
            tenant_id=tenant,
            evidence_id=evidence.evidence_id,
            observation_id=observation_id,
            object_id=maya.object.object_id,
            alias="M. Chen",
            principal=principal,
        ),
        "propose-maya-alias",
    )
    assert assertion.status == AliasAssertionStatus.PROPOSED
    assert registry.resolve(tenant, "M. Chen", principal).kind == ResolutionKind.UNRESOLVED

    approval_request = DecideAliasAssertionRequest(
        tenant_id=tenant,
        alias_assertion_id=assertion.alias_assertion_id,
        status=AliasAssertionStatus.APPROVED,
        expected_current_status=AliasAssertionStatus.PROPOSED,
        principal=principal,
    )
    lifecycle_store.record_alias_decision(approval_request, "approve-maya-alias")
    assert registry.resolve(tenant, "M. Chen", principal).kind == ResolutionKind.UNRESOLVED
    approved = lifecycle.decide_alias(approval_request, "approve-maya-alias")
    assert lifecycle.decide_alias(approval_request, "approve-maya-alias") == approved
    assert approved.assertion.status == AliasAssertionStatus.APPROVED
    history = registry.identity_history(tenant, maya.object.object_id, principal)
    assert history is not None
    alias_id = history.aliases[-1].alias_id

    candidate_generator = CandidateGenerationService(
        er_store,
        registry,
        er_store,
        generator_version="bounded-lexical-v2",
        constraint_reader=lifecycle_store,
        dependency_writer=lifecycle_store,
    )
    candidate_set = candidate_generator.generate(
        GenerateCandidatesRequest(
            tenant_id=tenant,
            observation_id=observation_id,
            principal=principal,
        ),
        "candidates-approved-maya-alias",
    )
    assert tuple(item.object_id for item in candidate_set.candidates) == (
        maya.object.object_id,
    )
    binder = ExactBindingService(er_store, registry)
    binding = binder.bind(
        BindMentionObservationRequest(
            tenant_id=tenant,
            observation_id=observation_id,
            resolver_version="alias-lifecycle-exact-v1",
            resolver_configuration_digest="1" * 64,
            principal=principal,
        ),
        "bind-approved-maya-alias",
    )
    assert binding.binding.resolution_basis == BindingResolutionBasis.APPROVED_ALIAS

    lifecycle = IdentityLifecycleService(
        lifecycle_store,
        er_store,
        registry,
        candidate_generator=candidate_generator,
        exact_binder=binder,
    )
    rejected = lifecycle.decide_alias(
        DecideAliasAssertionRequest(
            tenant_id=tenant,
            alias_assertion_id=assertion.alias_assertion_id,
            status=AliasAssertionStatus.REJECTED,
            expected_current_status=AliasAssertionStatus.APPROVED,
            principal=principal,
        ),
        "reject-maya-alias",
    )
    assert rejected.assertion.status == AliasAssertionStatus.REJECTED
    assert registry.resolve(tenant, "M. Chen", principal).kind == ResolutionKind.UNRESOLVED
    automatically_reconsidered = registry.current_binding_for_mention(
        tenant,
        evidence.evidence_id,
        binding.binding.mention,
        principal,
    )
    assert automatically_reconsidered is not None
    assert automatically_reconsidered.resolution_kind == ResolutionKind.UNRESOLVED
    assert automatically_reconsidered.supersedes_binding_id == binding.binding.binding_id
    impact = lifecycle.direct_impact(
        tenant, IdentityDependencyKind.ALIAS, alias_id, principal
    )
    assert impact.candidate_set_ids == ()
    assert impact.binding_ids == ()
    reconsidered = lifecycle_store.reconsideration_for_command(
        tenant,
        f"auto-reconsider-alias-{rejected.decision.alias_assertion_decision_id}",
        principal,
    )
    assert reconsidered is not None
    assert len(reconsidered.replacement_candidate_set_ids) == 1
    replacement_candidates = er_store.get_candidate_set(
        tenant, reconsidered.replacement_candidate_set_ids[0], principal
    )
    assert replacement_candidates is not None
    assert replacement_candidates.candidates == ()
    current = registry.current_binding_for_mention(
        tenant,
        evidence.evidence_id,
        binding.binding.mention,
        principal,
    )
    assert current is not None
    assert current.resolution_kind == ResolutionKind.UNRESOLVED
    assert current.supersedes_binding_id == binding.binding.binding_id


@pytest.mark.postgres
def test_verified_source_identifier_reassignment_and_temporal_candidate_lookup(
    ledger: EvidenceLedger,
    registry: ObjectRegistry,
    er_store: EntityResolutionStore,
    lifecycle_store: PostgresIdentityLifecycleStore,
    tenant: TenantId,
    instant: datetime,
) -> None:
    principal = _principal(tenant)
    reference = SourceReferenceInput(
        source_instance_id=SourceInstanceId("slack-lifecycle"),
        namespace="user_id",
        value="U123",
    )
    old = registry.register(
        RegisterObjectRequest(
            tenant_id=tenant,
            kind=ObjectKind.PERSON,
            canonical_name="Former Account Owner",
            source_reference=reference,
        ),
        "register-former-owner",
    )
    current = registry.register(
        RegisterObjectRequest(
            tenant_id=tenant,
            kind=ObjectKind.PERSON,
            canonical_name="Current Account Owner",
        ),
        "register-current-owner",
    )
    boundary = instant
    evidence = _commit(
        ledger,
        tenant,
        source="slack-lifecycle",
        source_type="slack",
        item="source-reassignment",
        content="<@U123> now belongs to the current owner.",
        source_created_at=boundary,
    )
    observation_id = _extract(
        ledger, er_store, evidence, principal, profile="slack-user"
    )
    old_history = registry.identity_history(tenant, old.object.object_id, principal)
    assert old_history is not None
    old_reference_id = old_history.source_references[0].source_reference_id
    lifecycle = IdentityLifecycleService(lifecycle_store, er_store, registry)
    source_observation = lifecycle.observe_source_identifier(
        ObserveSourceIdentifierRequest(
            tenant_id=tenant,
            evidence_id=evidence.evidence_id,
            observation_id=observation_id,
            object_id=current.object.object_id,
            verification=SourceIdentifierVerification.VERIFIED,
            valid_from=boundary,
            principal=principal,
        ),
        "observe-source-reassignment",
    )
    reassigned = lifecycle.reassign_source_identifier(
        ReassignSourceIdentifierRequest(
            tenant_id=tenant,
            source_identifier_observation_id=(
                source_observation.source_identifier_observation_id
            ),
            expected_current_source_reference_id=old_reference_id,
            principal=principal,
        ),
        "reassign-source-identifier",
    )
    assert reassigned.object_result.object.object_id == current.object.object_id

    candidate_generator = CandidateGenerationService(
        er_store,
        registry,
        er_store,
        generator_version="bounded-lexical-v2",
        constraint_reader=lifecycle_store,
        dependency_writer=lifecycle_store,
    )
    candidate_set = candidate_generator.generate(
        GenerateCandidatesRequest(
            tenant_id=tenant,
            observation_id=observation_id,
            principal=principal,
        ),
        "candidates-after-source-reassignment",
    )
    assert candidate_set.candidates[0].object_id == current.object.object_id
    assert candidate_set.candidates[0].generator_evidence[0].generator_kind == (
        CandidateGeneratorKind.EXACT_SOURCE_REFERENCE
    )
    before = registry.resolve_source_reference_at(
        tenant, reference, boundary - timedelta(seconds=1), principal
    )
    after = registry.resolve_source_reference_at(tenant, reference, boundary, principal)
    assert before is not None and before.object_id == old.object.object_id
    assert after is not None and after.object_id == current.object.object_id
    historical_evidence = _commit(
        ledger,
        tenant,
        source="slack-lifecycle",
        source_type="slack",
        item="historical-source-reference",
        content="<@U123>",
        source_created_at=boundary - timedelta(seconds=1),
    )
    historical_observation_id = _extract(
        ledger, er_store, historical_evidence, principal, profile="slack-user"
    )
    historical_binding = ExactBindingService(er_store, registry).bind(
        BindMentionObservationRequest(
            tenant_id=tenant,
            observation_id=historical_observation_id,
            resolver_version="temporal-source-exact-v1",
            resolver_configuration_digest="2" * 64,
            principal=principal,
        ),
        "bind-historical-source-reference",
    )
    assert historical_binding.binding.object_ids == (old.object.object_id,)


@pytest.mark.postgres
def test_local_constraints_and_canonical_name_selection_are_evidence_backed(
    ledger: EvidenceLedger,
    registry: ObjectRegistry,
    er_store: EntityResolutionStore,
    lifecycle_store: PostgresIdentityLifecycleStore,
    tenant: TenantId,
) -> None:
    principal = _principal(tenant)
    target = registry.register(
        RegisterObjectRequest(
            tenant_id=tenant,
            kind=ObjectKind.PROJECT,
            canonical_name="Northstar Migration",
        ),
        "register-northstar-lifecycle",
    )
    evidence = _commit(
        ledger,
        tenant,
        source="docs-constraints",
        source_type="document",
        item="constraint-evidence",
        content="Nova Bridge is delayed.",
    )
    observation_id = _extract(
        ledger, er_store, evidence, principal, profile="generic-document"
    )
    lifecycle = IdentityLifecycleService(lifecycle_store, er_store, registry)
    must_link = lifecycle.record_constraint(
        RecordIdentityConstraintRequest(
            tenant_id=tenant,
            evidence_id=evidence.evidence_id,
            observation_id=observation_id,
            object_id=target.object.object_id,
            constraint_kind=IdentityConstraintKind.MUST_LINK,
            principal=principal,
        ),
        "must-link-nova-northstar",
    )
    generator = CandidateGenerationService(
        er_store,
        registry,
        er_store,
        generator_version="bounded-lexical-v2",
        constraint_reader=lifecycle_store,
        dependency_writer=lifecycle_store,
    )
    linked = generator.generate(
        GenerateCandidatesRequest(
            tenant_id=tenant,
            observation_id=observation_id,
            principal=principal,
        ),
        "candidates-with-must-link",
    )
    assert linked.candidates[0].object_id == target.object.object_id
    assert linked.candidates[0].generator_evidence[0].generator_kind == (
        CandidateGeneratorKind.REVIEWER_MUST_LINK
    )
    cannot_link = lifecycle.record_constraint(
        RecordIdentityConstraintRequest(
            tenant_id=tenant,
            evidence_id=evidence.evidence_id,
            observation_id=observation_id,
            object_id=target.object.object_id,
            constraint_kind=IdentityConstraintKind.CANNOT_LINK,
            supersedes_constraint_id=must_link.identity_constraint_id,
            principal=principal,
        ),
        "cannot-link-nova-northstar",
    )
    excluded = generator.generate(
        GenerateCandidatesRequest(
            tenant_id=tenant,
            observation_id=observation_id,
            principal=principal,
        ),
        "candidates-with-cannot-link",
    )
    assert excluded.candidates == ()
    impact = lifecycle.direct_impact(
        tenant,
        IdentityDependencyKind.REVIEW_CONSTRAINT,
        str(cannot_link.identity_constraint_id),
        principal,
    )
    assert impact.candidate_set_ids == (excluded.candidate_set_id,)

    selection_request = SelectCanonicalNameRequest(
        tenant_id=tenant,
        evidence_id=evidence.evidence_id,
        observation_id=observation_id,
        object_id=target.object.object_id,
        canonical_name="Nova Bridge",
        principal=principal,
    )
    lifecycle_store.record_canonical_name_selection(
        selection_request, "select-nova-canonical-name"
    )
    assert registry.get(tenant, target.object.object_id, principal) == target.object
    selection = lifecycle.select_canonical_name(
        selection_request, "select-nova-canonical-name"
    )
    assert selection.object_result.object.canonical_name == "Nova Bridge"
    history = registry.identity_history(tenant, target.object.object_id, principal)
    assert history is not None
    assert history.canonical_names[-1].provenance_id == str(
        selection.canonical_name_selection_id
    )
