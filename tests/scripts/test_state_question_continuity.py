"""Trajectory plumbing proof; scripted output does not establish semantic quality."""

from fyralis.semantic_loop import (
    NoChangeCall,
    SemanticTurnResponse,
    StateEntryAdd,
    StateEntryEpistemicForm,
    StateEntryKeep,
    UpdateObjectStateCall,
)
from scripts.run_state_question_continuity import load_scenario, run_trajectory


def test_trajectory_persists_predecessors_and_replay_is_call_free(
    connection_factory, tenant, tmp_path
):
    rows, scenario = load_scenario("central")

    class Model:
        calls = 0

        def deliberate(self, request):
            self.calls += 1
            assert request.repair_scope is None, request.repair_scope
            if self.calls == 1:
                anchor = next(
                    o for o in request.context.resolved_objects if o.canonical_name == "Anchor"
                )
                evidence = next(
                    e
                    for e in request.context.visible_evidence
                    if e.content == rows["N003"]["content"]
                )
                return SemanticTurnResponse(
                    calls=(
                        UpdateObjectStateCall(
                            object=anchor.handle,
                            add=(
                                StateEntryAdd(
                                    dimension="Who reviews Anchor storage changes?",
                                    statement=(
                                        "Attributed report: Evan Brooks reviews "
                                        "Anchor storage changes."
                                    ),
                                    epistemic_form=StateEntryEpistemicForm.ATTRIBUTED_REPORT,
                                    basis_evidence_handles=(evidence.handle,),
                                ),
                            ),
                        ),
                    )
                )
            # Exercise frozen review/entry projection, not staffing semantic correctness.
            assert any(s.entries for s in request.object_local_states)
            required = set(request.required_state_review_entry_handles)
            calls = tuple(
                UpdateObjectStateCall(
                    object=state.object_handle,
                    keep=tuple(
                        StateEntryKeep(
                            entry=e.entry, reason="Anchor review scope remains unchanged."
                        )
                        for e in state.entries
                        if e.entry in required
                    ),
                )
                for state in request.object_local_states
                if any(e.entry in required for e in state.entries)
            )
            return SemanticTurnResponse(
                calls=calls or (NoChangeCall(reason="No change in this plumbing test."),)
            )

    model = Model()
    outcomes = run_trajectory(
        connection_factory, model, rows, scenario, tenant=tenant, output=tmp_path
    )
    assert model.calls == 4
    assert len(outcomes) == 4
    ids = [o["state"][0]["entry_version_id"] for o in outcomes]
    assert len(set(ids)) == 1
    assert len(list(tmp_path.glob("replay-*.json"))) == 4
