from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

from fyralis.app.evidence_coordinator import (
    EvidenceCoordinatorWorker,
    PostgresPipelineDeliveryStore,
)
from fyralis.app.ingestion_composition import StaticIngestionCapabilitiesV1
from fyralis.app.jira_ingestion_capability import jira_v3_ingestion_capability
from fyralis.app.jira_installation_authority import (
    PostgresJiraInstallationAuthorityStore,
    jira_authority_digest_v1,
)
from fyralis.app.raw_normalizer import RawNormalizerWorker
from fyralis.connectors.runtime import (
    AcquisitionInstallationV1,
    DurableDeliveryReceiptV1,
    InMemoryNormalizationBroker,
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    PostgresAcquisitionState,
    RawCaptureCommandV3,
    RawDeliveryV1,
    capture_raw_page_v3,
    deserialize_raw_capture_message,
    ingestion_topic_v1,
)
from fyralis.evidence import EvidenceKind, EvidenceLedger, SourceDescriptor
from fyralis.foundation import AccessLabel, FrozenClock, SourceInstanceId, TenantId
from fyralis.ingestion import (
    IngestionCoordinator,
    ProducerVersionsV1,
    TrustedJiraAuthorityV1,
    TrustedJiraProjectAccessV1,
    TrustedSourceAuthorityV1,
    deserialize_normalized_envelope,
)

ROOT = Path(__file__).parents[2]
CAPTURED_AT = datetime(2026, 11, 3, 4, 5, 6, tzinfo=UTC)
FIXTURE = (
    (ROOT / "tests/connectors/fixtures/jira/trial_v2/issues_page_1.json").read_bytes().rstrip(b"\n")
)


class _RawConsumer:
    def __init__(self, delivery: RawDeliveryV1) -> None:
        self._delivery: RawDeliveryV1 | None = delivery
        self.commits: list[object] = []

    def poll(self) -> RawDeliveryV1 | None:
        delivery, self._delivery = self._delivery, None
        return delivery

    def commit(self, receipt: object) -> None:
        self.commits.append(receipt)


class _EvidenceConsumer:
    def __init__(self, delivery: RawDeliveryV1) -> None:
        self._delivery: RawDeliveryV1 | None = delivery
        self.commits: list[DurableDeliveryReceiptV1] = []

    def poll(self) -> RawDeliveryV1 | None:
        delivery, self._delivery = self._delivery, None
        return delivery

    def commit_durable(self, receipt: DurableDeliveryReceiptV1) -> None:
        self.commits.append(receipt)


def _authority(*, generation: int = 3) -> TrustedJiraAuthorityV1:
    tenant = TenantId("tenant-jira-v3")
    return TrustedJiraAuthorityV1(
        installation=TrustedSourceAuthorityV1(
            active=True,
            tenant_id=tenant,
            source_instance_id=SourceInstanceId("jira:synthetic-v3"),
            connector_installation_id="jira-v3-installation",
            installation_generation=generation,
            source_type="jira",
        ),
        allowed_project_ids=frozenset({"10001"}),
        accepted_project_access=(
            TrustedJiraProjectAccessV1(
                project_id="10001",
                access=AccessLabel(
                    tenant_id=tenant,
                    required_compartments=frozenset({"jira.project:10001"}),
                ),
            ),
        ),
        native_signal_type=None,
    )


def _descriptor() -> SourceDescriptor:
    value = SourceDescriptor.model_validate_json(
        (ROOT / "tests/ingestion/fixtures/jira/adapter_v1/source_descriptor.json").read_bytes(),
        strict=True,
    )
    return value.model_copy(
        update={
            "tenant_id": _authority().installation.tenant_id,
            "source_instance_id": _authority().installation.source_instance_id,
        }
    )


