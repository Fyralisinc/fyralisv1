from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

import psycopg
import pytest
from psycopg import Connection

from fyralis.entity_resolution import (
    SLACK_USER_PROFILE,
    EntityResolutionStore,
    EvidenceMentionMismatch,
    EvidenceNotAccessible,
    ExtractEvidenceRequest,
    ExtractionCommandConflict,
    ExtractionDiagnosticCode,
    ExtractionDisposition,
    ExtractionMethod,
    MentionExtractionService,
    MentionObservationInput,
    RecordExtractionRequest,
    SourceIdentityProfileMismatch,
    extract_candidate_mentions,
)
from fyralis.evidence import Evidence, EvidenceLedger, RevisionCapability
from fyralis.foundation import (
    FrozenClock,
    PrincipalContext,
    PrincipalId,
    TenantId,
)
from fyralis.objects import Mention
from tests.evidence.conftest import candidate, source_descriptor


class _InjectedFailure(RuntimeError):
    pass


class _FailAt:
    def __init__(self, point: str) -> None:
        self._point = point

    def hit(self, point: str) -> None:
        if point == self._point:
            raise _InjectedFailure(point)


def _principal(tenant: TenantId, *compartments: str) -> PrincipalContext:
    return PrincipalContext(
        tenant_id=tenant,
        principal_id=PrincipalId("er-test"),
        compartments=frozenset(compartments),
        policy_version=1,
    )


def _commit(
    ledger: EvidenceLedger,
    tenant: TenantId,
    *,
    item: str,
    content: str,
    source_type: str = "slack",
    compartments: frozenset[str] = frozenset(),
    attributes: tuple[tuple[str, str], ...] | None = None,
) -> Evidence:
    descriptor = source_descriptor(
        tenant,
        "slack-acme",
        RevisionCapability.IMMUTABLE_EVENT,
    ).model_copy(update={"source_type": source_type})
    ledger.register_source(descriptor)
    evidence_candidate = candidate(
            tenant,
            "slack-acme",
            item,
            "r1",
            content=content,
            compartments=compartments,
        )
    if attributes is not None:
        evidence_candidate = evidence_candidate.model_copy(update={"attributes": attributes})
    return ledger.append(
        evidence_candidate,
        f"append-{item}",
    ).evidence


def _request(
    evidence: Evidence,
    principal: PrincipalContext,
    *,
    observations: tuple[MentionObservationInput, ...] | None = None,
    source_profile_id: str = "slack-user",
) -> RecordExtractionRequest:
    if observations is None:
        observations = extract_candidate_mentions(
            evidence.candidate,
            SLACK_USER_PROFILE,
            evidence_payload_digest=evidence.stable_payload_digest,
        ).observations
    return RecordExtractionRequest(
        tenant_id=evidence.candidate.tenant_id,
        evidence_id=evidence.evidence_id,
        source_profile_id=source_profile_id,
        source_profile_version=1,
        pipeline_version="entity-extraction-v1",
        configuration_digest="a" * 64,
        principal=principal,
        observations=observations,
    )


@pytest.fixture
def ledger(
    connection_factory: Callable[[], Connection[tuple[object, ...]]], instant: datetime
) -> EvidenceLedger:
    return EvidenceLedger(connection_factory, clock=FrozenClock(instant))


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


@pytest.mark.postgres
def test_record_replay_and_no_mention_are_immutable_terminal_receipts(
    store: EntityResolutionStore,
    ledger: EvidenceLedger,
    tenant: TenantId,
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
) -> None:
    viewer = _principal(tenant)
    evidence = _commit(ledger, tenant, item="native", content="<@U123> approved.")
    request = _request(evidence, viewer)

    receipt = store.record(request, "extract-native")
    replay = store.record(request, "extract-native")

    assert receipt == replay
    assert receipt.disposition == ExtractionDisposition.MENTIONS_OBSERVED
    assert len(receipt.observations) == 1
    assert receipt.observations[0].mention.text == "<@U123>"
    assert store.get_extraction(tenant, receipt.extraction_id, viewer) == receipt
    assert store.observations_for_evidence(tenant, evidence.evidence_id, viewer) == (
        receipt.observations[0],
    )

    no_mentions_evidence = _commit(
        ledger,
        tenant,
        item="none",
        content="No identity is present.",
    )
    no_mentions = store.record(
        _request(no_mentions_evidence, viewer, observations=()),
        "extract-none",
    )
    assert no_mentions.disposition == ExtractionDisposition.NO_MENTIONS
    assert no_mentions.observations == ()

    with connection_factory() as connection:
        counts = connection.execute(
            """
            SELECT
                (SELECT count(*) FROM entity_resolution.extraction_receipts),
                (SELECT count(*) FROM entity_resolution.mention_observations),
                (SELECT count(*) FROM objects.objects),
                (SELECT count(*) FROM objects.evidence_binding_decisions)
            """
        ).fetchone()
    assert counts == (2, 1, 0, 0)


