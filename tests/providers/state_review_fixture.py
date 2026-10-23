"""Scripted provider compatibility: exercise real review callbacks for declared test decisions.

Scripted choices are test intentions, never semantic quality evidence or runtime policy.
"""

from contextlib import contextmanager

from fyralis.providers import CodexCliProvider
from fyralis.providers.state_review_session import StateReviewSession


class ScriptedReviewProvider(CodexCliProvider):
    # Scripted legacy identity proposals remain a control for the native wire change.
    supports_identity_selectors = False
    supports_atomic_joint_submission = False
    requires_core_goal_participation_review = False

    def review_core_goal_participation(self, inputs):
        # These older scripted adapters prove mechanical controls only.
        return {"complete": True, "reviewed_evidence": inputs["trigger_evidence"], "gaps": []}

    @contextmanager
    def _search_runner(self, *args, **kwargs):
        self.scripted_review_tools = kwargs.get("state_review_tools")
        with super()._search_runner(*args, **kwargs) as runner:
            yield runner


def reviewed_terminal(provider, payload, schema):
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
            if "requires staging" not in str(error):
                return {"result": payload}  # Intentionally corrupt wire reaches rejection.
        try:
            packet = tools["stage"](payload)
        except (ValueError, KeyError, TypeError):
            return {"result": payload}
        if "draft_digest" not in packet:
            raise AssertionError(packet)
        if packet["settled"]:
            return {"result": {"reviewed_draft": packet["draft_digest"]}}
        raise AssertionError(packet)
    return {"result": payload}
