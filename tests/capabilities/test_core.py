import pytest

from fyralis.foundation import ObjectId
from fyralis.semantic_loop.capabilities import (
    CapabilityChange,
    CapabilityDefinition,
    CapabilityEpisode,
    CapabilityGrounding,
    CapabilityPublication,
    CapabilityReference,
    CapabilityReview,
    CapabilityStep,
    CapabilityView,
    apply_capability_changes,
    validate_capability_review,
)
from fyralis.semantic_loop.learning_assessment import (
    LearningAssessedCase,
    LearningMeaningAssessment,
    LearningObservation,
    assess_learning_meaning,
)

OWNER = ObjectId("object:alpen")
STATEMENTS = {
    "s1": "First deployment completed.",
    "s2": "Second deployment completed with a rollback limit.",
}


def observation(key="s1"):
    return LearningObservation(entry_version_id=key, quote=STATEMENTS[key])


def assessment(change="new"):
    return CapabilityGrounding(
        basis="reported_action",
        scope="Describe the reported deployment, not general reliability",
        observations=(observation(),),
        limits=("No repeated performance or unreported test result is established",),
    )


def definition(component=None):
    return CapabilityDefinition(
        name="Bounded release",
        outcome="Produce a deployed tested change",
        inputs=("Reviewed change",),
        outputs=("Reported deployment",),
        unknowns=("General reliability is unproven",),
        steps=(
            CapabilityStep(
                key="deploy",
                action="Deploy reviewed change",
                role="Infra",
                component=component,
                support=(observation(),),
            ),
        ),
    )


def create(key="micro", component=None):
    return CapabilityChange(
        key=key,
        operation="create",
        provider_object_id=OWNER,
        definition=definition(component),
        assessment=assessment(),
    )


def apply(changes, current=None, issued=None, publication_id="pub"):
    return apply_capability_changes(
        CapabilityPublication(command_id=publication_id, changes=tuple(changes)),
        publication_id=publication_id,
        current=current or {},
        issued=issued or {},
        statements=STATEMENTS,
        owner_ids=frozenset({OWNER}),
    )


def test_micro_macro_and_episode_preserve_definition_and_identity():
    micro, macro = apply(
        (create(), create("macro", CapabilityReference(capability_id="new:micro", version=1)))
    )
    assert macro.definition.steps[0].component.capability_id == micro.capability_id
    episode = CapabilityEpisode(
        key="later",
        summary="Later deployment reported",
        step_status={"deploy": "reported_done"},
        support=(observation("s2"),),
    )
    (updated,) = apply(
        (
            CapabilityChange(
                key="later",
                operation="episode",
                capability_id=micro.capability_id,
                expected_version=1,
                provider_object_id=OWNER,
                episode=episode,
            ),
        ),
        current={micro.capability_id: micro},
        issued={micro.capability_id: micro},
        publication_id="later",
    )
    assert updated.version == 2 and updated.definition_version == 1
    assert updated.capability_id == micro.capability_id and updated.definition == micro.definition


