"""Native effects compile to the existing canonical authority and admission boundary."""

import hashlib

import pytest
from jsonschema import Draft202012Validator

from fyralis.foundation import ObjectId
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.learning_handles import LearningHandles
from fyralis.providers.learning_wire import (
    decode_learning_effect,
    decode_learning_submission,
    learning_effect_instructions,
    learning_effect_path,
    learning_effect_policy_issues,
    learning_effect_schema,
    learning_hypothesis_schema,
)
from fyralis.semantic_loop.learning_assessment import assess_learning_meaning
from fyralis.semantic_loop.scientific_learning import (
    LearningInvestigationContext,
    validate_learning_assessment_references,
    validate_learning_basis,
)
from tests.support.providers_learning_material import request_with_entries
from tests.support.semantic_loop_learning_assessment import assessment, case


def _context(*, target=False):
    context = request_with_entries()
    history = context.trajectories[0]
    entries = tuple(
        entry.model_copy(update={"statement": text})
        for entry, text in zip(
            history.entries[:2],
            ("First release waited two days.", "Second release was approved immediately."),
            strict=True,
        )
    )
    return context.model_copy(
        update={
            "trajectories": (history.model_copy(update={"entries": entries}),),
            "working_explanation": "The releases show a bounded contrast; an unresolved change "
            "in review conditions may explain it.",
            "target_entry_version_id": "learned" if target else None,
            "maintenance_source_entry_version_ids": ("entry-0",) if target else (),
        }
    )


def _observations():
    return [{"entry_version_id": "entry-0", "quote": "First release waited two days."}]


def _learned_effect(*, change="new", roles=None):
    cases = [
        case(entry="entry-0", quote="First release waited two days.", **(roles or {})),
        case(entry="entry-1", quote="Second release was approved immediately.", **(roles or {})),
    ]
    value = assessment(cases, claim_change=change, owner_object_id=ObjectId("company"))
    wire = value.model_dump(mode="json", exclude={"contribution_explanation"})
    proposal = {"text": "The second release cleared review sooner."}
    if change == "new":
        wire.pop("claim_change")
        proposal["dimension"] = "review outcome contrast"
    else:
        wire.pop("owner_object_id")
        wire.pop("owner_reason")
    return {
        "decision": "learned_belief",
        "reason": "The issued clauses support this bounded contrast.",
        "assessment": wire,
        "proposal": proposal,
    }


def _compile(effect, context):
    Draft202012Validator(learning_effect_schema(context=context)).validate(effect)
    output, issues = decode_learning_effect({"result": effect}, context)
    assert not issues
    assert output is not None
    return output


def _admit(output, context):
    assert output.assessment is not None and output.proposal is not None
    return assess_learning_meaning(
        output.assessment,
        observed_statements={
            entry.entry_version_id: entry.statement
            for history in context.trajectories
            for entry in history.entries
        },
        related_entry_ids=frozenset({"entry-0", "entry-1"}),
        owner_ids=frozenset({ObjectId("company")}),
        operation="close"
        if output.proposal.retire
        else "revise"
        if output.proposal.target_entry_version_id
        else "add",
        target_entry_version_id=output.proposal.target_entry_version_id,
        target_owner_id=ObjectId("company") if context.target_entry_version_id else None,
    )


