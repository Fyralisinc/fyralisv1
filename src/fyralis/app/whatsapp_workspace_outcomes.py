"""Versioned native Work outcomes delivered to the originating admitted WhatsApp chat."""

from __future__ import annotations

import hashlib
import json
import logging
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import Annotated, Any, Literal
from zoneinfo import ZoneInfo

from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from pydantic import Field, field_validator, model_validator

from fyralis.answering import gap_principal_digest
from fyralis.app.whatsapp_gateway import (
    WHATSAPP_ACK_TOPIC_V1,
    WhatsAppGatewayInboundV1,
    _chat_partition_key,
)
from fyralis.app.whatsapp_questions import _authorize_workspace_sender
from fyralis.connectors import (
    NormalizationOutputKindV1,
    NormalizationOutputV1,
    RecordMeasurements,
    RecordMeasurementsResult,
)
from fyralis.connectors.operations.workflow_records import RecordProof, RecordVerification
from fyralis.execution import WorkNotFound, completion_satisfied
from fyralis.foundation import Contract


def work_outcome_reply_id(event_id: str, work_id: str, version: int) -> str:
    material = f"fyralis-whatsapp-work-outcome-v1\0{event_id}\0{work_id}\0{version}"
    return hashlib.sha256(material.encode()).hexdigest()


