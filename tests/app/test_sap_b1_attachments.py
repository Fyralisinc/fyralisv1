"""Linked originals retain native Evidence, source and fresh-authority boundaries."""

import hashlib
import json
import ssl
from types import SimpleNamespace

import pytest

from fyralis.app import sap_b1_attachments as app
from fyralis.connectors.sap_b1.attachments import SapB1AttachmentContent
from fyralis.connectors.sap_b1.types import SapB1Failure
from fyralis.foundation import EvidenceId, PrincipalContext, PrincipalId
from fyralis.ingestion.sap_b1 import sap_compartments, sap_source_prefix
from tests.support.sap_b1_native import config, installation


@pytest.fixture
def linked(monkeypatch):
    current = installation()
    principal = PrincipalContext(
        tenant_id=current.tenant_id,
        principal_id=PrincipalId("sap-original-reader"),
        compartments=sap_compartments(str(current.source_instance_id)),
        policy_version=1,
    )
    records = {}
    for identifier, resource, key, record in (
        ("parent", "Invoices", "1", {"DocEntry": 1, "AttachmentEntry": 7}),
        (
            "manifest",
            "Attachments2",
            "7",
            {
                "AbsoluteEntry": 7,
                "Attachments2_Lines": [
                    {"FileName": "invoice", "FileExtension": "pdf", "SourcePath": "/never/read"}
                ],
            },
        ),
    ):
        records[identifier] = SimpleNamespace(
            candidate=SimpleNamespace(
                tenant_id=current.tenant_id,
                source_instance_id=current.source_instance_id,
                source_item_key=f"{sap_source_prefix(str(current.source_instance_id))}/{resource}/{key}",
                attributes=(("sap_b1_resource", resource),),
                content=json.dumps(record),
            )
        )
    monkeypatch.setattr(
        app,
        "EvidenceLedger",
        lambda connect: SimpleNamespace(
            get=lambda tenant, identifier, caller: records.get(str(identifier))
        ),
    )
    approved = SimpleNamespace(allowed_resources=("Invoices", "Attachments2"))
    monkeypatch.setattr(app, "current_sap_b1_authority_v1", lambda connect, expected: approved)
    calls = []

    def fetch(selected, metadata, filename, resolver, tls, bounds, *, check_authority):
        check_authority()
        calls.append((metadata["AbsoluteEntry"], filename))
        resolver(selected.credential_ref)
        check_authority()
        return SapB1AttachmentContent(
            b"%PDF-original", hashlib.sha256(b"%PDF-original").hexdigest(), 7, filename
        )

    monkeypatch.setattr(app, "read_attachment_content", fetch)
    options = dict(
        connect=lambda: None,
        installation=current,
        config=config("Attachments2"),
        principal=principal,
        parent_evidence_id=EvidenceId("parent"),
        attachment_evidence_id=EvidenceId("manifest"),
        filename="invoice.pdf",
        resolve_credential=lambda ref: calls.append(("credential", ref)),
        ssl_context=ssl.create_default_context(),
    )
    return records, approved, calls, options


def test_linked_original_returns_exact_bytes_after_native_checks(linked):
    _, _, calls, options = linked
    result = app.read_sap_b1_linked_attachment_v1(**options)
    assert result.content == b"%PDF-original"
    assert calls[0] == (7, "invoice.pdf")
    assert len(calls) == 2


@pytest.mark.parametrize(
    "mutation",
    [
        "parent_denied",
        "manifest_denied",
        "foreign_source",
        "wrong_link",
        "withdrawn_resource",
        "unlisted_filename",
        "wrong_config",
    ],
)
def test_denial_precedes_provider_or_credential_access(linked, mutation):
    records, approved, calls, options = linked
    if mutation == "parent_denied":
        del records["parent"]
    elif mutation == "manifest_denied":
        del records["manifest"]
    elif mutation == "foreign_source":
        records["manifest"].candidate.source_instance_id = "other-company"
    elif mutation == "wrong_link":
        records["parent"].candidate.content = '{"DocEntry":1,"AttachmentEntry":8}'
    elif mutation == "withdrawn_resource":
        approved.allowed_resources = ("Invoices",)
    elif mutation == "unlisted_filename":
        options["filename"] = "other.pdf"
    elif mutation == "wrong_config":
        options["config"] = config("Items")
    with pytest.raises((PermissionError, SapB1Failure)):
        app.read_sap_b1_linked_attachment_v1(**options)
    assert calls == []


def test_revocation_during_transport_withholds_bytes(linked):
    records, _, calls, options = linked

    def revoke(ref):
        calls.append(("credential", ref))
        del records["parent"]

    options["resolve_credential"] = revoke
    with pytest.raises(PermissionError, match="no longer readable"):
        app.read_sap_b1_linked_attachment_v1(**options)


def test_final_fence_denies_bytes_when_transport_fails_to_recheck(linked, monkeypatch):
    records, _, _, options = linked

    def fetch(*args, **kwargs):
        del records["manifest"]
        return SapB1AttachmentContent(
            b"secret", hashlib.sha256(b"secret").hexdigest(), 7, "invoice.pdf"
        )

    monkeypatch.setattr(app, "read_attachment_content", fetch)
    with pytest.raises(PermissionError, match="no longer readable"):
        app.read_sap_b1_linked_attachment_v1(**options)