@pytest.mark.parametrize("existing", [False, True])
def test_inquiry_has_the_same_observed_basis_and_effect_without_positive_boilerplate(existing):
    context = _context()
    if existing:
        context = context.model_copy(
            update={
                "investigation": LearningInvestigationContext(
                    investigation_id="inquiry",
                    question=context.hypothesis,
                    resolution_need="Which review conditions changed?",
                    focus_object_ids=(ObjectId("project"),),
                )
            }
        )
    effect = {
        "decision": "investigation",
        "observations": _observations(),
        "next_needed": "Recover the second release's actual review conditions.",
        "related_entry_version_ids": ["entry-1"],
        "reason": "The contrast motivates this missing comparison.",
    }
    if not existing:
        effect.update(novelty_reason="A new unresolved review comparison.")
    output = _compile(effect, context)
    validate_learning_assessment_references(context, output)
    assert output.proposal is not None and output.assessment is not None
    canonical = {
        "decision": effect["decision"],
        "reason": effect["reason"],
        "proposal": {
            "text": context.hypothesis,
            "resolution_test": effect["next_needed"],
            "novelty_reason": effect.get("novelty_reason"),
            "reuse_investigation_id": effect.get("reuse_investigation_id"),
        },
        "assessment": {
            "claim_change": "new",
            "comparison_unit": "No established comparison yet.",
            "cases": [
                {
                    "scope": "Review comparison gap",
                    "observations": effect["observations"],
                    "grounding": False,
                    "falsification_test": False,
                    "counterexample": False,
                }
            ],
            "case_separation": "No independent case claim.",
            "contribution": "additional_understanding",
            "contribution_explanation": "The missing comparison remains unresolved.",
            "related_entry_version_ids": ["entry-1"],
            "owner_object_id": None,
            "owner_reason": "An inquiry has no new learned owner.",
        },
    }
    old, issues = decode_learning_submission({"result": canonical})
    assert not issues and old is not None
    assert output.proposal == old.proposal
    assert (
        validate_learning_basis(context.trajectories, output)
        == validate_learning_basis(context.trajectories, old)
        == ("entry-0",)
    )
    assert output.assessment.related_entry_version_ids == old.assessment.related_entry_version_ids
    assert not any(
        case.grounding or case.falsification_test or case.counterexample
        for case in output.assessment.cases
    )


@pytest.mark.parametrize("decision", ["resolve_investigation", "reject_investigation"])
def test_settlement_selects_observed_support_without_asserting_positive_cases(decision):
    context = _context().model_copy(
        update={
            "investigation": LearningInvestigationContext(
                investigation_id="inquiry",
                question="Did first-release approval take two days?",
                resolution_need="Read the actual release outcome.",
                focus_object_ids=(ObjectId("project"),),
            )
        }
    )
    output = _compile(
        {
            "decision": decision,
            "observations": _observations(),
            "reason": "The local question is settled.",
        },
        context,
    )
    validate_learning_assessment_references(context, output)
    assert validate_learning_basis(context.trajectories, output) == ("entry-0",)
    assert output.proposal is None


def test_no_effect_compiles_without_copied_null_branches():
    output = _compile({"decision": "no_candidate", "reason": "No new understanding."}, _context())
    old, issues = decode_learning_submission(
        {
            "result": {
                "decision": "no_candidate",
                "reason": "No new understanding.",
                "assessment": None,
                "proposal": None,
            }
        }
    )
    assert not issues and output == old
    assert learning_hypothesis_schema()["title"] == "learning-hypothesis-wire-v6"


def test_review_inherits_the_exact_target_owner_and_checks_all_changed_support():
    context = _context(target=True)
    output = _compile(
        {
            "decision": "reviewed_without_change",
            "observations": _observations(),
            "reason": "Changed support leaves the existing bounded claim unchanged.",
        },
        context,
    )
    validate_learning_assessment_references(context, output)
    assert output.assessment.owner_object_id == ObjectId("company")
    with pytest.raises(ValueError, match="all changed support"):
        validate_learning_assessment_references(
            context.model_copy(update={"maintenance_source_entry_version_ids": ("entry-1",)}),
            output,
        )


def test_learned_effect_preserves_the_full_positive_policy_and_inherits_only_account():
    context = _context()
    effect = _learned_effect()
    output = _compile(effect, context)
    validate_learning_assessment_references(context, output)
    assert _admit(output, context).rejection_reasons == ()
    assert learning_effect_policy_issues(context, output) == []
    original_assessment = dict(
        effect["assessment"],
        claim_change="new",
        contribution_explanation="Separate canonical contribution.",
    )
    old, issues = decode_learning_submission(
        {"result": dict(effect, assessment=original_assessment)}
    )
    assert not issues and old is not None
    assert output.assessment.model_dump(
        exclude={"contribution_explanation"}
    ) == old.assessment.model_dump(exclude={"contribution_explanation"})
    assert _admit(output, context) == _admit(old, context)


