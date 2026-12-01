"""Useful personal links survive sparse company Goal records and explicit source correction."""

import pytest

from fyralis.semantic_loop.person_goals import PersonGoalSession


def session():
    packet = {
        "direct_person_goals": ["G1"],
        "person": {
            "name": "Founder",
            "handle": "P",
            "kind": "person",
            "object_id": "person-founder",
        },
        "goals": [
            {"handle": "G1", "standing": "declared", "status": "active"},
            {"handle": "G2", "standing": "inferred", "status": "active"},
        ],
        "sources": [
            {"handle": "E1", "text": "Founder requested the launch plan. Review is pending."}
        ],
    }
    return PersonGoalSession(
        packet,
        read_goal=lambda handle: {"goal": packet["goals"][0]},
        read_source=lambda handle, offset: {
            "handle": handle,
            "text": "Founder called the launch plan a P0 priority.",
        },
        search=lambda query: {},
        authorize=lambda: None,
    )


def card():
    quote = [{"source": "E1", "quote": "Founder requested the launch plan."}]
    return {
        "goal": "G1",
        "title": "Prepare the launch plan",
        "relationship": "You requested the plan.",
        "relationship_support": quote,
        "priority": "now",
        "priority_reason": "Resolve the pending plan review.",
        "priority_support": quote,
        "status": "unknown",
        "position": "The plan was requested; completion is not established.",
        "status_support": quote,
        "next_move": "Ask the plan owner for the review result.",
        "next_reason": "That result determines the remaining launch preparation.",
        "next_support": quote,
    }


def submission():
    return {
        "cards": [card()],
        "dispositions": [
            {"goals": ["G2"], "disposition": "unresolved", "reason": "Missing current evidence."}
        ],
        "coverage": "Two issued Goals, with current uncertainty retained.",
    }


def test_material_person_omission_receives_feedback_then_corrects_and_releases():
    core = session()
    wrong = submission()
    del wrong["cards"][0]["relationship_support"]
    assert not core.submit(wrong)["acknowledged"]
    assert core.submit(submission())["review_required"]
    with pytest.raises(ValueError, match="coverage must pass"):
        core.released_result()
    assert not core.check_coverage(
        {"complete": False, "missing_or_incorrect": ["Verify the stated P0 priority from E1."]}
    )["released"]
    core.source("E1", 100)
    corrected = submission()
    corrected["cards"][0]["priority_support"] = [
        {"source": "E1", "quote": "Founder called the launch plan a P0 priority."}
    ]
    assert core.submit(corrected)["acknowledged"]
    assert core.check_coverage({"complete": True, "missing_or_incorrect": []})["released"]
    result = core.released_result()
    assert result.cards[0].relationship == "You requested the plan."
    assert result.cards[0].next_move == "Ask the plan owner for the review result."


def test_view_reports_a_missing_core_link_without_creating_a_person_tag():
    core = session()
    core._packet["direct_person_goals"] = []
    rejected = core.submit(submission())
    assert not rejected["acknowledged"]
    assert "core assimilation" in rejected["error"]
    corrected = submission()
    corrected["cards"] = []
    corrected["dispositions"].append(
        {
            "goals": ["G1"],
            "disposition": "unresolved",
            "reason": "Core processing omitted meaningful involvement.",
        }
    )
    assert core.submit(corrected)["acknowledged"]
    assert core.check_coverage({"complete": True, "missing_or_incorrect": []})["released"]
    assert not core.released_result().cards


def test_initial_case_uses_exact_source_wording_without_changing_person_roles():
    core = session()
    value = submission()
    value["cards"][0]["relationship_support"][0]["quote"] = "founder requested the launch plan."
    assert core.submit(value)["acknowledged"]
    assert core.check_coverage({"complete": True, "missing_or_incorrect": []})["released"]
    assert core.released_result().cards[0].relationship_support[0].quote == (
        "Founder requested the launch plan."
    )


def test_catalog_omission_is_explicitly_corrected_without_classifying_absence_as_irrelevance():
    core = session()
    wrong = submission()
    wrong["dispositions"] = []
    receipt = core.submit(wrong)
    assert "G2" in receipt["error"]
    assert core.submit(submission())["acknowledged"]
    core.check_coverage({"complete": True, "missing_or_incorrect": []})
    assert core.released_result().dispositions[0].disposition == "unresolved"


