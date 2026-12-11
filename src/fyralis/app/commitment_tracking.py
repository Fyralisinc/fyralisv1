"""Draft and track human commitments from authorized meeting originals."""

import hashlib
import json
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime
from typing import Annotated, Any, Literal, Protocol, cast
from zoneinfo import ZoneInfo

from psycopg import Connection, Cursor
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from pydantic import Field, StringConstraints, TypeAdapter

from fyralis.app.whatsapp_intake_review import MeetingSource, WhatsAppIntakeReviewApi
from fyralis.execution import (
    CommitmentDescription as Description,
)
from fyralis.execution import (
    CommitmentName as Name,
)
from fyralis.execution import (
    CommitmentReading as CommitmentReading,
)
from fyralis.execution import (
    SuggestedCommitment as SuggestedCommitment,
)
from fyralis.foundation import Contract, PostgresSessionLocks, PrincipalContext, TenantId

Key = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
EvidenceNote = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=12, max_length=1000)
]
_TASK_COLUMNS = (
    "task_id,assignee_id,action,due_date,proof,reported_at,verified_at,verified_by,evidence"
)


class CommitmentConflict(ValueError):
    pass


class CommitmentInterpretationUnavailable(RuntimeError):
    pass


class CommitmentMember(Contract):
    principal_id: Name
    name: Name
    lead: bool = False


class CommitmentDraftCommand(Contract):
    event_id: Key
    instructions: Description | None = None


class CommitmentDraft(Contract):
    draft_id: Key
    event_id: Key
    items: tuple[SuggestedCommitment, ...]
    confirmed: bool


class ConfirmedCommitment(Contract):
    principal_id: Name
    action: Description
    due_date: date
    proof: Description


class ConfirmCommitments(Contract):
    items: Annotated[tuple[ConfirmedCommitment, ...], Field(min_length=1, max_length=20)]


class VerifyCommitment(Contract):
    evidence: EvidenceNote


class CommitmentTask(Contract):
    task_id: Key
    assignee_id: Name
    assignee: str
    action: Description
    due_date: date
    proof: Description
    status: Literal["open", "reported", "verified"]
    reminder: Literal["upcoming", "due", "overdue"] | None
    reported_at: datetime | None
    verified_at: datetime | None
    verified_by: str | None
    evidence: str | None


def _digest(*values: str) -> str:
    return hashlib.sha256(json.dumps(values).encode()).hexdigest()


class _InterpretCommitments(Protocol):
    def __call__(
        self, *, text: str, local_date: date, instructions: str | None
    ) -> tuple[SuggestedCommitment, ...]: ...


