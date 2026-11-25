"""Governed acquisition -> durable media group -> native State/Learning -> current source reads."""

import hashlib
import json
from datetime import timedelta
from pathlib import Path

import pytest
from psycopg.types.json import Jsonb

from fyralis.app import compose_runtime
from fyralis.app.human_inquiry_qualification import CHECKS, HumanInquiryDispatchGate, source_files
from fyralis.app.human_inquiry_worker import HumanInquiryWorker
from fyralis.app.media_worker import MediaContributionWorker
from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.app.slack_ingestion_capability import slack_v3_ingestion_capability
from fyralis.app.slack_installation_authority import (
    PostgresSlackInstallationAuthorityStore,
    slack_authority_digest_v1,
)
from fyralis.connectors import RawDeliveryV1
from fyralis.connectors.runtime import (
    InMemoryRawObjectStore,
    InMemoryRawBroker,
    PostgresAcquisitionState,
    deserialize_raw_capture_message,
)
from fyralis.connectors.slack import (
    SlackGovernedAcquisitionWorker,
    SlackResourceClientV1,
    slack_acquisition_installation_v1,
    slack_incremental_public_resources_v1,
)
from fyralis.evidence import EvidenceLedger, SourceDescriptor, RevisionCapability
from fyralis.foundation import FrozenClock, PrincipalContext
from fyralis.ingestion import IngestionCoordinator
from fyralis.objects import ObjectKind
from tests.app.test_slack_v3_ingestion_capability import _RawConsumer
from tests.capabilities.test_human_inquiry_loop import HumanLearning
from tests.capabilities.test_inquiry_loop import NoModel, observed
from tests.capabilities.test_media_inquiry_loop import GroupIntake, VOICE
from tests.connectors.test_media_reading_core import audio, FakeSpeechTransport
from tests.connectors.test_slack_governed_acquisition import _config, _credential, _fixture, NOW
from tests.connectors.test_source_http import mock_source
from tests.retrieval.conftest import register_object


