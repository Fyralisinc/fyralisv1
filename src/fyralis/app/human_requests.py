"Small interaction projection. Evidence and native Learning remain semantic authority."

from collections.abc import Callable
from datetime import timedelta
from typing import TYPE_CHECKING, Any, Literal

from psycopg import Connection

from fyralis.foundation import Clock, EvidenceId, ObjectId, PrincipalContext
from fyralis.semantic_loop import ScientificLearningFrontierRequest, ScientificLearningSeedRequest

if TYPE_CHECKING:
    from .capability_inquiries import CapabilityHumanAnswer, CapabilityIssuedQuestion

from psycopg.types.json import Jsonb
from pydantic import Field

from fyralis.foundation import Contract
from fyralis.semantic_loop import scientific_learning_digest as digest

# The reviewed workflow owns the need for its evidence. An unrelated Learning
# review can restate the next step while the same source is still missing.
_WORKFLOW_NEED = "((r.frontier #>> '{human_need,workflow_evidence_need_key}') IS NOT NULL)"

# Other inquiries still use the issued condition to retire obsolete contact.
_OBSOLETE = (
    """EXISTS (
    SELECT 1 FROM semantic_runs.investigations i
    WHERE i.tenant_id=r.tenant_id AND i.investigation_id=r.investigation_id
      AND (i.status!='open' OR (r.issued_action IS NULL AND NOT """
    + _WORKFLOW_NEED
    + """ AND EXISTS (
          SELECT 1 FROM semantic_runs.attempts a
          WHERE a.tenant_id=r.tenant_id AND a.semantic_run_id=r.question_id
            AND a.status='completed'
            AND a.response_json->'human_question'->>'condition' IS NOT NULL
            AND COALESCE(i.next_needed,i.resolution_need) IS DISTINCT FROM CASE
                WHEN a.response_json->>'request_assessment' IS NULL
                THEN a.response_json->'proposal'->>'resolution_test'
                ELSE a.response_json->'human_question'->>'condition'
            END
            AND NOT EXISTS (
                SELECT 1 FROM semantic_runs.attempts newer
                WHERE newer.tenant_id=a.tenant_id AND newer.semantic_run_id=a.semantic_run_id
                  AND newer.status='completed' AND newer.attempt_number>a.attempt_number
            )
      )))
)"""
)


class HumanInteraction(Contract):
    command_id: str = Field(min_length=1, max_length=200)
    expected_revision: int = Field(ge=1)
    action: Literal["snooze", "decline", "referral"]
    hours: int = Field(default=8, ge=1, le=168)
    referral: str | None = Field(default=None, max_length=2000)


class IssuedInquiryAction(Contract):
    operation: Literal["count", "inspect", "finance_review"]
    target_object_id: ObjectId
    expected_result: str = Field(min_length=1, max_length=2000)
    support_entry_version_ids: tuple[str, ...] = Field(min_length=1)