@pytest.mark.postgres
def test_changed_command_conflicts_and_invalid_spans_or_profiles_write_nothing(
    store: EntityResolutionStore,
    ledger: EvidenceLedger,
    tenant: TenantId,
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
) -> None:
    viewer = _principal(tenant)
    evidence = _commit(ledger, tenant, item="validation", content="<@U123> approved.")
    request = _request(evidence, viewer)
    store.record(request, "extract-validation")

    changed = request.model_copy(update={"pipeline_version": "changed"})
    with pytest.raises(ExtractionCommandConflict, match="changed"):
        store.record(changed, "extract-validation")

    invalid_span = request.observations[0].model_copy(
        update={"mention": Mention(text="approved", start=0, end=8)}
    )
    with pytest.raises(EvidenceMentionMismatch, match="canonical Evidence"):
        store.record(
            request.model_copy(update={"observations": (invalid_span,)}),
            "extract-invalid-span",
        )

    invalid_rule = request.observations[0].model_copy(update={"source_rule_id": "unknown"})
    with pytest.raises(SourceIdentityProfileMismatch, match="outside"):
        store.record(
            request.model_copy(update={"observations": (invalid_rule,)}),
            "extract-invalid-rule",
        )

    forged_digest = request.observations[0].model_copy(
        update={"source_annotation_digest": "f" * 64}
    )
    with pytest.raises(SourceIdentityProfileMismatch, match="canonical Evidence"):
        store.record(
            request.model_copy(update={"observations": (forged_digest,)}),
            "extract-forged-native",
        )

    with connection_factory() as connection:
        count = connection.execute(
            "SELECT count(*) FROM entity_resolution.extraction_receipts"
        ).fetchone()
    assert count == (1,)


@pytest.mark.postgres
def test_profile_must_match_the_evidence_source_descriptor(
    store: EntityResolutionStore,
    ledger: EvidenceLedger,
    tenant: TenantId,
) -> None:
    evidence = _commit(
        ledger,
        tenant,
        item="jira-typed",
        content="No identity is present.",
        source_type="jira",
    )

    with pytest.raises(SourceIdentityProfileMismatch, match="descriptor"):
        store.record(
            _request(evidence, _principal(tenant), observations=()),
            "extract-wrong-profile",
        )


@pytest.mark.postgres
def test_reads_reapply_evidence_access_and_cross_tenant_isolation(
    store: EntityResolutionStore,
    ledger: EvidenceLedger,
    tenant: TenantId,
) -> None:
    evidence = _commit(
        ledger,
        tenant,
        item="restricted",
        content="<@U123> approved.",
        compartments=frozenset({"security"}),
    )
    writer = _principal(tenant, "security")
    receipt = store.record(_request(evidence, writer), "extract-restricted")
    hidden = _principal(tenant)
    other = _principal(TenantId("tenant-other"), "security")

    assert store.get_extraction(tenant, receipt.extraction_id, hidden) is None
    assert store.observations_for_evidence(tenant, evidence.evidence_id, hidden) == ()
    assert store.get_extraction(tenant, receipt.extraction_id, other) is None
    assert store.observations_for_evidence(tenant, evidence.evidence_id, other) == ()
    with pytest.raises(EvidenceNotAccessible):
        store.record(_request(evidence, hidden), "extract-hidden")


@pytest.mark.postgres
def test_concurrent_identical_command_creates_one_receipt(
    store: EntityResolutionStore,
    ledger: EvidenceLedger,
    tenant: TenantId,
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
) -> None:
    evidence = _commit(ledger, tenant, item="concurrent", content="<@U123> approved.")
    request = _request(evidence, _principal(tenant))

    with ThreadPoolExecutor(max_workers=2) as executor:
        receipts = tuple(
            executor.map(
                lambda _: store.record(request, "extract-concurrent"),
                range(2),
            )
        )

    assert receipts[0] == receipts[1]
    with connection_factory() as connection:
        counts = connection.execute(
            """
            SELECT
                (SELECT count(*) FROM entity_resolution.extraction_receipts),
                (SELECT count(*) FROM entity_resolution.mention_observations)
            """
        ).fetchone()
    assert counts == (1, 1)


