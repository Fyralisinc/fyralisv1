"""Addressed staff questions in the signed web inbox or the isolated simulator."""

import hashlib
from collections import Counter
from collections.abc import Callable, Iterator, Mapping
from contextlib import AbstractContextManager, contextmanager
from datetime import datetime
from typing import Annotated, Any, Literal, cast

from psycopg import Connection, Cursor, sql
from psycopg.rows import dict_row
from pydantic import AwareDatetime, Field

from fyralis.foundation import AccessLabel, Clock, Contract, PrincipalContext, TenantId, can_read
from fyralis.tools import canonical_json

Key = Annotated[str, Field(min_length=1, max_length=200, pattern=r"\S")]
Message = Annotated[str, Field(min_length=1, max_length=2000, pattern=r"\S")]
StaffChannel = Literal["simulated_whatsapp", "web"]
_CHANNEL_PREFIX = {"simulated_whatsapp": "staff-sim:", "web": "staff-web:"}

# The workflow scheduler owns cancellation. Match its saved native SEND result so a
# different question for the same case or recipient keeps its independent lifecycle.
_ISSUED_WORK = sql.SQL("""
    FROM tool_execution.work w
    WHERE w.tenant_id=q.tenant_id AND w.principal_id=q.owner_id
      AND starts_with(q.case_id, 'staff-case:') AND starts_with(w.work_id, q.case_id || ':')
      AND EXISTS (
          SELECT 1 FROM jsonb_array_elements(w.frame_json::jsonb->'results') result
          CROSS JOIN LATERAL (
              SELECT CASE
                  WHEN result->'tool'='{"tool_id":"staff.question.send","version":1}'::jsonb
                       AND result->>'status'='completed'
                  THEN (result->>'data_json')::jsonb
              END AS receipt
          ) sent
          WHERE sent.receipt->>'native_id'=q.question_id
            AND sent.receipt->>'case_id'=q.case_id
            AND sent.receipt->>'owner_id'=q.owner_id
            AND sent.receipt->>'recipient'=q.recipient
            AND COALESCE(sent.receipt->>'channel', 'simulated_whatsapp')=q.channel
      )
""")
_CLOSED = sql.SQL(
    "(q.settled_at IS NOT NULL OR EXISTS "
    "(SELECT 1 {} AND w.frame_json::jsonb->>'status'='cancelled'))"
).format(_ISSUED_WORK)


def staff_channel_resource(channel: StaffChannel, recipient: str) -> str:
    return _CHANNEL_PREFIX[channel] + recipient


class StaffReply(Contract):
    message_id: Key
    text: Message
    received_at: AwareDatetime
    channel: StaffChannel = Field(
        default="simulated_whatsapp", exclude_if=lambda v: v == "simulated_whatsapp"
    )


class StaffQuestion(Contract):
    question_id: Key
    case_id: Key
    owner_id: Key
    recipient: Key
    question: Message
    sent_at: AwareDatetime
    channel: StaffChannel = Field(
        default="simulated_whatsapp", exclude_if=lambda v: v == "simulated_whatsapp"
    )
    replies: tuple[StaffReply, ...] = ()


class StaffQuestionView(StaffQuestion):
    closed: bool = Field(default=False, exclude_if=lambda value: not value)


class StaffQuestionClosed(Exception):
    pass


class QuestionCommand(Contract):
    case_id: Key
    command_id: Key
    recipient: Key
    question: Message


class ReplyCommand(Contract):
    message_id: Key
    text: Message


