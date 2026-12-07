"""Admit accepted rows from installed staff workflows through the ordinary poll."""

from __future__ import annotations

import json
from datetime import timedelta
from decimal import Decimal
from typing import TYPE_CHECKING, cast
from unicodedata import normalize

from fyralis.app.jagadamba_staff_presets import PRESETS
from fyralis.app.staff_case_monitor import admissions_paused
from fyralis.app.staff_cases import STAFF_PRESET_PREFIX
from fyralis.app.staff_observation_document import (
    ObservationFormat,
    publish_staff_observation,
    source_line,
)
from fyralis.evidence import (
    DocumentEntitlement,
    EntitlementCapability,
    RevisionCapability,
    SourceDescriptor,
)
from fyralis.foundation import PrincipalContext, SourceInstanceId
from fyralis.objects import SourceReferenceInput
from fyralis.tools import ArtifactRef, ToolRejected, canonical_json

if TYPE_CHECKING:
    from datetime import datetime

    from fyralis.app.staff_cases import StaffCase, StaffCaseService
    from fyralis.app.staff_workflow_records import DomainRecord
    from fyralis.evidence import EvidenceLedger
    from fyralis.objects import ObjectRegistry

STAFF_WORKFLOW_RECORD_SOURCE = SourceInstanceId("fyralis:staff-workflow-record:v1")
_PERIOD_BASIS = {
    "orders": "Accepted export revisions establish quantities. The intake cohort is undated.",
    "lost_sales": "Six reviewed baseline periods, the review period and later posted trading.",
    "dispatch": "Accepted export revisions establish quantities. The dispatch cutoff is undated.",
    "management": "The exports identify prior and current bills and output without dates.",
}
_RECORD_NAMES = {
    "orders": "Dealer order line",
    "lost_sales": "Outlet sales and recovery",
    "dispatch": "Dispatch shipment line",
    "management": "Site electricity comparison",
    "daily": "Yard stock reconciliation",
}
_OBSERVATION = ObservationFormat(
    command_prefix="staff-workflow-record",
    locator_family="staff-workflow-record",
    heading_id="staff-record-subject",
    block_id="staff-record-observation",
    resolver_version="staff-workflow-record-v1",
    title_suffix="Dated workflow observation",
)


def staff_workflow_record_reference(
    connection_id: str,
    kind: str,
    refs: tuple[ArtifactRef, ...],
    key: tuple[str, ...],
) -> SourceReferenceInput:
    return SourceReferenceInput(
        source_instance_id=STAFF_WORKFLOW_RECORD_SOURCE,
        namespace=f"erp.staff-workflow.{kind}",
        value=canonical_json(
            (
                connection_id,
                tuple((ref.resource_id, ref.artifact_id) for ref in refs),
                key,
            )
        ),
    )


def _observation_text(kind: str, record: DomainRecord, name: str) -> list[str]:
    period = (
        f"Reporting cutoff key in the ledger: {record.key[1]}."
        if kind == "daily"
        else _PERIOD_BASIS[kind]
    )
    numbers = []
    for cell in record.cells:
        quantity = (
            "unknown" if cell.value is None else " ".join(filter(None, (cell.value, cell.unit)))
        )
        numbers.append(f"{cell.label}: {quantity}")
    return [
        f"{name}. Native record status: {record.status.replace('_', ' ')}.",
        period,
        *([record.reason] if record.reason else []),
        *numbers,
    ]


def _withdraw_uncorrected_daily_observations(
    evidence: EvidenceLedger, principal: PrincipalContext, now: datetime,
    document_keys: tuple[str, ...], series_key: str, refs: tuple[ArtifactRef, ...],
) -> None:
    """Withdraw previously published closing figures for these exact unanchored inputs."""
    source = STAFF_WORKFLOW_RECORD_SOURCE
    pins = tuple(f"Evidence {ref.evidence_id}. SHA-256 {ref.sha256}." for ref in refs)
    prefix = "Expected closing stock (posted ledger): "
    for doc_key in document_keys:
        if doc_key.rsplit(":observation:", 1)[0] != series_key:
            continue
        manifest = evidence.document_manifest(principal.tenant_id, source, doc_key, principal)
        if manifest is None:
            continue
        for section in manifest.sections:
            item = evidence.get(principal.tenant_id, section.evidence_id, principal)
            if item is None:
                continue
            content = item.candidate.content
            if all(pin in content for pin in pins) and any(
                line.startswith(prefix) and line != prefix + "unknown"
                for line in content.splitlines()
            ):
                evidence.append_document_entitlement(
                    principal.tenant_id, source, doc_key,
                    DocumentEntitlement(
                        capability=EntitlementCapability.UNAVAILABLE,
                        observed_at=max(now, item.recorded_at) + timedelta(microseconds=1),
                    ),
                    f"staff-workflow-correct-daily-opening:{manifest.revision_key}",
                )
                break


