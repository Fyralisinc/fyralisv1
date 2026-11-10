from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

import psycopg
import pytest
from pydantic import SecretStr

from fyralis.app.gmail_access import GmailMessageAccessService
from fyralis.app.gmail_attachments import (
    GmailAttachmentAccessService,
    GmailAttachmentProjectionService,
)
from fyralis.app.gmail_documents import GmailMessageProjectionService
from fyralis.connectors.gmail import (
    GmailAcquisitionError,
    GmailAuthorizationModeV1,
    GmailGovernedAcquisitionWorker,
    GmailInstallationConfigV1,
    GmailMailboxCycleReceiptV1,
    GmailMailboxV1,
    GmailReadOnlyClientV1,
    PostgresGmailMailboxState,
    adapt_gmail_attachment_v1,
    adapt_gmail_message_v1,
    gmail_acquisition_installation_v1,
    gmail_mailbox_resource_v1,
    gmail_mailbox_resources_v1,
    normalize_gmail_message_bundle_v1,
    process_gmail_mailbox_cycle_v1,
    replay_gmail_attachment_payloads_v1,
)
from fyralis.connectors.http import SourceRuntimeCredentialV1
from fyralis.connectors.runtime import (
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    PostgresAcquisitionState,
    deserialize_raw_capture_message,
)
from fyralis.evidence import EvidenceLedger, RevisionCapability, SourceDescriptor
from fyralis.foundation import FrozenClock, PrincipalContext, PrincipalId
from fyralis.objects import ObjectRegistry
from tests.connectors.test_gmail_custody import FIXTURES, _configuration, _fixture
from tests.connectors.test_source_http import mock_source

NOW = datetime(2026, 10, 29, 15, 0, tzinfo=UTC)
MAILBOX = "operator@example.invalid"


