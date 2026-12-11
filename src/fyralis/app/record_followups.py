"""Explicit, addressed handoffs on reviewed business records in the signed staff inbox."""

import hashlib
from collections.abc import Callable
from datetime import UTC, date, datetime
from typing import Annotated, Any, Literal, cast
from zoneinfo import ZoneInfo

from psycopg import Cursor
from psycopg.types.json import Jsonb
from pydantic import (
    AwareDatetime,
    Field,
    PositiveInt,
    StringConstraints,
    field_validator,
    model_validator,
)

from fyralis.app.staff_questions import Key, StaffQuestions
from fyralis.execution import StaffPresetName
from fyralis.foundation import Contract, PrincipalContext
from fyralis.tools import canonical_json


class FollowUpSource(Contract):
    resource_id: str
    artifact_id: str
    logical_revision: int
    evidence_id: str | None
    row_numbers: tuple[int, ...]


class VerifiedFollowUpSource(FollowUpSource):
    logical_revision: PositiveInt
    evidence_id: Annotated[str, Field(min_length=1)]
    row_numbers: Annotated[tuple[PositiveInt, ...], Field(min_length=1)]


class FollowUpFinanceOpening(Contract):
    currency: Literal["NPR"]
    net_posted: Annotated[str, Field(pattern=r"^-?\d+(?:\.\d+)?$")]
    bank_source: VerifiedFollowUpSource


class FollowUpRecord(Contract):
    """The authorized source snapshot held for the issuer, never sent to the employee."""

    workflow: StaffPresetName
    subscription_id: Key
    case_id: Key
    record_key: Annotated[tuple[str, ...], Field(min_length=1)]
    record_label: Annotated[str, Field(min_length=1, max_length=512, pattern=r"\S")]
    snapshot_id: Key
    source_refs: Annotated[tuple[FollowUpSource, ...], Field(min_length=1)]
    finance_opening: FollowUpFinanceOpening | None = None

    @model_validator(mode="after")
    def opening_belongs_to_record(self) -> "FollowUpRecord":
        if self.finance_opening is not None and (
            self.workflow != "collections"
            or self.finance_opening.bank_source.model_dump()
            not in (ref.model_dump() for ref in self.source_refs)
        ):
            raise ValueError("Finance opening basis must match a recorded bank source.")
        return self


class IssueFollowUp(Contract):
    command_id: Key
    owner_id: Key
    due_date: date
    instruction: Annotated[str, Field(max_length=500)] | None = None

    @field_validator("instruction", mode="before")
    @classmethod
    def trim_instruction(cls, value: object) -> object:
        return (value.strip() or None) if isinstance(value, str) else value


class FollowUpUpdateCommand(Contract):
    command_id: Key
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]


class FollowUpUpdate(Contract):
    update_id: Key
    author_id: Key
    text: str
    posted_at: AwareDatetime


class RecordFollowUp(Contract):
    """Receipt shared by the issuer and the single employee named in the request."""

    follow_up_id: Key
    workflow: StaffPresetName
    record_label: str
    requested_by: Key
    owner_id: Key
    due_date: date
    instruction: str | None
    requested_at: AwareDatetime
    accepted_at: AwareDatetime | None
    status: Literal["requested", "accepted"]
    latest_update_id: Key | None = None
    updated_at: AwareDatetime | None = None


class SharedFollowUpStatus(Contract):
    """The bounded status shared with an enrolled reviewer."""

    follow_up_id: Key
    record_label: str
    owner_id: Key
    due_date: date
    requested_at: AwareDatetime
    accepted_at: AwareDatetime | None
    source: VerifiedFollowUpSource | None
    bank_source: VerifiedFollowUpSource | None


class FollowUpConflict(ValueError):
    """An existing record assignment or request ID is bound to different details."""


