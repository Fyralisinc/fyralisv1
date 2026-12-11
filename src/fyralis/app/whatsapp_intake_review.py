"""Signed invoice review over durable intake-only WhatsApp media."""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Awaitable, Callable, Mapping, Sequence
from datetime import UTC, datetime
from typing import Annotated, Any, Literal

from psycopg import Cursor
from psycopg.rows import dict_row
from pydantic import Field

from fyralis.app.goal_clarifications import (
    GoalClarificationConflict,
    GoalClarificationService,
    HumanFeedbackOrigin,
    HumanFeedbackRequest,
)
from fyralis.app.whatsapp_gateway import (
    Sha256,
    WhatsAppGatewayInboundV1,
    parse_whatsapp_ask_command_v1,
)
from fyralis.app.whatsapp_media_runtime import WhatsAppMediaJobStoreV1, WhatsAppObjectReader
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import Contract, EvidenceId, ObjectId, PrincipalContext, TenantId
from fyralis.ingestion import MediaOccurrence
from fyralis.objects import ObjectKind, ObjectRegistry, SourceReferenceInput

_PATH = "/jagadamba/whatsapp/intake"
_EVENT_ID = re.compile(r"[0-9a-f]{64}")
_REVIEW_COLUMNS = (
    "event_id,revision,invoice_key,evidence_id,reviewer_id,reviewed_at,source_locator,"
    "object_digest,observed_value,value"
)
_REVIEW_SCOPE = "tenant_id=%s AND installation_id=%s AND installation_generation=%s AND event_id=%s"


class WhatsAppIntakeReviewCommand(Contract):
    expected_revision: Annotated[int, Field(ge=0)]
    invoice_key: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
    evidence_id: EvidenceId
    value: Annotated[str, Field(min_length=1, max_length=16000, pattern=r"\S")]


class WhatsAppIntakeReviewConflict(ValueError):
    pass


class MeetingSource(Contract):
    event_id: str
    source_id: str
    digest: str
    kind: Literal["text", "audio"]
    received_at: datetime
    text: str
    recording_digest: str | None = None


class WhatsAppReportInvoice(Contract):
    reference: SourceReferenceInput
    document_key: Annotated[str, Field(min_length=1)]


class WhatsAppTextReportProfile(Contract):
    company_object_id: ObjectId
    compartment: Annotated[str, Field(min_length=1, pattern=r"\S")]
    sender_digests: Annotated[dict[str, Sha256], Field(min_length=1)]
    invoices: Annotated[dict[Sha256, WhatsAppReportInvoice], Field(min_length=1)]


class WhatsAppTextReportCommand(Contract):
    invoice_key: Sha256