def seed_jira_v3_capability(
    connection_factory,
    *,
    raw_fixture: bytes = FIXTURE,
    resource_kind: str = "jira_project_issues",
    resource_id: str = "project/10001",
    installation_generation: int = 3,
) -> None:
    """Persist and replay the fixture through the complete V3 canonical pipeline."""
    authority = _authority(generation=installation_generation)
    trusted = authority.installation
    PostgresAcquisitionState(connection_factory).register_installation(
        AcquisitionInstallationV1(
            tenant_id=trusted.tenant_id,
            source_instance_id=trusted.source_instance_id,
            connector_installation_id=trusted.connector_installation_id,
            installation_generation=trusted.installation_generation,
            source_type="jira",
            authority_digest=jira_authority_digest_v1(authority),
            credential_reference="secret://synthetic/jira-v3",
            enabled=True,
        ),
        now=CAPTURED_AT,
    )
    authority_store = PostgresJiraInstallationAuthorityStore(connection_factory)
    authority_store.record(authority, recorded_at=CAPTURED_AT)
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(CAPTURED_AT))
    descriptor = _descriptor()
    ledger.register_source(descriptor)
    coordinator = IngestionCoordinator(connection_factory, ledger, clock=lambda: CAPTURED_AT)
    versions = ProducerVersionsV1(
        connector_version="jira-governed-v3",
        parser_version="jira-adf-v1",
        normalizer_version="jira-normalizer-v1",
    )
    capability = jira_v3_ingestion_capability(
        authority_store=authority_store,
        producer_versions=versions,
        descriptor_loader=lambda _authority: descriptor,
        coordinator=coordinator,
    )
    capabilities = StaticIngestionCapabilitiesV1((capability,))
    assert capabilities.sources == ("jira",)

    objects = InMemoryRawObjectStore()
    raw_broker = InMemoryRawBroker()
    command = RawCaptureCommandV3(
        tenant_id=trusted.tenant_id,
        source_instance_id=trusted.source_instance_id,
        connector_installation_id=trusted.connector_installation_id,
        installation_generation=trusted.installation_generation,
        capture_id="0123456789abcdef0123456789abcdef",
        captured_at=CAPTURED_AT,
        ingress_kind="jira_poll",
        resource_kind=resource_kind,
        resource_id=resource_id,
        stream_name=ingestion_topic_v1("raw", "jira"),
    )
    receipt = capture_raw_page_v3(
        command,
        SimpleNamespace(
            installation_generation=trusted.installation_generation,
            resource_kind=resource_kind,
            resource_id=resource_id,
            raw_response=raw_fixture,
            raw_digest=hashlib.sha256(raw_fixture).hexdigest(),
        ),
        objects=objects,
        broker=raw_broker,
    )
    delivery = RawDeliveryV1(
        stream_name=receipt.broker_receipt.stream_name,
        partition=receipt.broker_receipt.partition,
        offset=receipt.broker_receipt.offset,
        message=raw_broker.messages[receipt.broker_receipt.offset],
    )
    consumer = _RawConsumer(delivery)
    normalized_broker = InMemoryNormalizationBroker()
    worker = RawNormalizerWorker(
        consumer=consumer,
        objects=objects,
        broker=normalized_broker,
        registry=capabilities.raw_normalizers(),
    )

    normalization_receipt = worker.process_one()

    assert normalization_receipt is not None
    assert len(consumer.commits) == 1
    assert len(normalized_broker.messages) == 1
    envelope = deserialize_normalized_envelope(normalized_broker.messages[0].payload)
    assert envelope.normalized_at == CAPTURED_AT
    assert envelope.raw_lineage.raw_object_key.startswith("raw/v3/")
    if resource_kind == "jira_issue_comments":
        assert envelope.root.payload.kind is EvidenceKind.MESSAGE
        assert envelope.root.payload.source_item_key == "comment:30001"
    assert deserialize_raw_capture_message(delivery.message).captured_at == CAPTURED_AT

    normalized_delivery = RawDeliveryV1(
        stream_name=normalized_broker.messages[0].stream_name,
        partition=0,
        offset=11 + installation_generation - 3,
        message=normalized_broker.messages[0].payload,
    )
    evidence_consumer = _EvidenceConsumer(normalized_delivery)
    evidence_worker = EvidenceCoordinatorWorker(
        consumer=evidence_consumer,
        registry=capabilities.evidence_capabilities(),
        non_evidence_store=PostgresPipelineDeliveryStore(
            connection_factory, clock=lambda: CAPTURED_AT
        ),
        cluster_id="jira-v3-provider-free",
    )

    outcome = evidence_worker.process_one()

    assert outcome is not None
    assert outcome.outcome == "EVIDENCE_STORED_PENDING_GROUNDING"
    assert len(evidence_consumer.commits) == 1
    assert evidence_consumer.commits[0].outcome == "EVIDENCE_STORED_PENDING_GROUNDING"

    def heads():
        with connection_factory() as connection:
            installation = connection.execute(
                "SELECT connector_installation_id,installation_generation,active "
                "FROM ingestion.installation_authorization_heads"
            ).fetchall()
            scopes = connection.execute(
                "SELECT scope_kind,reference_namespace,reference_value,access_state,"
                "required_compartments FROM ingestion.scope_authorization_heads "
                "ORDER BY scope_kind,reference_value"
            ).fetchall()
            items = connection.execute(
                "SELECT source_item_key,lifecycle_state FROM ingestion.item_lifecycle_heads"
            ).fetchall()
            projects = connection.execute(
                "SELECT reference_namespace,reference_value,lifecycle_state "
                "FROM ingestion.primary_lifecycle_heads"
            ).fetchall()
        return installation, scopes, items, projects

    installed_heads = heads()
    item_key = envelope.root.payload.source_item_key
    assert installed_heads == (
        [(trusted.connector_installation_id, trusted.installation_generation, True)],
        [
            (
                "installation",
                "connector.installation.id",
                trusted.connector_installation_id,
                "allowed",
                [],
            ),
            ("item", "source.item.key", item_key, "allowed", ["jira.project:10001"]),
            ("primary", "jira.project.id", "10001", "allowed", ["jira.project:10001"]),
        ],
        [(item_key, "active")],
        [("jira.project.id", "10001", "active")],
    )

    restarted_consumer = _EvidenceConsumer(normalized_delivery)
    restarted = EvidenceCoordinatorWorker(
        consumer=restarted_consumer,
        registry=capabilities.evidence_capabilities(),
        non_evidence_store=PostgresPipelineDeliveryStore(
            connection_factory, clock=lambda: CAPTURED_AT
        ),
        cluster_id="jira-v3-provider-free",
    )
    assert restarted.process_one() == outcome
    assert restarted_consumer.commits == evidence_consumer.commits
    assert heads() == installed_heads


