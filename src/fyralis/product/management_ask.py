"""Teach and review a signed, source-grounded management brief in Ask."""

from __future__ import annotations

import asyncio
import hashlib
import json
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from typing import TYPE_CHECKING, Annotated, Any, Literal, Protocol

from psycopg import Connection, Cursor
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from pydantic import Field, TypeAdapter, ValidationError

from fyralis.app import (
    AnalyticsDomain,
    ManagementBriefing,
    ManagementBriefPolicy,
    management_brief_text,
)
from fyralis.foundation import Contract, ModelProviderError, PostgresSessionLocks, PrincipalContext
from fyralis.product.ask import ProductAskHttpApp

if TYPE_CHECKING:
    from fyralis.product.gateway_application import ASGIReceive, ASGISend


class _InterpretBrief(Protocol):
    def __call__(
        self, *, message: str, domains: tuple[AnalyticsDomain, ...]
    ) -> ManagementBriefPolicy: ...


class _Draft(Contract):
    action: Literal["draft"]
    review_id: Annotated[str, Field(pattern=r"^[0-9a-f]{32}$")]
    message: Annotated[str, Field(min_length=1, max_length=2000, pattern=r"\S")]


class _Publish(Contract):
    action: Literal["publish"]
    review_id: Annotated[str, Field(pattern=r"^[0-9a-f]{32}$")]


class _Investigate(Contract):
    action: Literal["investigate"]
    domain: AnalyticsDomain
    finding_id: Annotated[str, Field(min_length=1, max_length=160)]
    snapshot_revision: Annotated[int, Field(ge=1)]


_REQUEST: TypeAdapter[_Draft | _Publish | _Investigate] = TypeAdapter(
    Annotated[_Draft | _Publish | _Investigate, Field(discriminator="action")]
)


class _Conflict(ValueError):
    pass


