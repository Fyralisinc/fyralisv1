"""Finite media reading/publication under the existing company-worker ownership."""

import json
import time
from pathlib import Path
from typing import Any

from psycopg.types.json import Jsonb

from fyralis.app.goal_declarations import GoalDeclarationGrant
from fyralis.app.human_goal_evidence import append_human_report
from fyralis.app.human_inquiry_qualification import HumanInquiryDispatchGate
from fyralis.app.media_contributions import SOURCE, media_submission
from fyralis.app.media_reading import MediaReadError
from fyralis.connectors import media_document, normalize_document
from fyralis.evidence import DocumentOccurrence, RevisionCapability, SourceDescriptor
from fyralis.foundation import EvidenceId, ObjectId, PrincipalContext, RunId
from fyralis.ingestion import MediaInterpretation, MediaOccurrence
from fyralis.providers import (
    CodexMediaUnsupportedInput,
    ConversationAllowanceExceeded,
    LocalSpeechError,
)


class MediaContributionWorker:
    def __init__(
        self,
        service: Any,
        *,
        native_proof: Path,
        authorized: bool,
        reader_factory: Any,
        installed_proof: bool = False,
        max_reads: Any = 4,
        max_audio_seconds: Any = 180,
        max_images: Any = 4,
        max_pdf_pages: Any = 16,
        input_token_threshold: Any = 100000,
        wall_seconds: Any = 600,
        after_stage: Any = None,
        owner_object_ids: frozenset[ObjectId] | None = None,
    ) -> None:
        if not authorized:
            raise PermissionError("Media processing needs explicit authority")
        if not 1 <= max_reads <= 8 or not 0 < wall_seconds <= 1200 or input_token_threshold <= 0:
            raise ValueError("Use bounded media processing limits")
        self.service, self.reader_factory = service, reader_factory
        self.gate = HumanInquiryDispatchGate(
            native_proof, Path(__file__).resolve().parents[3], installed=installed_proof
        )
        self.limits = dict(
            reads=max_reads,
            audio=max_audio_seconds,
            images=max_images,
            pages=max_pdf_pages,
            tokens=input_token_threshold,
            seconds=wall_seconds,
        )
        self.owner_object_ids = owner_object_ids
        self.after_stage = after_stage or (lambda _: None)

    def run_once(self, principal: Any, *, limit: Any = 1) -> Any:
        service = self.service
        with service.connect() as lock:
            lock.autocommit = True
            key = f"human-worker:{principal.tenant_id}"
            if not lock.execute(
                "SELECT pg_try_advisory_lock(hashtextextended(%s,0))", (key,)
            ).fetchone()[0]:
                return {"status": "busy", "items": []}
            try:
                return self._run_owned(principal, limit=limit)
            finally:
                lock.execute("SELECT pg_advisory_unlock(hashtextextended(%s,0))", (key,))

    def _run_owned(self, principal: Any, *, limit: Any = 1) -> Any:
        if not 1 <= limit <= 4:
            raise ValueError("Process one to four media contributions")
        self.gate()
        service = self.service
        spent = dict(reads=0, audio=0.0, images=0, pages=0, tokens=0)
        started = time.monotonic()
        outcomes = []
        with service.connect() as c:
            rows = c.execute(
                "SELECT principal_id,command_id,payload,media_context,media_state FROM "
                "semantic_runs.human_request_events WHERE tenant_id=%s AND media_state IN "
                "('queued','processing') AND "
                "COALESCE((media_context->>'retired')::boolean,false)=false ORDER BY "
                "created_at,command_id LIMIT %s",
                (str(principal.tenant_id), limit),
            ).fetchall()
        for submitter, command, payload, context, _state in rows:
            if (
                self.owner_object_ids is not None
                and context.get("origin") != "slack"
                and context.get("owner_object_id") not in self.owner_object_ids
            ):
                continue
            if context.get("processor") is None:
                service.reauthorize(principal, media_submission(payload), context)
                context = {**context, "processor": principal.model_dump(mode="json")}
                with service.connect() as c:
                    c.execute(
                        "UPDATE semantic_runs.human_request_events SET media_context=%s WHERE "
                        "tenant_id=%s AND principal_id=%s AND command_id=%s",
                        (Jsonb(context), str(principal.tenant_id), submitter, command),
                    )
            if context.get("processor") != principal.model_dump(mode="json"):
                continue
            request = media_submission(payload)
            service.reauthorize(principal, request, context)
            with service.connect() as c:
                c.execute(
                    "UPDATE semantic_runs.human_request_events SET media_state='processing' "
                    "WHERE tenant_id=%s AND principal_id=%s AND command_id=%s",
                    (str(principal.tenant_id), submitter, command),
                )
                parts = c.execute(
                    "SELECT upload_id,occurrence,state,interpretation FROM "
                    "semantic_runs.media_uploads WHERE tenant_id=%s AND principal_id=%s AND "
                    "command_id=%s ORDER BY array_position(%s::text[],upload_id)",
                    (str(principal.tenant_id), submitter, command, list(request.upload_ids)),
                ).fetchall()
            if len(parts) != len(request.upload_ids):
                outcomes.append(
                    {"submission_id": request.command_id, "status": "waiting_for_files"}
                )
                continue
            blocked = False
            for identifier, raw_occ, part_state, _raw_reading in parts:
                if part_state == "ready":
                    continue
                if part_state in {"processing", "unknown", "failed"}:
                    self._part(
                        principal,
                        identifier,
                        state="unknown" if part_state == "processing" else part_state,
                        issue="Interpretation incomplete. Explicitly correct or replace"
                        " this source; no automatic retry.",
                    )
                    blocked = True
                    break
                occurrence = MediaOccurrence.model_validate_json(json.dumps(raw_occ))
                costs = dict(
                    reads=1,
                    audio=occurrence.inspection.audio_seconds or 0.0,
                    images=int(occurrence.inspection.kind == "image"),
                    pages=occurrence.inspection.unit_count
                    if occurrence.inspection.kind == "pdf"
                    else 0,
                )
                if (
                    time.monotonic() - started >= self.limits["seconds"]
                    or spent["tokens"] >= self.limits["tokens"]
                    or any(spent[k] + v > self.limits[k] for k, v in costs.items())
                ):
                    outcomes.append({"submission_id": request.command_id, "status": "bounded_stop"})
                    return {"status": "bounded_stop", "items": outcomes, "usage": spent}
                self.gate()
                service.reauthorize(principal, request, context)
                original = service.objects.read(occurrence.raw_object_key)
                self._part(
                    principal,
                    identifier,
                    state="processing",
                    receipt={"state": "started", "limits": self.limits},
                )
                for k, v in costs.items():
                    spent[k] += v

                def receipt(body: Any, identifier: Any = identifier) -> Any:
                    with service.connect() as c:
                        c.execute(
                            "UPDATE semantic_runs.media_uploads SET read_receipt=%s WHERE "
                            "tenant_id=%s AND upload_id=%s",
                            (Jsonb(json.loads(body)), str(principal.tenant_id), identifier),
                        )

                reader = self.reader_factory(receipt_sink=receipt)
                from dataclasses import replace

                remaining = max(0.001, self.limits["seconds"] - (time.monotonic() - started))
                reader.transport.config = replace(
                    reader.transport.config,
                    timeout_seconds=min(reader.transport.config.timeout_seconds, remaining),
                )
                reader.speech.timeout_seconds = min(180, remaining)
                try:
                    reading = reader.read(occurrence, original)
                    if reading.usage.input_tokens is None:
                        self._part(
                            principal,
                            identifier,
                            state="unknown",
                            issue="Model usage is unknown; do not retry blindly.",
                        )
                        blocked = True
                        break
                    spent["tokens"] += reading.usage.input_tokens
                    self._part(
                        principal,
                        identifier,
                        state="ready" if any(u.fragments for u in reading.units) else "failed",
                        reading=reading,
                        issue=None
                        if any(u.fragments for u in reading.units)
                        else "No readable content. Add a typed explanation or a clearer original.",
                    )
                    self.after_stage("after_interpretation")
                    if not any(u.fragments for u in reading.units):
                        blocked = True
                        break
                except ConversationAllowanceExceeded:
                    self._part(
                        principal,
                        identifier,
                        state="captured",
                        issue="Processing allowance exhausted before model dispatch; "
                        "waiting for explicit processing authority.",
                    )
                    with service.connect() as c:
                        c.execute(
                            "UPDATE semantic_runs.human_request_events SET media_state='queued' "
                            "WHERE tenant_id=%s AND principal_id=%s AND command_id=%s",
                            (str(principal.tenant_id), submitter, command),
                        )
                    return {"status": "bounded_stop", "items": outcomes, "usage": spent}
                except (LocalSpeechError, CodexMediaUnsupportedInput) as error:
                    self._part(principal, identifier, state="failed", issue=str(error))
                    blocked = True
                    break
                except MediaReadError as error:
                    known = error.usage is not None and error.usage.input_tokens is not None
                    if known:
                        assert error.usage is not None and error.usage.input_tokens is not None
                        spent["tokens"] += error.usage.input_tokens
                    self._part(
                        principal,
                        identifier,
                        state="failed" if known else "unknown",
                        issue=str(error),
                        receipt={
                            "usage": error.usage.model_dump(mode="json") if error.usage else None
                        },
                    )
                    blocked = True
                    break
                finally:
                    reader.close()
            if blocked:
                with service.connect() as c:
                    c.execute(
                        "UPDATE semantic_runs.human_request_events SET media_state='blocked' "
                        "WHERE tenant_id=%s AND principal_id=%s AND command_id=%s",
                        (str(principal.tenant_id), submitter, command),
                    )
                outcomes.append({"submission_id": request.command_id, "status": "blocked"})
                break
            service.reauthorize(principal, request, context)
            self.publish(principal, request, context, submitter, command)
            outcomes.append({"submission_id": request.command_id, "status": "published"})
        return {"status": "completed", "items": outcomes, "usage": spent}

    def _part(
        self,
        principal: Any,
        identifier: Any,
        *,
        state: Any,
        reading: Any = None,
        issue: Any = None,
        receipt: Any = None,
    ) -> Any:
        with self.service.connect() as c:
            c.execute(
                "UPDATE semantic_runs.media_uploads SET state=%s,interpretation=COALESCE(%s,inte"
                "rpretation),issue=%s,read_receipt=COALESCE(%s,read_receipt) WHERE tenant_id=%s "
                "AND upload_id=%s",
                (
                    state,
                    Jsonb(reading.model_dump(mode="json")) if reading else None,
                    issue,
                    Jsonb(receipt) if receipt else None,
                    str(principal.tenant_id),
                    identifier,
                ),
            )

    def publish(
        self, principal: Any, request: Any, context: Any, submitter: Any, command: Any
    ) -> Any:
        service = self.service
        app = service.runtime
        with app.database_scope.publication():
            service.reauthorize(principal, request, context)
            with service.connect() as c:
                parts = c.execute(
                    "SELECT upload_id,occurrence,interpretation,state FROM "
                    "semantic_runs.media_uploads WHERE tenant_id=%s AND principal_id=%s AND "
                    "command_id=%s ORDER BY array_position(%s::text[],upload_id)",
                    (str(principal.tenant_id), submitter, command, list(request.upload_ids)),
                ).fetchall()
            if len(parts) != len(request.upload_ids) or any(p[3] != "ready" for p in parts):
                raise ValueError("publish only a fully interpreted manifest")
            app.evidence.register_source(
                SourceDescriptor(
                    tenant_id=principal.tenant_id,
                    source_instance_id=SOURCE,
                    descriptor_version=1,
                    source_type="human-media",
                    semantic_role="fallible machine source reading",
                    authority_notes="uploader is not necessarily speaker or event performer",
                    freshness_notes="capture/transcription time is not business event time",
                    revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
                )
            )
            evidence: list[EvidenceId] = []
            routes = []
            attrs = (
                ("native_signal_type", "media.derived_source.reading"),
                ("authenticated_principal_id", submitter),
                ("actor_object_id", context.get("actor_object_id", "")),
                ("owner_object_id", context.get("owner_object_id", "")),
                ("subject_object_ids", json.dumps(list(request.subject_object_ids))),
                ("media_submission_id", request.command_id),
                ("response_kind", "machine_transcript_not_human_authored_or_verified_performance"),
                *(
                    (
                        ("question_id", request.question_id),
                        ("investigation_id", context["question"]["investigation_id"]),
                    )
                    if request.question_id
                    else ()
                ),
                *(
                    (("corrects_evidence_id", context["corrects_evidence_id"]),)
                    if context.get("corrects_evidence_id")
                    else ()
                ),
                *(
                    (("occurred_at", request.occurred_at.isoformat()),)
                    if request.occurred_at
                    else ()
                ),
            )
            if context.get("origin") == "slack":
                attrs = (
                    ("native_signal_type", "media.derived_source.reading"),
                    ("media_submission_id", request.command_id),
                    ("slack_channel_id", context["channel_id"]),
                    ("slack_parent_message_timestamp", context["message_ts"]),
                )
            for identifier, raw_occ, raw_reading, _ in parts:
                occurrence = MediaOccurrence.model_validate_json(json.dumps(raw_occ))
                reading = MediaInterpretation.model_validate_json(json.dumps(raw_reading))
                document = media_document(occurrence, reading, revision_order=1)
                document = DocumentOccurrence.model_validate(
                    {**document.model_dump(), "attributes": (*document.attributes, *attrs)}
                )
                normalized = normalize_document(document)
                if len(evidence) + len(normalized.sections) > 99:
                    raise ValueError(
                        "contribution exceeds 100 source sections; send a smaller group"
                    )
                appended = app.evidence.append_document_revision(
                    normalized, command + ":" + identifier
                )
                evidence.extend(item.evidence_id for item in appended.inserted_evidence)
                if appended.route_event_id:
                    routes.append(appended.route_event_id)
                self.after_stage("after_document_publication")
            if request.caption.strip():
                author = PrincipalContext.model_validate_json(json.dumps(context["submitter"]))
                snapshot = app.retrieval.freeze_snapshot(
                    principal.tenant_id, author, RunId("media-caption:" + request.command_id)
                )
                with service.connect() as c:
                    caption = append_human_report(
                        service.connect,
                        c,
                        author,
                        GoalDeclarationGrant.model_validate_json(json.dumps(context["grant"])),
                        clock=service.clock,
                        kind="inquiry_answer" if request.question_id else "feedback",
                        command=command + ":caption",
                        text=request.caption,
                        attributes=(
                            *tuple(
                                (k, v)
                                for k, v in attrs
                                if k not in {"native_signal_type", "response_kind"}
                            ),
                            (
                                "native_signal_type",
                                "human_inquiry_answer.event.content"
                                if request.question_id
                                else "human_feedback.event.content",
                            ),
                            ("response_kind", "attributed_human_report_not_verified_performance"),
                            *(
                                (("corrects_media_submission_id", request.corrects_submission_id),)
                                if request.corrects_submission_id
                                else ()
                            ),
                        ),
                        evidence_ids=tuple(evidence),
                        object_ids=tuple(
                            dict.fromkeys(
                                (ObjectId(context["owner_object_id"]), *request.subject_object_ids)
                            )
                        ),
                        snapshot=snapshot,
                    )
                    evidence.insert(0, caption.evidence.evidence_id)
            if not evidence:
                raise ValueError("contribution contains no readable source")
            if routes:
                app.document_routes.run_once(
                    principal.tenant_id,
                    "media:" + request.command_id,
                    limit=len(routes),
                    event_ids=tuple(routes),
                )
            with service.connect() as c:
                c.execute(
                    "UPDATE semantic_runs.human_request_events SET media_state='published',media"
                    "_evidence_ids=%s,evidence_id=%s,processing_state='pending' WHERE "
                    "tenant_id=%s AND principal_id=%s AND command_id=%s",
                    (
                        list(evidence),
                        str(evidence[0]),
                        str(principal.tenant_id),
                        submitter,
                        command,
                    ),
                )
            service.reauthorize(principal, request, context)
        self.after_stage("after_publication_commit")
