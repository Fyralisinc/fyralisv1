"""Frozen original source additions for the integrated gap story; no seeded bindings."""

from datetime import UTC, datetime

from fyralis.connectors import SyntheticRawEvent, normalize_synthetic
from fyralis.evidence import EvidenceKind, RevisionCapability, SourceDescriptor
from fyralis.foundation import SourceInstanceId

PROCUREMENT = (
    "September 16, 2026, Procurement update for Rook Systems' Project Atlas: a newly discovered "
    "cobalt export certificate is legally required before launch to the intended customers. "
    "The certificate has not been issued and its delivery date is unknown. There is no approved "
    "substitute. Prior Engineering launch forecasts did not account for this prerequisite. "
    "This is a readiness update; Rook Systems' September 30 launch goal is unchanged."
)
RESOLUTION = (
    "September 16, 2026, later joint Procurement, Engineering and Sales verification for Rook "
    "Systems' Project Atlas: the cobalt export certificate has now been issued and independently "
    "verified valid for all intended launch customers, resolving the earlier certificate issue. "
    "An early replacement rollback drill passed today; its signed passing result supersedes "
    "the failed drill and the former October 2 repeat plan. Acme signed an amendment moving the "
    "customer delivery promise from September 30 to October 15. Engineering now forecasts "
    "September 20. Rook Systems' declared internal launch goal remains September 30. Legal "
    "approval remains complete. These verified prerequisites do not establish an actual launch: "
    "no actual Atlas launch observation is recorded in this update."
)


def stage_update(app, viewer, *, content, item):
    source = SourceInstanceId("synthetic-procurement-verification")
    app.evidence.register_source(
        SourceDescriptor(
            tenant_id=viewer.tenant_id,
            source_instance_id=source,
            descriptor_version=1,
            source_type="synthetic",
            semantic_role="Signed Procurement and release verification records",
            authority_notes="Teams report verification; they cannot revise CEO intent.",
            freshness_notes="Frozen integrated story dated September 16, 2026.",
            revision_capability=RevisionCapability.IMMUTABLE_EVENT,
        )
    )
    raw = SyntheticRawEvent(
        tenant_id=viewer.tenant_id,
        source_instance_id=source,
        item_key=item,
        revision_key="1",
        kind=EvidenceKind.MESSAGE,
        text=content,
        author="release-verification",
        locator="synthetic://rook/verification/" + item,
        source_created_at=datetime(2026, 9, 16, 12 if item == "procurement" else 18, tzinfo=UTC),
        attributes=(("native_signal_type", "architecture_decisions.adr.decision"),),
    )
    normalized = normalize_synthetic(raw)
    saved = app.evidence.append_for_identity(normalized, "gap-source-" + item)
    return saved.evidence.evidence_id, raw, normalized
