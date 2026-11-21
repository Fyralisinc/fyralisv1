from __future__ import annotations

from datetime import timedelta

from fyralis.app.google_workspace_ingestion_capability import (
    google_calendar_raw_normalizer_registration_v1,
)
from fyralis.connectors.runtime import RawDeliveryV1, deserialize_raw_capture_message_v2
from fyralis.ingestion import (
    DocumentProjectionEnvelopeV1,
    ProducerVersionsV1,
    deserialize_normalized_envelope,
)
from tests.connectors.test_google_calendar_custody import _fixture
from tests.connectors.test_google_calendar_governed import NOW, _worker
from tests.connectors.test_google_calendar_governed import (
    _terminal_calendar_list_page as terminal_calendar_list_page,
)
from tests.connectors.test_source_http import mock_source


def test_governed_calendar_event_custody_reaches_document_envelopes(
    connection_factory,
) -> None:
    responses = [
        (200, {}, _fixture("acl_page.json")),
        (200, {}, _fixture("calendar_list_page.json")),
        (200, {}, _fixture("events_page.json")),
        (200, {}, terminal_calendar_list_page()),
    ]
    with mock_source(responses) as (base_url, _requests):
        worker, _, _, configuration, _, objects, broker = _worker(
            connection_factory, base_url
        )
        for step in range(3):
            assert worker.process_one(now=NOW + timedelta(microseconds=step)) is not None

    encoded = broker.messages[2]
    message = deserialize_raw_capture_message_v2(encoded)
    raw = objects.read(message.object_key)
    registration = google_calendar_raw_normalizer_registration_v1(
        load_configuration=lambda: configuration,
        producer_versions=ProducerVersionsV1(
            connector_version="google-calendar-native-v1",
            parser_version="google-calendar-parser-v1",
            normalizer_version="google-calendar-document-v1",
        ),
        legacy_normalized_at=lambda: NOW,
    )
    outputs = registration.normalizer(
        message,
        raw,
        RawDeliveryV1(
            stream_name=message.stream_name,
            partition=0,
            offset=2,
            message=encoded,
        ),
    )

    assert len(outputs) == 2
    assert all(
        isinstance(deserialize_normalized_envelope(item.payload).root, DocumentProjectionEnvelopeV1)
        for item in outputs
    )

