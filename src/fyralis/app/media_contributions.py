"""Durable media attachments around the existing human contribution journal and native intake."""

import hashlib
import json
from datetime import datetime
from typing import Annotated, Any, Literal

from psycopg.types.json import Jsonb
from pydantic import Field, model_validator

from fyralis.connectors import capture_media
from fyralis.evidence import (
    DocumentEntitlement,
    EntitlementCapability,
)
from fyralis.foundation import (
    AccessLabel,
    Contract,
    EvidenceId,
    ObjectId,
    PrincipalContext,
    RunId,
    SourceInstanceId,
)
from fyralis.ingestion import MediaOccurrence
from fyralis.semantic_loop import scientific_learning_digest

from .goal_declarations import GoalDeclarationGrant

SOURCE = SourceInstanceId("fyralis:human-media:v1")
Identifier = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{1,160}$")]


class MediaUploadReceipt(Contract):
    upload_id: Identifier
    state: Literal["captured"] = "captured"
    kind: Literal["audio", "image", "pdf"]
    content_digest: str
    original_url: str


class MediaSubmission(Contract):
    command_id: Identifier
    kind: Literal["answer", "report"]
    upload_ids: Annotated[tuple[Identifier, ...], Field(max_length=4)]
    caption: Annotated[str, Field(max_length=20000)] = ""
    question_id: str | None = None
    expected_revision: Annotated[int, Field(ge=1)] | None = None
    owner_object_id: ObjectId | None = None
    subject_object_ids: Annotated[tuple[ObjectId, ...], Field(max_length=8)] = ()
    occurred_at: datetime | None = None
    corrects_submission_id: Identifier | None = None
    corrects_evidence_id: EvidenceId | None = None

    @model_validator(mode="after")
    def shape(self) -> Any:
        if not self.upload_ids and not (
            self.caption.strip() and (self.corrects_submission_id or self.corrects_evidence_id)
        ):
            raise ValueError("attach an original or supply a linked typed correction")
        if len(set(self.upload_ids)) != len(self.upload_ids):
            raise ValueError("attachment IDs must be unique")
        if self.kind == "answer" and (not self.question_id or self.expected_revision is None):
            raise ValueError("a media answer requires its original question and revision")
        if self.kind == "report" and (
            self.question_id or self.expected_revision or not self.owner_object_id
        ):
            raise ValueError("a media report requires a reporting scope, not a question")
        if self.occurred_at and self.occurred_at.tzinfo is None:
            raise ValueError("event time must include a timezone")
        return self


class MediaContributionStatus(Contract):
    submission_id: Identifier
    state: Literal["queued", "processing", "blocked", "published"]
    understanding_state: Literal["none", "pending", "blocked", "complete"]
    uploads: tuple[MediaUploadReceipt, ...]
    evidence_ids: tuple[EvidenceId, ...]
    issue: str | None = None
    question_id: str | None = None
    owner_object_id: ObjectId | None = None
    subject_object_ids: tuple[ObjectId, ...] = ()
    occurred_at: str | None = None
    caption: str = ""
    current: tuple[dict[str, Any], ...] = ()


def save_media_upload(
    connect: Any, principal: PrincipalContext, upload_id: str, occurrence: MediaOccurrence
) -> None:
    with connect() as c:
        c.execute(
            "INSERT INTO "
            "semantic_runs.media_uploads(tenant_id,upload_id,principal_id,occurrence) "
            "VALUES(%s,%s,%s,%s) ON CONFLICT DO NOTHING",
            (
                str(principal.tenant_id),
                upload_id,
                str(principal.principal_id),
                Jsonb(occurrence.model_dump(mode="json")),
            ),
        )
        row = c.execute(
            "SELECT principal_id,occurrence FROM semantic_runs.media_uploads WHERE tenant_id=%s "
            "AND upload_id=%s",
            (str(principal.tenant_id), upload_id),
        ).fetchone()
        if row != (str(principal.principal_id), occurrence.model_dump(mode="json")):
            raise ValueError("upload identity conflict")