class ManagementAsk:
    def __init__(
        self,
        connect: Callable[[], Connection[Any]],
        briefing: ManagementBriefing,
        interpret: _InterpretBrief | None,
        *,
        writable: bool,
    ) -> None:
        self.connect = connect
        self.briefing = briefing
        self.interpret = interpret
        self.writable = writable
        self.locks = PostgresSessionLocks(connect)

    @staticmethod
    def _actor(p: PrincipalContext) -> tuple[str, str]:
        return str(p.tenant_id), str(p.principal_id)

    @contextmanager
    def _db(self, p: PrincipalContext) -> Iterator[Cursor[dict[str, Any]]]:
        tenant, actor = self._actor(p)
        with self.connect() as conn, conn.transaction(), conn.cursor(row_factory=dict_row) as cur:
            cur.execute("SELECT set_config('fyralis.tenant_id', %s, true)", (tenant,))
            cur.execute("SELECT set_config('fyralis.principal_id', %s, true)", (actor,))
            yield cur

    def _current(
        self, cur: Cursor[dict[str, Any]], p: PrincipalContext
    ) -> tuple[int, ManagementBriefPolicy | None]:
        row = cur.execute(
            """SELECT policy,published_revision FROM tool_execution.management_brief_revisions
               WHERE tenant_id=%s AND principal_id=%s AND published_revision IS NOT NULL
               ORDER BY published_revision DESC LIMIT 1""",
            self._actor(p),
        ).fetchone()
        if row is None:
            return 0, None
        return row["published_revision"], ManagementBriefPolicy.model_validate_json(
            json.dumps(row["policy"])
        )

    def _domains(self, p: PrincipalContext) -> tuple[AnalyticsDomain, ...]:
        domains = self.briefing.available_domains(p)
        if not domains:
            raise PermissionError("Management briefing requires an authorized analytics workspace.")
        return domains

    def _policy(self, p: PrincipalContext) -> tuple[int, ManagementBriefPolicy]:
        domains = self._domains(p)
        with self._db(p) as cur:
            revision, policy = self._current(cur, p)
        if policy is None:
            policy = ManagementBriefPolicy(domains=domains, max_items=10, priority="severity")
        return revision, self.briefing.validate_policy(p, policy)

    def show(self, p: PrincipalContext) -> dict[str, Any]:
        revision, policy = self._policy(p)
        brief = self.briefing.show(p, policy)
        return {
            "revision": revision,
            "brief": brief.model_dump(mode="json"),
            "answer": management_brief_text(brief),
            "can_teach": self.writable and callable(self.interpret),
        }

    @staticmethod
    def _read_draft(
        cur: Cursor[dict[str, Any]], actor: tuple[str, str], review_id: str, *, lock: bool = False
    ) -> dict[str, Any] | None:
        return cur.execute(
            """SELECT request_digest,based_on,policy,published_revision
               FROM tool_execution.management_brief_revisions
               WHERE tenant_id=%s AND principal_id=%s AND review_id=%s"""
            + (" FOR UPDATE" if lock else ""),
            (*actor, review_id),
        ).fetchone()

    def draft(self, p: PrincipalContext, command: _Draft) -> dict[str, Any]:
        domains = self._domains(p)
        if not self.writable or not callable(self.interpret):
            raise PermissionError("Ask teaching is unavailable for this account.")
        actor = self._actor(p)
        request_digest = hashlib.sha256(command.message.encode()).hexdigest()
        lock_key = "management-brief-draft:" + json.dumps((*actor, command.review_id))
        with self.locks.try_lock(lock_key) as acquired:
            if not acquired:
                raise _Conflict("Ask is still drafting this briefing.")
            with self._db(p) as cur:
                row = self._read_draft(cur, actor, command.review_id)
                revision, _ = self._current(cur, p)
            if row is not None:
                if row["request_digest"] != request_digest:
                    raise _Conflict("That review already has a different instruction.")
                policy = ManagementBriefPolicy.model_validate_json(json.dumps(row["policy"]))
                self.briefing.validate_policy(p, policy)
                return {
                    "review_id": command.review_id,
                    "policy": policy.model_dump(mode="json"),
                    "based_on": row["based_on"],
                    "published": row["published_revision"] is not None,
                }
            policy = self.interpret(message=command.message, domains=domains)
            self.briefing.validate_policy(p, policy)
            with self._db(p) as cur:
                cur.execute(
                    """INSERT INTO tool_execution.management_brief_revisions
                       (tenant_id,principal_id,review_id,request_digest,based_on,policy)
                       VALUES (%s,%s,%s,%s,%s,%s)""",
                    (
                        *actor,
                        command.review_id,
                        request_digest,
                        revision,
                        Jsonb(policy.model_dump(mode="json")),
                    ),
                )
            return {
                "review_id": command.review_id,
                "policy": policy.model_dump(mode="json"),
                "based_on": revision,
                "published": False,
            }

    def publish(self, p: PrincipalContext, command: _Publish) -> dict[str, Any]:
        if not self.writable:
            raise PermissionError("Publishing a management briefing is unavailable.")
        actor = self._actor(p)
        with self._db(p) as cur:
            cur.execute(
                "SELECT pg_advisory_xact_lock(hashtextextended(%s,0))",
                ("management-brief-publish:" + json.dumps(actor),),
            )
            row = self._read_draft(cur, actor, command.review_id, lock=True)
            if row is None:
                raise LookupError("Open the authorized Ask draft before confirming.")
            self.briefing.validate_policy(
                p, ManagementBriefPolicy.model_validate_json(json.dumps(row["policy"]))
            )
            if row["published_revision"] is None:
                revision, _ = self._current(cur, p)
                if row["based_on"] != revision:
                    raise _Conflict("The approved briefing changed. Draft a new policy against it.")
                cur.execute(
                    """UPDATE tool_execution.management_brief_revisions SET published_revision=%s
                       WHERE tenant_id=%s AND principal_id=%s AND review_id=%s""",
                    (revision + 1, *actor, command.review_id),
                )
        return self.show(p)

    async def respond(
        self, p: PrincipalContext, scope: Mapping[str, Any], receive: ASGIReceive, send: ASGISend
    ) -> None:
        reply = ProductAskHttpApp._send
        try:
            if scope["method"] == "GET":
                result = await asyncio.to_thread(self.show, p)
            elif scope["method"] == "POST":
                body = await ProductAskHttpApp._body(receive)
                command = _REQUEST.validate_json(body or b"")
                if isinstance(command, _Draft):
                    result = await asyncio.to_thread(self.draft, p, command)
                elif isinstance(command, _Publish):
                    result = await asyncio.to_thread(self.publish, p, command)
                else:

                    def investigate() -> dict[str, Any]:
                        _, policy = self._policy(p)
                        return self.briefing.investigate(
                            p,
                            policy,
                            command.domain,
                            command.finding_id,
                            command.snapshot_revision,
                        ).model_dump(mode="json")

                    result = await asyncio.to_thread(investigate)
            else:
                await reply(send, 405, {"error": "method_not_allowed"})
                return
        except PermissionError:
            await reply(send, 403, {"error": "management_brief_access_denied"})
        except _Conflict as error:
            await reply(send, 409, {"error": "management_brief_changed", "detail": str(error)})
        except LookupError:
            await reply(send, 404, {"error": "management_brief_draft_not_found"})
        except ModelProviderError:
            await reply(send, 503, {"error": "management_brief_draft_unavailable"})
        except ValidationError:
            await reply(send, 422, {"error": "invalid_management_brief_request"})
        except ValueError as error:
            await reply(
                send,
                422,
                {"error": "management_brief_needs_correction", "detail": str(error)[:500]},
            )
        else:
            await reply(send, 200, result)