class CommitmentTracking:
    def __init__(
        self,
        connect: Callable[[], Connection[Any]],
        tenant: TenantId,
        intake: WhatsAppIntakeReviewApi,
        members: tuple[CommitmentMember, ...],
        interpret: _InterpretCommitments,
        *,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
        locks: PostgresSessionLocks | None = None,
    ) -> None:
        self.connect, self.tenant, self.intake = connect, tenant, intake
        self.members = {member.principal_id: member for member in members}
        leads = {member.principal_id for member in members if member.lead}
        if (
            len(self.members) != len(members)
            or str(tenant) != intake.store.tenant_id
            or not leads
            or not leads <= intake.reviewers
            or not callable(interpret)
        ):
            raise ValueError("Commitment leads must be authorized meeting-source reviewers")
        self.interpret, self.clock = interpret, clock
        self.locks = locks or PostgresSessionLocks(connect)
        self.zone = ZoneInfo("Asia/Kathmandu")

    def member(self, p: PrincipalContext, *, lead: bool = False) -> CommitmentMember:
        member = self.members.get(str(p.principal_id)) if p.tenant_id == self.tenant else None
        if member is None or (lead and not member.lead):
            raise PermissionError("Meeting commitments are unavailable to this account")
        return member

    @contextmanager
    def _db(self) -> Iterator[Cursor[dict[str, Any]]]:
        with self.connect() as db, db.transaction(), db.cursor(row_factory=dict_row) as cur:
            cur.execute("SELECT set_config('fyralis.tenant_id', %s, true)", (str(self.tenant),))
            yield cur

    def _draft(self, row: dict[str, Any]) -> CommitmentDraft:
        return CommitmentDraft(
            draft_id=row["draft_id"],
            event_id=row["event_id"],
            items=TypeAdapter(CommitmentReading)
            .validate_json(json.dumps({"items": row["suggestions"]}))
            .items,
            confirmed=row["confirmed_digest"] is not None,
        )

    def _source(self, p: PrincipalContext, event_id: str) -> MeetingSource:
        sources = self.intake.meeting_sources(p, event_id)
        if not sources:
            raise LookupError("No readable meeting note matched")
        return sources[0]

    def _draft_for_source(
        self,
        cur: Cursor[dict[str, Any]],
        p: PrincipalContext,
        source: MeetingSource,
        *,
        lock: bool = False,
    ) -> dict[str, Any] | None:
        lock_clause = " FOR UPDATE OF draft" if lock else ""
        if source.recording_digest is None:
            row = cur.execute(
                """SELECT draft.* FROM tool_execution.commitment_drafts draft
                   WHERE draft.tenant_id=%s AND draft.draft_id=%s"""
                + lock_clause,
                (str(self.tenant), source.source_id),
            ).fetchone()
        else:
            # A shared recording may have several admitted events. Keep the chosen
            # draft's event and recheck that event's authorization before reusing it.
            source_ids = self.intake.meeting_recording_source_ids(p, source.recording_digest)
            row = cur.execute(
                """SELECT draft.* FROM tool_execution.commitment_drafts draft
                   WHERE draft.tenant_id=%s AND draft.draft_id=ANY(%s::text[])
                   ORDER BY draft.confirmed_digest IS NULL, array_position(%s::text[], draft.draft_id)
                   LIMIT 1"""
                + lock_clause,
                (str(self.tenant), source_ids, source_ids),
            ).fetchone()
        if row is not None:
            original = (
                source if row["event_id"] == source.event_id else self._source(p, row["event_id"])
            )
            if (
                original.source_id != row["draft_id"]
                or original.digest != row["source_digest"]
                or original.recording_digest != source.recording_digest
            ):
                raise CommitmentConflict("The meeting source changed")
        return row

    def sources(self, p: PrincipalContext) -> dict[str, Any]:
        self.member(p, lead=True)
        sources = self.intake.meeting_sources(p)
        return {
            "sources": [
                {
                    **source.model_dump(
                        mode="json",
                        include={"event_id", "kind", "received_at"},
                    ),
                    "excerpt": source.text[:240],
                }
                for source in sources
            ],
            "people": [
                member.model_dump(mode="json", include={"principal_id", "name"})
                for member in self.members.values()
            ],
        }

    def draft(self, p: PrincipalContext, command: CommitmentDraftCommand) -> CommitmentDraft:
        member = self.member(p, lead=True)
        source = self._source(p, command.event_id)
        lock_key = _digest(
            str(self.tenant),
            self.intake.store.installation_id,
            str(self.intake.store.generation),
            source.kind,
            source.recording_digest or source.source_id,
        )
        with self.locks.try_lock(f"meeting-commitment:{lock_key}") as locked:
            if not locked:
                raise CommitmentConflict("Drafting is in progress. Reopen this note in a moment.")
            with self._db() as cur:
                row = self._draft_for_source(cur, p, source)
                if row is not None:
                    return self._draft(row)
            try:
                proposals = self.interpret(
                    text=source.text,
                    local_date=source.received_at.astimezone(self.zone).date(),
                    instructions=command.instructions,
                )
                reading = CommitmentReading(items=proposals)
            except (ValueError, RuntimeError, OSError) as error:
                raise CommitmentInterpretationUnavailable(
                    "Ask could not draft this note"
                ) from error
            if self._source(p, source.event_id).digest != source.digest:
                raise CommitmentConflict("The meeting source changed")
            with self._db() as cur:
                row = cur.execute(
                    """INSERT INTO tool_execution.commitment_drafts
                       (tenant_id,draft_id,event_id,source_digest,drafted_by,suggestions)
                       VALUES (%s,%s,%s,%s,%s,%s) RETURNING *""",
                    (
                        str(self.tenant),
                        source.source_id,
                        source.event_id,
                        source.digest,
                        member.principal_id,
                        Jsonb(reading.model_dump(mode="json")["items"]),
                    ),
                ).fetchone()
                return self._draft(cast(dict[str, Any], row))

    def confirm(
        self, p: PrincipalContext, draft_id: str, command: ConfirmCommitments
    ) -> dict[str, Any]:
        self.member(p, lead=True)
        identities = {
            (item.principal_id, " ".join(item.action.casefold().split()), item.due_date)
            for item in command.items
        }
        if len(identities) != len(command.items) or any(
            item.principal_id not in self.members for item in command.items
        ):
            raise ValueError("Choose a roster owner and record each commitment once")
        submission = _digest(command.model_dump_json())
        with self._db() as cur:
            requested = cur.execute(
                """SELECT event_id,source_digest FROM tool_execution.commitment_drafts
                   WHERE tenant_id=%s AND draft_id=%s""",
                (str(self.tenant), draft_id),
            ).fetchone()
            if requested is None:
                raise LookupError("Open the Ask draft before confirming")
            source = self._source(p, requested["event_id"])
            if source.source_id != draft_id or source.digest != requested["source_digest"]:
                raise CommitmentConflict("The meeting source changed")
            draft = self._draft_for_source(cur, p, source, lock=True)
            if draft is None:
                raise CommitmentConflict("The meeting draft is no longer available")
            draft_id = draft["draft_id"]
            if draft["confirmed_digest"] is not None and draft["confirmed_digest"] != submission:
                raise CommitmentConflict("This draft was already confirmed")
            if draft["confirmed_digest"] is None:
                for index, item in enumerate(command.items):
                    cur.execute(
                        """INSERT INTO tool_execution.commitment_tasks
                           (tenant_id,task_id,draft_id,ordinal,assignee_id,action,due_date,proof)
                           VALUES (%s,%s,%s,%s,%s,%s,%s,%s)""",
                        (
                            str(self.tenant),
                            _digest(draft_id, str(index)),
                            draft_id,
                            index,
                            item.principal_id,
                            item.action,
                            item.due_date,
                            item.proof,
                        ),
                    )
                cur.execute(
                    """UPDATE tool_execution.commitment_drafts SET confirmed_digest=%s
                       WHERE tenant_id=%s AND draft_id=%s""",
                    (submission, str(self.tenant), draft_id),
                )
            rows = cur.execute(
                f"""SELECT {_TASK_COLUMNS} FROM tool_execution.commitment_tasks
                    WHERE tenant_id=%s AND draft_id=%s ORDER BY ordinal""",
                (str(self.tenant), draft_id),
            ).fetchall()
            return {"tasks": [self._task(row) for row in rows]}

    def _task(self, row: dict[str, Any]) -> dict[str, Any]:
        owner = self.members.get(row["assignee_id"])
        today = self.clock().astimezone(self.zone).date()
        status: Literal["open", "reported", "verified"] = (
            "verified" if row["verified_at"] else "reported" if row["reported_at"] else "open"
        )
        due = row["due_date"]
        reminder: Literal["upcoming", "due", "overdue"] | None = None
        if status != "verified":
            reminder = "due" if due == today else "overdue" if due < today else "upcoming"
        return CommitmentTask(
            **row,
            assignee=owner.name if owner else row["assignee_id"],
            status=status,
            reminder=reminder,
        ).model_dump(mode="json")

    def tasks(self, p: PrincipalContext) -> dict[str, Any]:
        member = self.member(p)
        with self._db() as cur:
            rows = cur.execute(
                f"""SELECT {_TASK_COLUMNS} FROM tool_execution.commitment_tasks
                    WHERE tenant_id=%s AND (%s OR assignee_id=%s)
                    ORDER BY verified_at IS NOT NULL, due_date, task_id LIMIT 100""",
                (str(self.tenant), member.lead, member.principal_id),
            ).fetchall()
        return {
            "tasks": [self._task(row) for row in rows],
            "can_review": member.lead,
            "principal_id": member.principal_id,
        }

    def settle(
        self, p: PrincipalContext, task_id: str, review: VerifyCommitment | None
    ) -> dict[str, Any]:
        member = self.member(p, lead=review is not None)
        with self._db() as cur:
            row = cur.execute(
                f"""SELECT {_TASK_COLUMNS} FROM tool_execution.commitment_tasks
                    WHERE tenant_id=%s AND task_id=%s FOR UPDATE""",
                (str(self.tenant), task_id),
            ).fetchone()
            if row is None:
                raise LookupError("Commitment not found")
            own = row["assignee_id"] == member.principal_id
            if (review is None and not own) or (review is not None and own):
                raise PermissionError(
                    "The owner reports completion and a separate lead verifies it"
                )
            if row["verified_at"]:
                if review is not None and (row["verified_by"], row["evidence"]) != (
                    member.principal_id,
                    review.evidence,
                ):
                    raise CommitmentConflict("A reviewer already verified this commitment")
                return self._task(row)
            if review is None:
                row = cur.execute(
                    f"""UPDATE tool_execution.commitment_tasks SET reported_at=COALESCE(reported_at,%s)
                        WHERE tenant_id=%s AND task_id=%s RETURNING {_TASK_COLUMNS}""",
                    (self.clock(), str(self.tenant), task_id),
                ).fetchone()
            else:
                row = cur.execute(
                    f"""UPDATE tool_execution.commitment_tasks
                        SET verified_at=%s, verified_by=%s, evidence=%s
                        WHERE tenant_id=%s AND task_id=%s RETURNING {_TASK_COLUMNS}""",
                    (self.clock(), member.principal_id, review.evidence, str(self.tenant), task_id),
                ).fetchone()
            return self._task(cast(dict[str, Any], row))
