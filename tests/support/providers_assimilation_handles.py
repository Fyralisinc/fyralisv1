"""Model fixtures return the reference spelling delivered by the native adapter."""

from fyralis.providers.assimilation_handles import AssimilationHandles
from fyralis.providers.codex_cli import _native_joint_payload
from fyralis.semantic_loop import reconciliation_request


def model_reply(turn, result, feedback=None):
    refs = AssimilationHandles()
    refs.issue(_native_joint_payload(reconciliation_request(turn, identity_pending=True)))
    for field in ("new_state", "new_goals", "investigation_candidates"):
        refs.issue((feedback or {}).get(field, []))
    return refs.display(result)
