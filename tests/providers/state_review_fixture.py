"""Scripted provider compatibility: exercise real review callbacks for declared test decisions.

The fixed acknowledgements are test intentions, never semantic quality evidence or runtime policy.
"""

from contextlib import contextmanager

from fyralis.providers import CodexCliProvider
from fyralis.providers.state_review_session import StateReviewSession


class ScriptedReviewProvider(CodexCliProvider):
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
        actual_session = tools["stage"].__self__
        preview = StateReviewSession(actual_session._request, ordinary=actual_session._ordinary)
        try:
            preview.finalize({"result": payload})
            return {"result": payload}
        except ValueError as error:
            if "unsettled" not in str(error):
                return {"result": payload}  # Intentionally corrupt wire reaches rejection.
        try:
            packet = tools["stage"](payload)
        except (ValueError, KeyError, TypeError):
            return {"result": payload}
        if not packet["settled"]:
            settled = tools["amend"](
                {
                    "digest": packet["draft_digest"],
                    "replacements": [],
                    "acknowledgements": [
                        {
                            "review_id": item["review_id"],
                            "reason": "The fixture declares these exact changes; other returned "
                            "answers intentionally remain unchanged.",
                        }
                        for item in packet["review_items"]
                    ],
                }
            )
            assert settled["settled"]
            return {"result": {"reviewed_draft": settled["draft_digest"]}}
    return {"result": payload}