def test_jira_v3_capability_uses_captured_time_and_durable_authority(connection_factory) -> None:
    seed_jira_v3_capability(connection_factory)


def test_jira_v3_comment_reaches_canonical_owner_and_replays_without_duplicate_heads(
    connection_factory,
) -> None:
    page = json.loads(
        (ROOT / "tests/connectors/fixtures/jira/trial_v2/comments_20001_page_1.json").read_bytes()
    )
    page["comments"] = [page["comments"][0]]
    page["total"] = 1
    page["comments"][0].pop("author")
    page["comments"][0].pop("visibility")
    page["comments"][0].update(
        {"self": "https://synthetic.atlassian.net/comment/30001", "jsdPublic": False}
    )
    seed_jira_v3_capability(
        connection_factory,
        raw_fixture=json.dumps(page).encode(),
        resource_kind="jira_issue_comments",
        resource_id="project/10001/issue/20001",
    )
    with connection_factory() as connection:
        stored = connection.execute(
            "SELECT evidence_kind,source_item_key,source_locator,"
            "access_compartments,author_locator "
            "FROM evidence.items"
        ).fetchall()
        assert stored == [
            (
                "message",
                "comment:30001",
                "jira:issue:20001:comment:30001",
                ["jira.project:10001"],
                None,
            )
        ]


