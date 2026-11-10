from __future__ import annotations

import base64
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from fyralis.connectors.http import EnvironmentSecretReferenceV1
from fyralis.connectors.runtime import (
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    RawCustodyConflict,
    RawCustodyError,
    ingestion_topic_v1,
)
from fyralis.connectors.telegram import (
    TelegramAcquisitionClientV1,
    TelegramAcquisitionError,
    TelegramChatKindV1,
    TelegramInstallationConfigV1,
    TelegramSelectedDialogV1,
)
from fyralis.connectors.telegram import (
    capture_telegram_dialog_page_v1 as _capture_telegram_dialog_page_v1,
)
from fyralis.connectors.telegram import (
    capture_telegram_history_page_v1 as _capture_telegram_history_page_v1,
)
from fyralis.connectors.telegram import (
    capture_telegram_update_batch_v1 as _capture_telegram_update_batch_v1,
)

FIXTURES = Path(__file__).parent / "fixtures" / "telegram"
NOW = datetime(2026, 11, 7, tzinfo=UTC)


def capture_telegram_dialog_page_v1(*args, **kwargs):  # type: ignore[no-untyped-def]
    return _capture_telegram_dialog_page_v1(*args, captured_at=NOW, **kwargs)


def capture_telegram_history_page_v1(*args, **kwargs):  # type: ignore[no-untyped-def]
    return _capture_telegram_history_page_v1(*args, captured_at=NOW, **kwargs)


def capture_telegram_update_batch_v1(*args, **kwargs):  # type: ignore[no-untyped-def]
    return _capture_telegram_update_batch_v1(*args, captured_at=NOW, **kwargs)


def _fixture(path: str) -> bytes:
    return (FIXTURES / path).read_bytes()


class ScriptedTelegramProcess:
    def __init__(self, *responses: bytes) -> None:
        self._responses = list(responses)
        self.requests: list[bytes] = []

    def exchange(self, request: bytes) -> bytes:
        self.requests.append(request)
        if not self._responses:
            raise AssertionError("unexpected Telegram process request")
        return self._responses.pop(0)


def _secret(name: str) -> EnvironmentSecretReferenceV1:
    return EnvironmentSecretReferenceV1(variable_name=name)


def _configuration(*, generation: int = 7) -> TelegramInstallationConfigV1:
    return TelegramInstallationConfigV1(
        tenant_id="tenant-synthetic",
        source_instance_id="telegram:synthetic",
        connector_installation_id="telegram-installation-synthetic",
        installation_generation=generation,
        enabled=True,
        api_id_reference=_secret("FYRALIS_TELEGRAM_API_ID"),
        api_hash_reference=_secret("FYRALIS_TELEGRAM_API_HASH"),
        session_encryption_key_reference=_secret("FYRALIS_TELEGRAM_SESSION_KEY"),
        expected_account_user_id=900000001,
        account_owner_principal_id="principal:telegram-operator",
        selected_dialogs=(
            TelegramSelectedDialogV1(
                chat_id=-100103,
                kind=TelegramChatKindV1.SUPERGROUP,
            ),
        ),
    )


def _decode(objects: InMemoryRawObjectStore, key: str) -> dict[str, object]:
    return json.loads(objects.read(key))


def test_history_pagination_is_exact_account_and_dialog_bound() -> None:
    configuration = _configuration()
    process = ScriptedTelegramProcess(
        _fixture("custody_v1/history_page_1.json"),
        _fixture("custody_v1/history_page_2.json"),
    )
    client = TelegramAcquisitionClientV1(
        configuration,
        process,
        current_configuration=lambda: configuration,
    )

    first = client.fetch_history_page(-100103)
    second = client.fetch_history_page(-100103, cursor=first.next_cursor)

    assert first.item_count == 2
    assert first.complete is False
    assert first.next_cursor == "before:7001"
    assert second.request_cursor == "before:7001"
    assert second.complete is True
    assert process.requests == [
        b'{"chat_id":-100103,"method":"history_page","protocol_version":1}',
        b'{"chat_id":-100103,"cursor":"before:7001","method":"history_page","protocol_version":1}',
    ]


def test_dialog_inventory_paginates_with_exact_request_lineage() -> None:
    configuration = _configuration()
    process = ScriptedTelegramProcess(
        _fixture("custody_v1/dialogs_page_1.json"),
        _fixture("custody_v1/dialogs_page_2.json"),
    )
    client = TelegramAcquisitionClientV1(
        configuration,
        process,
        current_configuration=lambda: configuration,
    )

    first = client.fetch_dialog_page()
    second = client.fetch_dialog_page(cursor=first.next_cursor)

    assert first.next_cursor == "dialogs:1"
    assert first.complete is False
    assert second.request_cursor == "dialogs:1"
    assert second.complete is True
    assert [item.chat_id for item in first.dialogs + second.dialogs] == [-100103, -100104]


