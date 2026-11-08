"""Custody only v2 created/updated wake-ups; no complete lifecycle/revocation support."""

import base64
import hashlib
import hmac
from datetime import UTC, datetime
from typing import Literal

from pydantic import SecretStr

from fyralis.connectors.hibob.native import (
    HiBobInstallationV1,
    HiBobRejected,
    Text,
    _json,
    _object,
    _Page,
    authority_digest,
)
from fyralis.connectors.runtime.custody import RawBroker, RawObjectStore, capture_raw_page_v3
from fyralis.connectors.runtime.types import RawCaptureCommandV3, RawCustodyReceiptV3
from fyralis.foundation import Contract


class HiBobWakeupV1(Contract):
    wakeup_id: str
    employee_id: str
    event_type: Literal["employee.created", "employee.updated"]
    authority_digest: Text
    custody: RawCustodyReceiptV3
    action: Literal["reconcile_selected_profile"] = "reconcile_selected_profile"


class HiBobWebhookControlV1(Contract):
    authority_digest: Text
    raw_digest: Text
    employee_id: str
    event_type: Literal["employee.created", "employee.updated"]
    disposition: Literal["selected_profile_reconciliation_wakeup"] = (
        "selected_profile_reconciliation_wakeup"
    )


def _event(
    authority: HiBobInstallationV1, raw: bytes
) -> tuple[Literal["employee.created", "employee.updated"], str]:
    event = _object(_json(raw))
    if set(event) != {"companyId", "type", "triggeredBy", "triggeredAt", "version", "data"}:
        raise HiBobRejected("HiBob webhook schema unsupported")
    if (
        type(event["companyId"]) is not int
        or event["companyId"] != authority.company_id
        or event["version"] != "v2"
        or event["type"] not in ("employee.created", "employee.updated")
        or not isinstance(event["triggeredBy"], str)
        or not event["triggeredBy"]
        or not isinstance(event["triggeredAt"], str)
    ):
        raise HiBobRejected("HiBob webhook company, version or event unsupported")
    try:
        datetime.fromisoformat(event["triggeredAt"])
    except ValueError as error:
        raise HiBobRejected("HiBob webhook timestamp invalid") from error
    data = _object(event["data"])
    allowed = (
        {"employeeId", "fieldUpdates"}
        if event["type"] == "employee.updated"
        else {"employeeId"}
    )
    if "employeeId" not in data or not set(data) <= allowed:
        raise HiBobRejected("HiBob webhook data unsupported")
    employee_id = data["employeeId"]
    if not isinstance(employee_id, str) or employee_id not in authority.selected_employee_ids:
        raise HiBobRejected("HiBob webhook employee is unselected")
    if "fieldUpdates" in data:
        updates = data["fieldUpdates"]
        if not isinstance(updates, list) or len(updates) > 400:
            raise HiBobRejected("HiBob webhook field updates unsupported")
        for update in updates:
            field = _object(update)
            if set(field) != {"id"} or not isinstance(field["id"], str) or not field["id"]:
                raise HiBobRejected("HiBob webhook field update unsupported")
    return event["type"], employee_id


def replay_employee_wakeup(
    authority: HiBobInstallationV1, raw: bytes, *, expected_digest: str
) -> HiBobWebhookControlV1:
    """Revalidate a custodied wake-up without ever promoting its partial payload."""

    digest = hashlib.sha256(raw).hexdigest()
    if digest != expected_digest:
        raise HiBobRejected("HiBob webhook custody digest mismatch")
    event_type, employee_id = _event(authority, raw)
    return HiBobWebhookControlV1(
        authority_digest=authority_digest(authority),
        raw_digest=digest,
        employee_id=employee_id,
        event_type=event_type,
    )


def capture_employee_wakeup(
    authority: HiBobInstallationV1,
    raw: bytes,
    *,
    signature: str,
    secret: SecretStr,
    received_at: datetime,
    objects: RawObjectStore,
    broker: RawBroker,
) -> HiBobWakeupV1:
    if not authority.enabled:
        raise HiBobRejected("HiBob webhook installation is disabled")
    if not 0 < len(raw) <= 65_536 or not secret.get_secret_value():
        raise HiBobRejected("HiBob webhook byte bound or secret invalid")
    expected = base64.b64encode(
        hmac.digest(secret.get_secret_value().encode(), raw, "sha512")
    ).decode("ascii")
    if not signature.isascii() or not hmac.compare_digest(signature, expected):
        raise HiBobRejected("HiBob webhook signature invalid")
    event_type, employee_id = _event(authority, raw)
    digest = hashlib.sha256(raw).hexdigest()
    if received_at.tzinfo is None or received_at.utcoffset() is None:
        raise HiBobRejected("HiBob webhook receipt time must be aware")
    # Each delivery retains its observation time. The event digest is the stable wake-up key;
    # a repeated event with a later receipt time cannot conflict with the original raw message.
    occurrence = digest + received_at.astimezone(UTC).isoformat()
    command = RawCaptureCommandV3(
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        connector_installation_id=authority.connector_installation_id,
        installation_generation=authority.installation_generation,
        capture_id=hashlib.sha256(occurrence.encode()).hexdigest()[:32],
        captured_at=received_at,
        ingress_kind="native_webhook",
        resource_kind="hibob_employee_wakeup",
        resource_id=digest,
        stream_name="fyralis.v1.raw.hibob",
    )
    receipt = capture_raw_page_v3(
        command,
        _Page(
            installation_generation=authority.installation_generation,
            raw_response=raw,
            raw_digest=digest,
        ),
        objects=objects,
        broker=broker,
    )
    return HiBobWakeupV1(
        wakeup_id=digest,
        employee_id=employee_id,
        event_type=event_type,
        authority_digest=authority_digest(authority),
        custody=receipt,
    )
