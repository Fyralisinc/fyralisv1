from __future__ import annotations

import base64
import json
from datetime import timedelta

import pytest

from fyralis.connectors.runtime import (
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    PostgresAcquisitionState,
)
from fyralis.connectors.telegram import (
    TelegramAcquisitionClientV1,
    TelegramGovernedAcquisitionWorker,
    TelegramProcessTransportV1,
    telegram_acquisition_installation_v1,
    telegram_live_resources_v1,
)
from tests.connectors.test_telegram_normalization import _bundle, _configuration


class ScriptedProcess(TelegramProcessTransportV1):
    def __init__(self, *responses: bytes) -> None:
        self.responses = list(responses)
        self.requests: list[bytes] = []

    def exchange(self, request: bytes) -> bytes:
        self.requests.append(request)
        if not self.responses:
            raise AssertionError("unexpected Telegram process request")
        return self.responses.pop(0)


def _process_response(configuration, *, method: str) -> bytes:  # type: ignore[no-untyped-def]
    bundle = json.loads(_bundle(configuration=configuration, method=method))
    return base64.b64decode(bundle["process_response_base64"])


def _changed_response(raw: bytes, **changes: object) -> bytes:
    value = json.loads(raw)
    value.update(changes)
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def _worker(connection_factory, configuration, process, instant, *, after_stage=None):  # type: ignore[no-untyped-def]
    acquisition = PostgresAcquisitionState(connection_factory)
    installation = telegram_acquisition_installation_v1(configuration)
    acquisition.register_installation(installation, now=instant)
    for resource in telegram_live_resources_v1(configuration):
        acquisition.register_resource(resource, now=instant)
    return TelegramGovernedAcquisitionWorker(
        state=acquisition,
        installation=installation,
        configuration=configuration,
        client=TelegramAcquisitionClientV1(
            configuration,
            process,
            current_configuration=lambda: configuration,
        ),
        current_configuration=lambda: configuration,
        objects=InMemoryRawObjectStore(),
        broker=InMemoryRawBroker(),
        owner_id="telegram-owner-synthetic",
        after_stage=after_stage,
    )


def test_governed_owner_prioritizes_updates_then_fair_history_custody(
    connection_factory, instant
) -> None:  # type: ignore[no-untyped-def]
    configuration = _configuration()
    process = ScriptedProcess(
        _process_response(configuration, method="update_batch"),
        _process_response(configuration, method="history_page"),
    )
    worker = _worker(connection_factory, configuration, process, instant)

    update = worker.process_one(now=instant)
    history = worker.process_one(now=instant + timedelta(seconds=1))

    assert update is not None and update.cursor.cycle_complete
    assert history is not None and history.cursor.cycle_complete
    assert process.requests[0] == b'{"method":"update_batch","protocol_version":1}'
    assert process.requests[1] == (
        b'{"chat_id":-100103,"method":"history_page","protocol_version":1}'
    )
    assert worker.objects.write_count == 2
    assert worker.broker.publish_count == 2


def test_governed_owner_resumes_after_custody_without_provider_refetch(
    connection_factory, instant
) -> None:  # type: ignore[no-untyped-def]
    configuration = _configuration()
    process = ScriptedProcess(_process_response(configuration, method="update_batch"))

    def crash(stage: str) -> None:
        if stage == "custody_recorded":
            raise RuntimeError("synthetic post-custody crash")

    worker = _worker(
        connection_factory,
        configuration,
        process,
        instant,
        after_stage=crash,
    )
    with pytest.raises(RuntimeError, match="post-custody"):
        worker.process_one(now=instant)
    worker.after_stage = None

    resumed = worker.process_one(now=instant + timedelta(seconds=1))

    assert resumed is not None and resumed.cursor.cycle_complete
    assert len(process.requests) == 1
    assert worker.objects.write_count == 1
    assert worker.broker.publish_count == 1


def test_governed_owner_reuses_prepared_intent_before_custody(connection_factory, instant) -> None:  # type: ignore[no-untyped-def]
    configuration = _configuration()
    response = _process_response(configuration, method="update_batch")
    process = ScriptedProcess(response, response)

    def crash(stage: str) -> None:
        if stage == "capture_prepared":
            raise RuntimeError("synthetic post-prepare crash")

    worker = _worker(
        connection_factory,
        configuration,
        process,
        instant,
        after_stage=crash,
    )
    with pytest.raises(RuntimeError, match="post-prepare"):
        worker.process_one(now=instant)
    worker.after_stage = None

    resumed = worker.process_one(now=instant + timedelta(seconds=1))

    assert resumed is not None and resumed.cursor.cycle_complete
    assert len(process.requests) == 2
    assert worker.objects.write_count == 1
    assert worker.broker.publish_count == 1


def test_paginated_updates_yield_to_history_without_losing_update_priority(
    connection_factory, instant
) -> None:  # type: ignore[no-untyped-def]
    configuration = _configuration()
    update = _process_response(configuration, method="update_batch")
    process = ScriptedProcess(
        _changed_response(update, complete=False, next_cursor="updates:next"),
        _process_response(configuration, method="history_page"),
        _changed_response(update, request_cursor="updates:next"),
    )
    worker = _worker(connection_factory, configuration, process, instant)

    first_update = worker.process_one(now=instant)
    history = worker.process_one(now=instant + timedelta(seconds=1))
    final_update = worker.process_one(now=instant + timedelta(seconds=5))

    assert first_update is not None and not first_update.cursor.cycle_complete
    assert history is not None and history.cursor.cycle_complete
    assert final_update is not None and final_update.cursor.cycle_complete
    assert [json.loads(request)["method"] for request in process.requests] == [
        "update_batch",
        "history_page",
        "update_batch",
    ]
