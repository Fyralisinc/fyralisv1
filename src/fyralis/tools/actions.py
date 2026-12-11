"""Durable external intents, CAS dispatch and conservative reconciliation."""

import hashlib
import json
from collections.abc import Callable
from dataclasses import replace
from typing import Any
from uuid import uuid4

from psycopg import Connection
from psycopg.rows import dict_row

from fyralis.foundation import Contract, PrincipalContext
from fyralis.tools.contracts import ToolGrant, ToolResource
from fyralis.tools.dispatch import ToolBinding, ToolContext, ToolRejected, canonical_json
from fyralis.tools.reconciliation import (
    ConfirmedReadback,
    NoEffectEvidence,
    NotPerformedReadback,
    Reconciliation,
    UnknownReadback,
)


class ActionConflict(ToolRejected):
    def __init__(self, message: str):
        super().__init__("action_conflict", message)


class ActionUncertain(RuntimeError):
    pass


class PostgresActionExecutor:
    """No automatic write retry. Submitted/uncertain effects require registered readback."""

    def __init__(self, connect: Callable[[], Connection[Any]]):
        self._connect = connect

    def correctable_commands(
        self, principal: PrincipalContext, commands: tuple[str, ...]
    ) -> tuple[str, ...]:
        """Project exact saved failed actions; argument rejections have no action row."""
        if not commands:
            return ()
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT command_id FROM tool_execution.actions WHERE tenant_id=%s "
                "AND principal_id=%s AND command_id=ANY(%s) "
                "AND status IN ('failed','cancelled_before_dispatch')",
                (str(principal.tenant_id), str(principal.principal_id), list(commands)),
            ).fetchall()
        available = {row[0] for row in rows}
        return tuple(command for command in commands if command in available)

    def dispatch_state(self, principal: PrincipalContext, command_id: str) -> str | None:
        """Read owned operational metadata when retiring a cancelled Work item."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT status FROM tool_execution.actions WHERE tenant_id=%s "
                "AND principal_id=%s AND command_id=%s",
                (str(principal.tenant_id), str(principal.principal_id), command_id),
            ).fetchone()
            return None if row is None else str(row[0])

    @staticmethod
    def _key(context: ToolContext) -> tuple[str, str, str]:
        return (
            str(context.principal.tenant_id),
            str(context.principal.principal_id),
            context.command_id,
        )

    def _read(self, context: ToolContext) -> dict[str, Any]:
        with self._connect() as conn, conn.cursor(row_factory=dict_row) as cur:
            row = cur.execute(
                "SELECT * FROM tool_execution.actions WHERE tenant_id=%s AND principal_id=%s "
                "AND command_id=%s",
                self._key(context),
            ).fetchone()
        if row is None:
            raise ActionConflict("Action does not exist under this principal")
        return dict(row)

    def _prepare(
        self, context: ToolContext, intent: str, authority: str, effect_key: str | None
    ) -> dict[str, Any]:
        if context.corrects_command_id is not None:
            previous = self._read(replace(context, command_id=context.corrects_command_id))
            if previous["status"] not in {"failed", "cancelled_before_dispatch"}:
                raise ActionConflict("Resolve the earlier effect before submitting a correction")
        with self._connect() as conn, conn.transaction():
            owns_effect = False
            if effect_key is not None:
                conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", (effect_key,))
                owns_effect = self._effect_owner(conn, context, effect_key) is None
            inserted = conn.execute(
                "INSERT INTO tool_execution.actions "
                "(tenant_id,principal_id,command_id,intent_json,authority_json,"
                "corrects_command_id,status,effect_token,effect_key,owns_effect) "
                "VALUES (%s,%s,%s,%s,%s,%s,'prepared',%s,%s,%s) "
                "ON CONFLICT (tenant_id,principal_id,command_id) DO NOTHING RETURNING version",
                (
                    *self._key(context),
                    intent,
                    authority,
                    context.corrects_command_id,
                    uuid4().hex,
                    effect_key,
                    owns_effect,
                ),
            ).fetchone()
            if inserted is not None:
                conn.execute(
                    "INSERT INTO tool_execution.action_events "
                    "(tenant_id,principal_id,command_id,version,status) "
                    "VALUES (%s,%s,%s,1,'prepared')",
                    self._key(context),
                )
        row = self._read(context)
        if row["intent_json"] != intent:
            raise ActionConflict("Command already identifies a different immutable action")
        return row

    @staticmethod
    def _effect_owner(conn: Connection[Any], context: ToolContext, effect_key: str) -> Any:
        with conn.cursor(row_factory=dict_row) as cur:
            return cur.execute(
                "SELECT status,intent_json,effect_token,acknowledgment_json "
                "FROM tool_execution.actions WHERE tenant_id=%s AND effect_key=%s "
                "AND owns_effect AND status NOT IN ('failed','cancelled_before_dispatch')",
                (str(context.principal.tenant_id), effect_key),
            ).fetchone()

    def _read_shared_effect(
        self, context: ToolContext, binding: ToolBinding, arguments: Contract, row: dict[str, Any]
    ) -> Reconciliation:
        context.check_dispatch()
        with self._connect() as conn, conn.transaction():
            conn.execute(
                "SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", (row["effect_key"],)
            )
            owner = self._effect_owner(conn, context, row["effect_key"])
            if owner is None:
                retired = conn.execute(
                    "SELECT updated_at FROM tool_execution.actions WHERE tenant_id=%s AND effect_key=%s "
                    "AND owns_effect AND status IN ('failed','cancelled_before_dispatch') "
                    "ORDER BY updated_at DESC LIMIT 1",
                    (str(context.principal.tenant_id), row["effect_key"]),
                ).fetchone()
                if retired is None:
                    return UnknownReadback()
                # This prepared follower never held dispatch authority for the effect. A new
                # owner cannot be admitted while the effect lock fences its terminal receipt.
                evidence = NoEffectEvidence(
                    intent_digest=hashlib.sha256(row["intent_json"].encode()).hexdigest(),
                    source_reference=f"fyralis:action:{context.command_id}:{row['version']}",
                    terminal_status="shared_owner_ended_before_effect",
                    completion_impossible=True,
                    observed_at=retired[0],
                )
                if not self._transition(
                    context,
                    row,
                    "failed",
                    code="effect_not_performed",
                    reconciliation=evidence,
                ):
                    raise ActionUncertain(
                        "Shared effect settlement raced with another action update"
                    )
                return NotPerformedReadback(evidence)
        if json.loads(owner["intent_json"])["arguments"] != arguments.model_dump(mode="json"):
            self._transition(context, row, "failed", code="shared_effect_intent_conflict")
            raise ActionConflict("This publication already has a different exact payload")
        if owner["status"] == "prepared" or binding.reconcile is None:
            return UnknownReadback()
        context.check_dispatch()
        result = binding.reconcile(
            replace(
                context,
                acknowledgment_json=owner["acknowledgment_json"],
                effect_token=owner["effect_token"],
                intent_digest=hashlib.sha256(owner["intent_json"].encode()).hexdigest(),
            ),
            arguments,
        )
        if not isinstance(result, ConfirmedReadback):
            return UnknownReadback()
        checked = binding.output_type.model_validate_json(result.output.model_dump_json())
        if len(checked.model_dump_json().encode()) > 1_048_576:
            raise ValueError("Oversized shared operation confirmation")
        context.check_dispatch()
        if not self._transition(context, row, "confirmed", output=checked.model_dump_json()):
            raise ActionUncertain("Shared effect confirmation raced with another action update")
        return ConfirmedReadback(checked)

    def _transition(
        self,
        context: ToolContext,
        row: dict[str, Any],
        status: str,
        *,
        output: str | None = None,
        code: str | None = None,
        acknowledgment: str | None = None,
        dispatch_authority: str | None = None,
        reconciliation: NoEffectEvidence | None = None,
    ) -> bool:
        legal = {
            "prepared": {"submitted", "cancelled_before_dispatch"}
            | ({"confirmed", "failed"} if row["effect_key"] and not row["owns_effect"] else set()),
            "submitted": {"submitted", "confirmed", "failed", "uncertain"},
            "uncertain": {"confirmed", "failed"},
        }
        if status not in legal.get(row["status"], set()):
            raise ActionConflict("Illegal external action transition")
        with self._connect() as conn, conn.transaction():
            changed = conn.execute(
                "UPDATE tool_execution.actions SET status=%s,output_json=%s,failure_code=%s,"
                "acknowledgment_json=COALESCE(%s,acknowledgment_json),"
                "dispatch_authority_json=COALESCE(%s,dispatch_authority_json),"
                "reconciliation_json=COALESCE(%s,reconciliation_json),"
                "version=version+1,updated_at=clock_timestamp() WHERE tenant_id=%s "
                "AND principal_id=%s AND command_id=%s AND version=%s AND status=%s "
                "RETURNING version",
                (
                    status,
                    output,
                    code,
                    acknowledgment,
                    dispatch_authority,
                    reconciliation.model_dump_json() if reconciliation else None,
                    *self._key(context),
                    row["version"],
                    row["status"],
                ),
            ).fetchone()
            if changed is None:
                return False
            conn.execute(
                "INSERT INTO tool_execution.action_events "
                "(tenant_id,principal_id,command_id,version,status,reconciliation_json) "
                "VALUES (%s,%s,%s,%s,%s,%s)",
                (
                    *self._key(context),
                    changed[0],
                    status,
                    reconciliation.model_dump_json() if reconciliation else None,
                ),
            )
        return True

    def execute(
        self,
        context: ToolContext,
        binding: ToolBinding,
        arguments: Contract,
        resources: tuple[ToolResource, ...],
        grant: ToolGrant,
    ) -> Contract:
        intent = canonical_json(
            {
                "tool": binding.ref.model_dump(mode="json"),
                "connection": context.connection.model_dump(mode="json"),
                "arguments": arguments.model_dump(mode="json"),
                "corrects_command_id": context.corrects_command_id,
            }
        )
        authority = canonical_json(
            {
                "grant": grant.model_dump(mode="json"),
                "resources": [r.model_dump(mode="json") for r in resources],
            }
        )
        effect_key = None
        if binding.effect_key is not None:
            effect_key = hashlib.sha256(
                canonical_json(
                    [
                        str(context.principal.tenant_id),
                        context.connection.connection_id,
                        context.connection.provider,
                        context.connection.actor_id,
                        binding.ref.model_dump(mode="json"),
                        binding.effect_key(arguments),
                    ]
                ).encode()
            ).hexdigest()
        row = self._prepare(context, intent, authority, effect_key)
        if row["status"] == "confirmed":
            return binding.output_type.model_validate_json(row["output_json"])
        if row["status"] in {"failed", "cancelled_before_dispatch"}:
            raise ToolRejected(
                "action_not_dispatchable",
                "Inspect the saved action; correction requires a new linked command.",
            )
        if row["effect_key"] is not None and not row["owns_effect"]:
            try:
                shared = self._read_shared_effect(context, binding, arguments, row)
            except ToolRejected:
                raise
            except Exception:
                raise ActionUncertain("Readback of the shared effect is unavailable") from None
            if isinstance(shared, ConfirmedReadback):
                return shared.output
            if isinstance(shared, NotPerformedReadback):
                raise ToolRejected(
                    "effect_not_performed",
                    "The earlier publisher stopped before the write. Use an explicit linked correction.",
                )
            raise ActionUncertain("A shared effect is awaiting verification")
        if row["status"] != "prepared" or not self._transition(
            context, row, "submitted", dispatch_authority=authority
        ):
            raise ActionUncertain("Reconcile the existing action; dispatch is not repeatable")
        row = self._read(context)

        def acknowledge(raw: str) -> None:
            nonlocal row
            if len(raw.encode()) > 16_384:
                raise ValueError("Oversized acknowledgment")
            payload = json.loads(raw)
            if not isinstance(payload, dict):
                raise ValueError("Acknowledgment must be an object")
            saved = canonical_json(payload)
            if row["acknowledgment_json"] == saved:
                return
            if row["acknowledgment_json"] is not None:
                raise ActionUncertain("Provider returned conflicting acknowledgment identities")
            if not self._transition(context, row, "submitted", acknowledgment=saved):
                raise ActionUncertain("Acknowledgment ownership changed")
            row = self._read(context)

        try:
            context.check_dispatch()
            output = binding.invoke(
                replace(context, acknowledge=acknowledge, effect_token=row["effect_token"]),
                arguments,
            )
            checked = binding.output_type.model_validate_json(output.model_dump_json())
            if len(checked.model_dump_json().encode()) > 1_048_576:
                raise ValueError("Oversized operation confirmation")
        except ToolRejected as error:
            if row["acknowledgment_json"] is not None:
                self._transition(context, row, "uncertain", code=error.feedback.code)
                raise ActionUncertain(
                    "Acknowledged effect needs authorized reconciliation"
                ) from None
            self._transition(context, row, "failed", code=error.feedback.code)
            raise
        except Exception:
            self._transition(context, row, "uncertain", code="unconfirmed_effect")
            raise ActionUncertain("External effect needs reconciliation") from None
        if not self._transition(context, row, "confirmed", output=checked.model_dump_json()):
            raise ActionUncertain("Effect returned after the action ownership changed")
        return checked

    def cancel_prepared(self, context: ToolContext) -> bool:
        row = self._read(context)
        return row["status"] == "prepared" and self._transition(
            context, row, "cancelled_before_dispatch"
        )

    def reconcile(
        self,
        context: ToolContext,
        binding: ToolBinding,
        arguments: Contract,
        resources: tuple[ToolResource, ...],
        grant: ToolGrant,
    ) -> Reconciliation:
        """Caller must reauthorize through dispatch; readback cannot invoke the write callback."""
        row = self._read(context)
        expected = canonical_json(
            {
                "tool": binding.ref.model_dump(mode="json"),
                "connection": context.connection.model_dump(mode="json"),
                "arguments": arguments.model_dump(mode="json"),
                "corrects_command_id": context.corrects_command_id,
            }
        )
        original = json.loads(row["intent_json"])
        current = json.loads(expected)
        original_connection = original.pop("connection")
        current_connection = current.pop("connection")
        identity = ("connection_id", "tenant_id", "provider", "actor_id")
        if original != current or any(
            original_connection[k] != current_connection[k] for k in identity
        ):
            raise ActionConflict(
                "Reconciliation must retain the original intent and provider account"
            )
        context.check_dispatch()
        if row["status"] == "confirmed":
            return ConfirmedReadback(binding.output_type.model_validate_json(row["output_json"]))
        digest = hashlib.sha256(row["intent_json"].encode()).hexdigest()
        if row["status"] == "failed":
            evidence = (
                NoEffectEvidence.model_validate_json(row["reconciliation_json"])
                if row.get("reconciliation_json")
                else NoEffectEvidence(
                    intent_digest=digest,
                    source_reference=f"fyralis:action:{context.command_id}:{row['version']}",
                    terminal_status="failed_before_effect",
                    completion_impossible=True,
                    observed_at=row["updated_at"],
                )
            )
            if evidence.intent_digest != digest:
                raise ActionConflict("No-effect evidence belongs to another immutable intent")
            return NotPerformedReadback(evidence)
        if row["status"] == "prepared" and row["effect_key"] is not None and not row["owns_effect"]:
            return self._read_shared_effect(context, binding, arguments, row)
        if row["status"] not in {"submitted", "uncertain"} or binding.reconcile is None:
            return UnknownReadback()
        result = binding.reconcile(
            replace(
                context,
                acknowledgment_json=row["acknowledgment_json"],
                intent_digest=digest,
                effect_token=row["effect_token"],
            ),
            arguments,
        )
        if isinstance(result, UnknownReadback):
            return result
        if isinstance(result, NotPerformedReadback):
            evidence = NoEffectEvidence.model_validate_json(result.evidence.model_dump_json())
            if evidence.intent_digest != digest:
                raise ActionConflict("No-effect evidence belongs to another immutable intent")
            context.check_dispatch()
            if not self._transition(
                context, row, "failed", code="effect_not_performed", reconciliation=evidence
            ):
                raise ActionConflict("Reconciliation raced with another action update")
            return NotPerformedReadback(evidence)
        if not isinstance(result, ConfirmedReadback):
            raise ActionConflict("Adapter must return a typed reconciliation outcome")
        checked = binding.output_type.model_validate_json(result.output.model_dump_json())
        if not self._transition(context, row, "confirmed", output=checked.model_dump_json()):
            raise ActionConflict("Reconciliation raced with another action update")
        return ConfirmedReadback(checked)