@pytest.mark.parametrize(
    "failure", ["one_case", "duplicate_case", "no_falsification", "already_represented"]
)
def test_compact_effect_cannot_relax_existing_positive_admission(failure):
    context = _context()
    effect = _learned_effect()
    value = effect["assessment"]
    if failure == "one_case":
        value["cases"] = value["cases"][:1]
    elif failure == "duplicate_case":
        value["cases"] = [value["cases"][0], value["cases"][0]]
    elif failure == "no_falsification":
        for case in value["cases"]:
            case["falsification_test"] = False
    else:
        value["contribution"] = "already_represented"
    output, issues = decode_learning_effect({"result": effect}, context)
    assert output is not None and not issues
    issues = learning_effect_policy_issues(context, output)
    assert len(issues) == 1
    assert issues[0]["path"] == "/result/assessment"
    assert issues[0]["code"] == "learning_positive_policy_not_satisfied"
    original, original_issues = decode_learning_submission(
        {
            "result": dict(
                effect,
                assessment=dict(
                    effect["assessment"],
                    claim_change="new",
                    contribution_explanation="Original contribution.",
                ),
            )
        }
    )
    assert original is not None and not original_issues
    assert issues[0]["rejection_reasons"] == list(_admit(original, context).rejection_reasons)


@pytest.mark.parametrize("withdraw", [False, True])
def test_positive_declared_policy_is_correctable_before_the_publication_callback(withdraw):
    context = _context()
    acknowledged = []

    def acknowledge(value):
        acknowledged.append(value)
        return {"status": "accepted"}

    provider = CodexCliProvider(CodexCliConfig())
    _learning_controls = provider._learning_question_tools(
        context,
        lambda _: {},
        acknowledge,
        lambda: context,
        read_entry_version_ids={"entry-0", "entry-1"},
        decode_submission=lambda envelope: decode_learning_effect(envelope, context),
        preflight_result=learning_effect_policy_issues,
    )
    submit = _learning_controls.submit
    accepted = _learning_controls.accepted
    effect = _learned_effect()
    effect["assessment"]["cases"] = effect["assessment"]["cases"][:1]
    rejected = submit({"result": effect})
    assert rejected["status"] == "rejected"
    assert rejected["code"] == "submission_format_invalid"
    assert rejected["remaining_corrections"] == 2
    assert not acknowledged and accepted() is None
    corrected = (
        {"decision": "no_candidate", "reason": "Existing facts do not warrant a new belief."}
        if withdraw
        else _learned_effect()
    )
    assert submit({"result": corrected})["status"] == "accepted"
    assert len(acknowledged) == 1 and acknowledged[0] == accepted()


def test_positive_policy_preflight_preserves_the_existing_frozen_reference_correction():
    context = _context()
    acknowledged = []
    provider = CodexCliProvider(CodexCliConfig())
    _learning_controls = provider._learning_question_tools(
        context,
        lambda _: {},
        lambda value: acknowledged.append(value) or {"status": "accepted"},
        lambda: context,
        read_entry_version_ids={"entry-0", "entry-1"},
        decode_submission=lambda envelope: decode_learning_effect(envelope, context),
        preflight_result=learning_effect_policy_issues,
    )
    submit = _learning_controls.submit
    accepted = _learning_controls.accepted
    effect = _learned_effect()
    effect["assessment"]["cases"][0]["observations"][0]["entry_version_id"] = "other-question"
    output, issues = decode_learning_effect({"result": effect}, context)
    assert output is not None and not issues
    assert learning_effect_policy_issues(context, output) == []
    rejected = submit({"result": effect})
    assert rejected["status"] == "rejected" and rejected["remaining_repairs"] == 1
    assert rejected["repair"]["issues"][0]["issued_references"] == ["entry-0"]
    assert not acknowledged and accepted() is None
    effect["assessment"]["cases"][0]["observations"][0]["entry_version_id"] = "entry-0"
    assert submit({"result": effect})["status"] == "accepted"
    assert len(acknowledged) == 1


