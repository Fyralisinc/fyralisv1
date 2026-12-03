"""Required reading precedes positive-effect eligibility without spending correction budget."""

from fyralis.foundation import ObjectId
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.learning_material import read_material
from fyralis.providers.learning_wire import decode_learning_effect, learning_effect_policy_issues
from tests.support.providers_learning_material import request_with_entries
from tests.support.semantic_loop_learning_assessment import assessment, case


def test_known_unread_observation_is_read_before_one_case_policy_reassessment():
    request = request_with_entries()
    entry = (
        request.trajectories[0]
        .entries[0]
        .model_copy(update={"statement": "First release waited two days for recorded review."})
    )
    current = request.model_copy(
        update={
            "trajectories": (request.trajectories[0].model_copy(update={"entries": (entry,)}),),
            "target_entry_version_id": None,
            "active_synthesized_entries": (),
            "working_explanation": "One known record requires a complete read before assessment.",
            "explanation_search_count": 0,
        }
    )
    scientific_assessment = assessment(
        [case(entry=entry.entry_version_id, quote=entry.statement)],
        owner_object_id=ObjectId("company"),
    )
    effect = {
        "decision": "learned_belief",
        "reason": "Propose an outcome comparison using this recorded release.",
        "assessment": scientific_assessment.model_dump(
            mode="json", exclude={"contribution_explanation", "claim_change"}
        ),
        "proposal": {
            "text": "The reviewed release waited longer for its outcome.",
            "dimension": "review outcome comparison",
            "capability": None,
        },
    }
    delivered = set()
    preflight_calls = []
    published = []

    def preflight(context, output):
        preflight_calls.append(output.decision)
        return learning_effect_policy_issues(context, output)

    def submit(output):
        published.append(output)
        return {"status": "accepted"}

    provider = CodexCliProvider(CodexCliConfig())
    _learning_controls = provider._learning_question_tools(
        current,
        lambda _: {},
        submit,
        lambda: current,
        read_entry_version_ids=delivered,
        decode_submission=lambda envelope: decode_learning_effect(envelope, current),
        preflight_result=preflight,
    )
    send = _learning_controls.submit
    accepted = _learning_controls.accepted
    for _ in range(4):
        needs = send({"result": effect})
        assert needs["status"] == "needs_material"
        assert needs["code"] == "observations_not_read"
        assert needs["entry_version_ids"] == [entry.entry_version_id]
        assert "remaining_corrections" not in needs
    assert not preflight_calls and not published and accepted() is None

    page = read_material(current, (entry.entry_version_id,))
    assert page.entries[0].statement == entry.statement
    delivered.update(item.entry_version_id for item in page.entries)
    current = current.model_copy(
        update={"working_explanation": "The complete record supports one local occurrence."}
    )
    rejected = send({"result": effect})
    assert rejected["code"] == "submission_format_invalid"
    assert rejected["remaining_corrections"] == 2
    assert "insufficient_assessed_grounding_cases" in str(rejected["issues"])
    assert preflight_calls == ["learned_belief"]
    assert not published and accepted() is None

    withdrawn = send(
        {
            "result": {
                "decision": "no_candidate",
                "reason": "Retain the qualified account; "
                "one occurrence does not support a pattern.",
            }
        }
    )
    assert withdrawn["status"] == "accepted"
    assert preflight_calls == ["learned_belief", "no_candidate"]
    assert len(published) == 1 and published[0].decision == "no_candidate"
    assert accepted() == published[0]
    assert current.working_explanation == "The complete record supports one local occurrence."
