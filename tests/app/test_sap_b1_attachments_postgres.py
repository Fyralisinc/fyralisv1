"""Native capture/grounding/read authorization is required for linked originals."""

import hashlib
import ssl
from datetime import timedelta

import pytest

from fyralis.app import sap_b1_attachments as app
from fyralis.app.authorization import AuthorizationCoordinator
from fyralis.app.grounding import ExactGroundingWorker
from fyralis.app.sap_b1_authority import set_sap_b1_collection_access_v1
from fyralis.connectors.runtime import PostgresAcquisitionState
from fyralis.connectors.sap_b1.attachments import SapB1AttachmentContent
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock, PrincipalContext, PrincipalId
from fyralis.ingestion.sap_b1 import sap_compartments
from tests.support import sap_b1_native as native


def test_native_linked_attachment_then_manifest_withdrawal_and_correction(
    connection_factory, monkeypatch
):
    original = b"%PDF-native-original"
    rows = {
        "Invoices": {"DocEntry": 1, "AttachmentEntry": 7},
        "Attachments2": {
            "AbsoluteEntry": 7,
            "Attachments2_Lines": [{"FileName": "invoice", "FileExtension": "pdf"}],
        },
    }
    monkeypatch.setattr(native, "RESOURCES", tuple(rows))
    monkeypatch.setattr(native, "fixture_records", lambda company, resource: [rows[resource]])
    installations, outcomes, _ = native.canonical_fixture(connection_factory, resources=tuple(rows))
    installation = installations[0]
    worker = ExactGroundingWorker(
        connection_factory,
        EvidenceLedger(connection_factory),
        clock=FrozenClock(native.NOW),
        max_workers=1,
        tenant_id=installation.tenant_id,
        source_instance_id=installation.source_instance_id,
    )
    grounded = worker.run_batch(
        worker_id="attachment-native", limit=2, lease_until=native.NOW + timedelta(minutes=1)
    )
    assert grounded.completed_pending_authorization == 2
    principal = PrincipalContext(
        tenant_id=installation.tenant_id,
        principal_id=PrincipalId("attachment-reader"),
        compartments=sap_compartments(str(installation.source_instance_id)),
        policy_version=1,
    )
    authorization = AuthorizationCoordinator(connection_factory, clock=FrozenClock(native.NOW))
    for outcome in outcomes:
        assert (
            authorization.evaluate(
                tenant_id=installation.tenant_id,
                grounding_work_id=outcome.grounding_work_id,
                principal=principal,
            ).decision
            == "READY_FOR_THINK"
        )
    contacts = []

    def fetch(config, metadata, filename, resolve, tls, bounds, *, check_authority):
        check_authority()
        assert metadata == rows["Attachments2"]
        contacts.append(filename)
        check_authority()
        return SapB1AttachmentContent(original, hashlib.sha256(original).hexdigest(), 7, filename)

    monkeypatch.setattr(app, "read_attachment_content", fetch)
    arguments = dict(
        connect=connection_factory,
        installation=installation,
        config=native.config("Attachments2"),
        principal=principal,
        parent_evidence_id=outcomes[0].evidence_id,
        attachment_evidence_id=outcomes[1].evidence_id,
        filename="invoice.pdf",
        resolve_credential=lambda ref: pytest.fail("fake transport must not access credentials"),
        ssl_context=ssl.create_default_context(),
    )
    assert app.read_sap_b1_linked_attachment_v1(**arguments).content == original
    set_sap_b1_collection_access_v1(
        connection_factory,
        installation,
        resource="Attachments2",
        enabled=False,
        operator_id="owner",
        reason="explicit attachment scope withdrawal",
        now=native.NOW,
    )
    with pytest.raises(PermissionError):
        app.read_sap_b1_linked_attachment_v1(**arguments)
    assert contacts == ["invoice.pdf"]
    set_sap_b1_collection_access_v1(
        connection_factory,
        installation,
        resource="Attachments2",
        enabled=True,
        operator_id="owner",
        reason="explicit scope correction",
        now=native.NOW,
    )
    assert app.read_sap_b1_linked_attachment_v1(**arguments).content == original
    PostgresAcquisitionState(connection_factory).set_paused(
        installation,
        paused=True,
        operator_id="owner",
        reason="pause during read",
        now=native.NOW,
    )
    with pytest.raises(PermissionError):
        app.read_sap_b1_linked_attachment_v1(**arguments)
    assert contacts == ["invoice.pdf", "invoice.pdf"]