@pytest.mark.parametrize("withdrawal", ["generation", "channel"])
@pytest.mark.parametrize("scoped", [False, True])
def test_slack_voice_acquisition_learning_original_withdrawal_restore_and_restart(
    connection_factory, tmp_path, withdrawal, scoped
):
    data = audio()
    timestamp = "1790869700.000000"
    parent = {
        "type": "message",
        "subtype": "file_share",
        "ts": timestamp,
        "text": "",
        "user": "U-MAYA",
        "files": [{"id": "F-SYNTHETIC", "title": "Alpen release", "mimetype": "audio/wav"}],
    }
    history = json.dumps(
        {
            "ok": True,
            "messages": [parent],
            "has_more": False,
            "response_metadata": {"next_cursor": ""},
        }
    ).encode()
    responses = [
        (200, {}, _fixture("auth.json")),
        (200, {}, history),
        (200, {}, b"placeholder"),
        (200, {"Content-Type": "audio/wav"}, data),
    ]
    store = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()
    with mock_source(responses) as (base_url, requests):
        config = _config(base_url)
        authority = config.authority
        responses[2] = (
            200,
            {},
            json.dumps(
                {
                    "ok": True,
                    "file": {
                        "id": "F-SYNTHETIC",
                        "size": len(data),
                        "url_private_download": base_url + "/files/F-SYNTHETIC/download",
                    },
                }
            ).encode(),
        )
        installation = slack_acquisition_installation_v1(
            authority,
            authority_digest=slack_authority_digest_v1(authority),
            credential_reference="secret://synthetic/slack/media",
        )
        state = PostgresAcquisitionState(connection_factory)
        state.register_installation(installation, now=NOW)
        state.register_resource(
            slack_incremental_public_resources_v1(
                installation,
                authority=authority,
                range_start=NOW - timedelta(minutes=10),
                range_end=NOW,
            )[0],
            now=NOW,
        )
        acquire = SlackGovernedAcquisitionWorker(
            state=state,
            installation=installation,
            client=SlackResourceClientV1(
                config, _credential(), current_authority=lambda: authority
            ),
            objects=store,
            broker=broker,
            owner_id="native-media",
        )
        assert acquire.process_one(now=NOW) is not None
        assert acquire.process_one(now=NOW + timedelta(seconds=1)) is not None
    assert len(requests) == 4
    authority_store = PostgresSlackInstallationAuthorityStore(connection_factory)
    authority_store.record(authority, recorded_at=NOW)
    descriptor = SourceDescriptor(
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        descriptor_version=1,
        source_type="slack",
        semantic_role="captured source",
        authority_notes="trusted conversation scope; not verified event performance",
        freshness_notes="source timestamps",
        revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
    )
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(NOW))
    ledger.register_source(descriptor)
    capability = slack_v3_ingestion_capability(
        authority_store=authority_store,
        descriptor_loader=lambda _: descriptor,
        coordinator=IngestionCoordinator(
            connection_factory,
            ledger,
            clock=lambda: NOW,
            accepted_normalizer_version="slack-governed-v1",
        ),
        media_objects=store,
    )
    for offset, raw_message in enumerate(broker.messages):
        message = deserialize_raw_capture_message(raw_message)
        raw = store.read(message.object_key)
        outputs = capability.raw_normalizer.normalizer(
            message,
            raw,
            RawDeliveryV1(
                stream_name=message.stream_name, partition=0, offset=offset, message=raw_message
            ),
        )
        assert outputs
    learning = HumanLearning()
    app = compose_runtime(
        connection_factory,
        NoModel(),
        identity_model=NoModel(),
        scientific_learning_model=learning,
        clock=FrozenClock(NOW),
        media_objects=store,
    )
    principal = PrincipalContext(
        tenant_id=authority.tenant_id,
        principal_id="reader",
        compartments=authority.public_channels[0].access.required_compartments,
        policy_version=1,
    )
    company = register_object(
        app.objects, principal.tenant_id, "Alpen", "company", kind=ObjectKind.ORGANIZATION
    )
    maya = register_object(
        app.objects, principal.tenant_id, "Maya", "engineer", kind=ObjectKind.PERSON
    )
    observed(
        app,
        principal,
        company,
        "Alpen: Maya works on releases. Completion and approval differ.",
        "slack-media-context",
        (maya,),
    )
    from fyralis.app.media_reading import CliMediaReader

    calls = []

    def reader(**kwargs):
        def reply(_):
            calls.append(True)
            return {
                "units": [
                    {
                        "unit": 1,
                        "coverage": "limited",
                        "limitations": ["Native authored fixture"],
                        "fragments": [{"kind": "text", "text": VOICE}],
                    }
                ]
            }

        return CliMediaReader(speech=FakeSpeechTransport(reply), **kwargs)

    root = Path(__file__).resolve().parents[2]
    proof = tmp_path / "control.json"
    proof.write_text(
        json.dumps(
            {
                "schema_version": "human-inquiry-native-proof-v1",
                "checks": dict.fromkeys(CHECKS, True),
                "source_files": source_files(root),
            }
        )
    )
    result = MediaContributionWorker(
        app.media, native_proof=proof, authorized=True, reader_factory=reader
    ).run_once(principal)
    assert result["items"][0]["status"] == "published"
    submission = result["items"][0]["submission_id"]
    saved = app.media.status(principal, submission)
    intake = GroupIntake()
    worker = HumanInquiryWorker(
        app.human_inquiries,
        SharedIdentityBatchRunner(app, intake, app.config),
        authorized=True,
        dispatch_gate=HumanInquiryDispatchGate(proof, root),
        owner_object_ids=frozenset({company.object_id}) if scoped else None,
    )
    # The source has no preselected owner. Only its exact processing identity may
    # continue, even when the worker is installed with a company-report scope.
    assert worker.run_once(principal.model_copy(update={"policy_version": 2}))["items"] == []
    if scoped:
        from fyralis.app.authorization import AuthorizationCoordinator, InstallationAuthorizationV1

        def pending_authority(version, active):
            AuthorizationCoordinator(connection_factory).record_installation(
                InstallationAuthorizationV1(
                    tenant_id=principal.tenant_id,
                    source_instance_id=authority.source_instance_id,
                    connector_installation_id=authority.connector_installation_id,
                    installation_generation=authority.installation_generation,
                    authority_version=version,
                    active=active,
                )
            )

        pending_authority(4, False)
        with pytest.raises(PermissionError):
            worker.run_once(principal)
        assert intake.calls == 0
        pending_authority(5, True)
    done = worker.run_once(principal)
    assert done["items"][0]["status"] == "complete"
    assert "compatibility check" in str(learning.contexts[-1].source_read_pages)
    assert learning.calls == 1 and len(calls) == 1
    identifier = saved.uploads[0].upload_id
    assert app.media.original(principal, identifier)[1] == data
    original = saved.evidence_ids[0]
    assert app.evidence.get(principal.tenant_id, original, principal) is not None
    # The same current authority heads gate text, derived State grounding and original bytes.
    from fyralis.app.authorization import AuthorizationCoordinator, InstallationAuthorizationV1

    authorization = AuthorizationCoordinator(connection_factory)

    def set_authority(version, active):
        authorization.record_installation(
            InstallationAuthorizationV1(
                tenant_id=principal.tenant_id,
                source_instance_id=authority.source_instance_id,
                connector_installation_id=authority.connector_installation_id,
                installation_generation=authority.installation_generation,
                authority_version=version,
                active=active,
            )
        )

    set_authority(6 if scoped else 4, False)
    assert app.evidence.get(principal.tenant_id, original, principal) is None
    with pytest.raises(PermissionError):
        app.media.original(principal, identifier)
    set_authority(7 if scoped else 5, True)
    assert app.media.original(principal, identifier)[1] == data
    assert worker.run_once(principal)["items"] == [] and len(calls) == 1

    # Signed file lifecycle events withdraw old readings, reacquire and publish a fresh revision.
    import hmac
    from pydantic import SecretStr
    from fyralis.connectors.slack import capture_verified_slack_event_v1

    secret = SecretStr("synthetic-file-events")

    def event(kind, number):
        at = NOW + timedelta(seconds=number)
        body = json.dumps(
            {
                "type": "event_callback",
                "team_id": authority.workspace_id,
                "event_id": f"Ev-file-{number}",
                "event_time": int(at.timestamp()),
                "event": {
                    "type": kind,
                    "file_id": "F-SYNTHETIC",
                    "channel_id": authority.public_channels[0].channel_id,
                    "event_ts": str(at.timestamp()),
                },
            }
        ).encode()
        stamp = str(int(at.timestamp()))
        signature = (
            "v0="
            + hmac.new(
                secret.get_secret_value().encode(),
                b"v0:" + stamp.encode() + b":" + body,
                hashlib.sha256,
            ).hexdigest()
        )
        capture_verified_slack_event_v1(
            authority,
            headers={"X-Slack-Request-Timestamp": stamp, "X-Slack-Signature": signature},
            body=body,
            signing_secret=secret,
            now=at,
            current_authority=lambda: authority,
            objects=store,
            broker=broker,
        )
        encoded = broker.messages[-1]
        message = deserialize_raw_capture_message(encoded)
        capability.raw_normalizer.normalizer(
            message,
            store.read(message.object_key),
            RawDeliveryV1(
                stream_name=message.stream_name,
                partition=0,
                offset=len(broker.messages),
                message=encoded,
            ),
        )
        return message, encoded

    event("file_unshared", 10)
    assert app.evidence.get(principal.tenant_id, original, principal) is None
    with pytest.raises(PermissionError):
        app.media.original(principal, identifier)
    refresh, encoded = event("file_shared", 11)
    with connection_factory() as c:
        before = c.execute(
            "SELECT count(*) FROM semantic_runs.human_request_events WHERE media_state IS NOT NULL"
        ).fetchone()[0]
    capability.raw_normalizer.normalizer(
        refresh,
        store.read(refresh.object_key),
        RawDeliveryV1(stream_name=refresh.stream_name, partition=0, offset=100, message=encoded),
    )
    with connection_factory() as c:
        assert (
            c.execute(
                "SELECT count(*) FROM semantic_runs.human_request_events WHERE media_state IS NOT NULL"
            ).fetchone()[0]
            == before
        )
    # Replaying the old history cannot reactivate its obsolete attachment binding.
    old = deserialize_raw_capture_message(broker.messages[0])
    capability.raw_normalizer.normalizer(
        old,
        store.read(old.object_key),
        RawDeliveryV1(
            stream_name=old.stream_name, partition=0, offset=101, message=broker.messages[0]
        ),
    )
    responses = [
        (200, {}, _fixture("auth.json")),
        (200, {}, b"placeholder"),
        (200, {"Content-Type": "audio/wav"}, data),
    ]
    with mock_source(responses) as (base_url, requests):
        responses[1] = (
            200,
            {},
            json.dumps(
                {
                    "ok": True,
                    "file": {
                        "id": "F-SYNTHETIC",
                        "size": len(data),
                        "url_private_download": base_url + "/files/F-SYNTHETIC/download",
                    },
                }
            ).encode(),
        )
        acquire = SlackGovernedAcquisitionWorker(
            state=state,
            installation=installation,
            client=SlackResourceClientV1(
                _config(base_url), _credential(), current_authority=lambda: authority
            ),
            objects=store,
            broker=broker,
            owner_id="refresh-native",
        )
        assert acquire.process_one(now=NOW + timedelta(seconds=20)) is not None
    fresh = deserialize_raw_capture_message(broker.messages[-1])
    capability.raw_normalizer.normalizer(
        fresh,
        store.read(fresh.object_key),
        RawDeliveryV1(
            stream_name=fresh.stream_name, partition=0, offset=102, message=broker.messages[-1]
        ),
    )
    result = MediaContributionWorker(
        app.media, native_proof=proof, authorized=True, reader_factory=reader
    ).run_once(principal)
    assert result["items"][0]["status"] == "published"
    current = app.media.status(principal, result["items"][0]["submission_id"])
    assert current.evidence_ids != saved.evidence_ids
    all_originals = (*saved.evidence_ids, *current.evidence_ids)
    assert app.evidence.visible_ids(
        principal.tenant_id, all_originals, principal
    ) == frozenset(current.evidence_ids)
    assert app.media.original(principal, current.uploads[0].upload_id)[1] == data
    assert app.evidence.get(principal.tenant_id, original, principal) is None
    assert len(calls) == 2
    # New installation generations and removed channels must not revive prior derived text.
    if withdrawal == "generation":
        authorization.record_installation(
            InstallationAuthorizationV1(
                tenant_id=principal.tenant_id,
                source_instance_id=authority.source_instance_id,
                connector_installation_id=authority.connector_installation_id,
                installation_generation=authority.installation_generation + 1,
                authority_version=8 if scoped else 6,
                active=True,
            )
        )
    else:
        from fyralis.app.authorization import PrimaryLifecycleAuthorizationV1

        authorization.record_primary_lifecycle(
            PrimaryLifecycleAuthorizationV1(
                tenant_id=principal.tenant_id,
                source_instance_id=authority.source_instance_id,
                reference_namespace="slack.channel.id",
                reference_value=authority.public_channels[0].channel_id,
                authority_version=6,
                lifecycle_state="removed",
            )
        )
    assert app.evidence.get(principal.tenant_id, current.evidence_ids[0], principal) is None
    assert not app.evidence.visible_ids(principal.tenant_id, all_originals, principal)
    with pytest.raises(PermissionError):
        app.media.original(principal, current.uploads[0].upload_id)
