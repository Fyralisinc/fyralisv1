from fyralis.providers import CodexCliConfig, CodexCliProvider
from tests.support.semantic_loop_learning_maintenance_review import fixture


def test_index_only_observation_requests_full_material_without_spending_repair():
    request, output = fixture()
    delivered = set()
    accepted = []

    def submit(value):
        accepted.append(value)
        return {"status": "accepted"}

    provider = CodexCliProvider(CodexCliConfig())
    _, send, result = provider._learning_question_tools(
        request, lambda _: {}, submit, lambda: request, read_entry_version_ids=delivered
    )
    envelope = {
        "result": output.model_dump(
            mode="json",
            exclude={
                "grounding_trajectory_ids",
                "falsification_trajectory_ids",
                "counterexample_trajectory_ids",
            },
        )
    }
    for _ in range(4):
        needs = send(envelope)
        assert needs["status"] == "needs_material"
        assert needs["entry_version_ids"] == ["observed-v2"]
        assert not accepted
    delivered.add("observed-v2")
    assert send(envelope)["status"] == "accepted"
    assert result() == output and len(accepted) == 1


def test_already_delivered_frontier_answer_needs_no_duplicate_read():
    request, output = fixture()
    provider = CodexCliProvider(CodexCliConfig())
    _, send, _ = provider._learning_question_tools(
        request,
        lambda _: {},
        lambda _: {"status": "accepted"},
        lambda: request,
        read_entry_version_ids={"observed-v2"},
    )
    assert (
        send(
            {
                "result": output.model_dump(
                    mode="json",
                    exclude={
                        "grounding_trajectory_ids",
                        "falsification_trajectory_ids",
                        "counterexample_trajectory_ids",
                    },
                )
            }
        )["status"]
        == "accepted"
    )


def test_trusted_novelty_preflight_allows_continuation_without_acknowledgement():
    request, output = fixture()
    receipts = iter([{"status": "needs_inquiry_review"}, {"status": "accepted"}])
    provider = CodexCliProvider(CodexCliConfig())
    _, send, accepted = provider._learning_question_tools(
        request, lambda _: {}, lambda _: next(receipts), lambda: request
    )
    envelope = {
        "result": output.model_dump(
            mode="json",
            exclude={
                "grounding_trajectory_ids",
                "falsification_trajectory_ids",
                "counterexample_trajectory_ids",
            },
        )
    }
    assert send(envelope)["status"] == "needs_inquiry_review"
    assert accepted() is None
    assert send(envelope)["status"] == "accepted"
