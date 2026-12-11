"""Persist the exact plan put before the operator for a staff case subscription."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta
from hashlib import sha256
from typing import TYPE_CHECKING, Any, cast

from psycopg import Connection
from psycopg.types.json import Jsonb
from pydantic import AwareDatetime, JsonValue

from fyralis.execution import CapabilityBindingRef
from fyralis.foundation import Contract, PrincipalContext
from fyralis.tools import canonical_json

if TYPE_CHECKING:
    from fyralis.app.staff_cases import StaffCaseService


class ActivationReview(Contract):
    owner: PrincipalContext
    expires_at: AwareDatetime
    method: CapabilityBindingRef
    plan: dict[str, JsonValue]


class ReviewPending(ValueError):
    """A reserved model call may have started before its result could be recorded."""


class ActivationReviews:
    def __init__(
        self, connect: Callable[[], Connection[Any]], clock: Callable[[], datetime]
    ) -> None:
        self.connect = connect
        self.clock = clock

    @staticmethod
    def _digest(data: object) -> str:
        return sha256(canonical_json(data).encode()).hexdigest()

    @staticmethod
    def _scope(
        conn: Connection[Any], principal: PrincipalContext, token: str
    ) -> tuple[str, str, str]:
        tenant = str(principal.tenant_id)
        actor = str(principal.principal_id)
        conn.execute(
            "SELECT set_config('fyralis.tenant_id', %s, true), "
            "set_config('fyralis.principal_id', %s, true)",
            (tenant, actor),
        )
        return tenant, actor, token

    def preview(
        self,
        principal: PrincipalContext,
        request_id: str,
        authoring_id: str,
        instruction: str,
        plan: Callable[[], tuple[CapabilityBindingRef, dict[str, JsonValue]]],
    ) -> tuple[str, ActivationReview]:
        """Reserve before interpretation. A lost response never repeats the same contact."""
        digest = self._digest([principal.model_dump(mode="json"), authoring_id, instruction])
        token = self._digest([str(principal.tenant_id), str(principal.principal_id), request_id])
        expiry = self.clock() + timedelta(minutes=20)
        with self.connect() as conn:
            scope = self._scope(conn, principal, token)
            reserved = (
                conn.execute(
                    """INSERT INTO tool_execution.staff_case_activation_reviews
                       (tenant_id, principal_id, token, instruction_digest, expires_at)
                   VALUES (%s, %s, %s, %s, %s) ON CONFLICT DO NOTHING""",
                    (*scope, digest, expiry),
                ).rowcount
                == 1
            )
        if not reserved:
            return token, self.read(principal, token, digest=digest)

        method, proposed = plan()
        review = ActivationReview(owner=principal, expires_at=expiry, method=method, plan=proposed)
        if expiry <= self.clock():
            raise PermissionError("The activation review expired. Request an updated preview.")
        with self.connect() as conn:
            scope = self._scope(conn, principal, token)
            changed = conn.execute(
                """UPDATE tool_execution.staff_case_activation_reviews SET review=%s
                   WHERE tenant_id=%s AND principal_id=%s AND token=%s
                     AND instruction_digest=%s AND review IS NULL""",
                (Jsonb(review.model_dump(mode="json")), *scope, digest),
            ).rowcount
            if changed != 1:
                raise ReviewPending("The activation preview changed. Request an updated preview.")
        return token, review

    def read(
        self,
        principal: PrincipalContext,
        token: str,
        *,
        digest: str | None = None,
    ) -> ActivationReview:
        with self.connect() as conn:
            scope = self._scope(conn, principal, token)
            row = conn.execute(
                """SELECT instruction_digest, expires_at, review
                   FROM tool_execution.staff_case_activation_reviews
                   WHERE tenant_id=%s AND principal_id=%s AND token=%s""",
                scope,
            ).fetchone()
        if row is None or row[1] <= self.clock():
            raise PermissionError("The activation review is unavailable or expired.")
        if digest is not None and digest != row[0]:
            raise ReviewPending("This request ID already identifies a different activation review.")
        if row[2] is None:
            raise ReviewPending(
                "This preview has no settled result. Open a fresh preview to try again."
            )
        review = ActivationReview.model_validate_json(canonical_json(row[2]))
        if review.owner != principal or review.expires_at != row[1]:
            raise PermissionError("The activation review no longer matches this session.")
        return review

    def confirm(
        self, principal: PrincipalContext, token: str, cases: StaffCaseService
    ) -> tuple[str, CapabilityBindingRef]:
        """Keep the reviewed token's durable canonical installation receipt."""
        from fyralis.app.staff_cases import StaffCaseSubscription

        review = self.read(principal, token)
        spec = StaffCaseSubscription.model_validate_json(canonical_json(review.plan))
        with self.connect() as conn:
            scope = self._scope(conn, principal, token)
            row = conn.execute(
                "SELECT activated_subscription_id,expires_at,review "
                "FROM tool_execution.staff_case_activation_reviews "
                "WHERE tenant_id=%s AND principal_id=%s AND token=%s FOR UPDATE",
                scope,
            ).fetchone()
            if row is None or row[2] != review.model_dump(mode="json"):
                raise PermissionError("The activation review changed. Request a fresh review.")

            def check_review() -> None:
                if cast(tuple[Any, ...], row)[1] <= self.clock():
                    raise PermissionError("The activation review is unavailable or expired.")

            sid, method = cases.activate_review(
                principal,
                token,
                spec,
                expected_method=review.method,
                subscription_id=row[0],
                check_review=check_review,
            )
            check_review()
            conn.execute(
                "UPDATE tool_execution.staff_case_activation_reviews SET activated_subscription_id=%s "
                "WHERE tenant_id=%s AND principal_id=%s AND token=%s",
                (sid, *scope),
            )
            return sid, method

    def acknowledgement(
        self, principal: PrincipalContext, token: str
    ) -> tuple[str, CapabilityBindingRef]:
        """Authorize a saved receipt without activating or changing an installation."""
        review = self.read(principal, token)
        with self.connect() as conn:
            scope = self._scope(conn, principal, token)
            row = conn.execute(
                "SELECT COALESCE(r.activated_subscription_id,legacy.subscription_id) "
                "FROM tool_execution.staff_case_activation_reviews r "
                "LEFT JOIN tool_execution.staff_case_subscriptions legacy "
                "ON legacy.tenant_id=r.tenant_id AND legacy.principal_id=r.principal_id "
                "AND legacy.subscription_id=r.token "
                "WHERE r.tenant_id=%s AND r.principal_id=%s AND r.token=%s",
                scope,
            ).fetchone()
        if row is None or row[0] is None:
            raise PermissionError("This activation has no saved installation receipt.")
        return row[0], review.method