def _raw(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def _message_page() -> bytes:
    return _raw(
        {
            "messages": [{"id": "message-003", "threadId": "thread-001"}],
            "resultSizeEstimate": 1,
        }
    )


def _history_page(*, deleted: bool = False, marker: str = "987654350") -> bytes:
    payload: dict[str, object] = {"historyId": marker}
    if deleted:
        payload["history"] = [
            {
                "id": marker,
                "messagesDeleted": [{"message": {"id": "message-003", "threadId": "thread-001"}}],
            }
        ]
    return _raw(payload)


def _label_history_page(marker: str = "987654350") -> bytes:
    return _raw(
        {
            "history": [
                {
                    "id": marker,
                    "labelsAdded": [
                        {
                            "labelIds": ["STARRED"],
                            "message": {"id": "message-003", "threadId": "thread-001"},
                        }
                    ],
                }
            ],
            "historyId": marker,
        }
    )


def _relabeled_message() -> bytes:
    value = json.loads(_fixture("message_full.json"))
    value["historyId"] = "987654350"
    value["labelIds"] = ["IMPORTANT", "INBOX", "STARRED"]
    return _raw(value)


def _profile(marker: str) -> bytes:
    return _raw(
        {
            "emailAddress": MAILBOX,
            "historyId": marker,
            "messagesTotal": 1,
            "threadsTotal": 1,
        }
    )


def _registered_worker(connection_factory, base_url: str, *, after_stage=None, **changes):
    configuration = _configuration(base_url).model_copy(update=changes)
    installation = gmail_acquisition_installation_v1(configuration)
    acquisition = PostgresAcquisitionState(connection_factory)
    acquisition.register_installation(installation, now=NOW)
    resource = gmail_mailbox_resource_v1(installation, mailbox_address=MAILBOX)
    acquisition.register_resource(resource, now=NOW)
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()
    mailbox_state = PostgresGmailMailboxState(connection_factory)
    worker = GmailGovernedAcquisitionWorker(
        state=acquisition,
        mailbox_state=mailbox_state,
        installation=installation,
        configuration=configuration,
        client=GmailReadOnlyClientV1(
            configuration,
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic-never-log")),
            credential_mailbox_address=MAILBOX,
            current_configuration=lambda: configuration,
        ),
        current_configuration=lambda: configuration,
        objects=objects,
        broker=broker,
        owner_id="gmail-governed-provider-free",
        live_poll_interval=timedelta(minutes=5),
        after_stage=after_stage,
    )
    return (
        worker,
        acquisition,
        mailbox_state,
        configuration,
        installation,
        resource,
        objects,
        broker,
    )


def test_full_sync_then_exact_history_delete_converges_mailbox_state(connection_factory) -> None:
    responses = [
        (200, {}, _fixture("profile.json")),
        (200, {}, _message_page()),
        (200, {}, _fixture("message_full.json")),
        (200, {}, _fixture("attachment.json")),
        (200, {}, _history_page(deleted=True)),
    ]
    with mock_source(responses) as (base_url, requests):
        worker, acquisition, mailbox_state, configuration, installation, resource, _, _ = (
            _registered_worker(connection_factory, base_url)
        )
        full = worker.process_one(now=NOW)
        active = mailbox_state.current(configuration, MAILBOX, "message-003")
        deleted = worker.process_one(now=NOW + timedelta(microseconds=1))

    assert full is not None and full.cursor.cycle_complete is False
    assert active is not None and active.lifecycle_state == "active"
    assert active.label_ids == ("IMPORTANT", "INBOX")
    assert deleted is not None and deleted.cursor.cycle_complete is True
    current = mailbox_state.current(configuration, MAILBOX, "message-003")
    assert current is not None and current.lifecycle_state == "deleted"
    assert current.history_id == "987654350"
    assert acquisition.cursor(installation, resource) == deleted.cursor
    assert len(requests) == 5


def test_restart_replays_custodied_discovery_before_advancing_cursor(connection_factory) -> None:
    stopped = False

    def stop_once(stage: str) -> None:
        nonlocal stopped
        if stage == "discovery_custody_recorded" and not stopped:
            stopped = True
            raise RuntimeError("synthetic post-custody crash")

    responses = [
        (200, {}, _fixture("profile.json")),
        (200, {}, _message_page()),
        (200, {}, _fixture("message_full.json")),
        (200, {}, _fixture("attachment.json")),
    ]
    with mock_source(responses) as (base_url, requests):
        setup = _registered_worker(connection_factory, base_url, after_stage=stop_once)
        (
            worker,
            acquisition,
            mailbox_state,
            configuration,
            installation,
            resource,
            objects,
            broker,
        ) = setup
        with pytest.raises(RuntimeError, match="post-custody crash"):
            worker.process_one(now=NOW)
        assert acquisition.cursor(installation, resource).cursor_version == 0
        result = worker.process_one(now=NOW + timedelta(microseconds=1))

    assert result is not None and result.cursor.cursor_version == 1
    assert mailbox_state.current(configuration, MAILBOX, "message-003") is not None
    assert [path for path, _ in requests if path.endswith("profile")] != []
    assert sum("/messages?" in path for path, _ in requests) == 1
    assert objects.write_count == 2
    assert broker.publish_count == 2


def test_restart_replays_mutations_idempotently_before_advancing_cursor(connection_factory) -> None:
    stopped = False

    def stop_once(stage: str) -> None:
        nonlocal stopped
        if stage == "mutations_classified" and not stopped:
            stopped = True
            raise RuntimeError("synthetic post-mutation crash")

    responses = [
        (200, {}, _fixture("profile.json")),
        (200, {}, _message_page()),
        (200, {}, _fixture("message_full.json")),
        (200, {}, _fixture("attachment.json")),
        (200, {}, _fixture("message_full.json")),
        (200, {}, _fixture("attachment.json")),
    ]
    with mock_source(responses) as (base_url, requests):
        (
            worker,
            acquisition,
            mailbox_state,
            configuration,
            installation,
            resource,
            _,
            _,
        ) = _registered_worker(connection_factory, base_url, after_stage=stop_once)
        with pytest.raises(RuntimeError, match="post-mutation crash"):
            worker.process_one(now=NOW)
        before = mailbox_state.current(configuration, MAILBOX, "message-003")
        assert before is not None
        assert acquisition.cursor(installation, resource).cursor_version == 0

        result = worker.process_one(now=NOW + timedelta(microseconds=1))

    after = mailbox_state.current(configuration, MAILBOX, "message-003")
    assert result is not None and result.cursor.cursor_version == 1
    assert after == before
    assert sum("/messages/message-003?" in path for path, _ in requests) == 2


def test_label_history_hydrates_current_state_without_rewriting_body_contract(
    connection_factory,
) -> None:
    responses = [
        (200, {}, _fixture("profile.json")),
        (200, {}, _message_page()),
        (200, {}, _fixture("message_full.json")),
        (200, {}, _fixture("attachment.json")),
        (200, {}, _label_history_page()),
        (200, {}, _relabeled_message()),
        (200, {}, _fixture("attachment.json")),
    ]
    with mock_source(responses) as (base_url, _):
        worker, _, mailbox_state, configuration, _, _, _, _ = _registered_worker(
            connection_factory, base_url
        )
        worker.process_one(now=NOW)
        before = mailbox_state.current(configuration, MAILBOX, "message-003")
        worker.process_one(now=NOW + timedelta(microseconds=1))

    after = mailbox_state.current(configuration, MAILBOX, "message-003")
    assert before is not None and after is not None
    assert before.custody_digest != after.custody_digest
    assert after.history_id == "987654350"
    assert after.label_ids == ("IMPORTANT", "INBOX", "STARRED")


def test_expired_history_runs_full_resync_without_deleting_absent_message(
    connection_factory,
) -> None:
    responses = [
        (200, {}, _fixture("profile.json")),
        (200, {}, _message_page()),
        (200, {}, _fixture("message_full.json")),
        (200, {}, _fixture("attachment.json")),
        (200, {}, _history_page(marker="987654350")),
        (404, {}, b'{"error":{"message":"expired"}}'),
        (200, {}, _profile("987654400")),
        (200, {}, _raw({"resultSizeEstimate": 0})),
    ]
    with mock_source(responses) as (base_url, _):
        worker, _, mailbox_state, configuration, _, _, _, _ = _registered_worker(
            connection_factory, base_url
        )
        worker.process_one(now=NOW)
        worker.process_one(now=NOW + timedelta(microseconds=1))
        recovered = worker.process_one(now=NOW + timedelta(minutes=5, microseconds=1))

    assert recovered is not None and recovered.cursor.cycle_complete is False
    current = mailbox_state.current(configuration, MAILBOX, "message-003")
    assert current is not None and current.lifecycle_state == "active"
    assert "987654400" in (recovered.cursor.cursor_value or "")


def test_ambiguous_get_failure_does_not_advance_or_infer_deletion(connection_factory) -> None:
    responses = [
        (200, {}, _fixture("profile.json")),
        (200, {}, _message_page()),
        (403, {}, b'{"error":{"message":"private policy"}}'),
    ]
    with mock_source(responses) as (base_url, _):
        worker, acquisition, mailbox_state, configuration, installation, resource, _, _ = (
            _registered_worker(connection_factory, base_url)
        )
        with pytest.raises(GmailAcquisitionError, match="access or existence is unknown"):
            worker.process_one(now=NOW)

    cursor = acquisition.cursor(installation, resource)
    assert cursor.cursor_version == 0
    assert mailbox_state.current(configuration, MAILBOX, "message-003") is None


def test_filtered_lifecycle_fails_closed_before_provider_reads(connection_factory) -> None:
    with mock_source([]) as (base_url, requests):
        worker, _, _, _, _, _, _, _ = _registered_worker(
            connection_factory, base_url, query="after:2026/01/01"
        )
        with pytest.raises(GmailAcquisitionError, match="coverage policy"):
            worker.process_one(now=NOW)
    assert requests == []


def test_fixture_path_remains_sanitized() -> None:
    assert FIXTURES.name == "contracts_v1"


def test_domain_worker_leases_only_its_credential_bound_mailbox(connection_factory) -> None:
    finance = "finance@example.invalid"
    responses = [
        (200, {}, _profile("987654500").replace(MAILBOX.encode(), finance.encode())),
        (200, {}, _raw({"resultSizeEstimate": 0})),
    ]
    with mock_source(responses) as (base_url, requests):
        base = _configuration(base_url)
        configuration = GmailInstallationConfigV1.model_validate(
            {
                **base.model_dump(mode="python"),
                "authorization_mode": GmailAuthorizationModeV1.DOMAIN_WIDE_DELEGATION,
                "selected_mailboxes": (
                    GmailMailboxV1(
                        email_address=MAILBOX,
                        owner_principal_id="principal:operator@example.invalid",
                    ),
                    GmailMailboxV1(
                        email_address=finance,
                        owner_principal_id="principal:finance@example.invalid",
                    ),
                ),
            },
            strict=True,
        )
        installation = gmail_acquisition_installation_v1(configuration)
        acquisition = PostgresAcquisitionState(connection_factory)
        acquisition.register_installation(installation, now=NOW)
        for resource in gmail_mailbox_resources_v1(installation, configuration):
            acquisition.register_resource(resource, now=NOW)
        result = GmailGovernedAcquisitionWorker(
            state=acquisition,
            mailbox_state=PostgresGmailMailboxState(connection_factory),
            installation=installation,
            configuration=configuration,
            client=GmailReadOnlyClientV1(
                configuration,
                SourceRuntimeCredentialV1(secret=SecretStr("synthetic-finance-token")),
                credential_mailbox_address=finance,
                current_configuration=lambda: configuration,
            ),
            current_configuration=lambda: configuration,
            objects=InMemoryRawObjectStore(),
            broker=InMemoryRawBroker(),
            owner_id="gmail-finance-worker",
        ).process_one(now=NOW)

    assert result is not None
    assert result.attempt.resource_id.endswith("finance%40example.invalid")
    assert all("operator%40example.invalid" not in path for path, _ in requests)


def test_worker_rejects_a_credential_mailbox_outside_current_selection(
    connection_factory,
) -> None:
    with mock_source([]) as (base_url, requests):
        configuration = _configuration(base_url)
        installation = gmail_acquisition_installation_v1(configuration)
        state = PostgresAcquisitionState(connection_factory)
        state.register_installation(installation, now=NOW)
        state.register_resource(
            gmail_mailbox_resource_v1(installation, mailbox_address=MAILBOX), now=NOW
        )
        worker = GmailGovernedAcquisitionWorker(
            state=state,
            mailbox_state=PostgresGmailMailboxState(connection_factory),
            installation=installation,
            configuration=configuration,
            client=GmailReadOnlyClientV1(
                configuration,
                SourceRuntimeCredentialV1(secret=SecretStr("synthetic-wrong-subject")),
                credential_mailbox_address="finance@example.invalid",
                current_configuration=lambda: configuration,
            ),
            current_configuration=lambda: configuration,
            objects=InMemoryRawObjectStore(),
            broker=InMemoryRawBroker(),
            owner_id="gmail-invalid-worker",
        )

        with pytest.raises(GmailAcquisitionError, match="credential mailbox is not selected"):
            worker.process_one(now=NOW)

    assert requests == []


def test_bounded_mailbox_cycle_continues_after_one_mailbox_failure(
    connection_factory,
) -> None:
    finance = "finance@example.invalid"
    responses = [
        (500, {}, b'{"error":{"message":"synthetic outage"}}'),
        (200, {}, _profile("987654500").replace(MAILBOX.encode(), finance.encode())),
        (200, {}, _raw({"resultSizeEstimate": 0})),
    ]
    with mock_source(responses) as (base_url, _):
        base = _configuration(base_url)
        configuration = GmailInstallationConfigV1.model_validate(
            {
                **base.model_dump(mode="python"),
                "authorization_mode": GmailAuthorizationModeV1.DOMAIN_WIDE_DELEGATION,
                "selected_mailboxes": (
                    GmailMailboxV1(
                        email_address=MAILBOX,
                        owner_principal_id="principal:operator@example.invalid",
                    ),
                    GmailMailboxV1(
                        email_address=finance,
                        owner_principal_id="principal:finance@example.invalid",
                    ),
                ),
            },
            strict=True,
        )
        installation = gmail_acquisition_installation_v1(configuration)
        state = PostgresAcquisitionState(connection_factory)
        state.register_installation(installation, now=NOW)
        for resource in gmail_mailbox_resources_v1(installation, configuration):
            state.register_resource(resource, now=NOW)

        def worker(mailbox: str) -> GmailGovernedAcquisitionWorker:
            return GmailGovernedAcquisitionWorker(
                state=state,
                mailbox_state=PostgresGmailMailboxState(connection_factory),
                installation=installation,
                configuration=configuration,
                client=GmailReadOnlyClientV1(
                    configuration,
                    SourceRuntimeCredentialV1(secret=SecretStr(f"synthetic-{mailbox}")),
                    credential_mailbox_address=mailbox,
                    current_configuration=lambda: configuration,
                ),
                current_configuration=lambda: configuration,
                objects=InMemoryRawObjectStore(),
                broker=InMemoryRawBroker(),
                owner_id=f"gmail-{mailbox}-worker",
            )

        receipt = process_gmail_mailbox_cycle_v1(
            (worker(MAILBOX), worker(finance)), now=NOW, max_mailboxes=2
        )

    assert type(receipt) is GmailMailboxCycleReceiptV1
    assert [(item.mailbox_address, item.status) for item in receipt.items] == [
        (finance, "processed"),
        (MAILBOX, "failed"),
    ]
    assert receipt.processed == 1
    assert receipt.failed == 1


def test_provider_free_cycle_reaches_visible_message_and_attachment_without_think(
    connection_factory, postgres_database_url: str
) -> None:
    responses = [
        (200, {}, _fixture("profile.json")),
        (200, {}, _message_page()),
        (200, {}, _fixture("message_normalization.json")),
        (200, {}, _fixture("attachment.json")),
    ]
    with mock_source(responses) as (base_url, _):
        worker, _, _, configuration, _, _, custody, broker = _registered_worker(
            connection_factory, base_url
        )
        assert worker.process_one(now=NOW) is not None

    message = next(
        deserialize_raw_capture_message(raw)
        for raw in broker.messages
        if deserialize_raw_capture_message(raw).resource_kind == "gmail_message_bundle"
    )
    raw_bundle = custody.read(message.object_key)
    dossier = normalize_gmail_message_bundle_v1(raw_bundle)
    parent = adapt_gmail_message_v1(dossier, configuration, revision_order=1)
    payload = replay_gmail_attachment_payloads_v1(raw_bundle, dossier)[0]
    child = adapt_gmail_attachment_v1(payload, dossier, parent, configuration, revision_order=1)
    evidence = EvidenceLedger(connection_factory, clock=FrozenClock(NOW))
    evidence.register_source(
        SourceDescriptor(
            tenant_id=configuration.tenant_id,
            source_instance_id=configuration.source_instance_id,
            descriptor_version=1,
            source_type="gmail",
            semantic_role="source-grounded mailbox message and attachment occurrences",
            authority_notes="provider-free exact Gmail custody",
            freshness_notes="one complete mailbox message revision",
            revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        )
    )
    registry = ObjectRegistry(connection_factory, evidence, clock=FrozenClock(NOW))
    grounding = PrincipalContext(
        tenant_id=configuration.tenant_id,
        principal_id=PrincipalId(parent.grounding_principal_id),
        policy_version=1,
    )
    parent_receipt = GmailMessageProjectionService(evidence, registry).project(
        parent, principal=grounding, command_id="gm8-parent-project"
    )
    child_receipt = GmailAttachmentProjectionService(evidence, registry).project(
        child, principal=grounding, command_id="gm8-child-project"
    )
    GmailMessageAccessService(evidence).apply_current(
        parent, configuration, observed_at=NOW, command_id="gm8-parent-access"
    )
    GmailAttachmentAccessService(evidence).apply_current(
        child, configuration, observed_at=NOW, command_id="gm8-child-access"
    )
    evidence_ids = frozenset(
        item.evidence_id
        for item in (
            *parent_receipt.document.inserted_evidence,
            *child_receipt.document.inserted_evidence,
        )
    )
    owner = PrincipalContext(
        tenant_id=configuration.tenant_id,
        principal_id=PrincipalId("principal:operator@example.invalid"),
        policy_version=1,
    )

    assert (
        evidence.visible_evidence_ids(configuration.tenant_id, evidence_ids, owner) == evidence_ids
    )
    assert (
        evidence.claim_outbox(
            configuration.tenant_id, "think-worker", 100, NOW + timedelta(minutes=1)
        )
        == ()
    )
    with psycopg.connect(postgres_database_url) as connection:
        assert connection.execute(
            "SELECT count(*) FROM evidence.route_outbox WHERE tenant_id=%s",
            (configuration.tenant_id,),
        ).fetchone() == (0,)
        assert connection.execute(
            "SELECT count(*) FROM evidence.route_readiness WHERE tenant_id=%s",
            (configuration.tenant_id,),
        ).fetchone() == (0,)
