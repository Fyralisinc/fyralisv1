"""Durable external intents, CAS dispatch and conservative reconciliation."""

import json
from collections.abc import Callable
from dataclasses import replace
from typing import Any

from psycopg import Connection
from psycopg.rows import dict_row

from fyralis.foundation import Contract, PrincipalContext
from fyralis.tools.contracts import ToolGrant, ToolResource
from fyralis.tools.dispatch import ToolBinding, ToolContext, ToolRejected, canonical_json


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

    def _prepare(self, context: ToolContext, intent: str, authority: str) -> dict[str, Any]:
        if context.corrects_command_id is not None:
            previous = self._read(replace(context, command_id=context.corrects_command_id))
            if previous["status"] not in {"failed", "cancelled_before_dispatch"}:
                raise ActionConflict("Resolve the earlier effect before submitting a correction")
        with self._connect() as conn, conn.transaction():
            inserted = conn.execute(
                "INSERT INTO tool_execution.actions "
                "(tenant_id,principal_id,command_id,intent_json,authority_json,"
                "corrects_command_id,status) "
                "VALUES (%s,%s,%s,%s,%s,%s,'prepared') ON CONFLICT DO NOTHING RETURNING version",
                (*self._key(context), intent, authority, context.corrects_command_id),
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
    ) -> bool:
        legal = {
            "prepared": {"submitted", "cancelled_before_dispatch"},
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
                "version=version+1,updated_at=clock_timestamp() WHERE tenant_id=%s "
                "AND principal_id=%s AND command_id=%s AND version=%s AND status=%s "
                "RETURNING version",
                (
                    status,
                    output,
                    code,
                    acknowledgment,
                    dispatch_authority,
                    *self._key(context),
                    row["version"],
                    row["status"],
                ),
            ).fetchone()
            if changed is None:
                return False
            conn.execute(
                "INSERT INTO tool_execution.action_events "
                "(tenant_id,principal_id,command_id,version,status) VALUES (%s,%s,%s,%s,%s)",
                (*self._key(context), changed[0], status),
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
        row = self._prepare(context, intent, authority)
        if row["status"] == "confirmed":
            return binding.output_type.model_validate_json(row["output_json"])
        if row["status"] in {"failed", "cancelled_before_dispatch"}:
            raise ToolRejected(
                "action_not_dispatchable",
                "Inspect the saved action; correction requires a new linked command.",
            )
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
            output = binding.invoke(replace(context, acknowledge=acknowledge), arguments)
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
    ) -> Contract | None:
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
            return binding.output_type.model_validate_json(row["output_json"])
        if row["status"] not in {"submitted", "uncertain"} or binding.reconcile is None:
            return None
        output = binding.reconcile(
            replace(context, acknowledgment_json=row["acknowledgment_json"]), arguments
        )
        if output is None:
            return None
        checked = binding.output_type.model_validate_json(output.model_dump_json())
        if not self._transition(context, row, "confirmed", output=checked.model_dump_json()):
            raise ActionConflict("Reconciliation raced with another action update")
        return checked