def test_documented_program_preserves_mode_and_unproven_terminal_outcome_through_composition():
    from fyralis.providers.capability_wire import capability_schema
    from fyralis.semantic_loop.capabilities import CapabilityRecord

    described = "The private commitment-only design submits an account update; full DA is unproven."
    support = LearningObservation(entry_version_id="design", quote=described)
    program = CapabilityDefinition(
        name="Describe submission of an EE account update",
        outcome="A submitted account update under the documented design",
        outputs=("Submitted account update",),
        conditions=("Private commitment-only design; deployment unverified",),
        exclusions=("Full data availability and accepted commitment are not established",),
        unknowns=("Successful operation, compatibility and capacity are unverified",),
        steps=(
            CapabilityStep(
                key="submit", action="Submit account update", role="Sequencer", support=(support,)
            ),
        ),
    )
    grounding = CapabilityGrounding(
        basis="documented_program",
        scope="Described architecture, not observed operation",
        observations=(support,),
        limits=program.exclusions,
    )
    child = CapabilityChange(
        key="submit",
        operation="create",
        provider_object_id=OWNER,
        definition=program,
        assessment=grounding,
    )
    parent = child.model_copy(
        update={
            "key": "parent",
            "definition": program.model_copy(
                update={
                    "steps": (
                        program.steps[0].model_copy(
                            update={
                                "component": CapabilityReference(
                                    capability_id="new:submit", version=1
                                )
                            }
                        ),
                    )
                }
            ),
        }
    )
    # A missing reusable boundary receives actionable feedback; the original data
    # remains intact and can be explicitly corrected through the same admission.
    missing = child.model_copy(
        update={"definition": program.model_copy(update={"unknowns": (), "exclusions": ()})}
    )
    with pytest.raises(ValueError, match="definition unknowns/exclusions"):
        apply_capability_changes(
            CapabilityPublication(command_id="design", changes=(missing,)),
            publication_id="design",
            current={},
            issued={},
            statements={"design": described},
            owner_ids=frozenset({OWNER}),
        )
    records = apply_capability_changes(
        CapabilityPublication(command_id="design", changes=(child, parent)),
        publication_id="design",
        current={},
        issued={},
        statements={"design": described},
        owner_ids=frozenset({OWNER}),
    )
    restored = tuple(CapabilityRecord.model_validate_json(r.model_dump_json()) for r in records)
    assert restored[1].definition.steps[0].component.capability_id == restored[0].capability_id
    for record in restored:
        assert record.assessment.basis == "documented_program"
        assert record.definition.conditions == program.conditions
        assert record.definition.unknowns == program.unknowns
        assert record.definition.exclusions == program.exclusions
        assert record.definition.outputs == ("Submitted account update",)
    assert "documented_program" in str(capability_schema(CapabilityPublication))

    # A documented procedure need not invent a conditional prerequisite just to
    # fit the contract. Its unproven operation remains an explicit reusable unknown.
    unconditional = "The design describes emitting an update. Operation has not been established."
    reference = LearningObservation(entry_version_id="unconditional", quote=unconditional)
    simple = child.model_copy(
        update={
            "definition": CapabilityDefinition(
                name="Describe emitting an update",
                outcome="Described update emission",
                unknowns=("Operation has not been established",),
                steps=(
                    CapabilityStep(
                        key="emit",
                        action="Emit an update",
                        role="Documented actor",
                        support=(reference,),
                    ),
                ),
            ),
            "assessment": grounding.model_copy(update={"observations": (reference,)}),
        }
    )
    (accepted,) = apply_capability_changes(
        CapabilityPublication(command_id="unconditional", changes=(simple,)),
        publication_id="unconditional",
        current={},
        issued={},
        statements={"unconditional": unconditional},
        owner_ids=frozenset({OWNER}),
    )
    assert accepted.definition.conditions == () and accepted.definition.unknowns


def test_stale_update_has_actionable_correction_then_succeeds():
    (record,) = apply((create(),))
    change = CapabilityChange(
        key="revised",
        operation="revise",
        capability_id=record.capability_id,
        expected_version=2,
        provider_object_id=OWNER,
        definition=definition(),
        assessment=assessment("retained"),
    )
    with pytest.raises(ValueError, match="Stale capability version"):
        apply(
            (change,), current={record.capability_id: record}, issued={record.capability_id: record}
        )
    assert (
        apply(
            (change.model_copy(update={"expected_version": 1}),),
            current={record.capability_id: record},
            issued={record.capability_id: record},
        )[0].version
        == 2
    )


def test_atomic_rejection_of_unsupported_component_and_quotes():
    with pytest.raises(ValueError, match="exact issued active capability"):
        apply((create(), create("macro", CapabilityReference(capability_id="invented", version=1))))
    bad = definition().model_copy(
        update={
            "steps": (
                definition()
                .steps[0]
                .model_copy(
                    update={
                        "support": (
                            LearningObservation(entry_version_id="s1", quote="Not in State"),
                        )
                    }
                ),
            )
        }
    )
    with pytest.raises(ValueError, match="exact issued observed-State quote"):
        apply((create().model_copy(update={"definition": bad}),))


def test_existing_scientific_gate_is_not_bypassed():
    from fyralis.semantic_loop.capabilities import CapabilityRecord, capability_observations

    weak = LearningMeaningAssessment(
        claim_change="new",
        comparison_unit="One deployment",
        cases=(
            LearningAssessedCase(
                scope="One event",
                observations=(observation(),),
                grounding=True,
                falsification_test=False,
                counterexample=False,
            ),
        ),
        case_separation="Only one event",
        contribution="additional_understanding",
        contribution_explanation="Reported deployment",
        related_entry_version_ids=(),
        owner_object_id=OWNER,
        owner_reason="Issued owner",
    )
    result = assess_learning_meaning(
        weak,
        observed_statements=STATEMENTS,
        related_entry_ids=frozenset(),
        owner_ids=frozenset({OWNER}),
        operation="add",
    )
    assert "insufficient_assessed_grounding_cases" in result.rejection_reasons
    assert "learning_assessment_requires_falsification_test" in result.rejection_reasons
    (record,) = apply((create(),))  # One reported case supports descriptive grounding.
    legacy = record.model_copy(update={"assessment": weak})
    assert (
        CapabilityRecord.model_validate_json(legacy.model_dump_json()).model_dump_json()
        == legacy.model_dump_json()
    )
    assert capability_observations(legacy.assessment) == (observation(),)


