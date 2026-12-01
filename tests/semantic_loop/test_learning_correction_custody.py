"""Native issued-context custody preserves one frozen correction across contacts."""

from unittest.mock import patch

import pytest

from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.learning_wire import decode_learning_effect
from fyralis.semantic_loop import SemanticRunConflict
from fyralis.semantic_loop.learning_goals import learning_model_payload
from fyralis.semantic_loop.learning_reference_repair import LearningReferenceRepair
from fyralis.semantic_loop.scientific_learning import batch_learning_hypothesis_requests
from tests.semantic_loop.test_native_learning_pass import pass_runtime as pass_runtime
from tests.support.semantic_loop_native_learning_effect import native_effect
from tests.support.semantic_loop_native_learning_pass import PassModel


def test_native_reference_patch_survives_checkpoint_without_reset_or_semantic_resubmission(
    pass_runtime,
    connection_factory,
):
    loop, frontier, request, _ = pass_runtime()
    provider = CodexCliProvider(CodexCliConfig())

    class InterruptedCorrection(PassModel):
        def __init__(self):
            super().__init__()
            self.frozen = None
            self.ids = ()

        def run_learning_pass_with_tools(self, discovery, select, prepare, **options):
            self.sessions += 1
            self.ids = options.get("resume_seed_ids") or select(self.discover_learning(discovery))
            for index, seed_id in enumerate(self.ids):
                question = prepare(seed_id)
                tools = provider._learning_question_tools(
                    question.initial,
                    question.search,
                    question.submit,
                    question.current,
                    reject_result=question.reject,
                    save_correction=question.save_correction,
                    decode_submission=lambda envelope, question=question: decode_learning_effect(
                        envelope,
                        question.current(),
                    ),
                )
                if self.sessions == 1:
                    self.write = True
                    output = self.test_learning_hypothesis(question.current())
                    question.explain(output.reason)
                    assert tools.submit({"result": {}})["remaining_corrections"] == 2
                    wrong = output.model_copy(
                        update={
                            "assessment": output.assessment.model_copy(
                                update={"owner_object_id": "not-an-issued-owner"},
                            )
                        }
                    )
                    reply = tools.submit({"result": native_effect(wrong, question.current())})
                    assert reply["status"] == "rejected" and reply.get("remaining_repairs") == 1, (
                        reply
                    )
                    state = question.current().native_correction
                    assert state is not None and state.frozen_context_json
                    assert state.format_failures == 1
                    with pytest.raises(SemanticRunConflict, match="cannot reset"):
                        question.save_correction(state.model_copy(update={"format_failures": 0}))
                    with pytest.raises(SemanticRunConflict, match="frozen input"):
                        question.save_correction(
                            state.model_copy(update={"frozen_context_json": None})
                        )
                    with pytest.raises(ValueError, match="frozen explanation"):
                        question.explain("Replace the original meaning during a reference edit.")
                    with pytest.raises(SemanticRunConflict, match="frozen support"):
                        question.search(("Expand to new support",))
                    current = question.current()
                    assert "native_correction" not in learning_model_payload(
                        current.model_dump(mode="json")
                    )
                    assert batch_learning_hypothesis_requests((current,)).individual_requests() == (
                        current,
                    )
                    self.frozen = state.model_dump_json()
                    question.checkpoint_budget(
                        {
                            "tool": "submit_learning_result",
                            "arguments": {
                                "seed_id": seed_id,
                                "result": {"replacements": []},
                            },
                        }
                    )
                    return
                if index == 0:
                    state = question.current().native_correction
                    assert state.model_dump_json() == self.frozen
                    frozen = tools.reference_repair()
                    assert isinstance(frozen, LearningReferenceRepair)
                    assert tools.support_frozen() and tools.remaining_corrections() == 0
                    # The host retains all unchanged meaning. Only the exact invalid
                    # fields are supplied again, through the existing repair compiler.
                    reply = tools.submit(
                        {
                            "result": {
                                "replacements": [
                                    {"path": issue.path, "replacement": issue.issued_references[0]}
                                    for issue in frozen.issues
                                ]
                            }
                        }
                    )
                    assert reply["status"] == "accepted", (
                        reply.get("issues"),
                        reply.get("code"),
                        reply.get("reason"),
                    )
                else:
                    self.write = False
                    output = self.test_learning_hypothesis(question.current())
                    question.explain(output.reason)
                    assert (
                        tools.submit({"result": native_effect(output, question.current())})[
                            "status"
                        ]
                        == "accepted"
                    )

    model = InterruptedCorrection()
    loop._model = model
    first = loop.run_pass_with_tools(frontier, request)
    assert first.status == "budget_paused" and not first.outcomes
    with connection_factory() as connection:
        saved = connection.execute(
            "SELECT issued_context->'native_correction' FROM semantic_runs.learning_conversations "
            "WHERE seed_id=%s",
            (model.ids[0],),
        ).fetchone()[0]
    assert saved and saved["frozen_context_json"]
    # A new process/instance reconstructs correction state from the existing journal.
    from tests.semantic_loop.test_learning_publication_pending import restart

    fresh = restart(loop, model)
    done = fresh.run_pass_with_tools(frontier, request, resume_budget_paused=True)
    assert done.status == "completed" and len(done.outcomes) == 2 and model.sessions == 2
    with patch.object(
        model, "run_learning_pass_with_tools", side_effect=AssertionError("provider")
    ):
        replay = fresh.run_pass_with_tools(frontier, request)
    assert replay.replayed and replay.outcomes == done.outcomes
