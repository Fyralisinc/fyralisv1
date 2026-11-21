"""Apply selected restrictive managed Telegram facts through existing authorization heads."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from contextlib import nullcontext
from typing import Any, Literal

from psycopg import Connection

from fyralis.app.authorization import (
    AuthorizationCoordinator,
    ItemLifecycleAuthorizationV1,
    ScopeAuthorizationV1,
)
from fyralis.app.managed_native_chat_authority import current_managed_chat_authority_v2
from fyralis.connectors.telegram.managed import (
    TelegramManagedControlV2,
    telegram_managed_source_item_key_v2,
)
from fyralis.ingestion import TrustedNativeChatAuthorityV1


class TelegramManagedLifecycleControlHandlerV2:
    """Persist restrictions before ACK; positive observations never create or restore grants."""

    def __init__(
        self,
        connect: Callable[[], Connection[Any]],
        load_authority: Callable[[], TrustedNativeChatAuthorityV1 | None],
        *,
        journal_connect: Callable[[], Connection[Any]] | None = None,
        retire_control: Callable[[bytes], bool] | None = None,
    ) -> None:
        self._connect, self._load = connect, load_authority
        self._journal_connect = connect if journal_connect is None else journal_connect
        self._retire_control = retire_control

    def __call__(self, payload: bytes) -> None:
        control = TelegramManagedControlV2.model_validate_json(payload, strict=True)
        authority = current_managed_chat_authority_v2(self._connect, self._load)
        if authority is None:
            raise PermissionError("Telegram control requires current reviewed native authority")
        installation = authority.installation
        asserted = control.authority_assertion
        if (
            installation.source_type == "telegram"
            and asserted.installation_generation < installation.installation_generation
            and asserted.model_dump(exclude={"installation_generation"})
            == installation.model_dump(exclude={"active", "installation_generation"})
            and control.raw_lineage.raw_topic == "fyralis.v1.raw.telegram"
            and control.raw_lineage.ingress_kind == "telegram_process"
        ):
            # Only an exact previously accepted control is a proven terminal replay.
            # Unknown retired frames still require original-object reconstruction.
            with self._journal_connect() as c:
                known = c.execute(
                    "SELECT 1 FROM ingestion.pipeline_delivery_receipts WHERE stage='control' "
                    "AND schema_version=%s AND outcome='CONTROL_COMPLETE' AND payload_digest=%s "
                    "LIMIT 1",
                    (control.schema_version, hashlib.sha256(payload).hexdigest()),
                ).fetchone()
            if known is not None:
                if current_managed_chat_authority_v2(self._connect, self._load) != authority:
                    raise PermissionError("Telegram successor changed during control retirement")
                return
            if self._retire_control is not None and self._retire_control(payload) is True:
                if current_managed_chat_authority_v2(self._connect, self._load) != authority:
                    raise PermissionError(
                        "Telegram successor changed during original-control retirement"
                    )
                return
        if (
            installation.source_type != "telegram"
            or control.authority_assertion.model_dump()
            != installation.model_dump(exclude={"active"})
            or control.authority_digest != authority.authority_digest
            or control.raw_lineage.raw_topic != "fyralis.v1.raw.telegram"
            or control.raw_lineage.ingress_kind != "telegram_process"
        ):
            raise PermissionError("Telegram managed control authority is stale")
        selected = {
            tuple(json.loads(item.reference_value))
            for item in authority.accepted_references
            if item.reference_namespace == "telegram.dialog.identity.v2"
        }
        if any((item.account_user_id, item.chat_id) not in selected for item in control.mutations):
            raise PermissionError(
                "Telegram managed control is outside selected account/dialog scope"
            )
        captured = control.captured_at
        # A restrictive fact wins over an exact semantic snapshot in the same captured batch.
        version = int(captured.timestamp()) * 1_000_000 + captured.microsecond + 2
        common: dict[str, Any] = dict(
            tenant_id=installation.tenant_id, source_instance_id=installation.source_instance_id
        )
        with self._connect() as c, c.transaction():
            if current_managed_chat_authority_v2(self._connect, self._load) != authority:
                raise PermissionError("Telegram managed control changed before restriction")
            writer = AuthorizationCoordinator(lambda: nullcontext(c))

            def revoke(kind: Literal["primary", "item"], namespace: str, reference: str) -> None:
                previous = c.execute(
                    "SELECT authority_version FROM ingestion.scope_authorization_heads "
                    "WHERE tenant_id=%s AND source_instance_id=%s AND scope_kind=%s "
                    "AND reference_namespace=%s AND reference_value=%s",
                    (
                        installation.tenant_id,
                        installation.source_instance_id,
                        kind,
                        namespace,
                        reference,
                    ),
                ).fetchone()
                if previous is not None and previous[0] > version:
                    return
                writer.record_scope_access(
                    ScopeAuthorizationV1(
                        **common,
                        scope_kind=kind,
                        reference_namespace=namespace,
                        reference_value=reference,
                        authority_version=version,
                        access_state="revoked",
                        required_compartments=frozenset(),
                        installation_generation=installation.installation_generation,
                    )
                )

            for mutation in control.mutations:
                kind, dimension, state = (
                    mutation.resource_kind.value,
                    mutation.dimension.value,
                    mutation.lifecycle_state,
                )
                restrictive = (
                    (kind == "message" and dimension == "existence" and state == "deleted")
                    or (kind == "dialog" and (state == "revoked" or dimension == "migration"))
                    or (kind == "topic" and state in {"closed", "deleted"})
                )
                if not restrictive:
                    continue
                if mutation.basis != "exact_update":
                    raise PermissionError(
                        "Telegram restrictions require exact custodied update facts"
                    )
                if kind == "message":
                    key = telegram_managed_source_item_key_v2(
                        mutation.account_user_id, mutation.chat_id, mutation.resource_id
                    )
                    previous = c.execute(
                        "SELECT authority_version FROM ingestion.item_lifecycle_heads WHERE "
                        "tenant_id=%s AND source_instance_id=%s AND source_item_key=%s",
                        (installation.tenant_id, installation.source_instance_id, key),
                    ).fetchone()
                    if previous is None or previous[0] <= version:
                        writer.record_item_lifecycle(
                            ItemLifecycleAuthorizationV1(
                                **common,
                                source_item_key=key,
                                authority_version=version,
                                lifecycle_state="deleted",
                            )
                        )
                elif kind == "dialog":
                    revoke(
                        "primary",
                        "telegram.dialog.identity.v2",
                        json.dumps(
                            [mutation.account_user_id, mutation.chat_id], separators=(",", ":")
                        ),
                    )
                else:
                    topic = json.dumps(
                        [mutation.account_user_id, mutation.chat_id, mutation.resource_id],
                        separators=(",", ":"),
                    )
                    rows = c.execute(
                        "SELECT item.source_item_key FROM evidence.items item "
                        "JOIN evidence.source_items source ON source.tenant_id=item.tenant_id "
                        "AND source.source_instance_id=item.source_instance_id "
                        "AND source.source_item_key=item.source_item_key "
                        "AND source.current_head_evidence_id=item.evidence_id "
                        "WHERE item.tenant_id=%s AND item.source_instance_id=%s "
                        "AND item.attributes @> %s::jsonb",
                        (
                            installation.tenant_id,
                            installation.source_instance_id,
                            json.dumps(
                                [
                                    [
                                        "telegram_topic_reference_namespace",
                                        "telegram.topic.identity.v2",
                                    ],
                                    ["telegram_topic_reference_value", topic],
                                ]
                            ),
                        ),
                    ).fetchall()
                    for row in rows:
                        revoke("item", "source.item.key", row[0])
            if current_managed_chat_authority_v2(self._connect, self._load) != authority:
                raise PermissionError("Telegram managed control changed during restriction")


__all__ = ["TelegramManagedLifecycleControlHandlerV2"]
