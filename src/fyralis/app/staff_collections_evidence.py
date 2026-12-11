"""Publish exact, owner-scoped observations from the installed Collections workflow."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from hashlib import sha256
from typing import TYPE_CHECKING, Any, cast

from fyralis.app.staff_collection_cutoff import (
    collections_source_cutoffs,
    latest_collections_cutoff,
)
from fyralis.app.staff_observation_document import (
    ObservationFormat,
    publish_staff_observation,
    source_line,
)
from fyralis.app.staff_question_work import SEND, SentQuestion
from fyralis.evidence import DocumentManifest, EvidenceLedger, RevisionCapability, SourceDescriptor
from fyralis.foundation import PrincipalContext, SourceInstanceId
from fyralis.objects import ObjectRegistry, SourceReferenceInput
from fyralis.tools import ArtifactRef, canonical_json

if TYPE_CHECKING:
    from psycopg import Connection

    from fyralis.app.staff_cases import StaffCase, StaffCaseService
    from fyralis.app.staff_questions import StaffQuestions, StaffQuestionView
    from fyralis.app.staff_workflow_records import DomainFinancePosting
    from fyralis.connectors import RecordRow

STAFF_COLLECTIONS_SOURCE = SourceInstanceId("fyralis:staff-collections-case:v1")
_CASE_ATTRIBUTE = "staff_collection_case"
_COLLECTIONS = "jagadamba-staff:collections"
_OBSERVATION = ObservationFormat(
    command_prefix="staff-collections",
    locator_family="staff-collections-case",
    heading_id="invoice-subject",
    block_id="collections-observation",
    resolver_version="staff-collections-invoice-v1",
    title_suffix="Dated Collections observation",
)


def staff_collection_case_key(
    principal: PrincipalContext,
    dealer_id: str,
    invoice_id: str,
) -> str:
    return canonical_json((str(principal.principal_id), dealer_id, "NPR", invoice_id))


def staff_collection_reference(dealer_id: str, invoice_id: str) -> SourceReferenceInput:
    return SourceReferenceInput(
        source_instance_id=STAFF_COLLECTIONS_SOURCE,
        namespace="erp.receivables.invoice",
        value=canonical_json((dealer_id, "NPR", invoice_id)),
    )


def _originals(refs: tuple[ArtifactRef, ...]) -> str:
    return canonical_json(tuple(ref.evidence_id for ref in refs))


def _source_line(ref: ArtifactRef, rows: tuple[int, ...] | None) -> str:
    return source_line(ref, rows, absent="none for this invoice")


def _posting_lines(postings: dict[int, DomainFinancePosting], rows: tuple[int, ...]) -> list[str]:
    from fyralis.app.staff_workflow_records import COLLECTION_POSTING_LIMIT

    matched = [postings[position] for position in rows if position in postings]
    lines = []
    for item in matched[-COLLECTION_POSTING_LIMIT:]:
        date = (
            f"The export records a posting time of {item.posted_at.isoformat()}."
            if item.posted_at is not None
            else "The original has no usable posting timestamp."
        )
        lines.append(
            f"Bank allocation export row {item.source_row} records posting {item.posting} "
            f"for NPR {item.amount}. {date}"
        )
    if len(matched) > COLLECTION_POSTING_LIMIT:
        lines.append("The accepted bank original contains additional matched allocation rows.")
    if lines:
        lines.append(
            "These timestamps describe postings in the allocation export. "
            "Bank receipt and file-delivery times require their own originals."
        )
    return lines


class StaffCollectionsEvidence:
    def __init__(self, cases: StaffCaseService, objects: ObjectRegistry) -> None:
        self.cases = cases
        self.host = cases.host
        self.objects = objects

    def current(
        self,
        principal: PrincipalContext,
        dealer_id: str,
        invoice_id: str,
        *,
        originals: tuple[ArtifactRef, ...] | None = None,
        case_owner: PrincipalContext | None = None,
    ) -> DocumentManifest | None:
        """Latest authorized dated observation retained from a completed case poll."""
        if principal.tenant_id != self.host.tenant_id:
            return None
        if case_owner is not None and case_owner != self.cases.shared_workspace_owner(principal):
            return None
        case_key = staff_collection_case_key(case_owner or principal, dealer_id, invoice_id)
        tenant = principal.tenant_id
        with self.cases._db(principal) as conn:
            row = conn.execute(
                """
                SELECT head.document_key, (
                    SELECT basis.attribute_value
                    FROM evidence.document_revision_attributes basis
                    WHERE (basis.tenant_id,basis.source_instance_id,
                           basis.document_key,basis.revision_key)
                      = (attr.tenant_id,attr.source_instance_id,attr.document_key,attr.revision_key)
                      AND basis.attribute_key='staff_finance_originals'
                )
                FROM evidence.document_revision_attributes attr
                JOIN evidence.document_heads head
                  ON (head.tenant_id,head.source_instance_id,
                      head.document_key,head.current_revision_key)
                   = (attr.tenant_id,attr.source_instance_id,attr.document_key,attr.revision_key)
                WHERE attr.tenant_id=%s AND attr.source_instance_id=%s
                  AND attr.attribute_key=%s AND attr.attribute_value=%s
                ORDER BY head.catalog_version DESC LIMIT 1
                """,
                (str(tenant), str(STAFF_COLLECTIONS_SOURCE), _CASE_ATTRIBUTE, case_key),
            ).fetchone()
        if row is None or (originals is not None and row[1] != _originals(originals)):
            return None
        return cast(EvidenceLedger, self.host.evidence).document_manifest(
            tenant, STAFF_COLLECTIONS_SOURCE, row[0], principal
        )

    def publish_subscription(self, principal: PrincipalContext, subscription_id: str) -> None:
        from fyralis.app.jagadamba_staff_presets import PRESETS
        from fyralis.app.staff_case_monitor import admissions_paused
        from fyralis.app.staff_cases import accepted_staff_case_source
        from fyralis.app.staff_workflow_records import read_finance_postings

        with self.cases._db(principal) as conn:
            spec, pin, paused = self.cases._subscription(
                conn, principal, subscription_id, lock=True
            )
            if (
                spec.authoring_id != _COLLECTIONS
                or paused
                or self.host.clock.now() >= spec.ends_at
                or admissions_paused(conn, self.cases._owner(principal), subscription_id)
            ):
                return
            self.cases._binding(principal, spec, pin)
            cases = self.cases._cases(conn, principal, subscription_id)
            if not cases:
                return
            refs_list = []
            for source in spec.settlement.sources:
                original = source.source
                head = self.host.artifacts.head(
                    principal, original.resource_id, original.artifact_id
                )
                if head is None:
                    return
                refs_list.append(accepted_staff_case_source(self.host, principal, head))
            refs = tuple(refs_list)
            if not all(self.host.artifacts.is_current(principal, ref) for ref in refs):
                return
            cutoff = None
            cutoff_confirmed = True
            stale_bank_cutoff = None
            if spec.collections_cutoff is not None:
                now = self.host.clock.now()
                cutoff = latest_collections_cutoff(now, spec.collections_cutoff)
                try:
                    aging_cutoff, bank_cutoff = collections_source_cutoffs(
                        self.host.artifacts,
                        principal,
                        refs,
                    )
                    cutoff_confirmed = aging_cutoff == bank_cutoff == cutoff
                    if aging_cutoff == cutoff and bank_cutoff < cutoff:
                        stale_bank_cutoff = bank_cutoff
                except ValueError:
                    cutoff_confirmed = False
            evidence = cast(EvidenceLedger, self.host.evidence).on_connection(conn)
            evidence.register_source(
                SourceDescriptor(
                    tenant_id=principal.tenant_id,
                    source_instance_id=STAFF_COLLECTIONS_SOURCE,
                    descriptor_version=1,
                    source_type="staff_collections_case",
                    semantic_role="Reviewed Collections observations about an exact invoice",
                    authority_notes="Finance verifies balances. Staff reports retain attribution.",
                    freshness_notes="Observations cite accepted files, their revisions and rows.",
                    revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
                )
            )
            postings = (
                read_finance_postings(
                    self.host.artifacts,
                    principal,
                    refs[1],
                    spec.settlement.sources[1].value,
                )
                if cutoff is not None and cutoff_confirmed
                else {}
            )
            for case in cases:
                primary = next(
                    (
                        check
                        for check in case.measurements
                        if check.label == PRESETS["collections"].primary_label
                    ),
                    None,
                )
                row = (
                    primary.row
                    if cutoff_confirmed
                    and primary is not None
                    and primary.row.key == case.key
                    and primary.sources == refs
                    else None
                )
                if row is not None or not cutoff_confirmed:
                    self._publish_case(
                        principal,
                        conn,
                        evidence,
                        subscription_id,
                        case,
                        refs,
                        row,
                        cutoff,
                        cutoff_confirmed,
                        postings,
                        stale_bank_cutoff,
                    )

    def _publish_case(
        self,
        principal: PrincipalContext,
        conn: Connection[Any],
        evidence: EvidenceLedger,
        subscription_id: str,
        case: StaffCase,
        refs: tuple[ArtifactRef, ...],
        row: RecordRow | None,
        cutoff: datetime | None,
        cutoff_confirmed: bool,
        postings: dict[int, DomainFinancePosting],
        stale_bank_cutoff: datetime | None,
    ) -> None:
        dealer, invoice = case.key
        name = f"Invoice {invoice} for {dealer} in NPR"
        finance = (
            f"Finance recorded NPR {row.operands[1]} in matched bank allocations "
            f"and NPR {max(Decimal(0), Decimal(row.value)):f} in overdue balance."
            if row is not None and row.value is not None and all(row.source_rows)
            else "The reviewed Finance exports do not establish this invoice's overdue balance."
        )
        lines = [f"{name}. {finance}"]
        if cutoff is not None:
            lines.append(
                f"Matched Finance reporting cutoff: {cutoff.isoformat()}."
                if cutoff_confirmed
                else f"Finance coverage is unknown at the required cutoff {cutoff.isoformat()}."
            )
        if stale_bank_cutoff is not None:
            lines.append(
                f"Latest accepted bank allocation cutoff: {stale_bank_cutoff.isoformat()}. "
                "The aging export covers the required cutoff. The bank export does not."
            )
        positions = row.source_rows if row is not None else (None,) * len(refs)
        lines.extend(_source_line(ref, rows) for ref, rows in zip(refs, positions, strict=True))
        if row is not None and row.value is not None and cutoff_confirmed:
            lines.extend(_posting_lines(postings, row.source_rows[1]))
        staff_promise = case.collection_promise
        extra_refs: tuple[ArtifactRef, ...] = ()
        need_attributes: tuple[tuple[str, str], ...] = ()
        if staff_promise is not None:
            saved = staff_promise.source
            if not saved.evidence_id or not self.host._artifact_evidence(principal, saved):
                raise PermissionError("The signed Collections promise original is unavailable.")
            name_of_staff = cast("StaffQuestions", self.host.staff_questions).display_name(
                staff_promise.staff
            )
            lines.append(
                f"Sales report by {name_of_staff} ({staff_promise.staff}) "
                f"at {staff_promise.reported_at.isoformat()}: {staff_promise.text}\n"
                f"Reviewed reported promise: NPR {staff_promise.amount} by "
                f"{staff_promise.due_at.isoformat()}. "
                f"{_source_line(saved, (staff_promise.source_row,))}"
            )
            extra_refs = (saved,)
            if (
                stale_bank_cutoff is not None
                and cutoff is not None
                and staff_promise.due_at <= cutoff
            ):
                lines.append(
                    f"Payment promised for {staff_promise.due_at.isoformat()} cannot be verified "
                    "from the available Finance files. The next Collections decision depends on "
                    "whether the allocation was recorded by the required cutoff."
                )
        if (
            staff_promise is not None
            and cutoff is not None
            and staff_promise.due_at <= cutoff
            and (stale_bank_cutoff is not None or cutoff_confirmed)
        ):
            from fyralis.app.workflow_evidence_needs import need_for

            target = staff_promise.due_at.isoformat()
            need = need_for(
                self.host,
                principal,
                key=(subscription_id, case.case_id, "bank-coverage", target),
                question=f"Has the bank allocation file covering {target} arrived for invoice {invoice} for {dealer}?",
                resolution=f"Review the accepted bank allocation file that covers the payment deadline for {invoice}.",
                consequence=f"The due payment promise for {invoice} depends on the missing accepted bank allocation file.",
                recipient=str(principal.principal_id),
                resolved=cutoff_confirmed,
            )
            if cutoff_confirmed:
                lines.append(
                    f"The accepted bank allocation file covers the payment deadline for {invoice}."
                )
            lines.append(need.statement())
            need_attributes = need.attributes(principal)
        progress = case.progress
        if progress is not None and cutoff_confirmed and row is not None:
            if progress.posted is None:
                lines.append("Finance verification of the reported promise is unknown.")
            else:
                _, baseline_bank = progress.baseline_sources
                if not self.host._artifact_evidence(principal, baseline_bank):
                    raise PermissionError(
                        "The signed promise's original bank baseline is unavailable."
                    )
                lines.append(
                    f"Finance recorded NPR {progress.posted} since the promise's matched "
                    f"bank baseline of NPR {progress.baseline}. "
                    f"Reviewed promise status: {progress.status}. "
                    f"{_source_line(baseline_bank, progress.baseline_rows)}"
                )
                extra_refs = (*extra_refs, baseline_bank)
        audience = self.host.workflow_evidence_readers | {str(principal.principal_id)}
        question = self.current_inquiry(principal, case)
        report_lines = self._report_lines(principal, case)
        if question is not None:
            actor = cast("StaffQuestions", self.host.staff_questions).display_name(
                question.recipient
            )
            report_lines.append(
                f"Staff Work already owns this Finance request. Work "
                f"{case.collection_inquiry_work_id} issued question {question.question_id} to "
                f"{actor} at {question.sent_at.isoformat()}: {question.question}"
            )
        if len(audience) > 1:
            self._publish_document(
                principal,
                conn,
                evidence,
                subscription_id,
                case,
                name,
                refs,
                extra_refs,
                lines,
                audience,
                cutoff=cutoff,
                need_attributes=need_attributes,
            )
            if not report_lines:
                return
        self._publish_document(
            principal,
            conn,
            evidence,
            subscription_id,
            case,
            name,
            refs,
            extra_refs,
            [*lines, *report_lines],
            frozenset({str(principal.principal_id)}),
            cutoff=cutoff,
            question_id=question.question_id if question else None,
            need_attributes=need_attributes if len(audience) == 1 else (),
        )

    def _publish_document(
        self,
        principal: PrincipalContext,
        conn: Connection[Any],
        evidence: EvidenceLedger,
        subscription_id: str,
        case: StaffCase,
        name: str,
        refs: tuple[ArtifactRef, ...],
        extra_refs: tuple[ArtifactRef, ...],
        lines: list[str],
        audience: frozenset[str],
        *,
        cutoff: datetime | None,
        question_id: str | None = None,
        need_attributes: tuple[tuple[str, str], ...] = (),
    ) -> None:
        dealer, invoice = case.key
        case_key = staff_collection_case_key(principal, dealer, invoice)
        series: tuple[tuple[str, str], ...] = ()
        if cutoff is not None:
            scope = canonical_json((case_key, cutoff.isoformat(), sorted(audience)))
            series = (
                ("route_ordering_series", sha256(scope.encode()).hexdigest()),
                ("route_ordering_legacy_attribute", _CASE_ATTRIBUTE),
            )
        publish_staff_observation(
            self.host,
            self.objects.on_connection(conn),
            evidence,
            principal,
            format=_OBSERVATION,
            reference=staff_collection_reference(dealer, invoice),
            series_key=case_key,
            subscription_id=subscription_id,
            record_id=case.case_id,
            name=name,
            refs=(*refs, *extra_refs),
            lines=lines,
            audience=audience,
            attributes=(
                (_CASE_ATTRIBUTE, case_key),
                *series,
                *need_attributes,
                ("staff_case_id", case.case_id),
                ("staff_subscription_id", subscription_id),
                ("staff_finance_originals", _originals(refs)),
                *((("staff_work_question_id", question_id),) if question_id is not None else ()),
            ),
        )

    def current_inquiry(
        self,
        principal: PrincipalContext,
        case: StaffCase,
    ) -> StaffQuestionView | None:
        work_id = case.collection_inquiry_work_id
        mailbox = self.host.staff_questions
        if work_id is None or mailbox is None or work_id not in case.work_ids:
            return None
        work = self.host.work.read_saved(principal, work_id)
        if work.status not in {"running", "waiting"}:
            return None
        for result in work.results:
            if (
                result.tool != SEND
                or result.status != "completed"
                or result.command_id in work.invalidated_commands
            ):
                continue
            sent = SentQuestion.model_validate_json(cast(str, result.data_json))
            question = mailbox.view(principal, sent.native_id)
            if not question.closed and (
                question.case_id,
                question.owner_id,
                question.recipient,
            ) == (case.case_id, str(principal.principal_id), sent.recipient):
                return question
        return None

    def _report_lines(self, principal: PrincipalContext, case: StaffCase) -> list[str]:
        mailbox = self.host.staff_questions
        if mailbox is None:
            return []
        lines = []
        for report in case.reports:
            question = mailbox.read(principal, report.question_id)
            if (question.case_id, question.owner_id, question.recipient) != (
                case.case_id,
                str(principal.principal_id),
                report.recipient,
            ) or not any(
                (reply.message_id, reply.text, reply.received_at)
                == (report.message_id, report.text, report.received_at)
                for reply in question.replies
            ):
                raise PermissionError(
                    "The signed staff report original no longer matches this case."
                )
            lines.append(
                f"Staff report by {mailbox.display_name(report.recipient)} ({report.recipient}) "
                f"at {report.received_at.isoformat()}: {report.text}\n"
                f"Original: {question.channel} question {report.question_id}, "
                f"message {report.message_id}."
            )
        return lines
