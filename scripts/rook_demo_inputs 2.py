"""Evaluation-only fixed identity adapter using existing Evidence/registry contracts.

No mention detection, alias resolution, IdentityService, provider or assimilation calls.
Caller releases records in availability order and handles returned semantic routes normally.
"""

from __future__ import annotations

from datetime import datetime

from fyralis.evidence import EvidenceCandidate, EvidenceKind, RevisionCapability, SourceDescriptor
from fyralis.foundation import AccessLabel, PrincipalContext, PrincipalId, SourceInstanceId
from fyralis.objects import (
    AddSourceReferenceRequest,
    BindEvidenceRequest,
    Mention,
    ObjectKind,
    RegisterObjectRequest,
    SourceReferenceInput,
)


def candidate(row, tenant):
    return EvidenceCandidate(
        tenant_id=tenant,
        source_instance_id=SourceInstanceId("rook:" + row["source"]),
        source_item_key=row["source_item_id"],
        revision_key=row["revision_id"],
        revision_order=int(row["revision_id"]),
        kind={
            "slack": EvidenceKind.MESSAGE,
            "standup": EvidenceKind.MESSAGE,
            "jira": EvidenceKind.TICKET,
            "notion": EvidenceKind.DOCUMENT,
        }[row["source"]],
        content=row["content"],
        source_created_at=datetime.fromisoformat(row["source_created_at"]),
        source_updated_at=datetime.fromisoformat(row["source_updated_at"]),
        author_locator=row["author_id"],
        source_locator=row["locator"],
        access=AccessLabel(
            tenant_id=tenant, required_compartments=frozenset(row["required_compartments"])
        ),
        attributes=(
            ("native_signal_type", "rook_fixture." + row["source"] + ".content"),
            *(
                (key, row[key])
                for key in ("surface", "action", "parent_item_id", "predecessor_record_id")
                if row.get(key)
            ),
        ),
    )


def append_fixed(row, fixed, catalog, *, tenant, evidence, registry, now):
    """Append one available record and apply frozen references idempotently.

    `catalog` contains only identity metadata. Its objects are registered just in time.
    `now` must be the same simulated clock used by the ledger/registry/downstream runtime.
    The caller, not this adapter, schedules assimilation/reconciliation from the append result.
    """
    if now < datetime.fromisoformat(row["available_at"]):
        raise ValueError("Record is not available at this checkpoint")
    if fixed["record_id"] != row["record_id"] or fixed["author_key"] != row["author_id"]:
        raise ValueError("Wrong fixed binding record")
    source_id = SourceInstanceId("rook:" + row["source"])
    objects = {obj["key"]: obj for obj in catalog}
    # Validate all supplied spans before any writes. Binding authority is the explicit reference.
    for binding in fixed["bindings"]:
        obj = objects[binding["key"]]
        if (
            row["content"][binding["start"] : binding["end"]] != binding["text"]
            or obj["available_at"] > row["available_at"]
        ):
            raise ValueError("Invalid frozen span or future identity")
        if binding.get("context_surface") is not None and (
            binding["context_surface"] != row["surface"]
            or not (
                row["surface"] == "#proj-" + obj["key"]
                or (row["source"] == "notion" and row["surface"].startswith(obj["name"] + " / "))
            )
            or obj["kind"] != "project"
            or binding["start"] != 0
            or binding["end"] != len(row["content"])
        ):
            raise ValueError("Invalid native project association")
        if binding.get("context_author") is not None and (
            binding["context_author"] != row["author_id"]
            or binding["key"] != row["author_id"]
            or obj["kind"] != "person"
        ):
            raise ValueError("Invalid supplied author reference")
    evidence.register_source(
        SourceDescriptor(
            source_instance_id=source_id,
            tenant_id=tenant,
            descriptor_version=1,
            source_type=row["source"],
            semantic_role="source-authored company material",
            authority_notes="Claims have only the authority stated by their source.",
            freshness_notes="Release by availability; preserve source timestamps.",
            revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        )
    )
    used = {fixed["author_key"], *(b["key"] for b in fixed["bindings"])}
    registered = {}
    for key in sorted(used):
        obj = objects[key]
        if obj["available_at"] > row["available_at"]:
            raise ValueError("Future author or Object")
        registered[key] = registry.register(
            RegisterObjectRequest(
                tenant_id=tenant,
                kind=ObjectKind(obj["kind"]),
                canonical_name=obj["name"],
            ),
            "rook-fixed-register-" + key,
        ).object.object_id
    author_ref = SourceReferenceInput(
        source_instance_id=source_id, namespace="author", value=row["author_id"]
    )
    registry.add_source_reference(
        AddSourceReferenceRequest(
            tenant_id=tenant,
            object_id=registered[fixed["author_key"]],
            source_reference=author_ref,
        ),
        "rook-fixed-author-" + row["source"] + "-" + row["author_id"],
    )
    result = evidence.append(candidate(row, tenant), "rook-fixed-append-" + row["record_id"])
    principal = PrincipalContext(
        tenant_id=tenant,
        principal_id=PrincipalId("rook-fixture"),
        policy_version=1,
        compartments=frozenset(row["required_compartments"]),
    )
    receipts = []
    for binding in fixed["bindings"]:
        token = (
            row["record_id"]
            + "-"
            + binding["key"]
            + "-"
            + str(binding["start"])
            + "-"
            + str(binding["end"])
        )
        reference = SourceReferenceInput(
            source_instance_id=source_id, namespace="fixture-identity-v2", value=token
        )
        registry.add_source_reference(
            AddSourceReferenceRequest(
                tenant_id=tenant,
                object_id=registered[binding["key"]],
                source_reference=reference,
            ),
            "rook-fixed-reference-" + token,
        )
        receipts.append(
            registry.bind(
                BindEvidenceRequest(
                    tenant_id=tenant,
                    evidence_id=result.evidence.evidence_id,
                    mention=Mention(
                        text=binding["text"], start=binding["start"], end=binding["end"]
                    ),
                    resolver_version="rook-supplied-identities-v2",
                    principal=principal,
                    source_reference=reference,
                ),
                "rook-fixed-bind-" + token,
            )
        )
    return result, receipts