@pytest.mark.parametrize("mistake", ["unknown", "duplicate", "missing", "mixed"])
def test_goal_accounting_identifies_unknown_duplicate_and_missing_before_quote_checks(mistake):
    core = session()
    wrong = submission()
    if mistake in {"unknown", "mixed"}:
        wrong["dispositions"].append(
            {"goals": ["G9"], "disposition": "unresolved", "reason": "Wrong reference."}
        )
    if mistake in {"duplicate", "mixed"}:
        wrong["dispositions"].append(
            {"goals": ["G1"], "disposition": "unresolved", "reason": "Repeated reference."}
        )
    if mistake in {"missing", "mixed"}:
        wrong["dispositions"] = [d for d in wrong["dispositions"] if d["goals"] != ["G2"]]
    wrong["cards"][0]["relationship_support"] = [{"source": "E1", "quote": "Not delivered."}]
    rejected = core.submit(wrong)
    assert not rejected["acknowledged"]
    for label, handle, condition in (
        ("unknown", "G9", "unknown"),
        ("duplicates", "G1", "duplicate"),
        ("missing", "G2", "missing"),
    ):
        expected = f'["{handle}"]' if mistake in {condition, "mixed"} else "[]"
        assert f'"{label}": {expected}' in rejected["error"]
    assert "quote" not in rejected["error"]
    assert core.submit(submission())["acknowledged"]
    assert core.check_coverage({"complete": True, "missing_or_incorrect": []})["released"]
    result = core.released_result()
    assert result.cards[0].goal == "G1"
    assert result.dispositions[0].goals == ("G2",)


@pytest.mark.parametrize("mistake", ["source", "quote"])
def test_person_source_reference_and_quote_feedback_correct_without_changing_siblings(mistake):
    core = session()
    wrong = submission()
    wrong["cards"][0]["relationship_support"] = [
        {
            "source": "unissued" if mistake == "source" else "E1",
            "quote": "Founder requested the launch plan."
            if mistake == "source"
            else "Not delivered.",
        }
    ]
    rejected = core.submit(wrong)
    assert not rejected["acknowledged"]
    assert f"/cards/0/relationship_support/0/{mistake}" in rejected["error"]
    assert core.submit(submission())["acknowledged"]
    assert core.check_coverage({"complete": True, "missing_or_incorrect": []})["released"]
    assert core.released_result().cards[0].relationship == card()["relationship"]
    assert core.released_result().dispositions[0].goals == ("G2",)


def test_source_access_revocation_prevents_release():
    core = session()
    core.submit(submission())
    core.check_coverage({"complete": True, "missing_or_incorrect": []})

    def denied():
        raise PermissionError("Source access was revoked")

    core._authorize = denied
    with pytest.raises(PermissionError, match="revoked"):
        core.released_result()


def test_source_allowance_reserves_native_submission_review_and_correction_within_96():
    core = session()
    for phase, quota in ((False, 60), (True, 18), (False, 8), (True, 4)):
        core.begin_phase(review=phase)
        for _ in range(quota):
            core.goal("G1")
        before = core._tools
        with pytest.raises(ValueError, match="Completion and correction"):
            core.goal("G1")
        assert core._tools == before
        if core._phase == 1:
            wrong = submission()
            wrong["dispositions"] = []
            assert not core.submit(wrong)["acknowledged"]
            assert core.submit(submission())["acknowledged"]
        elif core._phase == 2:
            assert not core.check_coverage(
                {"complete": False, "missing_or_incorrect": ["Inspect the next move."]}
            )["released"]
        elif core._phase == 3:
            assert core.submit(submission())["acknowledged"]
        else:
            assert core.check_coverage({"complete": True, "missing_or_incorrect": []})["released"]
    assert core.released_result().cards
    assert core._tools == 95


def test_person_excerpts_remain_exact_and_find_attribution_beyond_the_document_prefix():
    from fyralis.app.person_goal_material import person_excerpts

    body = "Unrelated discussion. " * 100 + "Founder: I requested the launch plan."
    excerpts = person_excerpts(body, "Founder")
    assert len(excerpts) == 1
    assert excerpts[0]["offset"] > 1200
    assert body[excerpts[0]["offset"] : excerpts[0]["next_offset"]] == excerpts[0]["text"]
    assert "Founder: I requested" in excerpts[0]["text"]
    assert not person_excerpts(body, "Another person")
