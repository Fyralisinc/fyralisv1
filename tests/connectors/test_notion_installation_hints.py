"""Installation hints authenticate scheduling facts, never entity scope or content."""

import json

import pytest

from fyralis.app.source_notion_control_event import custody_notion_installation_hint_v1
from fyralis.connectors.notion.events import verify_notion_installation_hint_v1
from fyralis.connectors.runtime import InMemoryRawObjectStore, RawCustodyConflict
from tests.connectors.test_notion_signed_event_signals import (
    INTEGRATION,
    OTHER,
    SUBSCRIPTION,
    TOKEN,
    WORKSPACE,
    authority,
    payload,
    signed,
    verify,
)


@pytest.mark.parametrize(
    "event",
    [
        "page.created",
        "page.content_updated",
        "page.properties_updated",
        "page.moved",
        "page.deleted",
        "page.undeleted",
        "data_source.created",
        "data_source.content_updated",
        "data_source.schema_updated",
        "data_source.deleted",
        "data_source.moved",
        "data_source.undeleted",
    ],
)
def test_signed_installation_hint_is_not_a_row_grant_and_retains_no_payload_content(event):
    grant = authority(managed=True)
    value = payload(event)
    value["entity"]["id"] = OTHER
    value["data"] = {"parent": {"id": "untrusted"}, "content": "PRIVATE_UNSELECTED_CONTENT"}
    body = json.dumps(value).encode()
    objects = InMemoryRawObjectStore()
    args = dict(
        body=body,
        signature=signed(body),
        verification_token=TOKEN,
        expected_workspace_id=WORKSPACE,
        expected_integration_id=INTEGRATION,
        expected_subscription_id=SUBSCRIPTION,
        current_authority=lambda: grant,
    )
    hint, receipt = custody_notion_installation_hint_v1(grant, objects=objects, **args)
    assert not hint.entity_authorized and not hint.canonical_eligible
    audit = objects.read(receipt.object_key)
    assert b"PRIVATE_UNSELECTED_CONTENT" not in audit and b"body_base64" not in audit
    assert b'"parent"' not in audit
    duplicate = custody_notion_installation_hint_v1(grant, objects=objects, **args)
    assert duplicate == (hint, receipt) and objects.write_count == 1
    with pytest.raises(ValueError):
        verify(raw=body, grant=grant)


def test_hint_authentication_precedes_any_native_callback_and_bad_custody_cannot_schedule():
    grant = authority(managed=True)
    raw = json.dumps(payload()).encode()
    calls = []
    args = dict(
        body=raw,
        signature="sha256=" + "0" * 64,
        verification_token=TOKEN,
        expected_workspace_id=WORKSPACE,
        expected_integration_id=INTEGRATION,
        expected_subscription_id=SUBSCRIPTION,
        authority=grant,
        current_authority=lambda: calls.append(True) or grant,
    )
    with pytest.raises(ValueError):
        verify_notion_installation_hint_v1(**args)
    assert not calls
    args["signature"] = signed(raw)

    class WrongReceipt(InMemoryRawObjectStore):
        def put_if_absent(self, *args):
            return super().put_if_absent(*args).model_copy(update={"content_digest": "f" * 64})

    args.pop("authority")
    with pytest.raises(RawCustodyConflict):
        custody_notion_installation_hint_v1(grant, objects=WrongReceipt(), **args)


def test_mixed_scope_hints_wake_only_reviewed_collectors_without_row_or_provider_authority():
    from datetime import UTC, datetime
    from types import SimpleNamespace

    from fyralis.app.notion_event_reconciliation import NotionEventReconcilerV1
    from fyralis.connectors.runtime import AcquisitionStateConflict
    from tests.connectors.test_notion_signed_event_signals import PAGE, SOURCE

    grant = authority(managed=True)
    second = grant.selected_data_sources[0].model_copy(update={"data_source_id": OTHER})
    grant = grant.model_copy(
        update={"selected_data_sources": (*grant.selected_data_sources, second)}
    )
    wakes = []

    def no_cycle(*_args):
        raise AcquisitionStateConflict("resource has no complete cycle")

    state = SimpleNamespace(
        completed_cycle_attempts=no_cycle,
        wake_resource=lambda _installation, resource, now: (
            wakes.append(resource.resource_id) or True
        ),
    )
    core = NotionEventReconcilerV1(
        state,
        credential_reference="secret://synthetic/notion/pair",
        current_authority=lambda: grant,
        clock=lambda: datetime(2026, 11, 16, tzinfo=UTC),
    )

    def handle(event, entity):
        value = payload(event)
        value["entity"]["id"] = entity
        body = json.dumps(value).encode()
        hint, receipt = custody_notion_installation_hint_v1(
            grant,
            body=body,
            signature=signed(body),
            verification_token=TOKEN,
            expected_workspace_id=WORKSPACE,
            expected_integration_id=INTEGRATION,
            expected_subscription_id=SUBSCRIPTION,
            current_authority=lambda: grant,
            objects=InMemoryRawObjectStore(),
        )
        wakes.clear()
        core(grant, hint, receipt)
        return set(wakes)

    assert handle("page.content_updated", PAGE) == {f"page/{PAGE}/metadata"}
    unknown = "00000000-0000-4000-8000-000000000001"
    assert handle("page.created", unknown) == {
        f"data_source/{SOURCE}/query",
        f"data_source/{OTHER}/query",
    }
    assert handle("data_source.content_updated", SOURCE) == {f"data_source/{SOURCE}/query"}
    assert handle("data_source.content_updated", unknown) == set()