class MediaContributionService:
    def __init__(self, runtime: Any, objects: Any) -> None:
        self.runtime, self.objects = runtime, objects
        self.human = runtime.human_inquiries
        self.connect = runtime.connect
        self.clock = self.human._clock

    def capture(
        self,
        principal: PrincipalContext,
        upload_id: str,
        content: bytes,
        *,
        title: Any = "Attachment",
    ) -> MediaUploadReceipt:
        # Validate the ID before a raw-store write or URI construction.
        MediaUploadReceipt(
            upload_id=upload_id,
            kind="audio",
            content_digest="validation",
            original_url="validation",
        )
        with self.connect() as c:
            prior = c.execute(
                "SELECT principal_id,occurrence FROM semantic_runs.media_uploads WHERE "
                "tenant_id=%s AND upload_id=%s",
                (str(principal.tenant_id), upload_id),
            ).fetchone()
        if prior:
            if prior[0] != str(principal.principal_id):
                raise PermissionError("upload unavailable")
            occurrence = MediaOccurrence.model_validate_json(json.dumps(prior[1]))
            if occurrence.inspection.content_digest != hashlib.sha256(content).hexdigest():
                raise ValueError("upload ID already binds different original bytes; use a new ID")
            if not occurrence.access.required_compartments <= principal.compartments:
                raise PermissionError("upload access changed")
            self.objects.put_if_absent(
                occurrence.raw_object_key, content, occurrence.inspection.content_digest
            )
            return self.upload_receipt(occurrence, upload_id)
        now = self.clock.now()
        occurrence = capture_media(
            content,
            objects=self.objects,
            tenant_id=principal.tenant_id,
            source_instance_id=SOURCE,
            media_key=f"{principal.principal_id}:{upload_id}",
            source_revision=hashlib.sha256(content).hexdigest(),
            title=title[:200] or "Attachment",
            source_locator=f"fyralis://media/uploads/{upload_id}/original",
            uploader_locator=f"principal:{principal.principal_id}",
            captured_at=now,
            access=AccessLabel(
                tenant_id=principal.tenant_id, required_compartments=principal.compartments
            ),
            entitlement=DocumentEntitlement(
                capability=EntitlementCapability.COARSE_ORGANIZATION,
                tenant_visible=True,
                observed_at=now,
            ),
        )
        self.save_upload(principal, upload_id, occurrence)
        return self.upload_receipt(occurrence, upload_id)

    def save_upload(
        self, principal: PrincipalContext, upload_id: str, occurrence: MediaOccurrence
    ) -> None:
        save_media_upload(self.connect, principal, upload_id, occurrence)

    @staticmethod
    def upload_receipt(occurrence: MediaOccurrence, identifier: str) -> MediaUploadReceipt:
        return MediaUploadReceipt(
            upload_id=identifier,
            kind=occurrence.inspection.kind,
            content_digest=occurrence.inspection.content_digest,
            original_url=f"/media/uploads/{identifier}/original",
        )

    def _context(self, principal: Any, request: Any, owners: Any, *, replay: Any = False) -> Any:
        if request.kind == "answer":
            question = self.human.get_question(principal, request.question_id)
            context, _ = self.human._issued(principal, request.question_id)
            saved = self.human._saved_requests(
                principal, RunId(request.question_id.split(":seed:")[0])
            )
            if saved is None:
                raise PermissionError("original question unavailable")
            owner = self.human._question_owner(saved[1].principal, context)
            processor = saved[1].principal
            recipient = question.human_question.recipient_object_id
            if (
                not replay
                and self.human.requests.metadata(principal.tenant_id, request.question_id)[
                    "revision"
                ]
                != request.expected_revision
            ):
                raise ValueError(
                    "question changed; refresh it before submitting; uploads remain saved"
                )
        else:
            owner = request.owner_object_id
            if owner not in owners:
                raise PermissionError("reporting scope unavailable")
            processor = None
            question = None
            recipient = None
        grant = self.human._authorizer(principal, owner) if self.human._authorizer else None
        if (
            grant is None
            or not grant.required_compartments <= principal.compartments
            or (recipient and grant.actor_object_id != recipient)
        ):
            raise PermissionError("only an authorized recipient can submit this contribution")
        for identifier in (owner, *request.subject_object_ids, grant.actor_object_id):
            if self.runtime.objects.get(principal.tenant_id, identifier, principal) is None:
                raise PermissionError("contribution context unavailable")
        correction = request.corrects_evidence_id
        if request.corrects_submission_id:
            with self.connect() as c:
                row = c.execute(
                    "SELECT question_id,evidence_id FROM semantic_runs.human_request_events "
                    "WHERE tenant_id=%s AND principal_id=%s AND command_id=%s",
                    (
                        str(principal.tenant_id),
                        str(principal.principal_id),
                        "media:" + request.corrects_submission_id,
                    ),
                ).fetchone()
            if row is None or row[0] != request.question_id:
                raise PermissionError("correct only your own contribution to the same question")
            correction = EvidenceId(row[1]) if row[1] else None
        if correction:
            item = self.runtime.evidence.get(principal.tenant_id, correction, principal)
            attrs = self.human._report_attributes(principal, item) if item else {}
            if (
                attrs.get("authenticated_principal_id") != str(principal.principal_id)
                or attrs.get("question_id") != request.question_id
            ):
                raise PermissionError("correction target unavailable")
        return {
            "submitter": principal.model_dump(mode="json"),
            "processor": processor.model_dump(mode="json") if processor is not None else None,
            "owner_object_id": str(owner),
            "actor_object_id": str(grant.actor_object_id),
            "grant": GoalDeclarationGrant(
                actor_object_id=grant.actor_object_id,
                required_compartments=grant.required_compartments,
            ).model_dump(mode="json"),
            "question": question.model_dump(mode="json") if question else None,
            "corrects_evidence_id": str(correction) if correction else None,
        }

    def submit(self, principal: Any, request: MediaSubmission, *, owners: Any = frozenset()) -> Any:
        command = "media:" + request.command_id
        with self.connect() as c:
            prior = c.execute(
                "SELECT payload_digest FROM semantic_runs.human_request_events WHERE "
                "tenant_id=%s AND principal_id=%s AND command_id=%s",
                (str(principal.tenant_id), str(principal.principal_id), command),
            ).fetchone()
        digest = scientific_learning_digest(request.model_dump(mode="json"))
        if prior and prior[0] != digest:
            raise ValueError("submission ID binds different content; use a new command ID")
        context = self._context(principal, request, owners, replay=bool(prior))
        with self.connect() as c, c.transaction():
            c.execute(
                "SELECT pg_advisory_xact_lock(hashtextextended(%s,0))",
                (f"media-save:{principal.tenant_id}:{principal.principal_id}:{command}",),
            )
            rows = c.execute(
                "SELECT upload_id,principal_id,command_id FROM semantic_runs.media_uploads WHERE"
                " tenant_id=%s AND upload_id=ANY(%s) FOR UPDATE",
                (str(principal.tenant_id), list(request.upload_ids)),
            ).fetchall()
            if len(rows) != len(request.upload_ids) or any(
                r[1] != str(principal.principal_id) or r[2] not in (None, command) for r in rows
            ):
                raise PermissionError(
                    "attach only your own captured uploads, once per contribution"
                )
            c.execute(
                "INSERT INTO semantic_runs.human_request_events(tenant_id,principal_id,command_i"
                "d,question_id,payload_digest,action,payload,media_context,media_state,created_a"
                "t) VALUES(%s,%s,%s,%s,%s,%s,%s,%s,'queued',%s) ON CONFLICT DO NOTHING",
                (
                    str(principal.tenant_id),
                    str(principal.principal_id),
                    command,
                    request.question_id,
                    digest,
                    "media_" + request.kind,
                    Jsonb(request.model_dump(mode="json")),
                    Jsonb(context),
                    self.clock.now(),
                ),
            )
            stored = c.execute(
                "SELECT payload_digest FROM semantic_runs.human_request_events WHERE "
                "tenant_id=%s AND principal_id=%s AND command_id=%s",
                (str(principal.tenant_id), str(principal.principal_id), command),
            ).fetchone()
            if stored[0] != digest:
                raise ValueError("submission payload changed")
            c.execute(
                "UPDATE semantic_runs.media_uploads SET command_id=%s WHERE tenant_id=%s AND "
                "upload_id=ANY(%s)",
                (command, str(principal.tenant_id), list(request.upload_ids)),
            )
            if request.question_id:
                c.execute(
                    "UPDATE semantic_runs.human_requests SET "
                    "state='answered',revision=revision+1 WHERE tenant_id=%s AND question_id=%s "
                    "AND state!='answered'",
                    (str(principal.tenant_id), request.question_id),
                )
        return self.status(principal, request.command_id)

    def event(self, principal: Any, submission_id: Any) -> Any:
        with self.connect() as c:
            row = c.execute(
                "SELECT principal_id,payload,media_context,media_state,media_evidence_ids,proces"
                "sing_state FROM semantic_runs.human_request_events WHERE tenant_id=%s AND "
                "command_id=%s AND media_state IS NOT NULL",
                (str(principal.tenant_id), "media:" + submission_id),
            ).fetchone()
        if row is None:
            raise PermissionError("contribution unavailable")
        context = row[2]
        if str(principal.principal_id) not in {
            row[0],
            (context.get("processor") or {}).get("principal_id"),
        } and (
            not row[4]
            or len(
                self.runtime.evidence.get_many(
                    principal.tenant_id, tuple(EvidenceId(i) for i in row[4]), principal
                )
            )
            != len(row[4])
        ):
            raise PermissionError("contribution unavailable")
        return row

    def status(self, principal: Any, submission_id: Any) -> Any:
        row = self.event(principal, submission_id)
        request = media_submission(row[1])
        uploads = []
        issues = []
        with self.connect() as c:
            parts = c.execute(
                "SELECT upload_id,occurrence,issue FROM semantic_runs.media_uploads WHERE "
                "tenant_id=%s AND command_id=%s ORDER BY upload_id",
                (str(principal.tenant_id), "media:" + submission_id),
            ).fetchall()
        for identifier, occ, issue in parts:
            occurrence = MediaOccurrence.model_validate_json(json.dumps(occ))
            if not occurrence.access.required_compartments <= principal.compartments:
                raise PermissionError("contribution source access changed")
            uploads.append(self.upload_receipt(occurrence, identifier))
            if issue:
                issues.append(issue)
        current = ()
        if row[2].get("origin") == "slack":
            from fyralis.app.slack_media import authorize_slack_media

            authorize_slack_media(self, principal, row[2])
        if row[4]:
            if len(
                self.runtime.evidence.get_many(
                    principal.tenant_id, tuple(EvidenceId(i) for i in row[4]), principal
                )
            ) != len(row[4]):
                raise PermissionError("contribution source unavailable")
            if row[2].get("origin") != "slack":
                status = self.human.report_status(principal, EvidenceId(row[4][0]))
                current = tuple(status["current"])
        elif request.question_id:
            self.human.get_question(principal, request.question_id)
        return MediaContributionStatus(
            submission_id=submission_id,
            state=row[3],
            understanding_state=row[5],
            uploads=tuple(uploads),
            evidence_ids=tuple(EvidenceId(i) for i in row[4]),
            issue="; ".join(issues) or None,
            current=current,
            question_id=request.question_id,
            owner_object_id=request.owner_object_id
            or (ObjectId(row[2]["owner_object_id"]) if row[2].get("owner_object_id") else None),
            subject_object_ids=request.subject_object_ids,
            occurred_at=request.occurred_at.isoformat() if request.occurred_at else None,
            caption=request.caption,
        )

    def original(self, principal: Any, upload_id: Any) -> Any:
        with self.connect() as c:
            row = c.execute(
                "SELECT principal_id,command_id,occurrence FROM semantic_runs.media_uploads "
                "WHERE tenant_id=%s AND upload_id=%s",
                (str(principal.tenant_id), upload_id),
            ).fetchone()
        if row is None:
            raise PermissionError("original unavailable")
        occurrence = MediaOccurrence.model_validate_json(json.dumps(row[2]))
        if not occurrence.access.required_compartments <= principal.compartments:
            raise PermissionError("original unavailable")
        if row[1]:
            status = self.status(principal, row[1].removeprefix("media:"))
            if not status.evidence_ids and row[0] != str(principal.principal_id):
                raise PermissionError("original not published")
        elif row[0] != str(principal.principal_id):
            raise PermissionError("original unavailable")
        content = self.objects.read(occurrence.raw_object_key)
        if hashlib.sha256(content).hexdigest() != occurrence.inspection.content_digest:
            raise ValueError("original integrity failure")
        return occurrence, content

    def list(self, principal: Any) -> Any:
        with self.connect() as c:
            rows = c.execute(
                "SELECT command_id FROM semantic_runs.human_request_events WHERE tenant_id=%s "
                "AND principal_id=%s AND media_state IS NOT NULL ORDER BY created_at DESC LIMIT "
                "30",
                (str(principal.tenant_id), str(principal.principal_id)),
            ).fetchall()
        result = []
        for row in rows:
            try:
                result.append(self.status(principal, row[0].removeprefix("media:")))
            except PermissionError:
                continue
        return tuple(result)

    def reauthorize(self, principal: Any, request: Any, context: Any) -> Any:
        if context.get("origin") == "slack":
            from fyralis.app.slack_media import authorize_slack_media

            authorize_slack_media(self, principal, context)
            return
        submitter = PrincipalContext.model_validate_json(json.dumps(context["submitter"]))
        if context["processor"] != principal.model_dump(mode="json") and not (
            request.kind == "report" and context["processor"] is None
        ):
            raise PermissionError("process as the original inquiry principal")
        if not submitter.compartments <= principal.compartments:
            raise PermissionError("processing identity cannot read the submitted source scope")
        current = self._context(
            submitter, request, frozenset({ObjectId(context["owner_object_id"])}), replay=True
        )
        if request.kind == "report":
            current["processor"] = context["processor"]
        if current != context:
            raise PermissionError("contribution context or authority changed")

    def evidence_attributes(self, principal: Any, evidence_id: Any) -> Any:
        # Document revision attributes are deliberately not copied into section Evidence.
        # Resolve the original contribution from its persisted, exact source membership.
        with self.connect() as c:
            row = c.execute(
                "SELECT principal_id,payload,media_context FROM "
                "semantic_runs.human_request_events WHERE tenant_id=%s AND "
                "%s=ANY(media_evidence_ids)",
                (str(principal.tenant_id), str(evidence_id)),
            ).fetchone()
        if row is None:
            raise PermissionError("media contribution lineage unavailable")
        submitter, payload, context = row
        request = MediaSubmission.model_validate_json(json.dumps(payload))
        attrs = {
            "authenticated_principal_id": submitter,
            "actor_object_id": context["actor_object_id"],
            "owner_object_id": context["owner_object_id"],
            "subject_object_ids": json.dumps(list(request.subject_object_ids)),
            "media_submission_id": request.command_id,
            "response_kind": "machine_transcript_not_human_authored_or_verified_performance",
        }
        if request.question_id:
            attrs.update(
                question_id=request.question_id,
                investigation_id=context["question"]["investigation_id"],
            )
        if context.get("corrects_evidence_id"):
            attrs["corrects_evidence_id"] = context["corrects_evidence_id"]
        if request.occurred_at:
            attrs["occurred_at"] = request.occurred_at.isoformat()
        return attrs


class SlackMediaSubmission(Contract):
    kind: Literal["source"] = "source"
    command_id: Identifier
    upload_ids: Annotated[tuple[Identifier, ...], Field(min_length=1, max_length=4)]
    caption: Literal[""] = ""
    question_id: None = None
    expected_revision: None = None
    owner_object_id: None = None
    subject_object_ids: tuple[ObjectId, ...] = ()
    occurred_at: None = None
    corrects_submission_id: None = None
    corrects_evidence_id: None = None


def media_submission(payload: Any) -> Any:
    kind = payload.get("kind")
    return (SlackMediaSubmission if kind == "source" else MediaSubmission).model_validate_json(
        json.dumps(payload)
    )
