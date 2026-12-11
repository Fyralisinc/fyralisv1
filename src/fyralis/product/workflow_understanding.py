"""Signed understanding and original replies for authorized workflow records."""

import json
from datetime import datetime
from typing import TYPE_CHECKING, Literal

from pydantic import Field

from fyralis.app import RECEIVABLES_CASE_RESOURCE as RESOURCE
from fyralis.app import RECEIVABLES_CASE_SOURCE as SOURCE
from fyralis.app import receivables_observation_key as observation_key
from fyralis.app import (
    STAFF_COLLECTIONS_SOURCE,
    RuntimeApplication,
    StaffCollectionsEvidence,
    UnderstandingContext,
    UnderstandingEntry,
    read_understanding,
    staff_collection_case_key,
    staff_collection_reference,
    staff_workflow_record_reference,
)
from fyralis.evidence import DocumentManifest
from fyralis.foundation import Contract, EvidenceId, ObjectId, PrincipalContext, RunId
from fyralis.objects import ObjectKind, SourceReferenceInput
from fyralis.semantic_loop import ObjectLocalStateEntryRecord
from fyralis.tools import ArtifactRef

from .workflow_workspace_analytics import WorkflowWorkspaceAnalytics

if TYPE_CHECKING:
    from .goals import ProductEvidenceSource
    from .workflow_workspace import WorkflowWorkspaceCase


class CaseInquiryReply(Contract):
    investigation_id: str
    evidence_id: EvidenceId
    question_id: str | None = Field(default=None, exclude_if=lambda value: value is None)
    author: str | None
    reported_at: datetime
    text: str


class CaseUnderstanding(Contract):
    subject_object_id: ObjectId
    subject_name: str
    status: Literal["current", "awaiting_assimilation"]
    entries: tuple[UnderstandingEntry, ...]
    history: tuple[UnderstandingEntry, ...]
    original_evidence_ids: tuple[EvidenceId, ...]
    report_owner_object_id: ObjectId | None
    latest_inquiry_reply: CaseInquiryReply | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
    )


