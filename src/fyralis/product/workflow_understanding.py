"""Signed understanding of an exactly identified, authorized receivables invoice."""

import json
from typing import TYPE_CHECKING, Literal

from fyralis.app.compose import RuntimeApplication
from fyralis.app.receivables_case_evidence import RESOURCE, SOURCE, observation_key
from fyralis.app.understanding import UnderstandingEntry
from fyralis.foundation import Contract, EvidenceId, ObjectId, PrincipalContext, RunId
from fyralis.objects import ObjectKind, SourceReferenceInput
from fyralis.semantic_loop.object_states import ObjectLocalStateEntryRecord
from fyralis.tools import ArtifactRef

from .workflow_workspace_analytics import WorkflowWorkspaceAnalytics

if TYPE_CHECKING:
    from .goals import ProductEvidenceSource
    from .workflow_workspace import WorkflowWorkspaceCase


class CaseUnderstanding(Contract):
    subject_object_id: ObjectId
    subject_name: str
    status: Literal["current", "awaiting_assimilation"]
    entries: tuple[UnderstandingEntry, ...]
    history: tuple[UnderstandingEntry, ...]
    original_evidence_ids: tuple[EvidenceId, ...]
    report_owner_object_id: ObjectId | None


class CaseUnderstandingReader:
    """Read the same principal-scoped State and original Evidence as Understanding."""

    def __init__(
        self,
        runtime: RuntimeApplication,
        *,
        read_owners: frozenset[ObjectId] = frozenset(),
        report_owners: frozenset[ObjectId] = frozenset(),
    ) -> None:
        self.runtime = runtime
        self.read_owners = read_owners
        self.report_owners = report_owners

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
        invoice = runtime.objects.resolve_source_reference(
            tenant,
            SourceReferenceInput(
                source_instance_id=SOURCE,
                namespace="erp.receivables.invoice",
                value=json.dumps(identity, separators=(",", ":")),
            ),
            principal,
        )
        if invoice is None or invoice.kind != ObjectKind.DOCUMENT:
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
                if (manifest := runtime.evidence.document_manifest(tenant, SOURCE, key, principal))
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
        )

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
        if evidence is None or evidence.candidate.source_instance_id != SOURCE:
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