@pytest.mark.parametrize("change", ["retained", "narrowed", "strengthened", "retired"])
def test_exact_maintenance_target_metadata_is_inherited_and_retirement_is_explicit(change):
    context = _context(target=True)
    effect = _learned_effect(change=change)
    if change == "retired":
        effect["assessment"]["cases"] = effect["assessment"]["cases"][:1]
        effect["assessment"]["cases"][0].update(grounding=False, counterexample=True)
    output = _compile(effect, context)
    validate_learning_assessment_references(context, output)
    assert output.proposal.target_entry_version_id == "learned"
    assert output.proposal.dimension == "ownership pattern"
    assert output.proposal.retire == (change == "retired")
    assert output.assessment.owner_object_id == ObjectId("company")
    assert _admit(output, context).rejection_reasons == ()
    assert learning_effect_policy_issues(context, output) == []


def test_long_account_is_preserved_once_and_bound_to_its_exact_bytes_without_truncation():
    context = _context().model_copy(
        update={"working_explanation": "Important qualification. " * 1000}
    )
    output = _compile(_learned_effect(), context)
    assert len(context.working_explanation) > 2000
    expected = (
        "Saved Learning account sha256: "
        + hashlib.sha256(context.working_explanation.encode("utf-8")).hexdigest()
    )
    assert output.assessment.contribution_explanation == expected
    revised = _compile(
        _learned_effect(),
        context.model_copy(
            update={"working_explanation": context.working_explanation + "Later correction."}
        ),
    )
    assert revised.assessment.contribution_explanation != expected
    assert context.working_explanation == "Important qualification. " * 1000


@pytest.mark.parametrize(
    "effect,path",
    [
        (
            {"decision": "no_candidate", "reason": "No effect.", "proposal": None},
            "/result/proposal",
        ),
        ({"decision": "search", "reason": "Keep looking."}, "/result/decision"),
        (
            {"decision": "investigation", "reason": "Gap.", "observations": _observations()},
            "/result/next_needed",
        ),
        (
            {
                "decision": "investigation",
                "reason": "Gap.",
                "observations": [],
                "next_needed": "Check approval.",
            },
            "/result/observations",
        ),
        (
            {
                "decision": "resolve_investigation",
                "reason": "Settled.",
                "observations": [{"entry_version_id": 5, "quote": "Exact support."}],
            },
            "/result/observations/0/entry_version_id",
        ),
    ],
)
def test_format_errors_identify_the_native_effect_field_to_correct(effect, path):
    context = _context()
    if effect["decision"] == "resolve_investigation":
        context = context.model_copy(
            update={
                "investigation": LearningInvestigationContext(
                    investigation_id="inquiry",
                    question=context.hypothesis,
                    resolution_need="Its recorded review outcome.",
                    focus_object_ids=(ObjectId("project"),),
                )
            }
        )
    output, issues = decode_learning_effect({"result": effect}, context)
    assert output is None and any(issue["path"] == path for issue in issues)


def test_wrong_observation_can_be_explicitly_corrected_through_existing_authority_checks():
    context = _context()
    effect = {
        "decision": "investigation",
        "reason": "Gap.",
        "observations": [
            {"entry_version_id": "entry-0", "quote": "The release waited seven days."}
        ],
        "next_needed": "Recover review conditions.",
        "related_entry_version_ids": [],
    }
    mistaken = _compile(effect, context)
    with pytest.raises(ValueError, match="unsupported quote"):
        validate_learning_assessment_references(context, mistaken)
    effect["observations"] = _observations()
    corrected = _compile(effect, context)
    validate_learning_assessment_references(context, corrected)
    assert validate_learning_basis(context.trajectories, corrected) == ("entry-0",)
    effect["observations"][0]["entry_version_id"] = "unissued"
    unissued = _compile(effect, context)
    with pytest.raises(ValueError, match="unissued observation"):
        validate_learning_assessment_references(context, unissued)