class HumanRequestStore:
    def __init__(
        self, connect: Callable[[], Connection[Any]], clock: Clock, *, daily_limit: int = 3
    ) -> None:
        if not 1 <= daily_limit <= 100:
            raise ValueError("Human daily contact limit must be between 1 and 100")
        self.connect, self.clock, self.daily_limit = connect, clock, daily_limit

    def issue(
        self,
        frontier: ScientificLearningFrontierRequest,
        seed: ScientificLearningSeedRequest,
        question: "CapabilityIssuedQuestion",
        *,
        covered_by_staff_work: bool = False,
    ) -> None:
        now = self.clock.now()
        tenant = str(frontier.tenant_id)
        person = str(question.human_question.recipient_object_id)
        with self.connect() as c, c.transaction():
            c.execute(
                "SELECT pg_advisory_xact_lock(hashtextextended(%s,0))",
                (f"human-issue:{tenant}:{person}",),
            )
            prior = c.execute(
                (
                    "SELECT 1 FROM semantic_runs.human_requests WHERE tenant_id=%s "
                    "AND question_id=%s"
                ),
                (tenant, question.question_id),
            ).fetchone()
            if prior:
                return
            question.human_question.require_value()
            # A settled inquiry or superseded evidence need must not occupy the slot.
            c.execute(
                "UPDATE semantic_runs.human_requests r SET state='superseded',revision=revision+1 "
                "WHERE r.tenant_id=%s "
                "AND r.recipient_object_id=%s AND r.state IN ('open','snoozed') "
                "AND " + _OBSOLETE,
                (tenant, person),
            )
            rows = c.execute(
                (
                    "SELECT state,question_text,created_at,revision FROM "
                    "semantic_runs.human_requests "
                    "WHERE tenant_id=%s AND recipient_object_id=%s AND "
                    "(investigation_id=%s OR "
                    "created_at>=%s)"
                ),
                (tenant, person, question.investigation_id, now - timedelta(days=1)),
            ).fetchall()
            # No repeated unanswered request; no verbatim repeat after an answer/decline.
            blocked = covered_by_staff_work or any(
                state in {"open", "snoozed"}
                or ((state != "superseded" or revision > 1) and text == question.question)
                for state, text, _, revision in rows
            )
            blocked = (
                blocked
                or sum(
                    created >= now - timedelta(days=1) and (state != "superseded" or revision > 1)
                    for state, _, created, revision in rows
                )
                >= self.daily_limit
            )
            c.execute(
                (
                    "INSERT INTO "
                    "semantic_runs.human_requests(tenant_id,question_id,investigation_id,learning_run_id,"
                    "recipient_object_id,frontier,seed_request,question_text,state,next_eligible_at,created_at,issued_action)"
                    " VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)"
                ),
                (
                    tenant,
                    question.question_id,
                    question.investigation_id,
                    str(frontier.learning_run_id),
                    person,
                    Jsonb(frontier.model_dump(mode="json")),
                    Jsonb(seed.model_dump(mode="json")),
                    question.question,
                    "superseded" if blocked else "open",
                    now,
                    now,
                    Jsonb(question.action.model_dump(mode="json")) if question.action else None,
                ),
            )

    def retire_unneeded(
        self, seed: ScientificLearningSeedRequest, investigation_id: str, review_seed_id: str
    ) -> None:
        """Hide obsolete contact only for the inquiry's current authorized review.

        A superseded row at revision 1 was never issued. Retiring an open row increments
        its revision, preserving that real contact in the existing daily/repetition limits.
        """
        with self.connect() as c, c.transaction():
            current = c.execute(
                "SELECT last_effect_run,status FROM semantic_runs.investigations WHERE "
                "tenant_id=%s AND investigation_id=%s FOR SHARE",
                (str(seed.tenant_id), investigation_id),
            ).fetchone()
            if current is None or current[0] != review_seed_id:
                return  # Replaying an older review must not withdraw newer contact.
            c.execute(
                "UPDATE semantic_runs.human_requests r SET state='superseded',revision=revision+1 "
                "WHERE tenant_id=%s AND investigation_id=%s AND state IN ('open','snoozed') "
                "AND seed_request->'principal'=%s AND (%s OR (r.issued_action IS NULL AND NOT "
                + _WORKFLOW_NEED
                + "))",
                (
                    str(seed.tenant_id),
                    investigation_id,
                    Jsonb(seed.principal.model_dump(mode="json")),
                    current[1] != "open",
                ),
            )

    def issued_action(
        self, tenant: str, question: str
    ) -> tuple[str, str, IssuedInquiryAction] | None:
        with self.connect() as c:
            row = c.execute(
                "SELECT investigation_id,question_text,issued_action::text FROM semantic_runs.human_requests "
                "WHERE tenant_id=%s AND question_id=%s AND issued_action IS NOT NULL",
                (tenant, question),
            ).fetchone()
        if row is None:
            return None
        return row[0], row[1], IssuedInquiryAction.model_validate_json(row[2])

    def action_reply_evidence(
        self,
        tenant: str,
        target: ObjectId,
        inquiries: tuple[str, ...],
    ) -> dict[str, tuple[EvidenceId, ...]]:
        if not inquiries:
            return {}
        with self.connect() as c:
            rows = c.execute(
                "SELECT r.investigation_id,e.evidence_id FROM semantic_runs.human_requests r "
                "JOIN semantic_runs.human_request_events e USING(tenant_id,question_id) "
                "WHERE r.tenant_id=%s AND r.investigation_id=ANY(%s) "
                "AND r.issued_action->>'target_object_id'=%s AND e.action='answer' "
                "ORDER BY e.created_at DESC,e.evidence_id DESC LIMIT 40",
                (tenant, list(inquiries), target),
            ).fetchall()
        grouped: dict[str, list[EvidenceId]] = {}
        for inquiry, evidence in rows:
            grouped.setdefault(inquiry, []).append(EvidenceId(evidence))
        return {inquiry: tuple(evidence) for inquiry, evidence in grouped.items()}

    def origin(self, tenant: str, run: str) -> Any:
        with self.connect() as c:
            return c.execute(
                (
                    "SELECT frontier,seed_request FROM semantic_runs.human_requests "
                    "WHERE "
                    "tenant_id=%s AND learning_run_id=%s LIMIT 1"
                ),
                (str(tenant), str(run)),
            ).fetchone()

    def list(self, tenant: str, person: str) -> list[str]:
        with self.connect() as c:
            return [
                r[0]
                for r in c.execute(
                    (
                        "SELECT question_id FROM semantic_runs.human_requests r WHERE "
                        "tenant_id=%s AND "
                        "recipient_object_id=%s AND state IN ('open','snoozed') AND "
                        "next_eligible_at<=%s AND NOT "
                        + _OBSOLETE
                        + " ORDER BY created_at,question_id LIMIT 50"
                    ),
                    (str(tenant), str(person), self.clock.now()),
                ).fetchall()
            ]

    def metadata(self, tenant: str, question: str) -> dict[str, Any]:
        with self.connect() as c:
            row = c.execute(
                (
                    "SELECT CASE WHEN state IN ('open','snoozed') AND "
                    + _OBSOLETE
                    + " THEN 'superseded' ELSE state END,revision,next_eligible_at FROM "
                    "semantic_runs.human_requests r WHERE tenant_id=%s AND question_id=%s"
                ),
                (str(tenant), question),
            ).fetchone()
        if row is None:
            raise PermissionError("Question unavailable")
        return {"state": row[0], "revision": row[1], "next_eligible_at": row[2].isoformat()}

    def reply(
        self,
        c: Connection[Any],
        principal: PrincipalContext,
        request: "CapabilityHumanAnswer",
        evidence_id: str,
    ) -> None:
        payload = request.model_dump(mode="json")
        c.execute(
            (
                "INSERT INTO "
                "semantic_runs.human_request_events(tenant_id,principal_id,command_id,question_id,payload_digest,action,payload,evidence_id,processing_state,created_at)"
                " VALUES(%s,%s,%s,%s,%s,'answer',%s,%s,'pending',%s) ON CONFLICT "
                "DO NOTHING"
            ),
            (
                str(principal.tenant_id),
                str(principal.principal_id),
                "answer:" + request.command_id,
                request.question_id,
                digest(payload),
                Jsonb(payload),
                str(evidence_id),
                self.clock.now(),
            ),
        )
        c.execute(
            (
                "UPDATE semantic_runs.human_requests SET "
                "state='answered',revision=revision+1"
                " WHERE tenant_id=%s AND question_id=%s AND state!='answered'"
            ),
            (str(principal.tenant_id), request.question_id),
        )

    def interact(
        self, principal: PrincipalContext, question: str, request: HumanInteraction
    ) -> Any:
        payload = {**request.model_dump(mode="json"), "question_id": question}
        key = (
            str(principal.tenant_id),
            str(principal.principal_id),
            "control:" + request.command_id,
        )
        with self.connect() as c, c.transaction():
            c.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", (":".join(key),))
            old = c.execute(
                (
                    "SELECT payload_digest,result FROM "
                    "semantic_runs.human_request_events WHERE "
                    "tenant_id=%s AND principal_id=%s AND command_id=%s"
                ),
                key,
            ).fetchone()
            if old:
                if old[0] != digest(payload):
                    raise ValueError("Interaction command payload changed")
                return old[1]
            row = c.execute(
                (
                    "SELECT CASE WHEN state IN ('open','snoozed') AND "
                    + _OBSOLETE
                    + " THEN 'superseded' ELSE state END,revision "
                    "FROM semantic_runs.human_requests r WHERE tenant_id=%s "
                    "AND question_id=%s FOR UPDATE"
                ),
                (key[0], question),
            ).fetchone()
            if row is None:
                raise PermissionError("Question unavailable")
            if row[1] != request.expected_revision:
                raise ValueError("Question changed; reload its current revision")
            if row[0] not in {"open", "snoozed"}:
                raise ValueError("Question is no longer open")
            state = "snoozed" if request.action == "snooze" else "declined"
            when = (
                self.clock.now() + timedelta(hours=request.hours)
                if state == "snoozed"
                else self.clock.now()
            )
            result = {"state": state, "revision": row[1] + 1, "next_eligible_at": when.isoformat()}
            c.execute(
                (
                    "UPDATE semantic_runs.human_requests SET "
                    "state=%s,revision=revision+1,next_eligible_at=%s WHERE "
                    "tenant_id=%s AND "
                    "question_id=%s"
                ),
                (state, when, key[0], question),
            )
            c.execute(
                (
                    "INSERT INTO "
                    "semantic_runs.human_request_events(tenant_id,principal_id,command_id,question_id,payload_digest,action,payload,result,created_at)"
                    " VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s)"
                ),
                (
                    *key,
                    question,
                    digest(payload),
                    request.action,
                    Jsonb(payload),
                    Jsonb(result),
                    self.clock.now(),
                ),
            )
            return result
