"""Two-way staff messaging on the isolated simulator. No external transport is installed."""

import hashlib
from contextlib import contextmanager
from typing import Annotated

from psycopg.rows import dict_row
from pydantic import AwareDatetime, Field

from fyralis.foundation import Contract, PrincipalContext
from fyralis.tools import canonical_json

Key = Annotated[str, Field(min_length=1, max_length=200, pattern=r"\S")]
Message = Annotated[str, Field(min_length=1, max_length=2000, pattern=r"\S")]


class StaffReply(Contract):
    message_id: Key
    text: Message
    received_at: AwareDatetime


class StaffQuestion(Contract):
    question_id: Key
    case_id: Key
    owner_id: Key
    recipient: Key
    question: Message
    sent_at: AwareDatetime
    replies: tuple[StaffReply, ...] = ()


class QuestionCommand(Contract):
    case_id: Key
    command_id: Key
    recipient: Key
    question: Message


class ReplyCommand(Contract):
    message_id: Key
    text: Message


class StaffQuestions:
    def __init__(self, connect, tenant: str, members: frozenset[str]):
        self.connect, self.tenant, self.members = connect, tenant, members

    def actor(self, principal: PrincipalContext) -> str:
        actor = str(principal.principal_id)
        if str(principal.tenant_id) != self.tenant or actor not in self.members:
            raise PermissionError("This employee is outside the simulated staff roster.")
        return actor

    def question_id(self, principal: PrincipalContext, command_id: Key) -> str:
        return hashlib.sha256(
            canonical_json([self.tenant, self.actor(principal), command_id]).encode()
        ).hexdigest()

    @contextmanager
    def _db(self, principal: PrincipalContext):
        with self.connect() as db, db.transaction(), db.cursor(row_factory=dict_row) as cur:
            cur.execute("SELECT set_config('fyralis.tenant_id', %s, true)", (self.tenant,))
            cur.execute(
                "SELECT set_config('fyralis.principal_id', %s, true)",
                (str(principal.principal_id),),
            )
            yield cur

    def send(self, principal, case_id, command_id, recipient, question):
        request = QuestionCommand(
            case_id=case_id, command_id=command_id, recipient=recipient, question=question
        )
        if request.recipient not in self.members:
            raise PermissionError("Choose an employee in the simulated staff roster.")
        qid = self.question_id(principal, request.command_id)
        with self._db(principal) as cur:
            cur.execute(
                """INSERT INTO tool_execution.staff_questions
                       (tenant_id, question_id, owner_id, recipient, case_id, question)
                   VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
                (self.tenant, qid, str(principal.principal_id), recipient, case_id, question),
            )
            row = self._question(cur, qid)
            if (row.case_id, row.recipient, row.question) != (case_id, recipient, question):
                raise ValueError("This send command already identifies a different question.")
            return row

    def _question(self, cur, qid):
        cur.execute(
            """SELECT question_id, owner_id, recipient, case_id, question, sent_at
               FROM tool_execution.staff_questions WHERE tenant_id=%s AND question_id=%s""",
            (self.tenant, qid),
        )
        row = cur.fetchone()
        if row is None:
            raise PermissionError("This question is unavailable.")
        return StaffQuestion.model_validate(row)

    def inbox(self, principal):
        actor = self.actor(principal)
        with self._db(principal) as cur:
            cur.execute(
                """SELECT question_id, owner_id, recipient, case_id, question, sent_at
                   FROM tool_execution.staff_questions WHERE tenant_id=%s AND recipient=%s
                   ORDER BY sent_at, question_id""",
                (self.tenant, actor),
            )
            return tuple(StaffQuestion.model_validate(row) for row in cur.fetchall())

    def reply(self, principal, question_id, message_id, text):
        actor = self.actor(principal)
        message = ReplyCommand(message_id=message_id, text=text)
        with self._db(principal) as cur:
            if self._question(cur, question_id).recipient != actor:
                raise PermissionError("Only the addressed employee can reply.")
            cur.execute(
                """INSERT INTO tool_execution.staff_question_replies
                       (tenant_id, question_id, actor, message_id, text)
                   VALUES (%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
                (self.tenant, question_id, actor, message.message_id, message.text),
            )
            cur.execute(
                """SELECT question_id, message_id, text, received_at
                   FROM tool_execution.staff_question_replies
                   WHERE tenant_id=%s AND actor=%s AND message_id=%s""",
                (self.tenant, actor, message_id),
            )
            row = cur.fetchone()
            if row.pop("question_id") != question_id or row["text"] != text:
                raise ValueError(
                    "This message was already received with different content or correlation."
                )
            return StaffReply.model_validate(row)

    def read(self, principal, question_id):
        actor = self.actor(principal)
        with self._db(principal) as cur:
            question = self._question(cur, question_id)
            if actor not in {question.owner_id, question.recipient}:
                raise PermissionError("This question is unavailable.")
            cur.execute(
                """SELECT message_id, text, received_at FROM tool_execution.staff_question_replies
                   WHERE tenant_id=%s AND question_id=%s ORDER BY ordinal""",
                (self.tenant, question_id),
            )
            return StaffQuestion(
                **question.model_dump(exclude={"replies"}), replies=tuple(cur.fetchall())
            )