class WhatsAppIntakeReviewApi:
    """Expose a reviewed value only with current access to its invoice and reading."""

    def __init__(
        self,
        store: WhatsAppMediaJobStoreV1,
        ledger: EvidenceLedger,
        original_reader: WhatsAppObjectReader | None,
        reviewers: frozenset[str],
        resolve_invoice: Callable[[PrincipalContext, str], bool],
        *,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
        text_report_profile: WhatsAppTextReportProfile | None = None,
    ) -> None:
        if not reviewers or not reviewers <= (store.intake_audience or frozenset()):
            raise ValueError("Reviewers must be within the installation's native reading audience")
        self.store = store
        self.ledger = ledger
        self.original_reader = original_reader
        self.reviewers = reviewers
        self.resolve_invoice = resolve_invoice
        self.clock = clock
        self.text_report_profile = text_report_profile

    @property
    def _installation(self) -> tuple[str, str, int]:
        return self.store.tenant_id, self.store.installation_id, self.store.generation

    def _authorize(self, principal: PrincipalContext) -> None:
        if (
            str(principal.tenant_id) != self.store.tenant_id
            or str(principal.principal_id) not in self.reviewers
        ):
            raise PermissionError("WhatsApp review requires an authorized reviewer")

    def _authorize_reader(self, principal: PrincipalContext) -> None:
        if str(principal.tenant_id) != self.store.tenant_id or str(principal.principal_id) not in (
            self.store.intake_audience or frozenset()
        ):
            raise PermissionError("WhatsApp reading requires current audience access")

    def _readings(
        self, principal: PrincipalContext, evidence_ids: Sequence[str]
    ) -> list[dict[str, str]]:
        readings = []
        for identifier in evidence_ids:
            evidence = self.ledger.get(
                TenantId(self.store.tenant_id), EvidenceId(identifier), principal
            )
            if evidence is None:
                continue
            readings.append(
                {
                    "evidence_id": identifier,
                    "source_locator": evidence.candidate.source_locator,
                    "text": evidence.candidate.content,
                }
            )
        return readings

    def _latest_review(self, cur: Cursor[dict[str, Any]], event_id: str) -> dict[str, Any] | None:
        cur.execute(
            f"""SELECT {_REVIEW_COLUMNS} FROM connector_runtime.whatsapp_intake_reviews
            WHERE {_REVIEW_SCOPE} ORDER BY revision DESC LIMIT 1""",
            (*self._installation, event_id),
        )
        return cur.fetchone()

    def _visible_review(
        self,
        principal: PrincipalContext,
        review: dict[str, Any] | None,
        readings: list[dict[str, str]],
    ) -> dict[str, Any] | None:
        if review is None or not any(
            item["evidence_id"] == review["evidence_id"] for item in readings
        ):
            return None
        if not self.resolve_invoice(principal, review["invoice_key"]):
            return None
        return review

    def list_items(self, principal: PrincipalContext) -> list[dict[str, Any]]:
        self._authorize(principal)
        with self.store.connect() as conn, conn.cursor(row_factory=dict_row) as cur:
            conn.execute(
                "SELECT set_config('fyralis.tenant_id', %s, true)", (self.store.tenant_id,)
            )
            cur.execute(
                """SELECT job.event_id, msg.sender_jid, msg.received_at, msg.message_kind,
                          job.occurrence, job.state, job.failure_category, job.evidence_ids
                FROM connector_runtime.whatsapp_media_jobs job
                JOIN connector_runtime.whatsapp_gateway_messages msg USING
                  (tenant_id,installation_id,installation_generation,event_id)
                WHERE job.tenant_id=%s AND job.installation_id=%s AND job.installation_generation=%s
                  AND job.intake_only AND job.state IN ('intake_complete','intake_failed')
                ORDER BY msg.received_at DESC, job.event_id DESC LIMIT 100""",
                self._installation,
            )
            items = []
            for row in cur.fetchall():
                readings = self._readings(principal, row["evidence_ids"])
                if row["state"] == "intake_complete" and not readings:
                    continue
                current = self._latest_review(cur, row["event_id"])
                visible = self._visible_review(principal, current, readings)
                if current is not None and visible is None:
                    continue
                occurrence = row["occurrence"] or {}
                items.append(
                    {
                        "event_id": row["event_id"],
                        "sender_jid": row["sender_jid"],
                        "received_at": row["received_at"],
                        "media_kind": occurrence.get("inspection", {}).get(
                            "kind", row["message_kind"]
                        ),
                        "state": row["state"],
                        "failure_category": row["failure_category"],
                        "current_review": visible,
                        "readings": readings,
                    }
                )
            return items

    def _meeting_source_id(self, event_id: str) -> str:
        return hashlib.sha256(json.dumps((*self._installation, event_id)).encode()).hexdigest()

    def meeting_recording_source_ids(
        self,
        principal: PrincipalContext,
        recording_digest: str,
    ) -> list[str]:
        """Find the source IDs of exact recording copies within this intake."""
        self._authorize(principal)
        with self.store.connect() as conn:
            conn.execute(
                "SELECT set_config('fyralis.tenant_id', %s, true)", (self.store.tenant_id,)
            )
            rows = conn.execute(
                """SELECT msg.event_id FROM connector_runtime.whatsapp_media_jobs job
                   JOIN connector_runtime.whatsapp_gateway_messages msg USING
                       (tenant_id,installation_id,installation_generation,event_id)
                   WHERE job.tenant_id=%s AND job.installation_id=%s
                     AND job.installation_generation=%s AND job.intake_only
                     AND msg.admission_mode='bot' AND msg.message_kind='audio' AND job.object_digest=%s
                   ORDER BY msg.received_at, msg.event_id""",
                (*self._installation, recording_digest),
            ).fetchall()
        return [self._meeting_source_id(event_id) for (event_id,) in rows]

    def meeting_sources(
        self,
        principal: PrincipalContext,
        event_id: str | None = None,
    ) -> list[MeetingSource]:
        self._authorize(principal)
        return self._meeting_sources(principal, event_id)

    def _meeting_sources(
        self,
        principal: PrincipalContext,
        event_id: str | None,
        *,
        sender_digest: str | None = None,
    ) -> list[MeetingSource]:
        with self.store.connect() as conn, conn.cursor(row_factory=dict_row) as cur:
            conn.execute(
                "SELECT set_config('fyralis.tenant_id', %s, true)", (self.store.tenant_id,)
            )
            cur.execute(
                """SELECT msg.event_id, msg.inbound_digest, msg.message_kind, msg.received_at,
                          msg.inbound_payload, job.evidence_ids, job.object_digest
                   FROM connector_runtime.whatsapp_gateway_messages msg
                   LEFT JOIN connector_runtime.whatsapp_media_jobs job USING
                      (tenant_id,installation_id,installation_generation,event_id)
                   WHERE msg.tenant_id=%s AND msg.installation_id=%s AND msg.installation_generation=%s
                     AND msg.admission_mode='bot'
                     AND (%s::text IS NULL OR msg.event_id=%s)
                     AND (%s::text IS NULL OR msg.sender_identity_digest=%s)
                     AND (msg.message_kind='text' OR (msg.message_kind='audio'
                          AND job.intake_only AND job.state='intake_complete'))
                   ORDER BY msg.received_at DESC, msg.event_id DESC LIMIT 30""",
                (*self._installation, event_id, event_id, sender_digest, sender_digest),
            )
            rows = cur.fetchall()
        items = []
        for row in rows:
            if row["message_kind"] == "text":
                text = (
                    WhatsAppGatewayInboundV1.model_validate_json(
                        json.dumps(row["inbound_payload"])
                    ).text
                    or ""
                )
            else:
                readings = self._readings(principal, row["evidence_ids"])
                if not readings or len(readings) != len(row["evidence_ids"]):
                    continue
                text = "\n".join(
                    reading["text"].partition("\nDerived text:\n")[2].strip()
                    for reading in readings
                )
            if not text.strip() or len(text) > 16_000:
                continue
            content = hashlib.sha256(json.dumps((row["inbound_digest"], text)).encode()).hexdigest()
            items.append(
                MeetingSource(
                    event_id=row["event_id"],
                    source_id=self._meeting_source_id(row["event_id"]),
                    digest=content,
                    kind=row["message_kind"],
                    received_at=row["received_at"],
                    text=text,
                    recording_digest=row["object_digest"],
                )
            )
        return items

    def submit_text_report(
        self,
        principal: PrincipalContext,
        event_id: str,
        *,
        feedback: GoalClarificationService,
        invoice_key: str,
    ) -> dict[str, Any]:
        """Confirm an exact admitted text against the installed sender and invoice route."""
        self._authorize_reader(principal)
        profile = self.text_report_profile
        if profile is None or profile.compartment not in principal.compartments:
            raise PermissionError("Confirm only your own WhatsApp report in its signed audience")
        sender = profile.sender_digests.get(str(principal.principal_id))
        target = profile.invoices.get(invoice_key)
        if not sender or target is None:
            raise PermissionError("The signed report or its selected invoice is unavailable")
        sources = self._meeting_sources(principal, event_id, sender_digest=sender)
        if len(sources) != 1 or sources[0].kind != "text":
            raise PermissionError("The signed WhatsApp original is unavailable")
        source = sources[0]
        if parse_whatsapp_ask_command_v1(source.text).disposition != "non_command":
            raise ValueError("Choose a first-person report from WhatsApp intake")
        manifest = self.ledger.document_manifest(
            principal.tenant_id, target.reference.source_instance_id, target.document_key, principal
        )
        invoice = ObjectRegistry(self.store.connect, self.ledger).resolve_source_reference(
            principal.tenant_id, target.reference, principal
        )
        if (
            manifest is None
            or not manifest.is_active
            or not manifest.sections
            or invoice is None
            or invoice.kind != ObjectKind.DOCUMENT
        ):
            raise PermissionError("The selected invoice has no accessible reviewed original")
        return feedback.submit_feedback(
            principal,
            HumanFeedbackRequest(
                command_id="whatsapp:" + source.source_id,
                text=source.text,
                owner_object_id=profile.company_object_id,
                subject_object_ids=(invoice.object_id,),
                occurred_at=source.received_at,
                related_evidence_ids=tuple(section.evidence_id for section in manifest.sections),
            ),
            owner_object_ids=frozenset({profile.company_object_id}),
            origin=HumanFeedbackOrigin(
                channel="whatsapp",
                locator=f"fyralis://whatsapp/{source.source_id}/{source.event_id}",
                received_at=source.received_at,
                digest=source.digest,
            ),
        )

    def reviewed_for_invoice(
        self, principal: PrincipalContext, invoice_key: str
    ) -> list[dict[str, Any]]:
        self._authorize_reader(principal)
        if not self.resolve_invoice(principal, invoice_key):
            raise PermissionError("The selected ERP invoice is unavailable")
        with self.store.connect() as conn, conn.cursor(row_factory=dict_row) as cur:
            conn.execute(
                "SELECT set_config('fyralis.tenant_id', %s, true)", (self.store.tenant_id,)
            )
            cur.execute(
                """SELECT review.event_id,review.revision,review.invoice_key,review.evidence_id,
                          review.reviewer_id,review.reviewed_at,review.source_locator,
                          review.object_digest,review.observed_value,review.value,
                          job.occurrence #>> '{inspection,kind}' AS media_kind,
                          msg.sender_jid,msg.received_at
                FROM connector_runtime.whatsapp_intake_reviews review
                JOIN connector_runtime.whatsapp_media_jobs job USING
                  (tenant_id,installation_id,installation_generation,event_id)
                JOIN connector_runtime.whatsapp_gateway_messages msg USING
                  (tenant_id,installation_id,installation_generation,event_id)
                WHERE review.tenant_id=%s AND review.installation_id=%s
                  AND review.installation_generation=%s
                  AND review.invoice_key=%s AND NOT EXISTS (
                    SELECT 1 FROM connector_runtime.whatsapp_intake_reviews newer
                    WHERE newer.tenant_id=review.tenant_id
                      AND newer.installation_id=review.installation_id
                      AND newer.installation_generation=review.installation_generation
                      AND newer.event_id=review.event_id
                      AND newer.revision > review.revision
                  )
                ORDER BY review.reviewed_at,review.event_id""",
                (*self._installation, invoice_key),
            )
            records = cur.fetchall()
        return [record for record in records if self._readings(principal, (record["evidence_id"],))]

    def _complete_job(
        self, cur: Cursor[dict[str, Any]], event_id: str, *, lock: bool = False
    ) -> dict[str, Any]:
        cur.execute(
            """SELECT job.object_digest, job.occurrence, job.evidence_ids, msg.inbound_payload
            FROM connector_runtime.whatsapp_media_jobs job
            JOIN connector_runtime.whatsapp_gateway_messages msg USING
              (tenant_id,installation_id,installation_generation,event_id)
            WHERE job.tenant_id=%s AND job.installation_id=%s AND job.installation_generation=%s
              AND job.event_id=%s AND job.intake_only AND job.state='intake_complete'"""
            + (" FOR UPDATE OF job" if lock else ""),
            (*self._installation, event_id),
        )
        row = cur.fetchone()
        if row is None:
            raise LookupError("No completed intake item was found")
        return row

    def read_original(self, principal: PrincipalContext, event_id: str) -> bytes:
        content, _ = self._read_original(principal, event_id)
        return content

    def _read_original(
        self, principal: PrincipalContext, event_id: str
    ) -> tuple[bytes, MediaOccurrence]:
        self._authorize_reader(principal)
        if self.original_reader is None:
            raise PermissionError("This intake profile only confirms text reports")
        with self.store.connect() as conn, conn.cursor(row_factory=dict_row) as cur:
            conn.execute(
                "SELECT set_config('fyralis.tenant_id', %s, true)", (self.store.tenant_id,)
            )
            row = self._complete_job(cur, event_id)
            readings = self._readings(principal, row["evidence_ids"])
            review = self._latest_review(cur, event_id)
            if (
                len(readings) != len(row["evidence_ids"])
                or (review is not None and not self._visible_review(principal, review, readings))
                or (review is None and str(principal.principal_id) not in self.reviewers)
            ):
                raise PermissionError("The original intake item is no longer readable")
        inbound = WhatsAppGatewayInboundV1.model_validate_json(json.dumps(row["inbound_payload"]))
        original = self.original_reader.read_verified(inbound)
        if hashlib.sha256(original).hexdigest() != row["object_digest"]:
            raise ValueError("The stored original differs from its admitted digest")
        occurrence = MediaOccurrence.model_validate_json(json.dumps(row["occurrence"]))
        if occurrence.inspection.content_digest != row["object_digest"]:
            raise ValueError("The reading does not cite this admitted original")
        return original, occurrence

    def submit(
        self, principal: PrincipalContext, event_id: str, command: WhatsAppIntakeReviewCommand
    ) -> dict[str, Any]:
        self._authorize(principal)
        if not self.resolve_invoice(principal, command.invoice_key):
            raise PermissionError("The selected ERP invoice is unavailable")
        with self.store.connect() as conn, conn.cursor(row_factory=dict_row) as cur:
            conn.execute(
                "SELECT set_config('fyralis.tenant_id', %s, true)", (self.store.tenant_id,)
            )
            row = self._complete_job(cur, event_id, lock=True)
            readings = self._readings(principal, row["evidence_ids"])
            current = self._latest_review(cur, event_id)
            if current and self._visible_review(principal, current, readings) is None:
                raise PermissionError("The existing review is no longer readable")
            revision = current["revision"] if current else 0
            if command.expected_revision != revision:
                raise WhatsAppIntakeReviewConflict(
                    "The review changed. Reopen the original and retry."
                )
            reading = next(
                (item for item in readings if item["evidence_id"] == command.evidence_id), None
            )
            if reading is None:
                raise PermissionError("The selected reading does not belong to this original")
            occurrence = MediaOccurrence.model_validate_json(json.dumps(row["occurrence"]))
            if occurrence.inspection.content_digest != row["object_digest"]:
                raise ValueError("The reading does not cite this admitted original")
            cur.execute(
                f"""INSERT INTO connector_runtime.whatsapp_intake_reviews
                (tenant_id,installation_id,installation_generation,{_REVIEW_COLUMNS})
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING {_REVIEW_COLUMNS}""",
                (
                    *self._installation,
                    event_id,
                    revision + 1,
                    command.invoice_key,
                    command.evidence_id,
                    principal.principal_id,
                    self.clock(),
                    reading["source_locator"],
                    row["object_digest"],
                    reading["text"],
                    command.value,
                ),
            )
            result = cur.fetchone()
            assert result is not None
            return result

    async def handle(
        self,
        scope: Mapping[str, Any],
        receive: Callable[[], Awaitable[dict[str, Any]]],
        send: Callable[[dict[str, Any]], Awaitable[None]],
        principal: PrincipalContext,
        *,
        feedback: GoalClarificationService | None = None,
    ) -> bool:
        path = str(scope.get("path", ""))
        method = scope.get("method")
        suffix = path.removeprefix(_PATH + "/").split("/")
        if path == _PATH and method == "GET":
            action = "list"
        elif (
            path.startswith(_PATH + "/")
            and len(suffix) == 2
            and _EVENT_ID.fullmatch(suffix[0])
            and (
                (method, suffix[1]) in {("GET", "original"), ("POST", "review")}
                or (
                    (method, suffix[1]) == ("POST", "report")
                    and self.text_report_profile is not None
                    and feedback is not None
                )
            )
        ):
            action = suffix[1]
        else:
            return False
        headers = [(b"content-type", b"application/json"), (b"cache-control", b"no-store")]
        status = 200
        try:
            if action == "list":
                body = json.dumps({"items": self.list_items(principal)}, default=str).encode()
            elif action == "original":
                body, occurrence = self._read_original(principal, suffix[0])
                mime = occurrence.inspection.mime_type
                headers = [
                    (b"content-type", mime.encode("ascii")),
                    (b"x-content-type-options", b"nosniff"),
                    (b"cache-control", b"no-store"),
                ]
            else:
                data = bytearray()
                while True:
                    frame = await receive()
                    if frame.get("type") == "http.disconnect":
                        return True
                    data.extend(frame.get("body", b""))
                    if len(data) > 65_536:
                        raise ValueError("Intake review body is too large")
                    if not frame.get("more_body", False):
                        break
                if action == "report":
                    assert feedback is not None
                    report = WhatsAppTextReportCommand.model_validate_json(data)
                    saved = self.submit_text_report(
                        principal, suffix[0], feedback=feedback, invoice_key=report.invoice_key
                    )
                    status = 200 if saved["replayed"] else 201
                else:
                    saved = self.submit(
                        principal, suffix[0], WhatsAppIntakeReviewCommand.model_validate_json(data)
                    )
                body = json.dumps(saved, default=str).encode()
        except PermissionError:
            status, body = 403, b'{"error":"intake_review_denied"}'
        except LookupError:
            status, body = 404, b'{"error":"intake_item_not_found"}'
        except WhatsAppIntakeReviewConflict:
            status, body = 409, b'{"error":"intake_review_revision_changed"}'
        except GoalClarificationConflict as error:
            status = 409
            body = json.dumps({"error": "intake_report_conflict", "message": str(error)}).encode()
        except ValueError:
            status, body = 400, b'{"error":"invalid_intake_review"}'
        await send({"type": "http.response.start", "status": status, "headers": headers})
        await send({"type": "http.response.body", "body": body})
        return True
