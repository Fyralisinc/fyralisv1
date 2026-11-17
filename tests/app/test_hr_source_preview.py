"""Source-ops private body correction gates using actual native SDK/parser clients."""

from __future__ import annotations

import json
from datetime import UTC, datetime

import pytest
from pydantic import SecretStr

from fyralis.app.source_connection_lifecycle import SourceSecretReferenceV1
from fyralis.app.source_onboarding_ashby import AshbyMachineCredentialOperationsV1
from fyralis.app.source_onboarding_hibob import HiBobMachineCredentialOperationsV1
from fyralis.connectors.runtime import InMemoryRawBroker, InMemoryRawObjectStore, TrialFileCustody
from tests.app.test_figma_grafana_sdk_native_transport_postgres import HttpOpener
from tests.connectors.test_ashby_native import RAW
from tests.connectors.test_hibob_native import METADATA, PEOPLE


def verify_private_hr_source_ops(source, tmp_path, monkeypatch):
    import fyralis.connectors.http as http
    from fyralis.connectors.ashby import native as ashby_native

    sampled_people = json.dumps(
        {
            "employees": [
                person
                for person in json.loads(PEOPLE)["employees"]
                if person["/root/id"]["value"] == "101"
            ]
        }
    ).encode()
    inventory = json.dumps(
        {"employees": [{"/root/id": {"value": i}} for i in ("101", "102")]}
    ).encode()
    empty_ashby = json.dumps({**json.loads(RAW), "results": []}).encode()
    oversized_ashby = json.dumps(
        {
            **json.loads(RAW),
            "results": [
                json.loads(RAW)["results"][0],
                {**json.loads(RAW)["results"][0], "id": "second-job"},
            ],
        }
    ).encode()
    responses = (
        [
            (200, {"Ashby-Version": "2026-01-01"}, raw)
            for raw in (RAW, empty_ashby, oversized_ashby, RAW, RAW)
        ]
        if source == "ashby"
        else [
            (200, {}, METADATA),
            (200, {}, inventory),
            (200, {}, METADATA),
            (200, {}, b'{"employees":[]}'),
            (200, {}, METADATA),
            (200, {}, PEOPLE),
            (200, {}, METADATA),
            (200, {}, sampled_people),
            (200, {}, METADATA),
            (200, {}, sampled_people),
        ]
    )
    opener = HttpOpener(responses)
    request_bodies = []
    original_open = opener.open

    def record_open(request, **kwargs):
        if request.data is not None:
            request_bodies.append(json.loads(request.data))
        return original_open(request, **kwargs)

    opener.open = record_open
    monkeypatch.setattr(
        ashby_native if source == "ashby" else http, "build_opener", lambda *_: opener
    )
    objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()
    disabled, enabled, receipts = [], [], []
    reference = SourceSecretReferenceV1(secret_id="secret://test")

    def make():
        common = dict(
            tenant_id="tenant-hr",
            source_instance_id=f"{source}:test",
            connector_installation_id=f"{source}-test",
            installation_generation=1,
            required_compartments=frozenset({"private"}),
            resolve_secret=lambda _: SecretStr("test-key"),
            write_disabled=disabled.append,
            write_enabled=enabled.append,
            load_disabled=lambda: disabled[-1],
            load_canary=lambda: receipts[-1],
            persist_canary=receipts.append,
            canary_directory=tmp_path / "canary",
            objects=objects,
            broker=broker,
            operator_id="operator",
            now=lambda: datetime(2026, 11, 17, tzinfo=UTC),
        )
        return (
            AshbyMachineCredentialOperationsV1(**common, cycle_id="a" * 32)
            if source == "ashby"
            else HiBobMachineCredentialOperationsV1(
                **common,
                reader=objects,
                run_id="preview",
                native_credential_reference="secret-ref:hibob/test",
            )
        )

    values = (
        {"organization_id": "org-attested", "organization_authority_confirmed": "yes"}
        if source == "ashby"
        else {"company_id": "123", "service_user_id": "888", "company_audience_confirmed": "yes"}
    )
    operations = make()
    result = operations.verify(reference, values)
    scopes = tuple(scope.scope_id for scope in result.scopes)
    operations.bind_scope(reference, result.authority_reference, scopes, values)
    with pytest.raises(ValueError):
        operations.run_canary(reference, result.authority_reference, scopes, 1)
    assert operations.preview_failure()
    with pytest.raises(ValueError):
        operations.run_canary(reference, result.authority_reference, scopes, 1)
    assert objects.write_count == broker.publish_count == 0
    assert operations.run_canary(reference, result.authority_reference, scopes, 1) == 1
    assert receipts[-1].item_count == 1
    if source == "ashby":
        assert request_bodies[-1]["limit"] == 1
    else:
        assert request_bodies[-1]["filters"][0]["values"] == ["101"]
    custody = TrialFileCustody(receipts[-1].review_root)
    assert custody.read_resource_pages(source, "body")[0][1] in {RAW, sampled_people}
    calls = len(opener.requests)
    cold = make()
    cold.recover(reference, values, result.authority_reference, scopes, 1)
    assert len(opener.requests) == calls
    cold.validate_canary()
    cold.activate(reference, result.authority_reference, scopes)
    assert enabled[-1].enabled
    # Sealed bytes cannot be replaced by a lifecycle count, and a new explicit preview repairs it.
    raw_path = next((receipts[-1].review_root / "raw").glob("*.json"))
    original = raw_path.read_bytes()
    raw_path.write_bytes(b"{}")
    with pytest.raises(ValueError):
        cold.validate_canary()
    unverified = make()
    unverified.recover(reference, values, result.authority_reference, scopes, 1)
    with pytest.raises(ValueError):
        unverified.activate(reference, result.authority_reference, scopes)
    assert unverified.run_canary(reference, result.authority_reference, scopes, 1) == 1
    unverified.validate_canary()
    unverified.activate(reference, result.authority_reference, scopes)
    assert raw_path.read_bytes() == b"{}" and original != b"{}"
    assert objects.write_count == broker.publish_count == 0


def test_hibob_identity_only_preview_cannot_qualify_a_body(tmp_path, monkeypatch):
    import fyralis.connectors.http as http
    from fyralis.app.source_onboarding_hr_canary import capture_hr_preview_v1
    from fyralis.connectors.hibob.native import HiBobReadOnlyClientV1
    from tests.connectors.test_hibob_native import authority

    selected = authority()
    selected = selected.model_copy(
        update={
            "selected_employee_ids": ("101",),
            "selected_fields": tuple(
                field for field in selected.selected_fields if field.id == "root.id"
            ),
        }
    )
    opener = HttpOpener(
        [(200, {}, METADATA), (200, {}, b'{"employees":[{"/root/id":{"value":"101"}}]}')]
    )
    monkeypatch.setattr(http, "build_opener", lambda *_: opener)
    with pytest.raises(ValueError, match="substantive"):
        capture_hr_preview_v1(
            configuration=selected,
            client=HiBobReadOnlyClientV1(selected, SecretStr("key")),
            current_configuration=lambda: selected,
            root=tmp_path / "identity-only",
            item_limit=1,
            captured_at=datetime(2026, 11, 17, tzinfo=UTC),
        )
    assert TrialFileCustody(tmp_path / "identity-only").verify_sealed().source_type == "hibob"