def test_jira_v3_inline_code_issue_reaches_canonical_and_replays(connection_factory):
    page = json.loads(FIXTURE)
    page["issues"][0]["fields"]["description"] = {
        "type": "doc",
        "version": 1,
        "content": [
            {
                "type": "paragraph",
                "content": [
                    {
                        "type": "text",
                        "text": "SYNTHETIC-INLINE-CODE-MARKER",
                        "marks": [{"type": "code"}],
                    }
                ],
            }
        ],
    }
    seed_jira_v3_capability(connection_factory, raw_fixture=json.dumps(page).encode())
    with connection_factory() as connection:
        rows = connection.execute("SELECT content FROM evidence.items").fetchall()
        assert len(rows) == 1
        assert "SYNTHETIC-INLINE-CODE-MARKER" in rows[0][0]


def test_jira_v3_observed_comment_visibility_withdraws_and_restores_unchanged_revision(
    connection_factory,
):

    import pytest

    from fyralis.app.source_prethink import ManagedSourcePreThinkWorker
    from fyralis.foundation import EvidenceId, PrincipalContext, PrincipalId
    from tests.app.test_managed_source_prethink_postgres import _healthy_lifecycle

    page = json.loads(
        (ROOT / "tests/connectors/fixtures/jira/trial_v2/comments_20001_page_1.json").read_bytes()
    )
    page["comments"] = [page["comments"][0]]
    page["total"] = 1
    original = json.dumps(page).encode()
    seed_jira_v3_capability(
        connection_factory,
        raw_fixture=original,
        resource_kind="jira_issue_comments",
        resource_id="project/10001/issue/20001",
    )
    authority = _authority()
    native = authority.installation
    lifecycle = _healthy_lifecycle(
        connection_factory,
        tenant=native.tenant_id,
        connector=native.connector_installation_id,
        scope="10001",
    )
    assert lifecycle.snapshot.installation_generation == 3
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(CAPTURED_AT))
    principal = PrincipalContext(
        tenant_id=native.tenant_id,
        principal_id=PrincipalId("jira-ingestion"),
        policy_version=1,
        compartments=frozenset({"jira.project:10001"}),
    )

    def ready():
        return ManagedSourcePreThinkWorker(
            connection_factory,
            tenant_id=native.tenant_id,
            source_instance_id=native.source_instance_id,
            connector_installation_id=native.connector_installation_id,
            source_type="jira",
            clock=FrozenClock(CAPTURED_AT),
        ).process_one()

    assert ready()["ready"] == 1
    with connection_factory() as connection:
        evidence_id, revision, content = connection.execute(
            "SELECT evidence_id,revision_key,content FROM evidence.items"
        ).fetchone()
    evidence_id = EvidenceId(evidence_id)
    assert ledger.get(native.tenant_id, evidence_id, principal) is not None
    authority_store = PostgresJiraInstallationAuthorityStore(connection_factory)
    capability = jira_v3_ingestion_capability(
        authority_store=authority_store,
        producer_versions=ProducerVersionsV1(
            connector_version="jira-governed-v3",
            parser_version="jira-adf-v1",
            normalizer_version="jira-normalizer-v1",
        ),
        descriptor_loader=lambda _: _descriptor(),
        coordinator=IngestionCoordinator(connection_factory, ledger, clock=lambda: CAPTURED_AT),
    )
    registry = StaticIngestionCapabilitiesV1((capability,))

    def deliver(raw, step):
        return _deliver_visibility_page(connection_factory, registry, native, raw, step)

    for step, reason in ((1, "restricted"), (3, "empty")):
        changed = json.loads(original)
        if reason == "restricted":
            changed["comments"][0]["visibility"] = {"type": "group", "value": "restricted"}
        else:
            changed["comments"][0]["body"] = {"type": "doc", "version": 1, "content": []}
        withdrawn = deliver(json.dumps(changed).encode(), step)
        assert len(withdrawn) == 1
        assert ledger.get(native.tenant_id, evidence_id, principal) is None
        # Replaying an old visible capture cannot reopen current access.
        deliver(original, 0)
        assert ledger.get(native.tenant_id, evidence_id, principal) is None
        restored = deliver(original, step + 1)
        assert len(restored) == 1
        assert ready()["ready"] == 1
        assert ledger.get(native.tenant_id, evidence_id, principal) is not None
        # Explicit old authority controls remain rejected after newer visibility restoration.
        from fyralis.app.jira_authority import JiraAuthorizationProjector

        with pytest.raises(ValueError, match="stale"):
            JiraAuthorizationProjector(connection_factory).observe(withdrawn[0], authority)
    with connection_factory() as connection:
        assert connection.execute("SELECT revision_key,content FROM evidence.items").fetchall() == [
            (revision, content)
        ]
        assert connection.execute(
            "SELECT lifecycle_state FROM ingestion.item_lifecycle_heads"
        ).fetchone() == ("active",)
        assert connection.execute("SELECT count(*) FROM evidence.items").fetchone() == (1,)


