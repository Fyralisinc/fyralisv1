"""Pure signed-signal core; no provider, custody, runtime or scheduling composition."""

import hashlib
import hmac
import json
from dataclasses import FrozenInstanceError

import pytest
from pydantic import SecretStr

from fyralis.connectors.notion.events import verify_notion_event_signal_v1
from fyralis.connectors.notion.managed_types import ManagedNotionAuthorityV2
from fyralis.connectors.notion.types import NotionTrustedDataSourceV1
from tests.connectors.test_notion_governed_acquisition import _authority

WORKSPACE = "13950b26-c203-4f3b-b97d-93ec06319565"
INTEGRATION = "0ef2e755-4912-8096-91c1-00376a88a5ca"
SUBSCRIPTION = "29d75c0d-5546-4414-8459-7b7a92f1fc4b"
PAGE = "153104cd-477e-809d-8dc4-ff2d96ae3090"
SOURCE = "15b104cd-477e-80c2-84a0-c32cefba5cff"
OTHER = "263104cd-477e-804b-8c32-000b2fcd241a"
TOKEN = SecretStr("synthetic-webhook-verification-only")


def authority(*, managed=False):
    legacy = _authority().model_copy(update={"workspace_id": WORKSPACE})
    page = legacy.selected_pages[0].model_copy(update={"page_id": PAGE})
    legacy = legacy.model_copy(update={"selected_pages": (page,)})
    if not managed:
        return legacy
    values = legacy.model_dump(exclude={"schema_version"})
    return ManagedNotionAuthorityV2(
        **values,
        maximum_rows_per_data_source=20,
        selected_data_sources=(
            NotionTrustedDataSourceV1(
                data_source_id=SOURCE, display_name="Reviewed data source", access=page.access
            ),
        ),
    )


def payload(event="page.content_updated"):
    return {
        "id": "56c3e00c-4f0c-4566-9676-4b058a50a03d",
        "timestamp": "2024-12-05T19:49:36.997Z",
        "workspace_id": WORKSPACE,
        "integration_id": INTEGRATION,
        "subscription_id": SUBSCRIPTION,
        "type": event,
        "attempt_number": 9,
        "entity": {
            "id": SOURCE if event.startswith("data_source.") else PAGE,
            "type": "data_source" if event.startswith("data_source.") else "page",
        },
        "data": {"parent": {"id": SOURCE, "type": "data_source"}},
    }


def signed(body):
    return "sha256=" + hmac.new(TOKEN.get_secret_value().encode(), body, hashlib.sha256).hexdigest()


def verify(value=None, *, raw=None, grant=None, signature=None, **extra):
    grant = grant or authority()
    raw = raw if raw is not None else json.dumps(value or payload()).encode()
    return verify_notion_event_signal_v1(
        body=raw,
        signature=signature if signature is not None else signed(raw),
        verification_token=extra.pop("verification_token", TOKEN),
        expected_workspace_id=extra.pop("expected_workspace_id", WORKSPACE),
        expected_integration_id=extra.pop("expected_integration_id", INTEGRATION),
        expected_subscription_id=extra.pop("expected_subscription_id", SUBSCRIPTION),
        authority=grant,
        current_authority=extra.pop("current_authority", lambda: grant),
        **extra,
    )


@pytest.mark.parametrize(
    "event",
    [
        "page.content_updated",
        "page.properties_updated",
        "data_source.content_updated",
        "data_source.schema_updated",
    ],
)
def test_documented_signal_types_match_exact_raw_and_are_never_content(event):
    raw = json.dumps(payload(event), indent=2).encode()
    result = verify(raw=raw, grant=authority(managed=True))
    assert result.payload_digest == hashlib.sha256(raw).hexdigest()
    assert result.canonical_eligible is False and result.attempt_number == 9
    assert (
        result.timestamp.year == 2024
    )  # Delayed/replayed signatures need durable custody dedup later.
    assert result == verify(raw=raw, grant=authority(managed=True))
    with pytest.raises(FrozenInstanceError):
        result.entity_id = OTHER