class CaseUnderstandingReader:
    """Read the same principal-scoped State and original Evidence as Understanding."""

    def __init__(
        self,
        runtime: RuntimeApplication,
        *,
        read_owners: frozenset[ObjectId] = frozenset(),
        report_owners: frozenset[ObjectId] = frozenset(),
        staff_collections: StaffCollectionsEvidence | None = None,
    ) -> None:
        self.runtime = runtime
        self.read_owners = read_owners
        self.report_owners = report_owners
        self.staff_collections = staff_collections

    def __call__(
        self,
        principal: PrincipalContext,
        *,
        dealer_id: str,
        currency: str,
        invoice_id: str,
        source: ArtifactRef,
        accepted_finance_record: bool = False,
    ) -> CaseUnderstanding | None:
        if source.resource_id != RESOURCE:
            return None

        identity = (dealer_id, currency, invoice_id)
        tenant = principal.tenant_id
        runtime = self.runtime
        case_key = json.dumps((str(principal.principal_id), *identity), separators=(",", ":"))
        head = runtime.evidence.document_manifest(tenant, SOURCE, case_key, principal)
        if head is None or not head.is_active:
            return None
        locator = f"workspace-artifact:{RESOURCE}:{source.artifact_id}:{source.logical_revision}"
        if head.source_locator != locator and not accepted_finance_record:
            return None
        observation = (
            runtime.evidence.document_manifest(
                tenant,
                SOURCE,
                observation_key(case_key, head.revision_key),
                principal,
            )
            if head.source_locator == locator
            else None
        )
        return self._read(
            principal,
            SourceReferenceInput(
                source_instance_id=SOURCE,
                namespace="erp.receivables.invoice",
                value=json.dumps(identity, separators=(",", ":")),
            ),
            case_key,
            observation,
        )

    def for_staff_collection(
        self,
        principal: PrincipalContext,
        *,
        dealer_id: str,
        invoice_id: str,
        originals: tuple[ArtifactRef, ...] | None,
        case_owner: PrincipalContext | None = None,
    ) -> CaseUnderstanding | None:
        if self.staff_collections is None:
            return None
        observation = self.staff_collections.current(
            principal,
            dealer_id,
            invoice_id,
            originals=originals,
            case_owner=case_owner,
        )
        if observation is None:
            return None
        return self._read(
            principal,
            staff_collection_reference(dealer_id, invoice_id),
            staff_collection_case_key(case_owner or principal, dealer_id, invoice_id),
            observation,
        )

    def _read(
        self,
        principal: PrincipalContext,
        reference: SourceReferenceInput,
        case_key: str,
        observation: DocumentManifest | None,
    ) -> CaseUnderstanding | None:
        tenant = principal.tenant_id
        runtime = self.runtime
        invoice = runtime.objects.resolve_source_reference(tenant, reference, principal)
        if invoice is None or invoice.kind != ObjectKind.DOCUMENT:
            return None
        observation_ids = (
            frozenset(section.evidence_id for section in observation.sections)
            if observation is not None and observation.is_active
            else frozenset()
        )

        snapshot = runtime.retrieval.freeze_snapshot(
            tenant, principal, RunId("workflow-understanding")
        )
        states = runtime.object_states.load(tenant, principal, snapshot, (invoice.object_id,))
        current = next(
            (target.current for target in states.targets if target.object_id == invoice.object_id),
            None,
        )
        entries: list[UnderstandingEntry] = []
        history: list[UnderstandingEntry] = []
        observations: set[EvidenceId] = set()
        if current is not None:
            prior = runtime.object_states.load_history(
                tenant, principal, snapshot, current, max_candidates=8
            )
            latest_ids = {entry.entry_version_id for entry in current.active_entries}
            candidates = {
                entry.entry_version_id: entry
                for state in (*prior, current)
                for entry in state.active_entries
            }
            candidates_ordered = sorted(
                candidates.values(),
                key=lambda e: (e.created_at, e.entry_version_id),
                reverse=True,
            )
            source_ids = {eid for entry in candidates_ordered for eid in _source_ids(entry)}
            visible_ids = runtime.evidence.visible_ids(tenant, tuple(source_ids), principal)
            document_keys = {
                citation.document_key
                for citation in runtime.evidence.document_citations(
                    tenant,
                    tuple(visible_ids),
                    catalog_version=snapshot.document_catalog_version,
                )
                if citation.document_key.startswith(f"{case_key}:observation:")
            }
            observations = {
                section.evidence_id
                for key in document_keys
                if (
                    manifest := runtime.evidence.document_manifest(
                        tenant,
                        reference.source_instance_id,
                        key,
                        principal,
                    )
                )
                and manifest.is_active
                for section in manifest.sections
            }
            for entry in candidates_ordered:
                ids = _source_ids(entry)
                if not visible_ids.issuperset(ids) or not observations.intersection(
                    entry.basis_evidence_ids
                ):
                    continue
                destination = (
                    entries
                    if entry.entry_version_id in latest_ids
                    and observation_ids.intersection(entry.basis_evidence_ids)
                    else history
                )
                if len(destination) < 5:
                    destination.append(
                        UnderstandingEntry(
                            entry_version_id=entry.entry_version_id,
                            statement=entry.statement,
                            formation=entry.formation_mode,
                            updated_at=entry.created_at,
                            effective_at=entry.effective_at,
                            evidence_ids=ids,
                        )
                    )

        # An exact invoice case never picks between different authorized reporting contexts.
        allowed_owners = self.read_owners & self.report_owners
        owner_id = next(iter(allowed_owners)) if len(allowed_owners) == 1 else None
        owner = runtime.objects.get(tenant, owner_id, principal) if owner_id else None
        return CaseUnderstanding(
            subject_object_id=invoice.object_id,
            subject_name=invoice.canonical_name,
            status="current" if entries else "awaiting_assimilation",
            entries=tuple(entries),
            history=tuple(history),
            original_evidence_ids=tuple(
                dict.fromkeys(
                    eid
                    for entry in (*entries, *history)
                    for eid in entry.evidence_ids
                    if eid in observations
                )
            ),
            report_owner_object_id=owner.object_id if owner is not None else None,
            latest_inquiry_reply=(
                self._latest_inquiry_reply(principal, invoice.object_id)
                if reference.source_instance_id == STAFF_COLLECTIONS_SOURCE
                else None
            ),
        )

    def for_staff_dispatch(
        self,
        principal: PrincipalContext,
        connection_id: str,
        originals: tuple[ArtifactRef, ...],
        key: tuple[str, ...],
    ) -> CaseInquiryReply | None:
        reference = staff_workflow_record_reference(connection_id, "dispatch", originals, key)
        subject = self.runtime.objects.resolve_source_reference(
            principal.tenant_id, reference, principal
        )
        if subject is None or subject.kind != ObjectKind.DOCUMENT:
            return None
        return self._latest_inquiry_reply(principal, subject.object_id)

    def _latest_inquiry_reply(
        self,
        principal: PrincipalContext,
        subject: ObjectId,
    ) -> CaseInquiryReply | None:
        if len(self.read_owners) != 1:
            return None
        try:
            view = read_understanding(
                self.runtime,
                principal,
                UnderstandingContext(
                    owner_object_id=next(iter(self.read_owners)),
                    subject_object_id=subject,
                ),
                self.read_owners,
            )
        except PermissionError:
            return None
        sources = sorted(
            (
                (inquiry_id, source)
                for inquiry_id, items in view.inquiry_sources.items()
                for source in items
            ),
            key=lambda item: (item[1].reported_at, item[1].evidence_id),
            reverse=True,
        )
        for inquiry_id, source in sources:
            evidence = self.runtime.evidence.get(principal.tenant_id, source.evidence_id, principal)
            if evidence is not None and evidence.candidate.content.strip():
                text = " ".join(evidence.candidate.content.split())
                if len(text) > 320:
                    text = text[:319].rstrip() + "…"
                return CaseInquiryReply(
                    investigation_id=inquiry_id,
                    evidence_id=source.evidence_id,
                    question_id=source.question_id,
                    author=source.author,
                    reported_at=source.reported_at,
                    text=text,
                )
        return None

    def original(
        self,
        principal: PrincipalContext,
        understanding: CaseUnderstanding | None,
        evidence_id: str,
    ) -> "ProductEvidenceSource":
        from .goals import ProductEvidenceSource

        if understanding is None or evidence_id not in understanding.original_evidence_ids:
            raise LookupError("This original statement is unavailable.")
        evidence = self.runtime.evidence.get(
            principal.tenant_id, EvidenceId(evidence_id), principal
        )
        if evidence is None or evidence.candidate.source_instance_id not in {
            SOURCE,
            STAFF_COLLECTIONS_SOURCE,
        }:
            raise LookupError("This original statement is unavailable.")
        return ProductEvidenceSource.from_evidence(evidence)


