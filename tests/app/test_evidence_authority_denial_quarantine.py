"""Only pre-publication authority denials are terminal metadata quarantine outcomes."""

from typing import cast

import pytest

from fyralis.app.evidence_coordinator import (
    EvidenceCapabilityRegistrationV1,
    EvidenceCoordinatorWorker,
    PostgresPipelineDeliveryStore,
    StaticEvidenceCapabilityRegistry,
)
from fyralis.connectors.http import SourceHttpUnavailable
from fyralis.connectors.runtime import RawDeliveryV1, ingestion_topic_v1
from fyralis.connectors.telegram.transport import TelegramNativeControlV1
from tests.app.test_evidence_coordinator_worker import (
    FakeConsumer,
    FakeNonEvidenceStore,
    _authority,
    _delivery,
)

POISON = "private-source-body-token-NEVER"


class Store(FakeNonEvidenceStore):
    def __init__(self, events, *, journal_failure=None):
        self.events = events
        self.reasons = []
        self.complete_calls = 0
        self.journal_failure = journal_failure

    def quarantine(self, *args, **kwargs):
        self.events.append("quarantine")
        self.reasons.append(kwargs["reason"])
        if self.journal_failure is not None:
            raise self.journal_failure
        return super().quarantine(*args, **kwargs)

    def complete_control(self, *args, **kwargs):
        self.complete_calls += 1
        self.events.append("complete_control")
        if self.journal_failure is not None:
            raise self.journal_failure
        return super().complete_control(*args, **kwargs)


def worker_for(stage, failure, *, journal_failure=None, successful_control=False):
    events = []
    control = TelegramNativeControlV1(authority_digest="a" * 64, raw_digest="b" * 64)
    delivery = (
        _delivery()
        if stage == "authority"
        else RawDeliveryV1(
            stream_name=ingestion_topic_v1("control", "telegram"),
            partition=0,
            offset=4,
            message=control.model_dump_json().encode(),
        )
    )

    class Consumer(FakeConsumer):
        def commit_durable(self, receipt):
            events.append("ack")
            super().commit_durable(receipt)

    consumer = Consumer([delivery])
    store = Store(events, journal_failure=journal_failure)

    def load(_):
        events.append("authority_loader")
        if stage == "authority":
            raise failure
        return _authority()

    def control_handler(_):
        events.append("control_handler")
        if not successful_control:
            raise failure

    def forbidden(*args, **kwargs):
        pytest.fail("Denied source must not reach descriptor/coordinator/publication")

    registry = StaticEvidenceCapabilityRegistry(
        (
            EvidenceCapabilityRegistrationV1(
                source="jira",
                accepted_normalizer_version="jira-normalizer-v1",
                authority_loader=load,
                descriptor_loader=forbidden,
                coordinator=forbidden,
            ),
        )
    )
    return (
        EvidenceCoordinatorWorker(
            consumer=consumer,
            registry=registry,
            non_evidence_store=cast(PostgresPipelineDeliveryStore, store),
            cluster_id="authority-denial",
            control_handlers={"telegram": control_handler},
        ),
        consumer,
        store,
        events,
    )


@pytest.mark.parametrize(
    "stage,reason",
    [("authority", "source_authority_denied"), ("control", "source_control_authority_denied")],
)
def test_before_publication_permission_denial_is_journaled_before_ack_without_dispatch(
    stage, reason, caplog
):
    worker, consumer, store, events = worker_for(stage, PermissionError(POISON))
    result = worker.process_one()
    assert result.outcome == "QUARANTINED"
    assert store.reasons == [reason] and store.complete_calls == 0
    assert events == [
        ("authority_loader" if stage == "authority" else "control_handler"),
        "quarantine",
        "ack",
    ]
    assert len(consumer.commits) == 1 and consumer.commits[0].outcome == "QUARANTINED"
    assert POISON not in caplog.text


@pytest.mark.parametrize("stage", ["authority", "control"])
@pytest.mark.parametrize("failure", [RuntimeError(POISON), SourceHttpUnavailable(POISON)])
def test_transient_or_unknown_failure_propagates_without_terminal_journal_or_ack(stage, failure):
    worker, consumer, store, events = worker_for(stage, failure)
    with pytest.raises(type(failure)) as caught:
        worker.process_one()
    assert caught.value is failure
    assert not consumer.commits and not store.reasons and store.complete_calls == 0
    assert events == ["authority_loader" if stage == "authority" else "control_handler"]


@pytest.mark.parametrize("stage", ["authority", "control"])
@pytest.mark.parametrize(
    "failure", [RuntimeError("journal unavailable"), PermissionError("journal denied")]
)
def test_denial_quarantine_journal_failure_propagates_without_ack(stage, failure):
    worker, consumer, store, events = worker_for(
        stage, PermissionError(POISON), journal_failure=failure
    )
    with pytest.raises(type(failure)) as caught:
        worker.process_one()
    assert caught.value is failure
    assert not consumer.commits and store.complete_calls == 0
    assert events[-1] == "quarantine"


def test_control_completion_journal_denial_is_not_misclassified_as_handler_denial():
    failure = PermissionError("control journal denied")
    worker, consumer, store, events = worker_for(
        "control", None, journal_failure=failure, successful_control=True
    )
    with pytest.raises(PermissionError) as caught:
        worker.process_one()
    assert caught.value is failure
    assert not consumer.commits and not store.reasons and store.complete_calls == 1
    assert events == ["control_handler", "complete_control"]