def _deliver_visibility_page(
    connection_factory, registry, native, raw, step, *, resource_kind="jira_issue_comments"
):
    objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()
    command = RawCaptureCommandV3(
        tenant_id=native.tenant_id,
        source_instance_id=native.source_instance_id,
        connector_installation_id=native.connector_installation_id,
        installation_generation=3,
        capture_id=f"{step:032x}",
        captured_at=CAPTURED_AT + timedelta(minutes=step),
        ingress_kind="jira_poll",
        resource_kind=resource_kind,
        resource_id="project/10001/issue/20001",
        stream_name=ingestion_topic_v1("raw", "jira"),
    )
    capture_raw_page_v3(
        command,
        SimpleNamespace(
            installation_generation=3,
            raw_response=raw,
            raw_digest=hashlib.sha256(raw).hexdigest(),
        ),
        objects=objects,
        broker=broker,
    )
    normal = InMemoryNormalizationBroker()
    worker = RawNormalizerWorker(
        consumer=_RawConsumer(
            RawDeliveryV1(
                stream_name=command.stream_name,
                partition=0,
                offset=step,
                message=broker.messages[0],
            )
        ),
        objects=objects,
        broker=normal,
        registry=registry.raw_normalizers(),
    )
    assert worker.process_one() is not None
    envelopes = []
    for position, message in enumerate(normal.messages):
        if message.stream_name != ingestion_topic_v1("normalized", "jira"):
            continue
        delivery = RawDeliveryV1(
            stream_name=message.stream_name,
            partition=0,
            offset=100 + 10 * step + position,
            message=message.payload,
        )
        consumer = _EvidenceConsumer(delivery)
        outcome = EvidenceCoordinatorWorker(
            consumer=consumer,
            registry=registry.evidence_capabilities(),
            non_evidence_store=PostgresPipelineDeliveryStore(
                connection_factory, clock=lambda: CAPTURED_AT
            ),
            cluster_id="jira-comment-visibility",
        ).process_one()
        assert outcome is not None and len(consumer.commits) == 1
        envelopes.append(deserialize_normalized_envelope(message.payload))
    return envelopes


