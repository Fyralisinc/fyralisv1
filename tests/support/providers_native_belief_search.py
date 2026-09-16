"""Shared scenario builders; contains no test cases."""

from fyralis.foundation import HandleKind, RunHandle
from fyralis.semantic_loop import (
    INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
    RunCapability,
    SemanticToolName,
)
from tests.support.providers_codex_cli import _request


def native_turn():
    base = _request()
    # Native tool schemas use production h_* Object handles, unlike the older text fixture.
    object_handle = RunHandle(kind=HandleKind.OBJECT, token="h_object_1")
    evidence = base.context.visible_evidence[0].model_copy(
        update={
            "handle": RunHandle(kind=HandleKind.EVIDENCE, token="h_trigger"),
            "bound_object_handles": (object_handle,),
            "signal_type": "issue_tracker.issue.fields.description",
            "content": "Atlas approval is unclear; the governing record is missing here.",
        }
    )
    return base.model_copy(
        update={
            "protocol_version": INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
            "capabilities": frozenset({RunCapability.SEARCH, RunCapability.OBJECT_STATE}),
            "allowed_tools": (
                SemanticToolName.SEARCH_MEMORY,
                SemanticToolName.UPDATE_OBJECT_STATE,
                SemanticToolName.NO_CHANGE,
            ),
            "object_state_target_handles": (object_handle,),
            "context": base.context.model_copy(
                update={
                    "visible_evidence": (evidence,),
                    "resolved_objects": (
                        base.context.resolved_objects[0].model_copy(
                            update={"handle": object_handle}
                        ),
                    ),
                    "trigger": base.context.trigger.model_copy(
                        update={
                            "evidence_handle": evidence.handle,
                            "evidence_handles": (evidence.handle,),
                        }
                    ),
                }
            ),
            "model_evidence_handles": (evidence.handle,),
            "remaining_search_rounds": 1,
        }
    )