class WhatsAppWorkOutcomeV1(Contract):
    schema_version: Literal["whatsapp-gateway-work-outcome-v1"] = "whatsapp-gateway-work-outcome-v1"
    reply_id: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    event_id: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    tenant_id: Annotated[str, Field(min_length=1, max_length=200)]
    installation_id: Annotated[str, Field(min_length=1, max_length=200)]
    installation_generation: Annotated[int, Field(ge=1)]
    provider_message_id: Annotated[str, Field(min_length=1, max_length=512)]
    chat_jid: Annotated[str, Field(min_length=1, max_length=512)]
    product_ask_request_id: Annotated[str, Field(min_length=1, max_length=160)]
    work_id: Annotated[str, Field(min_length=1, max_length=200)]
    work_version: Annotated[int, Field(ge=1)]
    work_status: Literal["waiting", "needs_attention", "completed", "failed", "cancelled"]
    reply_text: Annotated[str, Field(min_length=1, max_length=8192)]
    produced_at: datetime

    @field_validator("produced_at")
    @classmethod
    def aware(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Outcome timestamp must be timezone-aware")
        return value.astimezone(UTC)

    @model_validator(mode="after")
    def bound_identity(self) -> WhatsAppWorkOutcomeV1:
        if self.product_ask_request_id != "whatsapp-ask:" + self.event_id:
            raise ValueError("Outcome request differs from its originating event")
        if self.reply_id != work_outcome_reply_id(self.event_id, self.work_id, self.work_version):
            raise ValueError("Outcome identity differs from the native version")
        return self


def _staff_number(value: str | None) -> str:
    if value is None:
        return "unknown"
    try:
        number = Decimal(value)
        if not number.is_finite():
            return "unknown"
        rendered = format(number, ",f")
        return rendered.rstrip("0").rstrip(".") if "." in rendered else rendered
    except InvalidOperation:
        return value


def _staff_time(value: datetime) -> str:
    return value.astimezone(ZoneInfo("Asia/Kathmandu")).strftime("%-d %b %Y, %-I:%M %p Nepal time")


def _staff_summary(frame: Any) -> list[str] | None:
    """Describe native facts without equating a completed report with settlement."""
    from fyralis.app.jagadamba_staff_presets import PRESETS

    capability = frame.request.capability_id or ""
    kind = capability.removeprefix("jagadamba-staff:")
    if capability != "jagadamba-staff:" + kind or kind not in PRESETS:
        return None
    phase = {
        "completed": "Investigation complete.",
        "waiting": "Waiting for input.",
        "needs_attention": "Needs attention.",
        "failed": "Investigation could not be completed.",
        "cancelled": "Investigation cancelled.",
    }.get(frame.status, "Investigation in progress.")
    lines = [PRESETS[kind].label + " — " + phase]
    completed = [
        r
        for r in frame.results
        if r.status == "completed" and r.command_id not in frame.invalidated_commands
    ]
    invocations = {i.command_id: i for i in frame.invocations}
    measures, measured, measurement_request = None, None, None
    for result in completed:
        if result.tool.tool_id == "records.measure":
            measures = RecordMeasurementsResult.model_validate_json(result.data_json)
            measured = result
            invocation = invocations.get(result.command_id)
            measurement_request = (
                RecordMeasurements.model_validate_json(invocation.arguments_json)
                if invocation is not None
                else None
            )
    verified = False
    for result in completed:
        if result.tool.tool_id != "records.verify":
            continue
        proof = RecordProof.model_validate_json(result.data_json)
        invocation = invocations.get(result.command_id)
        request = (
            RecordVerification.model_validate_json(invocation.arguments_json)
            if invocation is not None
            else None
        )
        if (
            proof.valid
            and proof.complete
            and request is not None
            and measurement_request is not None
            and request.request == measurement_request.checks[0]
            and (
                result.command_id in frame.verified_checks.values()
                or (
                    frame.status == "completed"
                    and result.command_id in frame.completion_commands
                    and completion_satisfied(frame, frame.completion_commands)
                )
            )
        ):
            verified = True
            lines.append(
                "Report saved and checked against its source records at "
                + _staff_time(result.observed_at)
                + "."
            )
            break
    if measures is not None and measured is not None:
        if not verified:
            lines.append(
                "Records checked at "
                + _staff_time(measured.observed_at)
                + "; report verification is not yet confirmed."
            )
        lines.append("Check time is not the date of the source records.")
        for row in measures.results[0].rows[:4]:
            lines.append("Case: " + " / ".join(row.key) + ".")
            lines.extend(_staff_row_facts(kind, row, measures, measurement_request))
        if len(measures.results[0].rows) > 4:
            lines.append("More cases are available in the full review.")
    else:
        lines.append("Objective: " + frame.request.outcome[:800])
    if frame.status == "completed":
        lines.append(
            "Completing this investigation does not establish that the business exception is resolved."
        )
    return lines


def _staff_row_facts(
    kind: str,
    row: Any,
    measures: RecordMeasurementsResult,
    request: RecordMeasurements | None,
) -> list[str]:
    from fyralis.app.jagadamba_staff_presets import PRESETS

    if row.status == "unknown" or row.value is None:
        return ["The source records do not establish this measurement. " + (row.reason or "")]

    def operand(index: int) -> str:
        return _staff_number(row.operands[index]) if index < len(row.operands) else "unknown"

    value = _staff_number(row.value)
    lines: list[str] = []
    if kind == "collections":
        lines.append(
            f"Overdue bills: NPR {operand(0)}; bank allocations: NPR {operand(1)}; outstanding balance: NPR {value}."
        )
        lines.append(
            "A balance of zero or less closes the balance exception; it does not prove cash was collected."
        )
    elif kind == "orders":
        lines.append(
            f"Requested: {operand(0)} bags; Finance approved: {operand(1)}; signed acceptance: {operand(2)}; original demand still unfulfilled: {value} bags."
        )
    elif kind == "dispatch":
        lines.append(
            f"Shipped: {operand(0)} bags; signed acceptance: {operand(2)}; awaiting signed acceptance: {value} bags."
        )
        lines.append("Unloading alone does not establish signed acceptance.")
    elif kind == "lost_sales":
        lines.append(
            f"Six-month average: {operand(0)} tonnes; review sales: {operand(1)} tonnes; gap to the recovery threshold: {value} tonnes."
        )
        if request is not None and row.operands[0] is not None:
            weight = Decimal(request.checks[0].sources[0].weight)
            threshold = Decimal(row.operands[0]) * weight
            lines.append(
                f"Recovery threshold: {_staff_number(str(weight * 100))}% of the six-month average, or {_staff_number(str(threshold))} tonnes."
            )
        lines.append(
            "A positive gap flags sales below the threshold; recovery requires later posted trading."
        )
    elif kind == "management":
        lines.append(
            f"Current electricity: {operand(0)} kWh; posted production: {operand(1)} tonnes; electricity use: {value} kWh per tonne."
        )
        lines.append(
            "The investigation trigger is positive current kWh per tonne; no cost-rise threshold is applied."
        )
    elif kind == "daily":
        lines.append(
            f"Posted ledger stock: {operand(0)} tonnes; physical count: {operand(1)}; difference: {value} tonnes."
        )
        lines.append(
            "Cutoff: " + row.key[1] + "." if len(row.key) > 1 else "Use the exact source cutoff."
        )
        if row.anchor_rows and row.anchor_rows[0] == 1:
            lines.append(
                "The ledger includes exactly one opening-balance entry for this yard and cutoff."
            )
        else:
            lines.append("An opening-balance anchor is required for this yard and cutoff.")
    for index, (label, result) in enumerate(
        zip(PRESETS[kind].measurement_labels, measures.results[1:], strict=False)
    ):
        match = next((r for r in result.rows if r.key == row.key), None)
        if match is not None:
            unit = ""
            if kind == "management":
                unit = " kWh per tonne" if index == 0 else " NPR"
            elif kind == "lost_sales":
                unit = " tonnes" if index == 0 else " NPR"
            lines.append(label + ": " + _staff_number(match.value) + unit + ".")
    return lines


class WhatsAppWorkspaceOutcomeWorker:
    """Poll native references; journal and publish immutable transport outcomes only."""

    def __init__(
        self,
        *,
        store: Any,
        work: Any,
        publisher: Any,
        principal: Any,
        clock: Any,
        trusted_sender_identity_digest: str | None = None,
        delivery: Any = None,
        staff_cases: Any = None,
    ) -> None:
        self.store, self.work, self.publisher = store, work, publisher
        self.principal, self.clock = principal, clock
        self.trusted_sender_identity_digest = trusted_sender_identity_digest
        self.delivery = delivery
        self.staff_cases = staff_cases

    @classmethod
    def from_question_worker(cls, worker: Any) -> WhatsAppWorkspaceOutcomeWorker | None:
        app = worker.application
        work = worker.workspace_actions.work if worker.workspace_actions is not None else None
        if work is None and app is not None:
            work = app.work
        if app is None or work is None:
            return None
        return cls(
            store=worker.store,
            work=work,
            publisher=worker.publisher,
            principal=worker.principal,
            clock=worker.clock,
            trusted_sender_identity_digest=worker.trusted_sender_identity_digest,
            delivery=getattr(worker, "delivery", None),
            staff_cases=(
                worker.workspace_actions.presets.cases
                if worker.workspace_actions is not None
                and worker.workspace_actions.presets is not None
                else None
            ),
        )

    def _scope(self, connection: Any) -> None:
        connection.execute(
            "SELECT set_config('fyralis.tenant_id', %s, true)", (self.store._tenant_id,)
        )

    def _rows(self, limit: int) -> list[dict[str, Any]]:
        with self.store._connect() as connection, connection.transaction():
            self._scope(connection)
            with connection.cursor(row_factory=dict_row) as cursor:
                cursor.execute(
                    """SELECT q.*, m.inbound_payload
                    FROM connector_runtime.whatsapp_product_questions q
                    JOIN connector_runtime.whatsapp_gateway_messages m USING
                      (tenant_id,installation_id,installation_generation,event_id)
                    WHERE q.tenant_id=%s AND q.installation_id=%s
                      AND q.installation_generation=%s
                      AND q.status IN ('reply_published','terminal_suppressed')
                      AND q.principal_digest=%s AND q.workspace_context IS NOT NULL
                      AND (q.workspace_outcome->>'work_id' IS NOT NULL OR
                        q.workspace_outcome->'action_receipt'->>'operation'='preset.confirm')
                    ORDER BY q.workspace_outcome_polled_at NULLS FIRST,q.created_at,q.event_id
                    LIMIT %s FOR UPDATE OF q SKIP LOCKED""",
                    (
                        self.store._tenant_id,
                        self.store._installation_id,
                        self.store._installation_generation,
                        gap_principal_digest(self.principal),
                        limit,
                    ),
                )
                rows = list(cursor.fetchall())
            for row in rows:
                connection.execute(
                    """UPDATE connector_runtime.whatsapp_product_questions
                    SET workspace_outcome_polled_at=clock_timestamp()
                    WHERE tenant_id=%s AND installation_id=%s
                      AND installation_generation=%s AND event_id=%s""",
                    self._identity(row),
                )
            return rows

    @staticmethod
    def _identity(row: dict[str, Any]) -> tuple[Any, ...]:
        return tuple(
            row[key]
            for key in ("tenant_id", "installation_id", "installation_generation", "event_id")
        )

    def _read(self, row: dict[str, Any]) -> tuple[WhatsAppGatewayInboundV1, Any]:
        message = WhatsAppGatewayInboundV1.model_validate_json(
            json.dumps(row["inbound_payload"]), strict=True
        )
        if (
            self._identity(row)
            != (
                message.tenant_id,
                message.installation_id,
                message.installation_generation,
                message.event_id,
            )
            or str(self.principal.tenant_id) != message.tenant_id
        ):
            raise PermissionError("Outcome origin differs from current transport authority")
        _authorize_workspace_sender(message, self.trusted_sender_identity_digest)
        if row["principal_digest"] != gap_principal_digest(self.principal):
            raise PermissionError("Outcome principal changed")
        sid = self._subscription_id(row)
        if sid is not None and row["workspace_outcome"]["work_id"] not in self._subscription_work(
            row, sid
        ):
            raise PermissionError("Work no longer belongs to the confirmed workflow")
        frame = self.work.read(self.principal, row["workspace_outcome"]["work_id"])
        if frame.request.command_id != row["workspace_outcome"]["work_id"]:
            raise PermissionError("Native Work reader returned another request")
        return message, frame

    @staticmethod
    def _subscription_id(row: dict[str, Any]) -> str | None:
        receipt = row["workspace_outcome"].get("action_receipt") or {}
        if receipt.get("operation") == "preset.confirm":
            sid = receipt["result"]["subscription_id"]
            if not isinstance(sid, str):
                raise PermissionError("The activation receipt has no workflow identity")
            return sid
        return None

    def _subscription_work(self, row: dict[str, Any], sid: str) -> tuple[str, ...]:
        if self.staff_cases is None:
            raise PermissionError("Staff workflow outcome access is unavailable")
        spec, method, _, cases = self.staff_cases.workspace_subscription(
            self.principal, sid, with_cases=True
        )
        receipt = row["workspace_outcome"]["action_receipt"]
        if method.model_dump(mode="json") != receipt["result"]["method"]:
            raise PermissionError("The confirmed workflow method changed")
        display = receipt.get("staff_case_confirmation")
        if display is not None and spec.model_dump(mode="json") != display["plan"]:
            raise PermissionError("The confirmed workflow plan changed")
        return tuple(dict.fromkeys(wid for case in cases for wid in case.work_ids))

    def _sources(self, row: dict[str, Any]) -> tuple[dict[str, Any], ...]:
        sid = self._subscription_id(row)
        if sid is None:
            return (row,)
        # No scheduler or Work submission occurs here. Native cases discover only
        # existing admitted Work, and _read repeats this authority at publication.
        return tuple(
            {
                **row,
                "workspace_outcome": {
                    **row["workspace_outcome"],
                    "work_id": wid,
                    "work_version": 0,
                },
            }
            for wid in self._subscription_work(row, sid)
        )

    @staticmethod
    def _native_text(frame: Any) -> str:
        lines = [f"Work {frame.request.command_id} · version {frame.version}: {frame.status}."]
        lines.append("Requested objective: " + frame.request.outcome[:800])
        if frame.outcome is not None:
            lines.append("Native assessment: " + frame.outcome.condition)
            lines.extend(reason[:300] for reason in frame.outcome.reasons[:3])
        completed = [
            result
            for result in frame.results
            if result.status == "completed" and result.command_id not in frame.invalidated_commands
        ]
        if completed:
            lines.append(
                "Confirmed operations: "
                + ", ".join(
                    f"{result.tool.tool_id} ({result.command_id})" for result in completed[-4:]
                )
            )
        if frame.verified_checks:
            descriptions = {check.key: check.description for check in frame.request.checks}
            lines.append(
                "Verified checks: "
                + "; ".join(
                    descriptions.get(key, key)[:300] for key in list(frame.verified_checks)[:4]
                )
            )
        for result in frame.results[-2:]:
            if result.feedback is not None:
                lines.append("Native feedback: " + result.feedback.message[:700])
        if frame.messages:
            lines.append("Latest native note: " + frame.messages[-1][:700])
        if frame.wait is not None:
            lines.append(frame.wait.question[:1200])
            lines.append(
                "Wait: " + frame.wait.key + "; expires " + frame.wait.expires_at.isoformat()
            )
            if frame.wait.reason == "human_decision" and (
                frame.wait.decision is None and frame.wait.native_decision_id is None
            ):
                command = {
                    "work_id": frame.request.command_id,
                    "expected_version": frame.version,
                    "kind": "reply",
                    "wait_key": frame.wait.key,
                    "message": "YOUR REPLY",
                }
                lines.append(
                    "Replace YOUR REPLY and send /workspace work.control " + json.dumps(command)
                )
        if frame.status in {"waiting", "needs_attention"}:
            lines.append(
                "Inspect the current native review: /workspace work.read "
                + json.dumps({"work_id": frame.request.command_id})
            )
        return "\n".join(lines)[:8192]

    @staticmethod
    def _text(frame: Any) -> str:
        lines = _staff_summary(frame)
        if lines is None:
            return WhatsAppWorkspaceOutcomeWorker._native_text(frame)
        if frame.wait is not None:
            lines.append(frame.wait.question)
            if frame.wait.reason == "external_event":
                deadline_label = "Staff response due by "
            elif frame.wait.reason == "human_decision":
                deadline_label = "Your reply or decision needed by "
            else:
                deadline_label = "Wait expires at "
            lines.append(deadline_label + _staff_time(frame.wait.expires_at) + ".")
            if frame.wait.reason == "human_decision":
                lines.append(
                    "Open the current review below before deciding; it contains the full evidence and proposed action."
                )
            if frame.wait.reason == "human_decision" and (
                frame.wait.decision is None and frame.wait.native_decision_id is None
            ):
                command = {
                    "work_id": frame.request.command_id,
                    "expected_version": frame.version,
                    "kind": "reply",
                    "wait_key": frame.wait.key,
                    "message": "YOUR REPLY",
                }
                lines.append(
                    "Replace YOUR REPLY and send /workspace work.control " + json.dumps(command)
                )
        if frame.status in {"waiting", "needs_attention", "failed"}:
            for result in frame.results[-2:]:
                if result.feedback is not None:
                    lines.append("Action needed: " + result.feedback.message[:700])
        review = "Open the current review: /workspace work.read " + json.dumps(
            {"work_id": frame.request.command_id}
        )
        text = "\n".join([*lines, review])
        if len(text) > 8192:
            return "\n".join(
                [
                    lines[0],
                    "Open the full review for all evidence, questions and required decisions.",
                    review,
                ]
            )
        return text

    def run_once(self, *, limit: int = 10) -> int:
        if not 1 <= limit <= 100:
            raise ValueError("Outcome poll limit must be between 1 and 100")
        published = 0
        for origin in self._rows(limit):
            try:
                sources = self._sources(origin)
            except (PermissionError, WorkNotFound):
                self._suppress(origin, "native_authority_denied")
                continue
            except Exception:
                logging.getLogger(__name__).exception("WhatsApp workflow outcome discovery failed")
                continue
            for row in sources:
                published += self._notify(row)
        return published

    def _notify(self, row: dict[str, Any]) -> int:
        published = 0
        try:
            message, frame = self._read(row)
            self._suppress_prior_versions(row, frame.version)
            baseline = row["workspace_outcome"].get("work_version")
            if type(baseline) is not int or frame.version <= baseline:
                return 0
            if frame.status not in {
                "waiting",
                "needs_attention",
                "completed",
                "failed",
                "cancelled",
            }:
                return 0
            reply = WhatsAppWorkOutcomeV1(
                reply_id=work_outcome_reply_id(
                    message.event_id, frame.request.command_id, frame.version
                ),
                event_id=message.event_id,
                tenant_id=message.tenant_id,
                installation_id=message.installation_id,
                installation_generation=message.installation_generation,
                provider_message_id=message.provider_message_id,
                chat_jid=message.chat_jid,
                product_ask_request_id=row["product_ask_request_id"],
                work_id=frame.request.command_id,
                work_version=frame.version,
                work_status=frame.status,
                reply_text=self._text(frame),
                produced_at=self.clock(),
            )
            published += self._publish(row, reply)
        except (PermissionError, WorkNotFound):
            # Current native authority wins over retained reply bytes.
            self._suppress(row, "native_authority_denied")
        except Exception:
            # Kafka may have accepted bytes before its response was lost. Keep
            # the committed exact outbox; the edge owns send ambiguity/dedup.
            logging.getLogger(__name__).exception("WhatsApp native outcome publication failed")
        return published

    def _stage(self, source: dict[str, Any], reply: WhatsAppWorkOutcomeV1) -> str:
        # One native version is delivered once per paired/principal conversation,
        # even when several later status turns reference the same Work.
        delivery_key = hashlib.sha256(
            json.dumps(
                [source["workspace_context"]["thread_id"], reply.work_id, reply.work_version],
                separators=(",", ":"),
            ).encode()
        ).hexdigest()
        with self.store._connect() as connection, connection.transaction():
            self._scope(connection)
            identity = connection.execute(
                """INSERT INTO connector_runtime.whatsapp_workspace_outcomes
                (tenant_id,installation_id,installation_generation,event_id,reply_id,reply_payload,delivery_key)
                VALUES (%s,%s,%s,%s,%s,%s,%s)
                ON CONFLICT (tenant_id,installation_id,installation_generation,delivery_key)
                DO UPDATE SET delivery_key=EXCLUDED.delivery_key RETURNING reply_id""",
                (
                    *self._identity(source),
                    reply.reply_id,
                    Jsonb(reply.model_dump(mode="json")),
                    delivery_key,
                ),
            ).fetchone()[0]
            if not isinstance(identity, str):
                raise ValueError("Native outcome publication identity is unavailable")
            return identity

    def _suppress(self, source: dict[str, Any], reason: str) -> None:
        with self.store._connect() as connection, connection.transaction():
            self._scope(connection)
            connection.execute(
                """UPDATE connector_runtime.whatsapp_workspace_outcomes
                SET suppressed_at=clock_timestamp(),suppression_reason=%s
                WHERE tenant_id=%s AND installation_id=%s AND installation_generation=%s
                  AND event_id=%s AND published_at IS NULL AND suppressed_at IS NULL
                  AND (%s::text IS NULL OR reply_payload->>'work_id'=%s)""",
                (
                    reason,
                    *self._identity(source),
                    source["workspace_outcome"].get("work_id"),
                    source["workspace_outcome"].get("work_id"),
                ),
            )

    def _suppress_prior_versions(self, source: dict[str, Any], version: int) -> None:
        with self.store._connect() as connection, connection.transaction():
            self._scope(connection)
            connection.execute(
                """UPDATE connector_runtime.whatsapp_workspace_outcomes
                SET suppressed_at=clock_timestamp(),suppression_reason='native_version_changed'
                WHERE tenant_id=%s AND installation_id=%s AND installation_generation=%s
                  AND event_id=%s AND published_at IS NULL AND suppressed_at IS NULL
                  AND reply_payload->>'work_id'=%s
                  AND reply_payload->>'work_version'<>%s""",
                (*self._identity(source), source["workspace_outcome"]["work_id"], str(version)),
            )

    def _publish(self, source: dict[str, Any], reply: WhatsAppWorkOutcomeV1) -> int:
        if self._stage(source, reply) != reply.reply_id:
            return 0
        identity = (*self._identity(source)[:3], reply.reply_id)
        with self.store._connect() as connection, connection.transaction():
            self._scope(connection)
            payload, published, suppressed = connection.execute(
                """SELECT reply_payload,published_at,suppressed_at
                FROM connector_runtime.whatsapp_workspace_outcomes
                WHERE tenant_id=%s AND installation_id=%s AND installation_generation=%s
                  AND reply_id=%s FOR UPDATE""",
                identity,
            ).fetchone()
            if published is not None or suppressed is not None:
                return 0
            retained = WhatsAppWorkOutcomeV1.model_validate_json(json.dumps(payload), strict=True)
            message, current = self._read(source)
            if (current.version, current.status, self._text(current)) != (
                retained.work_version,
                retained.work_status,
                retained.reply_text,
            ):
                connection.execute(
                    """UPDATE connector_runtime.whatsapp_workspace_outcomes
                    SET suppressed_at=clock_timestamp(),suppression_reason='native_version_changed'
                    WHERE tenant_id=%s AND installation_id=%s AND installation_generation=%s
                      AND reply_id=%s""",
                    identity,
                )
                return 0
            if self.delivery is not None:
                receipt = self.delivery.publish_reply(retained)
            else:
                receipt = self.publisher.publish_output_confirmed(
                    NormalizationOutputV1(
                        stream_name=WHATSAPP_ACK_TOPIC_V1,
                        kind=NormalizationOutputKindV1.CONTROL,
                        message_key=retained.reply_id,
                        payload=retained.model_dump_json().encode(),
                    ),
                    partition_key=_chat_partition_key(message),
                )
            if (
                receipt.stream_name != WHATSAPP_ACK_TOPIC_V1
                or receipt.kind is not NormalizationOutputKindV1.CONTROL
                or receipt.message_key != retained.reply_id
                or receipt.message_digest
                != hashlib.sha256(retained.model_dump_json().encode()).hexdigest()
            ):
                raise ValueError("Outcome publication returned another boundary")
            connection.execute(
                """UPDATE connector_runtime.whatsapp_workspace_outcomes
                SET reply_topic=%s,reply_partition=%s,reply_offset=%s,published_at=clock_timestamp()
                WHERE tenant_id=%s AND installation_id=%s AND installation_generation=%s AND reply_id=%s""",
                (receipt.stream_name, receipt.partition, receipt.offset, *identity),
            )
            return 1