def test_partial_grounding_requires_exact_issued_support_then_corrects():
    bad = assessment().model_copy(
        update={
            "observations": (
                LearningObservation(entry_version_id="s1", quote="Unreported deployment"),
            )
        }
    )
    with pytest.raises(ValueError, match="grounding requires exact issued"):
        apply((create().model_copy(update={"assessment": bad}),))
    assert apply((create(),))[0].assessment == assessment()


def test_independent_review_checks_actual_publication_exact_reads_and_honest_absence():
    (record,) = apply((create(),))
    reference = CapabilityReference(capability_id=record.capability_id, version=1)
    review = CapabilityReview(
        disposition="published",
        reason="A bounded partial program was recorded",
        observations=(observation(),),
    )
    arguments = dict(statements=STATEMENTS, views=(CapabilityView(record=record),), writes=())
    with pytest.raises(ValueError, match="Publish capabilities before"):
        validate_capability_review(review, **arguments)
    validate_capability_review(review, **{**arguments, "writes": (reference,)})
    retained = review.model_copy(update={"disposition": "retained"})
    with pytest.raises(ValueError, match="Retained review must name"):
        validate_capability_review(retained, **arguments)
    retained = retained.model_copy(update={"capabilities": (reference,)})
    validate_capability_review(retained, **arguments)
    with pytest.raises(ValueError, match="exact issued active"):
        validate_capability_review(retained, **{**arguments, "views": ()})
    absent = review.model_copy(update={"disposition": "not_supported"})
    validate_capability_review(absent, **arguments)
    with pytest.raises(ValueError, match="not_supported review cannot"):
        validate_capability_review(absent, **{**arguments, "writes": (reference,)})


def test_partial_program_does_not_need_invented_inputs_or_outputs():
    partial = CapabilityDefinition(
        name="Bounded deployment",
        outcome="A reported Testnet deployment",
        unknowns=("Input/output specifications are not recorded in the reviewed observations",),
        steps=definition().steps,
    )
    (record,) = apply((create().model_copy(update={"definition": partial}),))
    assert record.definition.inputs == record.definition.outputs == ()


def test_composition_cannot_cycle_through_an_existing_parent():
    micro, macro = apply(
        (create(), create("macro", CapabilityReference(capability_id="new:micro", version=1)))
    )
    records = {record.capability_id: record for record in (micro, macro)}
    change = CapabilityChange(
        key="cycle",
        operation="revise",
        capability_id=micro.capability_id,
        expected_version=1,
        provider_object_id=OWNER,
        definition=definition(CapabilityReference(capability_id=macro.capability_id, version=1)),
        assessment=assessment("retained"),
    )
    with pytest.raises(ValueError, match="composition cannot contain a cycle"):
        apply((change,), current=records, issued=records, publication_id="cycle")


def test_retirement_preserves_the_program_and_rejects_further_changes():
    (record,) = apply((create(),))
    (retired,) = apply(
        (
            CapabilityChange(
                key="retire",
                operation="retire",
                capability_id=record.capability_id,
                expected_version=1,
                provider_object_id=OWNER,
                assessment=assessment("retired"),
            ),
        ),
        current={record.capability_id: record},
        issued={record.capability_id: record},
        publication_id="retire",
    )
    assert retired.status == "retired" and retired.definition == record.definition
    with pytest.raises(ValueError, match="Retired capabilities"):
        apply(
            (
                CapabilityChange(
                    key="change",
                    operation="revise",
                    capability_id=record.capability_id,
                    expected_version=2,
                    provider_object_id=OWNER,
                    assessment=assessment("retained"),
                ),
            ),
            current={retired.capability_id: retired},
            issued={retired.capability_id: retired},
        )


def test_local_program_graph_order_is_host_owned_and_permutation_invariant():
    child = create("child")
    parent = create("parent", CapabilityReference(capability_id="new:child", version=1))
    forward = apply((child, parent))
    reverse = apply((parent, child))
    assert forward == reverse
    by_name = {record.capability_id: record for record in reverse}
    assert len(by_name) == 2
    assert reverse[1].definition.steps[0].component.capability_id == reverse[0].capability_id


def test_local_program_graph_rejects_missing_and_cycles_before_application():
    with pytest.raises(ValueError, match="exact issued active"):
        apply((create("parent", CapabilityReference(capability_id="new:missing", version=1)),))
    with pytest.raises(ValueError, match="cycle"):
        apply(
            (
                create("a", CapabilityReference(capability_id="new:b", version=1)),
                create("b", CapabilityReference(capability_id="new:a", version=1)),
            )
        )