def test_dialog_history_and_updates_enter_exact_raw_custody() -> None:
    configuration = _configuration()
    process = ScriptedTelegramProcess(
        _fixture("contracts_v1/dialogs_page.json"),
        _fixture("custody_v1/history_page_1.json"),
        _fixture("custody_v1/update_batch.json"),
    )
    client = TelegramAcquisitionClientV1(
        configuration,
        process,
        current_configuration=lambda: configuration,
    )
    dialog_page = client.fetch_dialog_page()
    history_page = client.fetch_history_page(-100103)
    update_batch = client.fetch_update_batch(cursor="updates:41")
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker(partition_count=8)

    dialog_receipt = capture_telegram_dialog_page_v1(
        configuration,
        dialog_page,
        current_configuration=lambda: configuration,
        objects=objects,
        broker=broker,
    )
    history_receipt = capture_telegram_history_page_v1(
        configuration,
        history_page,
        current_configuration=lambda: configuration,
        objects=objects,
        broker=broker,
    )
    update_receipt = capture_telegram_update_batch_v1(
        configuration,
        update_batch,
        current_configuration=lambda: configuration,
        objects=objects,
        broker=broker,
    )

    assert {
        dialog_receipt.resource_kind,
        history_receipt.resource_kind,
        update_receipt.resource_kind,
    } == {
        "telegram_dialog_inventory_page",
        "telegram_history_page",
        "telegram_update_batch",
    }
    assert all(
        receipt.stream_name == "fyralis.v1.raw.telegram"
        for receipt in (dialog_receipt, history_receipt, update_receipt)
    )
    assert {
        receipt.broker_receipt.partition
        for receipt in (dialog_receipt, history_receipt, update_receipt)
    } == {dialog_receipt.broker_receipt.partition}
    assert all(
        receipt.captured_at == NOW
        for receipt in (dialog_receipt, history_receipt, update_receipt)
    )
    assert all(
        receipt.object_receipt.object_key.startswith("raw/v3/")
        for receipt in (dialog_receipt, history_receipt, update_receipt)
    )
    history_bundle = _decode(objects, history_receipt.object_receipt.object_key)
    assert history_bundle["schema_version"] == "telegram-raw-page-v1"
    assert history_bundle["account_user_id"] == 900000001
    assert history_bundle["chat_id"] == -100103
    assert history_bundle["request_cursor"] is None
    assert history_bundle["next_cursor"] == "before:7001"
    assert base64.b64decode(str(history_bundle["process_response_base64"])) == _fixture(
        "custody_v1/history_page_1.json"
    )
    assert "FYRALIS_TELEGRAM" not in json.dumps(history_bundle)


def test_duplicate_and_partial_publish_resume_without_process_refetch() -> None:
    configuration = _configuration()
    process = ScriptedTelegramProcess(_fixture("custody_v1/history_page_1.json"))
    client = TelegramAcquisitionClientV1(
        configuration,
        process,
        current_configuration=lambda: configuration,
    )
    page = client.fetch_history_page(-100103)
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker(fail_publishes=True)

    with pytest.raises(RawCustodyError, match="broker publish"):
        capture_telegram_history_page_v1(
            configuration,
            page,
            current_configuration=lambda: configuration,
            objects=objects,
            broker=broker,
        )
    broker.fail_publishes = False
    first = capture_telegram_history_page_v1(
        configuration,
        page,
        current_configuration=lambda: configuration,
        objects=objects,
        broker=broker,
    )
    duplicate = capture_telegram_history_page_v1(
        configuration,
        page,
        current_configuration=lambda: configuration,
        objects=objects,
        broker=broker,
    )

    assert len(process.requests) == 1
    assert objects.write_count == 1
    assert broker.publish_count == 1
    assert duplicate == first


def test_same_page_identity_with_different_bytes_conflicts() -> None:
    configuration = _configuration()
    client = TelegramAcquisitionClientV1(
        configuration,
        ScriptedTelegramProcess(_fixture("custody_v1/history_page_1.json")),
        current_configuration=lambda: configuration,
    )
    page = client.fetch_history_page(-100103)

    forged = page.model_copy(update={"raw_response": page.raw_response + b" "})
    with pytest.raises(TelegramAcquisitionError, match="digest"):
        capture_telegram_history_page_v1(
            configuration,
            forged,
            current_configuration=lambda: configuration,
            objects=InMemoryRawObjectStore(),
            broker=InMemoryRawBroker(),
        )

    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()
    capture_telegram_history_page_v1(
        configuration,
        page,
        current_configuration=lambda: configuration,
        objects=objects,
        broker=broker,
    )

    changed_raw = page.raw_response + b" "
    changed = page.model_copy(
        update={
            "raw_response": changed_raw,
            "raw_digest": hashlib.sha256(changed_raw).hexdigest(),
        }
    )
    with pytest.raises(RawCustodyConflict, match="different bytes"):
        capture_telegram_history_page_v1(
            configuration,
            changed,
            current_configuration=lambda: configuration,
            objects=objects,
            broker=broker,
        )


