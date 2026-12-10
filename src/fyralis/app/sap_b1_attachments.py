"""Read linked SAP originals through current native Evidence and installation authority."""

from __future__ import annotations

import json
import ssl
from collections.abc import Callable
from urllib.parse import quote

from fyralis.app.sap_b1_authority import ConnectionFactory, current_sap_b1_authority_v1
from fyralis.connectors.runtime import AcquisitionInstallationV1
from fyralis.connectors.sap_b1.acquisition import sap_b1_authority_digest
from fyralis.connectors.sap_b1.attachments import (
    SapB1AttachmentContent,
    attachment_content_url,
    read_attachment_content,
)
from fyralis.connectors.sap_b1.resource_catalog import resource_record_key
from fyralis.connectors.sap_b1.types import SapB1BoundsV1, SapB1ConfigV1, SapB1CredentialsV1
from fyralis.evidence import Evidence, EvidenceLedger
from fyralis.foundation import EvidenceId, PrincipalContext
from fyralis.ingestion.sap_b1 import sap_source_prefix

_DEFAULT_BOUNDS = SapB1BoundsV1()


def read_sap_b1_linked_attachment_v1(
    connect: ConnectionFactory,
    *,
    installation: AcquisitionInstallationV1,
    config: SapB1ConfigV1,
    principal: PrincipalContext,
    parent_evidence_id: EvidenceId,
    attachment_evidence_id: EvidenceId,
    filename: str,
    resolve_credential: Callable[[str], SapB1CredentialsV1],
    ssl_context: ssl.SSLContext,
    bounds: SapB1BoundsV1 = _DEFAULT_BOUNDS,
) -> SapB1AttachmentContent:
    """Fetch one file linked by an authorized current parent and attachment manifest.

    Both Evidence IDs must already have passed native ingestion, grounding and
    authorization. Every source-contact fence repeats those ordinary reads and
    checks exact native installation/resource authority. Original bytes are
    returned only after a final check; this does not create new Evidence or
    imply immutable source bytes from attachment metadata.
    """
    if (
        config.resource != "Attachments2"
        or installation.source_type != "sap_b1"
        or principal.tenant_id != installation.tenant_id
        or installation.authority_digest != sap_b1_authority_digest(config)
        or installation.credential_reference != config.credential_ref
        or parent_evidence_id == attachment_evidence_id
    ):
        raise PermissionError("SAP attachment requires its exact approved installation")
    ledger = EvidenceLedger(connect)
    pinned: tuple[Evidence, Evidence] | None = None
    metadata: dict[str, object] = {}

    def check() -> None:
        nonlocal pinned, metadata
        authority = current_sap_b1_authority_v1(connect, installation)
        parent = ledger.get(installation.tenant_id, parent_evidence_id, principal)
        attachment = ledger.get(installation.tenant_id, attachment_evidence_id, principal)
        if parent is None or attachment is None:
            raise PermissionError("SAP attachment parent or manifest is no longer readable")
        if pinned is not None and pinned != (parent, attachment):
            raise PermissionError("SAP attachment Evidence changed during retrieval")
        records = []
        for evidence in (parent, attachment):
            candidate = evidence.candidate
            resource = dict(candidate.attributes).get("sap_b1_resource")
            if (
                candidate.tenant_id != installation.tenant_id
                or candidate.source_instance_id != installation.source_instance_id
                or resource not in authority.allowed_resources
            ):
                raise PermissionError("SAP attachment Evidence is outside approved source scope")
            try:
                record = json.loads(candidate.content)
                if not isinstance(record, dict):
                    raise ValueError()
                key = resource_record_key(resource, record)
                expected = (
                    sap_source_prefix(str(installation.source_instance_id))
                    + "/"
                    + resource
                    + "/"
                    + quote(key, safe="")
                )
                if candidate.source_item_key != expected:
                    raise ValueError()
            except (ValueError, TypeError, KeyError):
                raise PermissionError("SAP attachment Evidence identity differs") from None
            records.append(record)
        parent_record, attachment_record = records
        if (
            dict(attachment.candidate.attributes).get("sap_b1_resource") != "Attachments2"
            or dict(parent.candidate.attributes).get("sap_b1_resource") == "Attachments2"
            or type(parent_record.get("AttachmentEntry")) is not int
            or parent_record["AttachmentEntry"] != attachment_record.get("AbsoluteEntry")
        ):
            raise PermissionError("SAP parent does not link the exact attachment manifest")
        attachment_content_url(config, attachment_record, filename)
        pinned = parent, attachment
        metadata = attachment_record

    check()
    result = read_attachment_content(
        config,
        metadata,
        filename,
        resolve_credential,
        ssl_context,
        bounds,
        check_authority=check,
    )
    check()
    if result.session_cleanup_required:
        raise PermissionError("SAP attachment session cleanup requires explicit correction")
    return result