def test_unknown_or_wrong_kind_handles_do_not_issue_authority_for_compact_observations():
    handles = LearningHandles()
    issued = handles.issue({"entry_version_id": "entry-0", "object_id": "company"})
    effect = {
        "decision": "investigation",
        "observations": [
            {
                "entry_version_id": issued["entry_version_id"],
                "quote": "First release waited two days.",
            }
        ],
        "next_needed": "Recover review conditions.",
        "related_entry_version_ids": [],
        "reason": "Gap.",
    }
    output = _compile(handles.decode(effect), _context())
    validate_learning_assessment_references(_context(), output)
    for invalid in ("S999", issued["object_id"], "entry-0"):
        effect["observations"][0]["entry_version_id"] = invalid
        with pytest.raises(ValueError, match="Unknown S reference"):
            handles.decode(effect)


def test_reuse_keeps_its_model_selected_inquiry_reference_without_new_question_boilerplate():
    context = _context()
    effect = {
        "decision": "investigation",
        "observations": _observations(),
        "next_needed": "Recover the actual review conditions.",
        "related_entry_version_ids": [],
        "reuse_investigation_id": "issued-equivalent-inquiry",
        "reason": "Continue the same unresolved comparison.",
    }
    output = _compile(effect, context)
    assert output.proposal.reuse_investigation_id == "issued-equivalent-inquiry"
    assert output.proposal.novelty_reason is None
    validate_learning_assessment_references(context, output)


def test_fixed_metadata_and_missing_account_cannot_be_silently_invented():
    context = _context(target=True)
    effect = _learned_effect(change="retained")
    effect["proposal"]["target_entry_version_id"] = "different"
    effect["assessment"]["owner_object_id"] = "different"
    output, issues = decode_learning_effect({"result": effect}, context)
    assert output is None
    assert {issue["path"] for issue in issues} == {
        "/result/proposal/target_entry_version_id",
        "/result/assessment/owner_object_id",
    }
    for broken in (
        context.model_copy(update={"active_synthesized_entries": ()}),
        context.model_copy(update={"working_explanation": None}),
    ):
        output, issues = decode_learning_effect(
            {"result": _learned_effect(change="retained")}, broken
        )
        assert output is None and issues


def test_all_local_support_clauses_survive_canonical_chunking_without_new_aggregate_limit():
    context = _context()
    observations = [
        {"entry_version_id": "entry-0", "quote": f"Observed release condition {i}."}
        for i in range(130)
    ]
    history = context.trajectories[0]
    context = context.model_copy(
        update={
            "trajectories": (
                history.model_copy(
                    update={
                        "entries": (
                            history.entries[0].model_copy(
                                update={
                                    "statement": " ".join(item["quote"] for item in observations)
                                }
                            ),
                            history.entries[1],
                        )
                    }
                ),
            )
        }
    )
    effect = {
        "decision": "investigation",
        "observations": observations,
        "next_needed": "Determine whether those conditions explain the review contrast.",
        "related_entry_version_ids": [],
        "reason": "These observations expose the remaining comparison.",
    }
    output = _compile(effect, context)
    validate_learning_assessment_references(context, output)
    assert [len(case.observations) for case in output.assessment.cases] == [64, 64, 2]
    assert [
        item.model_dump() for case in output.assessment.cases for item in case.observations
    ] == observations
    assert validate_learning_basis(context.trajectories, output) == ("entry-0",)
    assert not any(
        case.grounding or case.falsification_test or case.counterexample
        for case in output.assessment.cases
    )
    effect["observations"][129]["quote"] = 5
    output, issues = decode_learning_effect({"result": effect}, context)
    assert output is None
    assert any(issue["path"] == "/result/observations/129/quote" for issue in issues)


