"""Trusted native channel composition; registration never resolves roles from message text."""

import hashlib
import json
from typing import Any

from fyralis.foundation import PrincipalContext
from fyralis.gateway.contracts.shared import InstallationIdentity


def bind_whatsapp_application(
    application: Any,
    principal: PrincipalContext,
    *,
    installation_id: str,
    installation_generation: int,
    workspace_actions: Any = None,
    sender_reference: str,
) -> Any:
    from fyralis_whatsapp.adapter import WhatsAppApplicationBinding

    return WhatsAppApplicationBinding(
        application,
        principal,
        InstallationIdentity(str(principal.tenant_id), installation_id, installation_generation),
        workspace_actions=workspace_actions,
        sender_reference=sender_reference,
    )


def web_installation_identity(
    principal: PrincipalContext, actor_reference: str | None
) -> InstallationIdentity:
    """Stable host identity; mutable permission/session data supplies no identity."""
    framed = json.dumps(
        [
            "fyralis-web-host-v1",
            str(principal.tenant_id),
            str(principal.principal_id),
            actor_reference,
        ],
        ensure_ascii=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return InstallationIdentity(
        str(principal.tenant_id), "web:" + hashlib.sha256(framed).hexdigest(), 1
    )
