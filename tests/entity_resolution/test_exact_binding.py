from collections.abc import Callable
from datetime import datetime

import pytest
from psycopg import Connection

from fyralis.entity_resolution import (
    BindMentionObservationRequest,
    EntityResolutionStore,
    ExactBindingService,
    ExtractEvidenceRequest,
    MentionExtractionService,
)
from fyralis.evidence import Evidence, EvidenceLedger, RevisionCapability
from fyralis.foundation import FrozenClock, PrincipalContext, PrincipalId, TenantId
from fyralis.objects import (
    AddAliasRequest,
    BindEvidenceRequest,
    BindingConflict,
    BindingDecisionReason,
    BindingDisposition,
    BindingResolutionBasis,
    Mention,
    ObjectKind,
    ObjectRegistry,
    RegisterObjectRequest,
    SourceReferenceInput,
)
from tests.evidence.conftest import candidate, source_descriptor


def _principal(tenant: TenantId) -> PrincipalContext:
    return PrincipalContext(
        tenant_id=tenant,
        principal_id=PrincipalId("er-exact-test"),
        compartments=frozenset(),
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


def _commit(
    ledger: EvidenceLedger,
    tenant: TenantId,
    *,
    source: str,
    source_type: str,
    item: str,
    content: str,
) -> Evidence:
    ledger.register_source(
        source_descriptor(
            tenant,
            source,
            RevisionCapability.IMMUTABLE_EVENT,
        ).model_copy(update={"source_type": source_type})
    )
    return ledger.append(
        candidate(tenant, source, item, "1", content=content),
        f"append-{item}",
    ).evidence


def _extract(
    ledger: EvidenceLedger,
    store: EntityResolutionStore,
    evidence: Evidence,
    principal: PrincipalContext,
    *,
    profile_id: str,
    profile_version: int = 1,
) -> str:
    receipt = MentionExtractionService(ledger, store).extract(
        ExtractEvidenceRequest(
            tenant_id=evidence.candidate.tenant_id,
            evidence_id=evidence.evidence_id,
            source_profile_id=profile_id,
            source_profile_version=profile_version,
            principal=principal,
        ),
        f"extract-{evidence.candidate.source_item_key}",
    )
    assert len(receipt.observations) == 1
    return str(receipt.observations[0].observation_id)


def _bind_request(
    tenant: TenantId,
    principal: PrincipalContext,
    observation_id: str,
    *,
    resolver_version: str = "exact-v1",
    digest: str = "a" * 64,
    expected: str | None = None,
) -> BindMentionObservationRequest:
    return BindMentionObservationRequest(
        tenant_id=tenant,
        observation_id=observation_id,
        resolver_version=resolver_version,
        resolver_configuration_digest=digest,
        principal=principal,
        expected_current_binding_id=expected,
    )


@pytest.mark.postgres
def test_native_exact_binding_is_reconstructable_from_observation(
    ledger: EvidenceLedger,
    er_store: EntityResolutionStore,
    registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    principal = _principal(tenant)
    evidence = _commit(
        ledger,
        tenant,
        source="slack-acme",
        source_type="slack",
        item="native-bind",
        content="<@U123> approved.",
    )
    reference = SourceReferenceInput(
        source_instance_id=evidence.candidate.source_instance_id,
        namespace="user_id",
        value="U123",
    )
    registered = registry.register(
        RegisterObjectRequest(
            tenant_id=tenant,
            kind=ObjectKind.PERSON,
            canonical_name="Maya Chen",
            source_reference=reference,
        ),
        "register-maya-native",
    )
    observation_id = _extract(
        ledger,
        er_store,
        evidence,
        principal,
        profile_id="slack-user",
    )
    service = ExactBindingService(er_store, registry)

    result = service.bind(
        _bind_request(tenant, principal, observation_id),
        "bind-native-observation",
    )
    replay = service.bind(
        _bind_request(tenant, principal, observation_id),
        "bind-native-observation",
    )

    assert result == replay
    binding = result.binding
    assert binding.object_ids == (registered.object.object_id,)
    assert binding.resolution_basis == BindingResolutionBasis.SOURCE_REFERENCE
    assert binding.matched_source_reference_id is not None
    assert binding.mention_observation_id == observation_id
    assert binding.extractor_id == "fyralis.slack-native"
    assert binding.normalizer_version == "evidence-content-v1"
    assert binding.resolver_configuration_digest == "a" * 64
    assert binding.candidate_set_digest is not None
    assert len(binding.candidate_set_digest) == 64
    assert set(binding.decision_reason_codes) == {
        BindingDecisionReason.SOURCE_REFERENCE_MATCHED,
        BindingDecisionReason.UNIQUE_EXACT_MATCH,
    }
    assert registry.get_binding(tenant, binding.binding_id, principal) == binding


@pytest.mark.postgres
def test_generic_alias_and_unresolved_bindings_record_exact_basis(
    ledger: EvidenceLedger,
    er_store: EntityResolutionStore,
    registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    principal = _principal(tenant)
    atlas = registry.register(
        RegisterObjectRequest(
            tenant_id=tenant,
            kind=ObjectKind.PROJECT,
            canonical_name="Atlas Platform",
        ),
        "register-atlas-platform",
    )
    registry.add_alias(
        AddAliasRequest(
            tenant_id=tenant,
            object_id=atlas.object.object_id,
            alias="Atlas",
        ),
        "alias-atlas",
    )
    atlas_evidence = _commit(
        ledger,
        tenant,
        source="docs-acme",
        source_type="document",
        item="alias-bind",
        content="Atlas is active.",
    )
    atlas_observation = _extract(
        ledger,
        er_store,
        atlas_evidence,
        principal,
        profile_id="generic-document",
    )
    alias_binding = ExactBindingService(er_store, registry).bind(
        _bind_request(tenant, principal, atlas_observation),
        "bind-alias-observation",
    ).binding

    assert alias_binding.resolution_basis == BindingResolutionBasis.APPROVED_ALIAS
    assert alias_binding.object_ids == (atlas.object.object_id,)
    assert len(alias_binding.matched_alias_ids) == 1
    assert BindingDecisionReason.EXACT_APPROVED_ALIAS_MATCHED in (
        alias_binding.decision_reason_codes
    )

    unknown_evidence = _commit(
        ledger,
        tenant,
        source="docs-acme",
        source_type="document",
        item="unknown-bind",
        content="Nova Bridge is delayed.",
    )
    unknown_observation = _extract(
        ledger,
        er_store,
        unknown_evidence,
        principal,
        profile_id="generic-document",
    )
    unknown = ExactBindingService(er_store, registry).bind(
        _bind_request(tenant, principal, unknown_observation),
        "bind-unknown-observation",
    ).binding

    assert unknown.resolution_basis == BindingResolutionBasis.NO_EXACT_MATCH
    assert unknown.object_ids == ()
    assert unknown.decision_reason_codes == (BindingDecisionReason.NO_EXACT_MATCH,)


@pytest.mark.postgres
def test_explanation_change_requires_resolver_version_and_exact_predecessor(
    ledger: EvidenceLedger,
    er_store: EntityResolutionStore,
    registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    principal = _principal(tenant)
    registry.register(
        RegisterObjectRequest(
            tenant_id=tenant,
            kind=ObjectKind.PERSON,
            canonical_name="Maya Chen",
        ),
        "register-maya-name",
    )
    evidence = _commit(
        ledger,
        tenant,
        source="docs-acme",
        source_type="document",
        item="versioned-bind",
        content="Maya Chen approved.",
    )
    observation_id = _extract(
        ledger,
        er_store,
        evidence,
        principal,
        profile_id="generic-document",
    )
    service = ExactBindingService(er_store, registry)
    first = service.bind(
        _bind_request(tenant, principal, observation_id),
        "bind-versioned-v1",
    )
    unchanged = service.bind(
        _bind_request(tenant, principal, observation_id),
        "bind-versioned-v1-same",
    )
    assert unchanged.disposition == BindingDisposition.UNCHANGED
    assert unchanged.binding.binding_id == first.binding.binding_id

    with pytest.raises(BindingConflict, match="explanation changed"):
        service.bind(
            _bind_request(tenant, principal, observation_id, digest="b" * 64),
            "bind-versioned-config-change",
        )
    with pytest.raises(BindingConflict, match="must name the current"):
        service.bind(
            _bind_request(
                tenant,
                principal,
                observation_id,
                resolver_version="exact-v2",
                digest="b" * 64,
            ),
            "bind-versioned-v2-stale",
        )

    corrected = service.bind(
        _bind_request(
            tenant,
            principal,
            observation_id,
            resolver_version="exact-v2",
            digest="b" * 64,
            expected=first.binding.binding_id,
        ),
        "bind-versioned-v2",
    )
    assert corrected.disposition == BindingDisposition.CORRECTED
    assert corrected.binding.supersedes_binding_id == first.binding.binding_id
    assert corrected.binding.resolver_configuration_digest == "b" * 64


@pytest.mark.postgres
def test_legacy_direct_binding_remains_readable_but_has_no_claimed_explanation(
    ledger: EvidenceLedger,
    registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    principal = _principal(tenant)
    registered = registry.register(
        RegisterObjectRequest(
            tenant_id=tenant,
            kind=ObjectKind.PROJECT,
            canonical_name="Atlas",
        ),
        "register-legacy-atlas",
    )
    evidence = _commit(
        ledger,
        tenant,
        source="docs-acme",
        source_type="document",
        item="legacy-bind",
        content="Atlas is active.",
    )
    binding = registry.bind(
        BindEvidenceRequest(
            tenant_id=tenant,
            evidence_id=evidence.evidence_id,
            mention=Mention(text="Atlas", start=0, end=5),
            resolver_version="legacy-exact-v1",
            principal=principal,
        ),
        "bind-legacy-atlas",
    ).binding

    assert binding.object_ids == (registered.object.object_id,)
    assert binding.resolution_basis == BindingResolutionBasis.LEGACY_EXACT_UNKNOWN_BASIS
    assert binding.mention_observation_id is None
    assert binding.candidate_set_digest is None
    assert binding.decision_reason_codes == ()
    assert registry.get_binding(tenant, binding.binding_id, principal) == binding