class StaffWorkflowEvidence:
    def __init__(self, cases: StaffCaseService, objects: ObjectRegistry):
        self.cases = cases
        self.host = cases.host
        self.objects = objects

    def publish_subscription(self, principal: PrincipalContext, subscription_id: str) -> None:
        # Reuse the same uncapped native record calculation behind signed case reads.
        from fyralis.app.staff_workflow_records import (
            Preset,
            project_workflow_record,
            read_preset_observations,
        )

        with self.cases._db(principal) as conn:
            spec, pin, paused = self.cases._subscription(
                conn, principal, subscription_id, lock=True
            )
            kind = cast(Preset, spec.authoring_id.removeprefix(STAFF_PRESET_PREFIX))
            now = self.host.clock.now()
            if (
                not spec.authoring_id.startswith(STAFF_PRESET_PREFIX)
                or kind not in _RECORD_NAMES
                or paused
                or now >= spec.ends_at
                or admissions_paused(conn, self.cases._owner(principal), subscription_id)
            ):
                return
            self.cases._binding(principal, spec, pin)
            results = self.cases._results(principal, spec, now=now)
            cases = self.cases._cases(conn, principal, subscription_id)
            presets = self.cases.presets
            assert presets is not None  # The signed preset binding above requires this runtime.
            refs = tuple(
                presets._ref_map(
                    PRESETS[kind],
                    presets._inputs(spec.authoring_id),
                    tuple(ref for result in results for ref in result.sources),
                ).values()
            )
            evidence = self.host.evidence.on_connection(conn)
            evidence.register_source(
                SourceDescriptor(
                    tenant_id=principal.tenant_id,
                    source_instance_id=STAFF_WORKFLOW_RECORD_SOURCE,
                    descriptor_version=1,
                    source_type="staff_workflow_record",
                    semantic_role="Native workflow measurements and attributed staff reports",
                    authority_notes="Cited originals establish facts for the reviewed scope.",
                    freshness_notes="Captures accepted file revisions and contributing rows.",
                    revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
                )
            )
            actor = str(principal.principal_id)
            scope = canonical_json((actor, subscription_id))
            prior_documents = evidence.current_document_keys_by_attribute(
                principal.tenant_id, STAFF_WORKFLOW_RECORD_SOURCE, "staff_observation_scope", scope,
            )
            prior_series = {key.rsplit(":observation:", 1)[0] for key in prior_documents}
            prior_keys = {tuple(json.loads(series)[2]) for series in prior_series}
            observations = read_preset_observations(
                self.cases,
                principal,
                spec,
                cases,
                results,
                retained_keys=prior_keys,
            )
            if not all(self.host.artifacts.is_current(principal, ref) for ref in refs):
                return
            objects = self.objects.on_connection(conn)
            for observation in observations:
                record = project_workflow_record(kind, observation, scope_id=scope)
                series = canonical_json((actor, subscription_id, record.key))
                if kind == "daily" and observation.measures[0] is not None:
                    anchor_rows = observation.measures[0].row.anchor_rows
                    if anchor_rows and anchor_rows[0] != 1:
                        _withdraw_uncorrected_daily_observations(
                            evidence, principal, now, prior_documents, series, refs,
                        )
                label = normalize("NFC", " ".join(record.label.split()))
                name = f"{_RECORD_NAMES[kind]} {label}"
                lines = _observation_text(kind, record, name)
                positions = {
                    (ref.resource_id, ref.artifact_id): ref.row_numbers
                    for ref in record.source_refs
                }
                lines.extend(
                    source_line(
                        ref,
                        positions.get((ref.resource_id, ref.artifact_id), ()),
                        absent="none for this record",
                    )
                    for ref in refs
                )
                need_attributes: tuple[tuple[str, str], ...] = ()
                quantity_observation: tuple[str, list[str], tuple[tuple[str, str], ...]] | None = None
                if kind == "dispatch" and record.status in {"missing_receipt", "reconciled", "mismatch"}:
                    from fyralis.app.workflow_evidence_needs import need_for

                    shipment, line = record.key
                    recipient = presets._inputs(spec.authoring_id).staff.get("receiving")
                    quantity_series = canonical_json((actor, subscription_id, record.key, "receiving-quantity"))
                    measures = {cell.id: cell for cell in record.cells}
                    pending = measures["awaiting_acceptance"]
                    short = (
                        record.status == "mismatch" and pending.value is not None and Decimal(pending.value) > 0
                    )
                    corrected = record.status == "reconciled" and quantity_series in prior_series
                    if short or corrected:
                        shipped = measures["shipped"].value
                        signed = measures["accepted"].value
                        unit = pending.unit or "units"
                        variance = (
                            f"The gate register records {shipped} {unit} and the signed receiving note "
                            f"records {signed} {unit} for shipment {shipment}, line {line}."
                        )
                        quantity_need = need_for(
                            self.host, principal,
                            key=(subscription_id, record.key, "receiving-quantity"),
                            question=(
                                f"Can Receiving reconcile the difference of {pending.value} {unit} for shipment "
                                f"{shipment}, line {line}? {variance}"
                            ),
                            resolution=(
                                f"Review accepted records that reconcile the dispatched and signed "
                                f"quantities for shipment {shipment}, line {line}."
                            ),
                            consequence=f"{variance} The accepted records leave {pending.value} {unit} to reconcile.",
                            recipient=recipient, resolved=corrected,
                        )
                        quantity_observation = (
                            quantity_series,
                            [*lines, "Receiving quantity reconciliation.", quantity_need.statement()],
                            quantity_need.attributes(principal),
                        )
                    need = need_for(
                        self.host, principal,
                        key=(subscription_id, record.key, "signed-receiving-note"),
                        question=f"Where is the signed receiving note for shipment {shipment}, line {line}?",
                        resolution=f"Receive a matched signed acceptance record for shipment {shipment}, line {line}.",
                        consequence=f"Shipment {shipment}, line {line} has a gate load but signed receiving evidence is missing.",
                        recipient=recipient,
                        resolved=record.status != "missing_receipt",
                    )
                    if need.resolved:
                        lines.append(f"The accepted receiver register now covers {shipment}, line {line}.")
                    lines.append(need.statement())
                    need_attributes = need.attributes(principal)
                reported = self._staff_lines(principal, observation.case)
                attributes = (
                    ("staff_observation_scope", scope),
                    ("staff_subscription_id", subscription_id),
                    ("staff_workflow_kind", kind),
                    ("staff_record_key", canonical_json(record.key)),
                )
                if record.native_case_id is not None:
                    attributes += (("staff_case_id", record.native_case_id),)
                authority = self.host.workflow_evidence_readers | {actor}
                audience = {"business": (series, lines, authority, need_attributes)}
                if reported:
                    audience["signed_staff"] = (series, [*lines, *reported], frozenset({actor}), ())
                if quantity_observation is not None:
                    quantity_key, quantity_lines, quantity_attributes = quantity_observation
                    audience["receiving_quantity"] = (quantity_key, quantity_lines, authority, quantity_attributes)
                for visibility, (series_key, content, readers, obligation) in audience.items():
                    publish_staff_observation(
                        self.host,
                        objects,
                        evidence,
                        principal,
                        format=_OBSERVATION,
                        reference=staff_workflow_record_reference(
                            self.host.connection_id, kind, refs, record.key
                        ),
                        series_key=series_key,
                        subscription_id=subscription_id,
                        record_id=record.source_record_id,
                        name=name,
                        refs=refs,
                        lines=content,
                        audience=readers,
                        attributes=(
                            *attributes, ("staff_record_audience", visibility),
                            *obligation,
                        ),
                    )

    def _staff_lines(self, principal: PrincipalContext, case: StaffCase | None) -> list[str]:
        if case is None or self.host.staff_questions is None:
            return []
        mailbox = self.host.staff_questions
        lines = []
        try:
            deliveries = self.cases._question_deliveries(principal, case)
        except (PermissionError, LookupError, ToolRejected):
            return []
        for work_id, question in deliveries:
            recipient = mailbox.display_name(question.recipient)
            status = "closed" if question.closed else "issued"
            lines.append(
                f"Staff question {question.question_id} ({question.channel}, {status}) under "
                f"Work {work_id} to {recipient} ({question.recipient}) "
                f"at {question.sent_at.isoformat()}: {question.question}"
            )
            for reply in question.replies:
                current = reply == question.replies[-1]
                prefix = "Latest staff report" if current else "Earlier staff report"
                lines.append(
                    f"{prefix} by {recipient} ({question.recipient}) "
                    f"at {reply.received_at.isoformat()} from {reply.channel} "
                    f"question {question.question_id}, message {reply.message_id}: "
                    f"{reply.text}"
                )
        return lines
