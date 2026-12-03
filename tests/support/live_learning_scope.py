"""Qualification-only bound for one saved native question; no alternate recovery writer."""

from fyralis.semantic_loop import LearningRunIndeterminate


def run_single_saved_question(
    backend,
    request,
    select,
    prepare,
    *,
    target_seed_id,
    pass_status,
    evidence=None,
    **options,
):
    original = tuple(options.get("resume_seed_ids") or ())
    if original.count(target_seed_id) != 1:
        raise ValueError("Choose exactly one target from the original saved pending questions")
    retained = {}
    if evidence is not None:
        evidence.update(
            original_resume_seed_ids=list(original),
            allowed_seed_id=target_seed_id,
            operator_checkpointed=False,
        )

    def scoped_prepare(seed_id):
        if seed_id != target_seed_id:
            raise ValueError("This qualification authorizes only the exact saved question")
        question = prepare(seed_id)
        retained[seed_id] = question
        return question

    # A raised backend error propagates. Never manufacture an operator checkpoint
    # from a finally block after an ambiguous provider/publication effect.
    result = backend.run_learning_pass_with_tools(
        request,
        select,
        scoped_prepare,
        **{**options, "resume_seed_ids": (target_seed_id,)},
    )
    status = pass_status()
    if status == "budget_paused":
        if evidence is not None:
            evidence["native_checkpoint_already_present"] = True
        return result
    question = retained.get(target_seed_id)
    if question is None or question.outcome() is None:
        raise LearningRunIndeterminate("Saved target ended without an acknowledged outcome")
    if status == "inflight":
        if question.checkpoint_budget is None:
            raise LearningRunIndeterminate("Saved target has no native checkpoint owner")
        receipt = question.checkpoint_budget(
            {
                "tool": "operator_single_question_boundary",
                "arguments": {
                    "completed_target_seed_id": target_seed_id,
                    "held_seed_ids": [seed for seed in original if seed != target_seed_id],
                },
            }
        )
        if receipt.get("status") != "budget_paused":
            raise LearningRunIndeterminate("Native single-question boundary was not acknowledged")
        if evidence is not None:
            evidence["operator_checkpointed"] = True
            evidence["checkpoint_receipt"] = receipt
    return result