@pytest.mark.parametrize(
    "canonical,native",
    [
        ("/assessment/cases/1/observations/0/quote", "/observations/64/quote"),
        (
            "/result/assessment/cases/2/observations/1/entry_version_id",
            "/result/observations/129/entry_version_id",
        ),
        ("/assessment/related_entry_version_ids/0", "/related_entry_version_ids/0"),
        ("/result/proposal/resolution_test", "/result/next_needed"),
        ("/proposal/novelty_reason", "/novelty_reason"),
        ("/proposal/reuse_investigation_id", "/reuse_investigation_id"),
    ],
)
def test_canonical_repair_feedback_projects_back_to_the_original_native_field(canonical, native):
    assert learning_effect_path(canonical) == native


def test_native_schema_advertises_existing_canonical_quote_and_reference_limits():
    branches = learning_effect_schema()["anyOf"]
    inquiry = next(
        branch
        for branch in branches
        if branch["properties"]["decision"]["enum"] == ["investigation"]
    )["properties"]
    assert "maxItems" not in inquiry["observations"]
    properties = inquiry["observations"]["items"]["properties"]
    assert properties["entry_version_id"]["maxLength"] == 500
    assert properties["quote"]["maxLength"] == 2000
    assert inquiry["next_needed"]["maxLength"] == 2000
    assert (
        next(
            branch["properties"]["novelty_reason"]
            for branch in branches
            if "novelty_reason" in branch["properties"]
        )["maxLength"]
        == 2000
    )


@pytest.mark.parametrize("exploratory", [False, True])
def test_native_instructions_translate_output_fields_without_replacing_scientific_policy(
    exploratory,
):
    from fyralis.semantic_loop import learning_hypothesis_instructions

    canonical = learning_hypothesis_instructions(exploratory=exploratory)
    native = learning_effect_instructions(exploratory=exploratory)
    assert "Save the complete source-grounded account once" in native
    assert (
        "Case, comparison and positive-publication requirements below apply to learned_belief"
        in native
    )
    assert "contribution_explanation" not in native
    assert "resolution_test" not in native
    assert "Set retire for retirement" not in native
    assert "Use decision=search" not in native
    assert "For Search use null assessment/proposal" not in native
    assert "proposal.text is the question" not in native
    assert "Return assessment for investigation" not in native
    assert "actual observed gap in cases[].observations" not in native
    assert "mark unresolved\ncases as non-grounding" not in native
    assert "Empty arrays and null proposal fields are used when irrelevant" not in native
    semantic_sentences = (
        "Do not fabricate observations or case independence.",
        "Do not substitute 'there is no end-to-end proof' for an explanation of what might "
        "prevent the goal.",
        "Do not manufacture cases to meet a minimum count.",
        "A new empirical claim needs at least two distinct assessed grounding cases and a\n"
        "real falsification test; this minimum does not establish causality or broad "
        "generalizability.",
        "Do not infer missing facts from absence in a bounded result; narrow the next question "
        "using\nnewly discovered names, keys and effective dates.",
        "Do not use Evidence handles as State entry_version_ids or claim raw-only facts\n"
        "have passed learned-belief admission: formal assessment/publication still requires "
        "issued observed\nState quotes.",
        "Those observations\nmotivate the inquiry without establishing its hypothesis.",
        "If no issued candidate appropriately owns a new conclusion, return no_candidate and "
        "identify the\nmissing owner context in the reason.",
        "A narrowed claim must\nactually reduce its previous warranted scope or strength; "
        "retaining or strengthening a positive\nempirical claim still needs distinct "
        "grounding cases.",
    )
    checked = 0
    for sentence in semantic_sentences:
        if sentence in canonical:
            assert sentence in native
            checked += 1
    assert checked >= (2 if exploratory else 6)
    assert canonical == learning_hypothesis_instructions(exploratory=exploratory)
    if not exploratory:
        assert "Declare assessment.claim_change retired for retirement" in native
        assert "one contrary\ncase can justify correction or retirement" in native
