"""Scripted provider compatibility: exercise mechanical State staging callbacks.

Scripted choices are test intentions, never semantic quality evidence or runtime policy.
"""

import json
from contextlib import contextmanager

from fyralis.providers import CodexCliProvider
from fyralis.providers.state_review_session import StateReviewSession


class ScriptedReviewProvider(CodexCliProvider):
    # Scripted legacy identity proposals remain a control for the native wire change.
    supports_identity_selectors = False
    supports_atomic_joint_submission = False

    @contextmanager
    def _search_runner(self, *args, **kwargs):
        self.scripted_review_tools = kwargs.get("state_review_tools")
        with super()._search_runner(*args, **kwargs) as runner:
            yield runner


def reviewed_terminal(provider, payload, schema, *, support_assessor=None):
    if support_assessor is not None:
        # Structured provider output crosses JSON before native staging. In-memory
        # fixture tuples are not JSON arrays under strict schema validation.
        payload = json.loads(json.dumps(payload))
    if "result" not in schema.get("properties", {}):
        return payload  # Narrow reference-repair protocols are not State finalization.
    tools = getattr(provider, "scripted_review_tools", None)
    if tools:
        # Provider-free preview avoids staging the genuine new-only shortcut. Fixture subclasses
        # can still add identity or inquiry fields before the single real terminal submission.
        actual_session = getattr(tools["stage"], "_review_session", None)
        if actual_session is None:
            actual_session = tools["stage"].__self__
        preview = StateReviewSession(actual_session._request, ordinary=actual_session._ordinary)
        try:
            preview.finalize({"result": payload})
            if actual_session._validator is None:
                return {"result": payload}
        except ValueError as error:
            if "requires staging" not in str(error) and not (
                support_assessor is not None and "source-support" in str(error)
            ):
                return {"result": payload}  # Intentionally corrupt wire reaches rejection.
        try:
            packet = tools["stage"](payload)
        except (ValueError, KeyError, TypeError):
            return {"result": payload}
        if packet.get("source_support_checks") and support_assessor is not None:
            packet = tools["amend"]({"support_checks": support_assessor(packet)})
        if "draft_digest" not in packet:
            raise AssertionError(packet)
        if packet["settled"]:
            return {"result": {"done": True}}
        raise AssertionError(packet)
    return {"result": payload}