class StaffQuestions:
    def __init__(
        self,
        connect: Callable[[], AbstractContextManager[Connection[Any]]],
        tenant: str,
        members: frozenset[str],
        *,
        channel: StaffChannel = "simulated_whatsapp",
        display_names: Mapping[str, str] | None = None,
        audience_compartments: Mapping[str, frozenset[str]] | None = None,
        clock: Clock | None = None,
    ) -> None:
        if channel not in _CHANNEL_PREFIX:
            raise ValueError("Choose an installed staff question channel.")
        self.connect, self.tenant, self.members = connect, tenant, members
        self.channel = channel
        self.clock = clock
        self._audiences = dict(audience_compartments or {})
        if self._audiences.keys() - members:
            raise ValueError("Staff audience access must name configured roster members.")
        names = dict(display_names or {})
        if names.keys() - members or any(
            not name.strip() or len(name) > 200 for name in names.values()
        ):
            raise ValueError("Choose a short staff display name for each configured roster member.")
        labels = {
            member: names.get(member, member.replace("-", " ").replace("_", " ").title()).strip()
            for member in members
        }
        counts = Counter(label.casefold() for label in labels.values())
        self._display_names = {
            member: label if counts[label.casefold()] == 1 else f"{label} ({member})"
            for member, label in labels.items()
        }

    def display_name(self, actor: str) -> str:
        return self._display_names.get(actor, actor.replace("-", " ").replace("_", " ").title())

    def _timestamp(self) -> sql.Composable:
        if self.clock is None:
            return sql.SQL("DEFAULT")
        value = self.clock.now()
        if value.utcoffset() is None:
            raise ValueError("A staff inbox timestamp must include its timezone.")
        return sql.Literal(value)

    def resource_id(self, recipient: str) -> str:
        return staff_channel_resource(self.channel, recipient)

    def destination_label(self, recipient: str) -> AccessLabel:
        if recipient not in self.members:
            raise PermissionError("Choose an employee in the staff question roster.")
        return AccessLabel(
            tenant_id=cast(TenantId, self.tenant),
            required_compartments=self._audiences.get(recipient, frozenset()),
        )

    def question_label(self, principal: PrincipalContext, question_id: str) -> AccessLabel:
        self.actor(principal)
        with self._db(principal) as cur:
            cur.execute(
                "SELECT required_compartments FROM tool_execution.staff_questions "
                "WHERE tenant_id=%s AND channel=%s AND question_id=%s "
                "AND %s IN (owner_id, recipient)",
                (self.tenant, self.channel, question_id, str(principal.principal_id)),
            )
            row = cur.fetchone()
            if row is None:
                raise PermissionError("This question is unavailable.")
            label = AccessLabel(
                tenant_id=cast(TenantId, self.tenant),
                required_compartments=frozenset(row["required_compartments"]),
            )
            if not can_read(label, principal):
                raise PermissionError("This question is unavailable.")
            return label

    def actor(self, principal: PrincipalContext) -> str:
        actor = str(principal.principal_id)
        if str(principal.tenant_id) != self.tenant or actor not in self.members:
            raise PermissionError("This employee is outside the staff question roster.")
        if not can_read(self.destination_label(actor), principal):
            raise PermissionError("This employee lacks the configured staff inbox access.")
        return actor

    def question_id(self, principal: PrincipalContext, command_id: Key) -> str:
        identity = [self.tenant, self.actor(principal), command_id]
        if self.channel == "web":
            # Existing simulator receipts reference the original three-part identity.
            identity.insert(0, self.channel)
        return hashlib.sha256(canonical_json(identity).encode()).hexdigest()

    @contextmanager
    def _db(self, principal: PrincipalContext) -> Iterator[Cursor[dict[str, Any]]]:
        with self.connect() as db, db.transaction(), db.cursor(row_factory=dict_row) as cur:
            cur.execute(
                "SELECT set_config('fyralis.tenant_id', %s, true), "
                "set_config('fyralis.principal_id', %s, true), "
                "set_config('fyralis.staff_channel', %s, true), "
                "set_config('fyralis.staff_compartments', %s, true)",
                (
                    self.tenant,
                    str(principal.principal_id),
                    self.channel,
                    canonical_json(sorted(principal.compartments)),
                ),
            )
            yield cur

    def send(
        self,
        principal: PrincipalContext,
        case_id: str,
        command_id: str,
        recipient: str,
        question: str,
    ) -> StaffQuestion:
        request = QuestionCommand(
            case_id=case_id, command_id=command_id, recipient=recipient, question=question
        )
        if request.recipient not in self.members:
            raise PermissionError("Choose an employee in the staff question roster.")
        qid = self.question_id(principal, request.command_id)
        label = self.destination_label(request.recipient)
        if not can_read(label, principal):
            raise PermissionError("The sender lacks the destination's staff inbox access.")
        with self._db(principal) as cur:
            cur.execute(
                sql.SQL("""INSERT INTO tool_execution.staff_questions
                       (tenant_id, channel, question_id, owner_id, recipient, case_id,
                        question, required_compartments, sent_at)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,{}) ON CONFLICT DO NOTHING""").format(
                    self._timestamp()
                ),
                (
                    self.tenant,
                    self.channel,
                    qid,
                    str(principal.principal_id),
                    recipient,
                    case_id,
                    question,
                    sorted(label.required_compartments),
                ),
            )
            row = self._question(cur, qid, principal)
            if (row.case_id, row.recipient, row.question) != (case_id, recipient, question):
                raise ValueError("This send command already identifies a different question.")
            return row

    def _question(
        self,
        cur: Cursor[dict[str, Any]],
        qid: str,
        principal: PrincipalContext,
        *,
        view: bool = False,
    ) -> StaffQuestion:
        cur.execute(
            sql.SQL("""SELECT question_id, owner_id, recipient, case_id, question, sent_at,
                              channel, required_compartments{}
                       FROM tool_execution.staff_questions q
                       WHERE tenant_id=%s AND channel=%s AND question_id=%s""").format(
                sql.SQL(", {} AS closed").format(_CLOSED) if view else sql.SQL("")
            ),
            (self.tenant, self.channel, qid),
        )
        row = cur.fetchone()
        if row is None:
            raise PermissionError("This question is unavailable.")
        label = AccessLabel(
            tenant_id=cast(TenantId, self.tenant),
            required_compartments=frozenset(row.pop("required_compartments")),
        )
        if not can_read(label, principal):
            raise PermissionError("This question is unavailable.")
        return (StaffQuestionView if view else StaffQuestion).model_validate(row)

    def _question_lock(self, cur: Cursor[dict[str, Any]], question_id: str) -> None:
        key = canonical_json(["staff-question-reply", self.tenant, self.channel, question_id])
        cur.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", (key,))

    def close_settled(
        self, principal: PrincipalContext, question_id: str, case_id: str, now: datetime
    ) -> None:
        actor = self.actor(principal)
        with self._db(principal) as cur:
            self._question_lock(cur, question_id)
            cur.execute(
                """UPDATE tool_execution.staff_questions
                   SET settled_at=COALESCE(settled_at,%s)
                   WHERE tenant_id=%s AND channel=%s AND question_id=%s
                         AND case_id=%s AND owner_id=%s""",
                (now, self.tenant, self.channel, question_id, case_id, actor),
            )
            if cur.rowcount != 1:
                raise PermissionError("Choose the exact issued question to close this case.")

    def inbox(self, principal: PrincipalContext) -> tuple[StaffQuestion, ...]:
        actor = self.actor(principal)
        with self._db(principal) as cur:
            cur.execute(
                sql.SQL("""SELECT question_id, owner_id, recipient, case_id, question, sent_at,
                                  channel
                           FROM tool_execution.staff_questions q
                           WHERE tenant_id=%s AND channel=%s AND recipient=%s AND NOT {}
                             AND required_compartments <@ %s::text[]
                           ORDER BY sent_at, question_id""").format(_CLOSED),
                (self.tenant, self.channel, actor, sorted(principal.compartments)),
            )
            return tuple(StaffQuestion.model_validate(row) for row in cur.fetchall())

    def attention_threads(
        self, principal: PrincipalContext
    ) -> tuple[tuple[StaffQuestion, tuple[str, ...]], ...]:
        """Read recipient questions and reply identities without exposing response text."""
        actor = self.actor(principal)
        with self._db(principal) as cur:
            cur.execute(
                sql.SQL("""SELECT q.question_id, q.owner_id, q.recipient, q.case_id, q.question,
                                  q.sent_at, q.channel,
                                  ARRAY(SELECT r.message_id
                                        FROM tool_execution.staff_question_replies r
                                        WHERE r.tenant_id=q.tenant_id AND r.channel=q.channel
                                          AND r.question_id=q.question_id AND r.actor=q.recipient)
                                      AS reply_ids
                           FROM tool_execution.staff_questions q
                           WHERE q.tenant_id=%s AND q.channel=%s AND q.recipient=%s AND NOT {}
                             AND q.required_compartments <@ %s::text[]
                           ORDER BY q.sent_at DESC, q.question_id""").format(_CLOSED),
                (self.tenant, self.channel, actor, sorted(principal.compartments)),
            )
            threads = []
            for row in cur.fetchall():
                reply_ids = tuple(row.pop("reply_ids"))
                threads.append((StaffQuestion.model_validate(row), reply_ids))
            return tuple(threads)

    def reply(
        self, principal: PrincipalContext, question_id: str, message_id: str, text: str
    ) -> StaffReply:
        actor = self.actor(principal)
        message = ReplyCommand(message_id=message_id, text=text)
        with self._db(principal) as cur:
            self._question_lock(cur, question_id)
            if self._question(cur, question_id, principal).recipient != actor:
                raise PermissionError("Only the addressed employee can reply.")
            # Serialize a new reply against cancellation of the Work that sent this question.
            cur.execute(
                sql.SQL("""SELECT w.frame_json::jsonb->>'status' AS status FROM
                           tool_execution.staff_questions q CROSS JOIN LATERAL (
                               SELECT w.frame_json {} FOR SHARE OF w
                           ) w WHERE q.tenant_id=%s AND q.channel=%s AND q.question_id=%s
                             AND q.recipient=%s""").format(_ISSUED_WORK),
                (self.tenant, self.channel, question_id, actor),
            )
            closed = any(row["status"] == "cancelled" for row in cur.fetchall())
            cur.execute(
                "SELECT settled_at FROM tool_execution.staff_questions "
                "WHERE tenant_id=%s AND channel=%s AND question_id=%s",
                (self.tenant, self.channel, question_id),
            )
            closed = closed or cast(dict[str, Any], cur.fetchone())["settled_at"] is not None
            if not closed:
                cur.execute(
                    sql.SQL("""INSERT INTO tool_execution.staff_question_replies
                           (tenant_id, channel, question_id, actor, message_id, text, received_at)
                       VALUES (%s,%s,%s,%s,%s,%s,{}) ON CONFLICT DO NOTHING""").format(
                        self._timestamp()
                    ),
                    (self.tenant, self.channel, question_id, actor, message_id, message.text),
                )
            cur.execute(
                """SELECT question_id, message_id, text, received_at, channel
                   FROM tool_execution.staff_question_replies
                   WHERE tenant_id=%s AND channel=%s AND actor=%s AND message_id=%s""",
                (self.tenant, self.channel, actor, message_id),
            )
            row = cur.fetchone()
            if row is None:
                raise StaffQuestionClosed("This question closed when its assignment ended.")
            if row.pop("question_id") != question_id or row["text"] != text:
                raise ValueError(
                    "This message was already received with different content or correlation."
                )
            return StaffReply.model_validate(row)

    def read(self, principal: PrincipalContext, question_id: str) -> StaffQuestion:
        return self._read(principal, question_id, view=False)

    def view(self, principal: PrincipalContext, question_id: str) -> StaffQuestionView:
        return cast(StaffQuestionView, self._read(principal, question_id, view=True))

    def _read(self, principal: PrincipalContext, question_id: str, *, view: bool) -> StaffQuestion:
        actor = self.actor(principal)
        with self._db(principal) as cur:
            question = self._question(cur, question_id, principal, view=view)
            if actor not in {question.owner_id, question.recipient}:
                raise PermissionError("This question is unavailable.")
            cur.execute(
                """SELECT message_id, text, received_at, channel
                   FROM tool_execution.staff_question_replies
                   WHERE tenant_id=%s AND channel=%s AND question_id=%s ORDER BY ordinal""",
                (self.tenant, self.channel, question_id),
            )
            return type(question)(
                **{**question.model_dump(exclude={"replies"}), "replies": tuple(cur.fetchall())}
            )
