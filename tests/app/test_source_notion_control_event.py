"""Notion change signals have durable attempt custody, never canonical publication."""

import base64
import hashlib
import inspect
import json

import pytest

from fyralis.app.source_notion_control_event import custody_notion_source_control_v1
from fyralis.connectors.runtime import InMemoryRawObjectStore, RawCustodyConflict, RawCustodyError
from tests.connectors.test_notion_signed_event_signals import (
    INTEGRATION,
    OTHER,
    SOURCE,
    SUBSCRIPTION,
    TOKEN,
    WORKSPACE,
    authority,
    payload,
    signed,
)


def custody(objects, *, raw=None, grant=None, current=None, **kwargs):
    grant = grant or authority(managed=True)
    raw = raw if raw is not None else json.dumps(payload()).encode()
    return custody_notion_source_control_v1(
        grant,
        body=raw,
        signature=kwargs.pop("signature", signed(raw)),
        verification_token=TOKEN,
        expected_workspace_id=WORKSPACE,
        expected_integration_id=INTEGRATION,
        expected_subscription_id=SUBSCRIPTION,
        current_authority=current or (lambda: grant),
        objects=objects,
        **kwargs,
    )


def test_exact_duplicate_and_fresh_caller_restart_reuse_sealed_custody():
    objects = InMemoryRawObjectStore()
    raw = json.dumps(payload(), indent=2).encode()
    signal, first = custody(objects, raw=raw)
    again, second = custody(objects, raw=raw)
    # Recreated caller/authority has no in-memory cache or receipt index.
    restarted, third = custody(objects, raw=raw, grant=authority(managed=True))
    assert signal == again == restarted
    assert first.object_key == second.object_key == third.object_key
    assert objects.write_count == 1
    envelope_raw = objects._objects[first.object_key]
    envelope = json.loads(envelope_raw)
    assert base64.b64decode(envelope["body_base64"], validate=True) == raw
    assert envelope["payload_digest"] == hashlib.sha256(raw).hexdigest()
    assert first.object_key == "raw/v3/" + hashlib.sha256(envelope_raw).hexdigest()
    assert first.content_length == len(envelope_raw)
    grant = authority(managed=True)
    for field in (
        "tenant_id",
        "source_instance_id",
        "connector_installation_id",
        "installation_generation",
        "workspace_id",
    ):
        assert envelope[field] == getattr(grant, field)
    assert (
        envelope["authority_digest"] == hashlib.sha256(grant.model_dump_json().encode()).hexdigest()
    )
    assert envelope["canonical_eligible"] is envelope["signal"]["canonical_eligible"] is False
    assert TOKEN.get_secret_value() not in envelope_raw.decode()


def test_legitimate_attempt_variation_retains_distinct_body_not_logical_exactly_once():
    objects = InMemoryRawObjectStore()
    body = payload()
    signal, first = custody(objects, raw=json.dumps(body).encode())
    body["attempt_number"] += 1
    other, second = custody(objects, raw=json.dumps(body).encode())
    assert signal.event_id == other.event_id and signal.payload_digest != other.payload_digest
    assert first.object_key != second.object_key and objects.write_count == 2


@pytest.mark.parametrize(
    "field,value",
    [("content_digest", "0" * 64), ("object_key", "raw/v3/" + "0" * 64), ("content_length", 1)],
)
def test_wrong_custody_receipt_never_returns_success(field, value):
    class WrongReceipt(InMemoryRawObjectStore):
        def put_if_absent(self, key, content, content_digest):
            return (
                super()
                .put_if_absent(key, content, content_digest)
                .model_copy(update={field: value})
            )

    with pytest.raises(RawCustodyConflict):
        custody(WrongReceipt())


def test_invalid_typed_receipt_and_failed_store_do_not_return_custody():
    class InvalidReceipt(InMemoryRawObjectStore):
        def put_if_absent(self, key, content, content_digest):
            return (
                super()
                .put_if_absent(key, content, content_digest)
                .model_copy(update={"content_length": "not-an-int"})
            )

    with pytest.raises(RawCustodyConflict, match="invalid"):
        custody(InvalidReceipt())
    with pytest.raises(RawCustodyError):
        custody(InMemoryRawObjectStore(fail_writes=True))


@pytest.mark.parametrize("change", ["tenant", "generation", "disabled"])
def test_changed_authority_during_put_preserves_failure_artifact_without_success(change):
    initial = authority(managed=True)
    current = [initial]
    update = (
        {"tenant_id": "foreign-tenant"}
        if change == "tenant"
        else {"installation_generation": 99}
        if change == "generation"
        else {"enabled": False}
    )

    class ChangeDuringPut(InMemoryRawObjectStore):
        changed = False

        def put_if_absent(self, key, content, content_digest):
            receipt = super().put_if_absent(key, content, content_digest)
            if not self.changed:
                current[0] = initial.model_copy(update=update)
                self.changed = True
            return receipt

    objects = ChangeDuringPut()
    with pytest.raises(ValueError, match="current"):
        custody(objects, grant=initial, current=lambda: current[0])
    assert objects.write_count == 1  # Failed-run raw evidence is retained.
    current[0] = initial
    custody(objects, grant=initial, current=lambda: current[0])
    assert objects.write_count == 1  # Explicit reviewed correction revalidates existing bytes.


def test_row_parent_changed_mid_put_denies_then_explicit_current_parent_correction_succeeds():
    parent = [SOURCE]
    body = payload()
    body["entity"]["id"] = OTHER
    raw = json.dumps(body).encode()

    class MoveDuringPut(InMemoryRawObjectStore):
        def put_if_absent(self, key, content, content_digest):
            receipt = super().put_if_absent(key, content, content_digest)
            parent[0] = OTHER
            return receipt

    objects = MoveDuringPut()
    with pytest.raises(ValueError, match="scope"):
        custody(objects, raw=raw, current_page_data_source=lambda _: parent[0])
    # New source-owned current-parent observation is required, not event data.parent.
    custody(objects, raw=raw, current_page_data_source=lambda _: SOURCE)
    assert objects.write_count == 1


def test_bad_signature_has_no_custody_or_authority_reads_and_no_other_effect_surface():
    objects = InMemoryRawObjectStore()

    def forbidden():
        pytest.fail("Unauthenticated body reached current authority")

    with pytest.raises(ValueError, match="signature"):
        custody(objects, signature="sha256=" + "0" * 64, current=forbidden)
    assert objects.write_count == 0
    parameters = inspect.signature(custody_notion_source_control_v1).parameters
    assert not (
        {"broker", "connect", "provider", "refresh", "lifecycle", "schedule"} & set(parameters)
    )