_RECEIPT_FIELDS = """
    r.follow_up_id, r.workflow, r.record_label, r.requested_by, r.owner_id, r.due_date,
    r.instruction, r.requested_at, a.accepted_at,
    latest.update_id AS latest_update_id, latest.posted_at AS updated_at,
    CASE WHEN a.accepted_at IS NULL THEN 'requested' ELSE 'accepted' END AS status
"""
_RECEIPT_TABLES = """
    FROM tool_execution.record_follow_ups r
    LEFT JOIN tool_execution.record_follow_up_acceptances a USING (tenant_id, follow_up_id)
    LEFT JOIN LATERAL (
        SELECT u.update_id, u.author_id, u.text, u.posted_at
        FROM tool_execution.record_follow_up_updates u
        WHERE u.tenant_id = r.tenant_id AND u.follow_up_id = r.follow_up_id
        ORDER BY u.ordinal DESC LIMIT 1
    ) latest ON true
"""
_RECEIPT = f"SELECT {_RECEIPT_FIELDS} {_RECEIPT_TABLES}"
_ISSUED_ORDER = """ORDER BY COALESCE(latest.posted_at,a.accepted_at,r.requested_at) DESC,
                           r.follow_up_id"""


def _now() -> datetime:
    return datetime.now(UTC)