@pytest.mark.postgres
@pytest.mark.parametrize(
    "point",
    ("after_extraction_receipt_insert", "after_mention_observations_insert"),
)
def test_faults_roll_back_receipt_and_observations(
    point: str,
    ledger: EvidenceLedger,
    tenant: TenantId,
    instant: datetime,
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    postgres_database_url: str,
) -> None:
    evidence = _commit(ledger, tenant, item=f"fault-{point}", content="<@U123> approved.")
    store = EntityResolutionStore(
        connection_factory,
        ledger,
        ledger,
        clock=FrozenClock(instant),
        fault_injector=_FailAt(point),
    )

    with pytest.raises(_InjectedFailure, match=point):
        store.record(_request(evidence, _principal(tenant)), f"extract-fault-{point}")

    with psycopg.connect(postgres_database_url) as connection:
        counts = connection.execute(
            """
            SELECT
                (SELECT count(*) FROM entity_resolution.extraction_receipts),
                (SELECT count(*) FROM entity_resolution.mention_observations)
            """
        ).fetchone()
    assert counts == (0, 0)


@pytest.mark.postgres
def test_extraction_service_records_native_first_reconciliation_and_exact_replay(
    store: EntityResolutionStore,
    ledger: EvidenceLedger,
    tenant: TenantId,
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
) -> None:
    evidence = _commit(
        ledger,
        tenant,
        item="service-overlap",
        content="<@U123|Maya Singh> approved Atlas.",
    )
    viewer = _principal(tenant)
    request = ExtractEvidenceRequest(
        tenant_id=tenant,
        evidence_id=evidence.evidence_id,
        source_profile_id="slack-user",
        source_profile_version=1,
        principal=viewer,
    )
    service = MentionExtractionService(ledger, store)

    receipt = service.extract(request, "extract-service-overlap")
    replay = service.extract(request, "extract-service-overlap")

    assert receipt == replay
    assert tuple(item.mention.text for item in receipt.observations) == (
        "<@U123|Maya Singh>",
        "Atlas",
    )
    assert receipt.observations[0].extraction_method == ExtractionMethod.SOURCE_NATIVE
    assert receipt.observations[1].extraction_method == ExtractionMethod.GENERIC
    assert receipt.diagnostics[0].code == ExtractionDiagnosticCode.OVERLAPPING_GENERIC_DROPPED

    changed_service = MentionExtractionService(
        ledger,
        store,
        pipeline_version="entity-extraction-v2",
    )
    with pytest.raises(ExtractionCommandConflict, match="changed"):
        changed_service.extract(request, "extract-service-overlap")

    with connection_factory() as connection:
        counts = connection.execute(
            """
            SELECT
                (SELECT count(*) FROM objects.objects),
                (SELECT count(*) FROM objects.evidence_binding_decisions)
            """
        ).fetchone()
    assert counts == (0, 0)


@pytest.mark.postgres
def test_rejected_native_annotation_is_a_durable_no_binding_outcome(
    store: EntityResolutionStore,
    ledger: EvidenceLedger,
    tenant: TenantId,
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
) -> None:
    evidence = _commit(
        ledger,
        tenant,
        item="invalid-native",
        content="@octavia approved.",
        source_type="github",
        attributes=(("identity_annotations.v1", "not-json"),),
    )
    viewer = _principal(tenant)
    receipt = MentionExtractionService(ledger, store).extract(
        ExtractEvidenceRequest(
            tenant_id=tenant,
            evidence_id=evidence.evidence_id,
            source_profile_id="github-identity",
            source_profile_version=1,
            principal=viewer,
        ),
        "extract-invalid-native",
    )

    assert receipt.disposition == ExtractionDisposition.NO_MENTIONS
    assert receipt.observations == ()
    assert receipt.diagnostics[0].code == (
        ExtractionDiagnosticCode.MALFORMED_NATIVE_ANNOTATIONS
    )
    assert store.get_extraction(tenant, receipt.extraction_id, viewer) == receipt
    with connection_factory() as connection:
        counts = connection.execute(
            """
            SELECT
                (SELECT count(*) FROM objects.objects),
                (SELECT count(*) FROM objects.evidence_binding_decisions)
            """
        ).fetchone()
    assert counts == (0, 0)


@pytest.mark.postgres
def test_extraction_service_cannot_observe_restricted_evidence(
    store: EntityResolutionStore,
    ledger: EvidenceLedger,
    tenant: TenantId,
) -> None:
    evidence = _commit(
        ledger,
        tenant,
        item="service-restricted",
        content="Secret Atlas is blocked.",
        compartments=frozenset({"executive"}),
    )

    with pytest.raises(EvidenceNotAccessible):
        MentionExtractionService(ledger, store).extract(
            ExtractEvidenceRequest(
                tenant_id=tenant,
                evidence_id=evidence.evidence_id,
                source_profile_id="slack-user",
                source_profile_version=1,
                principal=_principal(tenant),
            ),
            "extract-service-restricted",
        )