def test_signature_authentication_precedes_any_current_or_parent_callback():
    def forbidden(*_args):
        pytest.fail("Unauthenticated input invoked an authority/parent callback")

    for signature in ("", "sha256=" + "0" * 64, "sha256=" + "a" * 63, "sha256=" + "A" * 64):
        with pytest.raises(ValueError, match="signature"):
            verify(
                signature=signature, current_authority=forbidden, current_page_data_source=forbidden
            )
    with pytest.raises(ValueError, match="signature"):
        verify(
            raw=b'{"changed": true}',
            signature=signed(b'{"changed":true}'),
            current_authority=forbidden,
        )


@pytest.mark.parametrize(
    "pin", ["expected_workspace_id", "expected_integration_id", "expected_subscription_id"]
)
def test_trusted_subscription_pins_are_independent_and_exact(pin):
    with pytest.raises(ValueError, match="trusted subscription"):
        verify(**{pin: OTHER})


@pytest.mark.parametrize(
    "raw",
    [
        b'{"id":1,"id":2}',
        b'{"data":{"x":1,"x":2}}',
        b'{"x":NaN}',
        b'{"x":Infinity}',
        b"[]",
        b"\xff",
        b"{",
        b"[" * 2000,
    ],
)
def test_signed_malformed_or_duplicate_key_json_is_rejected(raw):
    with pytest.raises(ValueError, match="JSON"):
        verify(raw=raw)


@pytest.mark.parametrize(
    "field,value",
    [
        ("id", 1),
        ("id", "invalid"),
        ("timestamp", "2026-11-15"),
        ("timestamp", "2026-11-15T12:00:00"),
        ("timestamp", None),
        ("attempt_number", True),
        ("attempt_number", 0),
        ("attempt_number", None),
        ("type", "page.deleted"),
        ("type", "connection.revoked"),
        ("type", []),
        ("entity", {"type": "data_source", "id": PAGE}),
    ],
)
def test_typed_envelope_and_finite_event_allowlist(field, value):
    body = payload()
    body[field] = value
    with pytest.raises(ValueError):
        verify(body)


def test_missing_optional_attempt_is_accepted_and_token_and_body_bounds_apply():
    body = payload()
    del body["attempt_number"]
    assert verify(body).attempt_number is None
    for token in (SecretStr(""), SecretStr("x" * 4097)):
        with pytest.raises(ValueError, match="token"):
            verify(verification_token=token)
    with pytest.raises(ValueError, match="bounds"):
        verify(raw=b" " * 1_048_577)


def test_unselected_page_cannot_borrow_payload_parent_or_data_source_authority():
    body = payload()
    body["entity"]["id"] = OTHER
    with pytest.raises(ValueError, match="scope"):
        verify(body, grant=authority(managed=True))
    with pytest.raises(ValueError, match="scope"):
        verify(payload("data_source.content_updated"), grant=authority())
    with pytest.raises(ValueError, match="scope"):
        verify(body, grant=authority(managed=True), current_page_data_source=lambda _: PAGE)
    calls = []
    result = verify(
        body,
        grant=authority(managed=True),
        current_page_data_source=lambda page: calls.append(page) or SOURCE,
    )
    assert result.entity_id == OTHER and calls == [OTHER, OTHER]


def test_authority_generation_pause_and_parent_change_fail_then_explicit_correction():
    grant = authority(managed=True)
    for changed in (
        grant.model_copy(update={"enabled": False}),
        grant.model_copy(update={"installation_generation": grant.installation_generation + 1}),
    ):
        with pytest.raises(ValueError, match="current"):
            verify(grant=grant, current_authority=lambda changed=changed: changed)
    current = iter((grant, grant, grant.model_copy(update={"enabled": False})))
    with pytest.raises(ValueError, match="changed"):
        verify(grant=grant, current_authority=lambda: next(current))
    body = payload()
    body["entity"]["id"] = OTHER
    parents = iter((SOURCE, PAGE))
    with pytest.raises(ValueError):
        verify(body, grant=grant, current_page_data_source=lambda _: next(parents))
    assert verify(body, grant=grant, current_page_data_source=lambda _: SOURCE).entity_id == OTHER
    assert verify(grant=grant).installation_generation == grant.installation_generation
