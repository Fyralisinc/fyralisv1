"""Render exact retained native wire bytes; never split or omit a mandatory review."""

import hashlib
import json
from typing import Any

from fyralis.app.whatsapp_gateway import WhatsAppGatewayReplyV1
from fyralis.app.whatsapp_workspace_outcomes import WhatsAppWorkOutcomeV1
from fyralis.gateway.contracts.channel import RenderPlan
from fyralis.gateway.contracts.shared import InstallationIdentity


def render_reply(
    reply: WhatsAppGatewayReplyV1 | WhatsAppWorkOutcomeV1, installation: InstallationIdentity
) -> RenderPlan:
    if (reply.tenant_id, reply.installation_id, reply.installation_generation) != (
        installation.tenant_id,
        installation.installation_id,
        installation.generation,
    ):
        raise PermissionError("Reply differs from the trusted WhatsApp installation")
    payload = reply.model_dump_json().encode()
    digest = hashlib.sha256(payload).hexdigest()
    return RenderPlan(
        installation,
        reply.reply_id,
        reply.chat_jid,
        payload,
        digest,
        reply.product_ask_request_id,
        (digest,),
    )


def render_workspace_decision(payload: dict[str, Any]) -> str | None:
    """One complete native review, without repeating frame/audit history."""
    from fyralis.app.whatsapp_questions import OVERSIZED_ANSWER_REPLY
    from fyralis.execution import WorkFrame, decision_review_basis
    from fyralis.tools import canonical_json

    if payload.get("operation") != "work.read":
        return None
    result = payload.get("result")
    if not isinstance(result, dict) or not isinstance(result.get("work"), dict):
        return None
    frame = WorkFrame.model_validate_json(json.dumps(result["work"]), strict=True)
    basis = decision_review_basis(frame)
    if basis is None or frame.wait is None or frame.wait.decision is None:
        return None
    prompt = frame.wait.decision
    command = {
        "work_id": frame.request.command_id,
        "expected_version": frame.version,
        "kind": "reply",
        "wait_key": frame.wait.key,
        "decision": {"choice": "approve", "basis_digest": prompt.basis_digest},
    }
    text = "\n".join(
        (
            "Native Work review",
            "Work: " + frame.request.command_id,
            "Revision: " + str(frame.version),
            "Status: " + frame.status,
            "Objective: " + frame.request.outcome,
            frame.wait.question,
            "Basis digest: " + prompt.basis_digest,
            "Expires: " + prompt.expires_at.isoformat(),
            "Complete native review basis:",
            canonical_json(basis),
            "To approve exactly this version and action, reply Confirm, or send:",
            "/workspace work.control " + canonical_json(command),
        )
    )
    return text if 0 < len(text) <= 8192 else OVERSIZED_ANSWER_REPLY