def test_governed_capture_identity_can_distinguish_repeated_terminal_poll_cycles() -> None:
    configuration = _configuration()
    client = TelegramAcquisitionClientV1(
        configuration,
        ScriptedTelegramProcess(_fixture("custody_v1/update_batch.json")),
        current_configuration=lambda: configuration,
    )
    page = client.fetch_update_batch(cursor="updates:41")
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()

    first = capture_telegram_update_batch_v1(
        configuration,
        page,
        current_configuration=lambda: configuration,
        objects=objects,
        broker=broker,
        capture_id="1" * 32,
    )
    second = capture_telegram_update_batch_v1(
        configuration,
        page,
        current_configuration=lambda: configuration,
        objects=objects,
        broker=broker,
        capture_id="2" * 32,
    )

    assert first.capture_id == "1" * 32
    assert second.capture_id == "2" * 32
    assert objects.write_count == 2
    assert broker.publish_count == 2

    with pytest.raises(ValueError, match="capture ID"):
        capture_telegram_update_batch_v1(
            configuration,
            page,
            current_configuration=lambda: configuration,
            objects=objects,
            broker=broker,
            capture_id="not-a-sha-prefix",
        )


def test_acquisition_rejects_unselected_chat_substitution_and_generation_change() -> None:
    configuration = _configuration()
    process = ScriptedTelegramProcess(_fixture("custody_v1/history_page_1.json"))
    client = TelegramAcquisitionClientV1(
        configuration,
        process,
        current_configuration=lambda: configuration,
    )
    with pytest.raises(TelegramAcquisitionError, match="not selected"):
        client.fetch_history_page(-100999)
    assert process.requests == []

    changed = _configuration(generation=8)
    current = configuration
    client = TelegramAcquisitionClientV1(
        configuration,
        process,
        current_configuration=lambda: current,
    )
    current = changed
    with pytest.raises(TelegramAcquisitionError, match="authority changed"):
        client.fetch_history_page(-100103)
    assert process.requests == []


def test_capture_generation_change_before_publish_leaves_no_raw_effect() -> None:
    configuration = _configuration()
    client = TelegramAcquisitionClientV1(
        configuration,
        ScriptedTelegramProcess(_fixture("custody_v1/history_page_1.json")),
        current_configuration=lambda: configuration,
    )
    page = client.fetch_history_page(-100103)
    changed = _configuration(generation=8)
    configurations = iter((configuration, changed))
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()

    with pytest.raises(TelegramAcquisitionError, match="authority changed"):
        capture_telegram_history_page_v1(
            configuration,
            page,
            current_configuration=lambda: next(configurations),
            objects=objects,
            broker=broker,
        )
    assert objects.write_count == 0
    assert broker.publish_count == 0


def test_generation_change_during_process_exchange_rejects_returned_page() -> None:
    configuration = _configuration()
    changed = _configuration(generation=8)
    current = [configuration]

    class ChangingProcess:
        def exchange(self, request: bytes) -> bytes:
            current[0] = changed
            return _fixture("custody_v1/history_page_1.json")

    client = TelegramAcquisitionClientV1(
        configuration,
        ChangingProcess(),
        current_configuration=lambda: current[0],
    )
    with pytest.raises(TelegramAcquisitionError, match="authority changed"):
        client.fetch_history_page(-100103)


def test_payload_digest_and_response_identity_fail_closed() -> None:
    configuration = _configuration()
    malformed = json.loads(_fixture("custody_v1/history_page_1.json"))
    malformed["provider_payload_sha256"] = "0" * 64
    client = TelegramAcquisitionClientV1(
        configuration,
        ScriptedTelegramProcess(json.dumps(malformed).encode()),
        current_configuration=lambda: configuration,
    )
    with pytest.raises(TelegramAcquisitionError, match="malformed history_page response"):
        client.fetch_history_page(-100103)

    substituted = json.loads(_fixture("custody_v1/history_page_1.json"))
    substituted["chat_id"] = -100104
    client = TelegramAcquisitionClientV1(
        configuration,
        ScriptedTelegramProcess(json.dumps(substituted).encode()),
        current_configuration=lambda: configuration,
    )
    with pytest.raises(TelegramAcquisitionError, match="dialog identity changed"):
        client.fetch_history_page(-100103)


def test_telegram_topic_catalog_activates_full_native_pipeline() -> None:
    for stage in ("raw", "normalized", "control", "dlq"):
        assert ingestion_topic_v1(stage, "telegram") == f"fyralis.v1.{stage}.telegram"