def test_known_issue_and_complete_comment_absence_recover_through_native_v3(connection_factory):
    from fyralis.app.source_prethink import ManagedSourcePreThinkWorker
    from fyralis.connectors.jira.observation import (
        JiraKnownIssueObservationV1,
        serialize_jira_known_issue_observation_v1,
    )
    from fyralis.foundation import EvidenceId, PrincipalContext, PrincipalId
    from tests.app.test_managed_source_prethink_postgres import _healthy_lifecycle
    from tests.connectors.test_jira_known_observation import comments, metadata

    seed_jira_v3_capability(connection_factory)
    authority = _authority()
    native = authority.installation
    _healthy_lifecycle(
        connection_factory,
        tenant=native.tenant_id,
        connector=native.connector_installation_id,
        scope="10001",
    )
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(CAPTURED_AT))
    principal = PrincipalContext(
        tenant_id=native.tenant_id,
        principal_id=PrincipalId("jira-ingestion"),
        policy_version=1,
        compartments=frozenset({"jira.project:10001"}),
    )
    capability = jira_v3_ingestion_capability(
        authority_store=PostgresJiraInstallationAuthorityStore(connection_factory),
        producer_versions=ProducerVersionsV1(
            connector_version="jira-governed-v3",
            parser_version="jira-adf-v1",
            normalizer_version="jira-normalizer-v1",
        ),
        descriptor_loader=lambda _: _descriptor(),
        coordinator=IngestionCoordinator(connection_factory, ledger, clock=lambda: CAPTURED_AT),
    )
    registry = StaticIngestionCapabilitiesV1((capability,))

    def ready():
        worker = ManagedSourcePreThinkWorker(
            connection_factory,
            tenant_id=native.tenant_id,
            source_instance_id=native.source_instance_id,
            connector_installation_id=native.connector_installation_id,
            source_type="jira",
            clock=FrozenClock(CAPTURED_AT),
        )
        for _ in range(4):
            result = worker.process_one()
            if result is None:
                break

    def deliver(
        step, *, status=200, ids=("30001",), prior=(), complete=True, total=None, restore=False
    ):
        value = JiraKnownIssueObservationV1(
            issue_id="20001",
            project_id="10001",
            metadata_status=status,
            metadata_body=metadata()[2].decode() if status == 200 else None,
            comments_status=200 if status == 200 else None,
            comments_body=comments(ids, total=total).decode() if status == 200 else None,
            complete=complete,
            restore_issue_access=restore,
            prior_comment_ids=prior,
            observed_comment_ids=tuple(sorted(ids)) if status == 200 else (),
        )
        raw = serialize_jira_known_issue_observation_v1(value, maximum_bytes=4_194_304)
        return _deliver_visibility_page(
            connection_factory,
            registry,
            native,
            raw,
            step,
            resource_kind="jira_known_issue_observation",
        )

    ready()
    deliver(1)
    ready()
    with connection_factory() as connection:
        identities = dict(
            connection.execute("SELECT source_item_key,evidence_id FROM evidence.items").fetchall()
        )
        initial = connection.execute(
            "SELECT source_item_key,revision_key,content FROM evidence.items "
            "ORDER BY source_item_key"
        ).fetchall()
    ticket = EvidenceId(identities["20001"])
    comment = EvidenceId(identities["comment:30001"])
    assert ledger.get(native.tenant_id, ticket, principal) and ledger.get(
        native.tenant_id, comment, principal
    )
    # Incomplete inventories do not withdraw unobserved comments.
    partial = deliver(2, ids=("30002",), prior=("30001",), complete=False, total=2)
    assert all(
        getattr(envelope.root.payload, "access_state", None) != "unknown" for envelope in partial
    )
    assert ledger.get(native.tenant_id, comment, principal)
    deliver(3, ids=(), prior=("30001",))
    assert ledger.get(native.tenant_id, comment, principal) is None
    assert ledger.get(native.tenant_id, ticket, principal)
    deliver(4)
    ready()
    assert ledger.get(native.tenant_id, comment, principal)
    for step, status in ((5, 403), (7, 404)):
        output = deliver(step, status=status, prior=("30001",))
        assert len(output) == 2
        assert ledger.get(native.tenant_id, ticket, principal) is None
        assert ledger.get(native.tenant_id, comment, principal) is None
        deliver(step + 1, restore=True)
        ready()
        assert ledger.get(native.tenant_id, ticket, principal) and ledger.get(
            native.tenant_id, comment, principal
        )
    with connection_factory() as connection:
        assert (
            connection.execute(
                "SELECT source_item_key,revision_key,content FROM evidence.items "
                "WHERE source_item_key IN ('20001','comment:30001') ORDER BY source_item_key"
            ).fetchall()
            == initial
        )
        assert connection.execute(
            "SELECT DISTINCT lifecycle_state FROM ingestion.item_lifecycle_heads"
        ).fetchall() == [("active",)]
