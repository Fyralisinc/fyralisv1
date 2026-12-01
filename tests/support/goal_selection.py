"""Original-source replay cases. Review expectations never enter a model request."""

import json
from datetime import UTC, datetime
from pathlib import Path

from fyralis.foundation import HandleKind, RunHandle
from fyralis.semantic_loop import RunCapability, SemanticToolName, SemanticTurnRequest
from fyralis.semantic_loop.goals import GoalContext, GoalHandle
from tests.support.providers_native_belief_search import native_turn

CORPUS = Path(__file__).parents[1] / "providers/fixtures/goal_selection_alpen.json"


def cases():
    return json.loads(CORPUS.read_text())["cases"]


def source_turn(case):
    """Isolated issued context with exact original text and optional existing Goal.

    This is a bounded source replay, not a whole-company Retrieval snapshot. The
    fixture company handle is the authorized fallback, not a fabricated binding.
    """
    corpus = json.loads(CORPUS.read_text())
    originals = {s["evidence_id"]: s for s in corpus["sources"]}
    base = native_turn()
    owner = base.object_state_target_handles[0]
    evidence = []
    source_handles = {
        s["source_instance_id"]: RunHandle(
            kind=HandleKind.SOURCE_INSTANCE, token=f"h_source_type_{i}"
        )
        for i, s in enumerate(originals.values(), 1)
    }
    for i, identifier in enumerate(case["evidence_ids"], 1):
        original = originals[identifier]
        record = base.context.visible_evidence[0].model_copy(
            update={
                "handle": RunHandle(kind=HandleKind.EVIDENCE, token=f"h_source_{i}"),
                "content": original["content"],
                "bound_object_handles": (),
                "signal_type": original["signal_type"],
                "source_item_key": original["source_item_key"],
                "source_handle": source_handles[original["source_instance_id"]],
                "source_locator": original["source_locator"],
                "recorded_at": datetime.fromisoformat(original["recorded_at"]),
                "revision_key": original["revision_key"],
                "predecessor_revision_key": original["predecessor_revision_key"],
                "source_created_at": datetime.fromisoformat(original["source_created_at"])
                if original["source_created_at"]
                else None,
                "source_updated_at": datetime.fromisoformat(original["source_updated_at"])
                if original["source_updated_at"]
                else None,
            }
        )
        evidence.append(record)
    handles = tuple(e.handle for e in evidence)
    goal = case["existing_goal"]
    turn = base.model_copy(
        update={
            "capabilities": frozenset({RunCapability.OBJECT_STATE, RunCapability.GOAL}),
            "allowed_tools": (
                SemanticToolName.UPDATE_OBJECT_STATE,
                SemanticToolName.UPDATE_GOAL,
                SemanticToolName.NO_CHANGE,
            ),
            "company_state_fallback_handle": owner,
            "context": base.context.model_copy(
                update={
                    "snapshot": base.context.snapshot.model_copy(
                        update={"frozen_at": datetime(2026, 10, 14, tzinfo=UTC)}
                    ),
                    "visible_evidence": tuple(evidence),
                    "source_context": tuple(
                        base.context.source_context[0].model_copy(
                            update={
                                "handle": handle,
                                "source_type": "isolated-source-replay",
                                "semantic_role": "Original source text in a mechanical fixture",
                                "authority_notes": "No company authority context in this fixture",
                                "freshness_notes": "Original capture and event dates retained",
                            }
                        )
                        for handle in dict.fromkeys(e.source_handle for e in evidence)
                    ),
                    "resolved_objects": (
                        base.context.resolved_objects[0].model_copy(
                            update={"canonical_name": "Alpen Labs", "kind": "organization"}
                        ),
                    ),
                    "trigger": base.context.trigger.model_copy(
                        update={"evidence_handle": handles[0], "evidence_handles": handles}
                    ),
                }
            ),
            "model_evidence_handles": handles,
            "object_dossiers": (),
            "goals": (
                GoalContext(
                    handle=GoalHandle(token="goal_existing_audit"),
                    owner=owner,
                    desired_state=goal["desired_state"],
                    standing=goal["standing"],
                    grounded_objects=(owner,),
                    basis_evidence=handles,
                    version=goal["version"],
                ),
            )
            if goal
            else (),
            "goal_catalog_complete": bool(goal),
            "remaining_search_rounds": 0,
        }
    )
    return SemanticTurnRequest.model_validate_json(
        json.dumps(
            {
                **turn.model_dump(mode="json"),
                "protocol_version": turn.protocol_version,
            }
        )
    )