class RecordFollowUps:
    """Issuance follows live record authorization in the calling product boundary."""

    def __init__(
        self,
        mailbox: StaffQuestions,
        *,
        issuer: str | None,
        reporting_timezone: str = "Asia/Kathmandu",
        clock: Callable[[], datetime] = _now,
    ):
        if mailbox.channel != "web":
            raise ValueError("Record follow-ups require the signed web staff inbox.")
        if issuer is not None and issuer not in mailbox.members:
            raise ValueError("The follow-up requester must belong to the signed staff roster.")
        self.mailbox = mailbox
        self.issuer = issuer
        self.reporting_timezone = ZoneInfo(reporting_timezone)
        self.clock = clock

    def _requester(self, principal: PrincipalContext) -> str:
        actor = self.mailbox.actor(principal)
        if actor != self.issuer:
            raise PermissionError("This employee cannot request follow-up on this record.")
        return actor

    def owners(self, principal: PrincipalContext) -> tuple[str, ...]:
        actor = self._requester(principal)
        return tuple(sorted(self.mailbox.members - {actor}))

    def local_date(self, instant: datetime | None = None) -> date:
        instant = self.clock() if instant is None else instant
        if instant.utcoffset() is None:
            raise ValueError("Follow-ups require a timezone-aware clock.")
        return instant.astimezone(self.reporting_timezone).date()

    def _id(
        self, workflow: StaffPresetName, subscription_id: str, record_key: tuple[str, ...]
    ) -> str:
        key = [self.mailbox.tenant, workflow, subscription_id, list(record_key)]
        return hashlib.sha256(canonical_json(key).encode()).hexdigest()

    def _receipt(self, cur: Cursor[dict[str, Any]], fid: str, actor: str) -> RecordFollowUp | None:
        cur.execute(
            _RECEIPT
            + """ WHERE r.tenant_id=%s AND r.follow_up_id=%s
                              AND (r.owner_id=%s OR r.requested_by=%s)""",
            (self.mailbox.tenant, fid, actor, actor if actor == self.issuer else None),
        )
        row = cur.fetchone()
        return RecordFollowUp.model_validate(row) if row else None

    def for_record(
        self,
        principal: PrincipalContext,
        workflow: StaffPresetName,
        subscription_id: str,
        record_key: tuple[str, ...],
    ) -> RecordFollowUp | None:
        actor = self._requester(principal)
        with self.mailbox._db(principal) as cur:
            receipt = self._receipt(cur, self._id(workflow, subscription_id, record_key), actor)
            return receipt if receipt and receipt.requested_by == actor else None

    def issue(
        self,
        principal: PrincipalContext,
        target: FollowUpRecord,
        command: IssueFollowUp,
    ) -> RecordFollowUp:
        actor = self._requester(principal)
        if command.owner_id == actor or command.owner_id not in self.mailbox.members:
            raise PermissionError("Choose another employee from the signed staff roster.")
        tenant = self.mailbox.tenant
        fid = self._id(target.workflow, target.subscription_id, target.record_key)
        now = self.clock()
        local_today = self.local_date(now)
        with self.mailbox._db(principal) as cur:
            created = False
            if command.due_date >= local_today:
                cur.execute(
                    """INSERT INTO tool_execution.record_follow_ups
                           (tenant_id, follow_up_id, requested_by, owner_id, workflow, record_label,
                            due_date, instruction, requested_at)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
                       ON CONFLICT DO NOTHING RETURNING follow_up_id""",
                    (
                        tenant,
                        fid,
                        actor,
                        command.owner_id,
                        target.workflow,
                        target.record_label,
                        command.due_date,
                        command.instruction,
                        now,
                    ),
                )
                created = cur.fetchone() is not None

            receipt = self._receipt(cur, fid, actor)
            if not receipt:
                if command.due_date < local_today:
                    raise ValueError("Choose today or a later due date.")
                raise FollowUpConflict("This record already has a follow-up.")
            if (receipt.requested_by, receipt.owner_id, receipt.due_date, receipt.instruction) != (
                actor,
                command.owner_id,
                command.due_date,
                command.instruction,
            ):
                raise FollowUpConflict(
                    "This record already has a follow-up with different details."
                )

            # Even an identical request from another tab reserves its command ID.
            # A conflict here rolls back any new record inserted earlier in this transaction.
            cur.execute(
                """INSERT INTO tool_execution.record_follow_up_commands
                       (tenant_id, requested_by, command_id, follow_up_id, basis)
                   VALUES (%s,%s,%s,%s,%s)
                   ON CONFLICT (tenant_id, requested_by, command_id) DO NOTHING""",
                (
                    tenant,
                    actor,
                    command.command_id,
                    fid,
                    Jsonb(target.model_dump(mode="json")) if created else None,
                ),
            )
            cur.execute(
                """SELECT follow_up_id FROM tool_execution.record_follow_up_commands
                   WHERE tenant_id=%s AND requested_by=%s AND command_id=%s""",
                (tenant, actor, command.command_id),
            )
            if cast(dict[str, Any], cur.fetchone())["follow_up_id"] != fid:
                raise FollowUpConflict("This request ID already belongs to another record.")
            return receipt

    def read(self, principal: PrincipalContext, follow_up_id: str) -> RecordFollowUp:
        actor = self.mailbox.actor(principal)
        with self.mailbox._db(principal) as cur:
            receipt = self._receipt(cur, follow_up_id, actor)
            if not receipt:
                raise PermissionError("This follow-up is unavailable.")
            return receipt

    def basis(self, principal: PrincipalContext, follow_up_id: str) -> FollowUpRecord:
        actor = self._requester(principal)
        with self.mailbox._db(principal) as cur:
            cur.execute(
                """SELECT basis::text FROM tool_execution.record_follow_up_commands
                   WHERE tenant_id=%s AND follow_up_id=%s AND requested_by=%s
                         AND basis IS NOT NULL""",
                (self.mailbox.tenant, follow_up_id, actor),
            )
            row = cur.fetchone()
            if not row:
                raise PermissionError("This follow-up is unavailable.")
            return FollowUpRecord.model_validate_json(row["basis"])

    def _shareable(
        self, cur: Cursor[dict[str, Any]], follow_up_id: str, actor: str
    ) -> RecordFollowUp:
        receipt = self._receipt(cur, follow_up_id, actor)
        if receipt is None or receipt.requested_by != actor or receipt.workflow != "collections":
            raise PermissionError("Only the Collections requester may share this follow-up.")
        return receipt

    def _share_lock(self, cur: Cursor[dict[str, Any]], follow_up_id: str) -> None:
        key = canonical_json(["follow-up-share", self.mailbox.tenant, follow_up_id])
        cur.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", (key,))

    def _shared_reviewer(
        self, cur: Cursor[dict[str, Any]], follow_up_id: str, actor: str
    ) -> str | None:
        cur.execute(
            """SELECT reviewer_id FROM tool_execution.record_follow_up_shares
               WHERE tenant_id=%s AND follow_up_id=%s AND requested_by=%s""",
            (self.mailbox.tenant, follow_up_id, actor),
        )
        row = cur.fetchone()
        return row["reviewer_id"] if row else None

    def shared_reviewer(self, principal: PrincipalContext, follow_up_id: str) -> str | None:
        actor = self._requester(principal)
        with self.mailbox._db(principal) as cur:
            return self._shared_reviewer(cur, follow_up_id, actor)

    def share(
        self,
        principal: PrincipalContext,
        follow_up_id: str,
        reviewer_id: str,
        source: VerifiedFollowUpSource | None,
        bank_source: VerifiedFollowUpSource | None = None,
    ) -> None:
        actor = self._requester(principal)
        with self.mailbox._db(principal) as cur:
            receipt = self._shareable(cur, follow_up_id, actor)
            if reviewer_id not in self.mailbox.members - {actor, receipt.owner_id}:
                raise ValueError("Choose a reviewer from the signed staff list.")
            self._share_lock(cur, follow_up_id)
            existing = self._shared_reviewer(cur, follow_up_id, actor)
            if existing == reviewer_id:
                return
            if existing:
                raise FollowUpConflict("Revoke the current share before choosing another reviewer.")
            cur.execute(
                """INSERT INTO tool_execution.record_follow_up_shares
                       (tenant_id, follow_up_id, requested_by, reviewer_id, owner_id,
                        record_label, due_date, requested_at, source, bank_source)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                (
                    self.mailbox.tenant,
                    follow_up_id,
                    actor,
                    reviewer_id,
                    receipt.owner_id,
                    receipt.record_label,
                    receipt.due_date,
                    receipt.requested_at,
                    Jsonb(source.model_dump(mode="json")) if source else None,
                    Jsonb(bank_source.model_dump(mode="json")) if bank_source else None,
                ),
            )

    def revoke(self, principal: PrincipalContext, follow_up_id: str) -> RecordFollowUp:
        actor = self._requester(principal)
        with self.mailbox._db(principal) as cur:
            receipt = self._shareable(cur, follow_up_id, actor)
            self._share_lock(cur, follow_up_id)
            cur.execute(
                """DELETE FROM tool_execution.record_follow_up_shares
                   WHERE tenant_id=%s AND follow_up_id=%s AND requested_by=%s""",
                (self.mailbox.tenant, follow_up_id, actor),
            )
            return receipt

    def shared(
        self,
        principal: PrincipalContext,
        follow_up_id: str | None = None,
    ) -> tuple[SharedFollowUpStatus, ...]:
        actor = self.mailbox.actor(principal)
        with self.mailbox._db(principal) as cur:
            cur.execute(
                """SELECT s.follow_up_id, s.record_label, s.owner_id, s.due_date, s.requested_at,
                          a.accepted_at, s.source::text, s.bank_source::text
                   FROM tool_execution.record_follow_up_shares s
                   LEFT JOIN tool_execution.record_follow_up_acceptances a
                     USING (tenant_id, follow_up_id)
                   WHERE s.tenant_id=%s AND s.reviewer_id=%s
                     AND s.follow_up_id=COALESCE(%s,s.follow_up_id)
                   ORDER BY s.requested_at DESC, s.follow_up_id""",
                (self.mailbox.tenant, actor, follow_up_id),
            )
            items = []
            for row in cur.fetchall():
                for field in ("source", "bank_source"):
                    value = row[field]
                    if value is not None:
                        row[field] = VerifiedFollowUpSource.model_validate_json(value)
                items.append(SharedFollowUpStatus.model_validate(row))
            return tuple(items)

    def inbox(self, principal: PrincipalContext) -> tuple[RecordFollowUp, ...]:
        actor = self.mailbox.actor(principal)
        with self.mailbox._db(principal) as cur:
            cur.execute(
                _RECEIPT
                + """ WHERE r.tenant_id=%s AND r.owner_id=%s
                               ORDER BY a.accepted_at IS NOT NULL, r.due_date, r.follow_up_id""",
                (self.mailbox.tenant, actor),
            )
            return tuple(RecordFollowUp.model_validate(row) for row in cur.fetchall())

    def issued(self, principal: PrincipalContext) -> tuple[RecordFollowUp, ...]:
        actor = self.mailbox.actor(principal)
        if actor != self.issuer:
            return ()
        with self.mailbox._db(principal) as cur:
            cur.execute(
                _RECEIPT + " WHERE r.tenant_id=%s AND r.requested_by=%s " + _ISSUED_ORDER,
                (self.mailbox.tenant, actor),
            )
            return tuple(RecordFollowUp.model_validate(row) for row in cur.fetchall())

    def issued_attention(
        self, principal: PrincipalContext
    ) -> tuple[tuple[RecordFollowUp, FollowUpRecord, FollowUpUpdate | None], ...]:
        actor = self.mailbox.actor(principal)
        if actor != self.issuer:
            return ()
        with self.mailbox._db(principal) as cur:
            cur.execute(
                f"""SELECT {_RECEIPT_FIELDS}, cmd.basis::text, latest.author_id, latest.text
                    {_RECEIPT_TABLES}
                    JOIN tool_execution.record_follow_up_commands cmd
                      USING (tenant_id, follow_up_id, requested_by)
                    WHERE r.tenant_id=%s AND r.requested_by=%s AND cmd.basis IS NOT NULL
                    {_ISSUED_ORDER}""",
                (self.mailbox.tenant, actor),
            )
            attention = []
            for row in cur.fetchall():
                basis = FollowUpRecord.model_validate_json(row.pop("basis"))
                author_id = row.pop("author_id")
                update_text = row.pop("text")
                receipt = RecordFollowUp.model_validate(row)
                latest = (
                    FollowUpUpdate(
                        update_id=receipt.latest_update_id,
                        author_id=author_id,
                        text=update_text,
                        posted_at=cast(datetime, receipt.updated_at),
                    )
                    if receipt.latest_update_id is not None
                    else None
                )
                attention.append((receipt, basis, latest))
            return tuple(attention)

    def acknowledgements(self, principal: PrincipalContext) -> tuple[RecordFollowUp, ...]:
        return tuple(
            receipt for receipt in self.issued(principal) if receipt.accepted_at is not None
        )

    def accept(self, principal: PrincipalContext, follow_up_id: str) -> RecordFollowUp:
        actor = self.mailbox.actor(principal)
        with self.mailbox._db(principal) as cur:
            cur.execute(
                """INSERT INTO tool_execution.record_follow_up_acceptances
                       (tenant_id, follow_up_id, accepted_by, accepted_at)
                   SELECT r.tenant_id, r.follow_up_id, r.owner_id, greatest(r.requested_at,%s)
                   FROM tool_execution.record_follow_ups r
                   WHERE r.tenant_id=%s AND r.follow_up_id=%s AND r.owner_id=%s
                   ON CONFLICT DO NOTHING""",
                (self.clock(), self.mailbox.tenant, follow_up_id, actor),
            )
            receipt = self._receipt(cur, follow_up_id, actor)
            if not receipt or receipt.owner_id != actor:
                raise PermissionError("Only the employee assigned this follow-up can accept it.")
            return receipt

    def updates(self, principal: PrincipalContext, follow_up_id: str) -> tuple[FollowUpUpdate, ...]:
        actor = self.mailbox.actor(principal)
        with self.mailbox._db(principal) as cur:
            if not self._receipt(cur, follow_up_id, actor):
                raise PermissionError("This follow-up is unavailable.")
            cur.execute(
                """SELECT update_id, author_id, text, posted_at
                   FROM (SELECT update_id, author_id, text, posted_at, ordinal
                         FROM tool_execution.record_follow_up_updates
                         WHERE tenant_id=%s AND follow_up_id=%s
                         ORDER BY ordinal DESC LIMIT 50) recent
                   ORDER BY ordinal""",
                (self.mailbox.tenant, follow_up_id),
            )
            return tuple(FollowUpUpdate.model_validate(row) for row in cur.fetchall())

    def add_update(
        self,
        principal: PrincipalContext,
        follow_up_id: str,
        command: FollowUpUpdateCommand,
    ) -> FollowUpUpdate:
        tenant = self.mailbox.tenant
        actor = self.mailbox.actor(principal)
        with self.mailbox._db(principal) as cur:
            receipt = self._receipt(cur, follow_up_id, actor)
            if not receipt or receipt.owner_id != actor:
                raise PermissionError("Only the assigned owner can post an update.")
            if receipt.accepted_at is None:
                raise ValueError("Accept this follow-up before posting an update.")
            update_id = hashlib.sha256(
                canonical_json([tenant, actor, command.command_id]).encode()
            ).hexdigest()
            cur.execute(
                """INSERT INTO tool_execution.record_follow_up_updates
                       (tenant_id, follow_up_id, author_id, command_id, update_id, text, posted_at)
                   VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (tenant_id, author_id, command_id)
                   DO NOTHING""",
                (
                    tenant,
                    follow_up_id,
                    actor,
                    command.command_id,
                    update_id,
                    command.text,
                    max(receipt.accepted_at, self.clock()),
                ),
            )
            cur.execute(
                """SELECT follow_up_id, update_id, author_id, text, posted_at
                   FROM tool_execution.record_follow_up_updates
                   WHERE tenant_id=%s AND author_id=%s AND command_id=%s""",
                (tenant, actor, command.command_id),
            )
            row = cast(dict[str, Any], cur.fetchone())
            if row.pop("follow_up_id") != follow_up_id or row["text"] != command.text:
                raise FollowUpConflict("This update was already sent with different details.")
            return FollowUpUpdate.model_validate(row)