def _source_ids(entry: ObjectLocalStateEntryRecord) -> tuple[EvidenceId, ...]:
    return tuple(dict.fromkeys((*entry.basis_evidence_ids, *entry.support_evidence_ids)))


def read_workflow_analytics_understanding(
    analytics: WorkflowWorkspaceAnalytics,
    reader: CaseUnderstandingReader | None,
    principal: PrincipalContext,
    subscription_id: str,
    kind: str,
    metric_id: str,
    snapshot_id: str,
    record_id: str,
) -> CaseUnderstanding | None:
    record, original = analytics.contribution(
        principal, subscription_id, kind, metric_id, snapshot_id, record_id
    )
    if reader is None or record.type != "receivable":
        return None
    return reader(
        principal,
        dealer_id=record.values["dealer_id"],
        currency=record.values["currency"],
        invoice_id=record.values["invoice_id"],
        source=original,
        accepted_finance_record=True,
    )


def read_workflow_analytics_evidence(
    analytics: WorkflowWorkspaceAnalytics,
    reader: CaseUnderstandingReader | None,
    principal: PrincipalContext,
    subscription_id: str,
    kind: str,
    metric_id: str,
    snapshot_id: str,
    record_id: str,
    evidence_id: str,
) -> "ProductEvidenceSource":
    if reader is None:
        raise LookupError("This original statement is unavailable.")
    understanding = read_workflow_analytics_understanding(
        analytics,
        reader,
        principal,
        subscription_id,
        kind,
        metric_id,
        snapshot_id,
        record_id,
    )
    return reader.original(principal, understanding, evidence_id)


def read_workflow_case_evidence(
    reader: CaseUnderstandingReader | None,
    principal: PrincipalContext,
    case: "WorkflowWorkspaceCase",
    evidence_id: str,
) -> "ProductEvidenceSource":
    if reader is None:
        raise LookupError("This original statement is unavailable.")
    return reader.original(principal, case.understanding, evidence_id)
