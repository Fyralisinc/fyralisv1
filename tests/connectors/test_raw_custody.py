import hashlib
from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from fyralis.connectors.jira import (
    InMemoryJiraAcquisitionState,
    JiraCheckpointConflict,
    JiraInstallationConfigV1,
    poll_jira_pages_v1,
)
from fyralis.connectors.runtime import (
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    RawCaptureCommandV1,
    RawCustodyConflict,
    RawCustodyError,
    RawCustodyReceiptV1,
    capture_raw_page_v1,
    raw_broker_message_bytes_v1,
)
from tests.support.connectors_jira_acquisition_runtime import client, config, fixture, mock_jira

NOW = datetime(2026, 9, 3, 8, 0, tzinfo=UTC)


def acquired_page():
    with mock_jira([(200, {}, fixture("page_1.json"))]) as (base_url, _):
        configuration = config(base_url)
        state = InMemoryJiraAcquisitionState()
        state.activate_installation(configuration)
        lease = state.acquire_lease(
            configuration, owner_id="poller-a", now=NOW, ttl=timedelta(seconds=30)
        )
        page = poll_jira_pages_v1(
            client(configuration), configuration=configuration, state=state, lease=lease, now=NOW
        )[0]
    return configuration, state, lease, page


def command(configuration: JiraInstallationConfigV1) -> RawCaptureCommandV1:
    return RawCaptureCommandV1(
        tenant_id=configuration.tenant_id,
        source_instance_id=configuration.source_instance_id,
        connector_installation_id=configuration.connector_installation_id,
        installation_generation=configuration.installation_generation,
        capture_id="0123456789abcdef0123456789abcdef",
        ingress_kind="jira_poll",
        stream_name="raw.synthetic.v1",
    )


def test_cursor_advances_only_after_immutable_object_and_broker_receipts() -> None:
    configuration, state, lease, page = acquired_page()
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()

    receipt = capture_raw_page_v1(command(configuration), page, objects=objects, broker=broker)
    checkpoint = state.commit_raw_custody(
        configuration, lease=lease, page=page, receipt=receipt, now=NOW
    )

    assert objects.read(receipt.object_receipt.object_key) == page.raw_response
    assert receipt.object_receipt.content_digest == page.raw_digest
    assert receipt.broker_receipt.message_digest == receipt.raw_message_digest
    assert page.raw_response not in broker.messages[0]
    assert checkpoint.next_page_token == page.next_page_token


@pytest.mark.parametrize("failure", ["object", "broker"])
def test_failure_before_complete_custody_does_not_advance_cursor(failure: str) -> None:
    configuration, state, _lease, page = acquired_page()
    objects = InMemoryRawObjectStore(fail_writes=failure == "object")
    broker = InMemoryRawBroker(fail_publishes=failure == "broker")

    with pytest.raises(RawCustodyError):
        capture_raw_page_v1(command(configuration), page, objects=objects, broker=broker)
    assert state.checkpoint(configuration).page_ordinal == 0
    assert broker.messages == ()


def test_retry_is_idempotent_but_same_capture_id_with_different_bytes_conflicts() -> None:
    configuration, _, _, page = acquired_page()
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()
    first = capture_raw_page_v1(command(configuration), page, objects=objects, broker=broker)
    replay = capture_raw_page_v1(command(configuration), page, objects=objects, broker=broker)

    assert replay == first
    assert objects.write_count == 1
    assert broker.publish_count == 1
    changed_bytes = page.raw_response + b" "
    changed = page.model_copy(
        update={
            "raw_response": changed_bytes,
            "raw_digest": hashlib.sha256(changed_bytes).hexdigest(),
        }
    )
    with pytest.raises(RawCustodyConflict, match="capture identity"):
        capture_raw_page_v1(command(configuration), changed, objects=objects, broker=broker)
    assert broker.publish_count == 1


def test_cursor_rejects_forged_or_cross_tenant_custody_receipt() -> None:
    configuration, state, lease, page = acquired_page()
    receipt = capture_raw_page_v1(
        command(configuration), page, objects=InMemoryRawObjectStore(), broker=InMemoryRawBroker()
    )
    forged = receipt.model_copy(update={"tenant_id": "tenant-other"})
    with pytest.raises(JiraCheckpointConflict, match="custody receipt"):
        state.commit_raw_custody(configuration, lease=lease, page=page, receipt=forged, now=NOW)

    forged_stream = receipt.model_copy(update={"stream_name": "raw.other.v1"})
    with pytest.raises(JiraCheckpointConflict, match="custody receipt"):
        state.commit_raw_custody(
            configuration, lease=lease, page=page, receipt=forged_stream, now=NOW
        )


def test_raw_receipt_rejects_unknown_fields_and_binds_stream_to_broker() -> None:
    configuration, _, _, page = acquired_page()
    receipt = capture_raw_page_v1(
        command(configuration), page, objects=InMemoryRawObjectStore(), broker=InMemoryRawBroker()
    )
    values = receipt.model_dump(mode="python")
    values["unexpected"] = True
    with pytest.raises(ValidationError):
        RawCustodyReceiptV1.model_validate(values, strict=True)
    unsafe_command = command(configuration).model_dump(mode="python")
    unsafe_command["stream_name"] = "raw stream; unsafe"
    with pytest.raises(ValidationError):
        RawCaptureCommandV1.model_validate(unsafe_command, strict=True)

    assert receipt.stream_name == receipt.broker_receipt.stream_name
    assert b'"schema_version":"raw-capture-message-v1"' in raw_broker_message_bytes_v1(receipt)
    assert receipt.raw_message_digest == (
        "60070004a027339a1962ace6cc85b3435fb72a421a1682dfd245fe20d335430a"
    )


def test_raw_custody_contract_is_strict_and_contains_no_evidence_or_normalized_payload() -> None:
    configuration, _, _, page = acquired_page()
    receipt = capture_raw_page_v1(
        command(configuration), page, objects=InMemoryRawObjectStore(), broker=InMemoryRawBroker()
    )
    rendered = receipt.model_dump_json()
    assert "Evidence" not in rendered
    assert "NormalizedEnvelope" not in rendered
    assert "source_primary_" not in rendered
