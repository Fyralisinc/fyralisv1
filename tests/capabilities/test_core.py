import pytest

from fyralis.foundation import ObjectId
from fyralis.semantic_loop.capabilities import (
    CapabilityChange,
    CapabilityDefinition,
    CapabilityEpisode,
    CapabilityPublication,
    CapabilityReference,
    CapabilityStep,
    apply_capability_changes,
)
from fyralis.semantic_loop.learning_assessment import (
    LearningAssessedCase,
    LearningMeaningAssessment,
    LearningObservation,
)

OWNER = ObjectId("object:alpen")
STATEMENTS = {
    "s1": "First deployment completed.",
    "s2": "Second deployment completed with a rollback limit.",
}


def observation(key="s1"):
    return LearningObservation(entry_version_id=key, quote=STATEMENTS[key])


def assessment(change="new"):
    return LearningMeaningAssessment(
        claim_change=change,
        comparison_unit="A reported deployment episode, not each source record",
        cases=tuple(
            LearningAssessedCase(
                scope=key,
                observations=(observation(key),),
                grounding=True,
                falsification_test=key == "s2",
                counterexample=False,
            )
            for key in STATEMENTS
        ),
        case_separation="Two separate deployment reports; reliability beyond them is unknown.",
        contribution="additional_understanding",
        contribution_explanation="Connect preparation and deployment.",
        related_entry_version_ids=(),
        owner_object_id=OWNER,
        owner_reason="Alpen's bounded ability",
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
    weak = assessment().model_copy(update={"cases": assessment().cases[:1]})
    with pytest.raises(ValueError, match="insufficient_assessed_grounding_cases"):
        apply((create().model_copy(update={"assessment": weak}),))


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
