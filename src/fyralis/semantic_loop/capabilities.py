"""Learning-owned capabilities: a bounded ability and its evidence-backed operating program.

This pure core confers no access, execution, Goal-intent or publication authority.
"""

import hashlib
from collections.abc import Mapping
from typing import Annotated, Literal

from pydantic import Field, model_validator

from fyralis.foundation import Contract, ObjectId
from fyralis.semantic_loop.learning_assessment import (
    LearningMeaningAssessment,
    LearningObservation,
    resolve_learning_quote,
)

Text = Annotated[str, Field(min_length=1, max_length=2000)]
Key = Annotated[str, Field(min_length=1, max_length=200)]


class CapabilityReference(Contract):
    capability_id: Key
    version: Annotated[int, Field(ge=1)]


class CapabilityStep(Contract):
    key: Key
    action: Text
    role: Text
    inputs: Annotated[tuple[Text, ...], Field(max_length=12)] = ()
    outputs: Annotated[tuple[Text, ...], Field(max_length=12)] = ()
    # A macro step can invoke a supported micro capability. No arbitrary name matching.
    component: CapabilityReference | None = Field(
        default=None,
        description="Use null for a local action. For separately useful supported sub-work, "
        "reference its exact issued capability/version. To compose new capabilities in one "
        "batch, create the child earlier and use capability_id='new:<child change key>', "
        "version=1. A macro may be partial; its outcome need not complete a Goal.",
    )
    support: Annotated[tuple[LearningObservation, ...], Field(min_length=1, max_length=16)]


class CapabilityHandoff(Contract):
    source_step: Key
    target_step: Key
    condition: Text
    transferred: Text
    support: Annotated[tuple[LearningObservation, ...], Field(min_length=1, max_length=16)]


class CapabilityDefinition(Contract):
    name: Text
    outcome: Text
    inputs: Annotated[tuple[Text, ...], Field(max_length=12)] = ()
    outputs: Annotated[tuple[Text, ...], Field(max_length=12)] = ()
    conditions: Annotated[tuple[Text, ...], Field(max_length=12)] = ()
    exclusions: Annotated[tuple[Text, ...], Field(max_length=12)] = ()
    unknowns: Annotated[tuple[Text, ...], Field(max_length=12)] = ()
    steps: Annotated[tuple[CapabilityStep, ...], Field(min_length=1, max_length=24)]
    handoffs: Annotated[tuple[CapabilityHandoff, ...], Field(max_length=32)] = ()

    @model_validator(mode="after")
    def valid_program(self) -> "CapabilityDefinition":
        keys = [step.key for step in self.steps]
        if len(keys) != len(set(keys)):
            raise ValueError("Program step keys must be unique")
        for edge in self.handoffs:
            if edge.source_step not in keys or edge.target_step not in keys:
                raise ValueError("Handoff endpoints must be program step keys")
            if edge.source_step == edge.target_step:
                raise ValueError("Handoff must connect different steps")
        return self


class CapabilityEpisode(Contract):
    key: Key
    summary: Text
    step_status: dict[Key, Literal["reported_done", "blocked", "unknown"]]
    support: Annotated[tuple[LearningObservation, ...], Field(min_length=1, max_length=16)]


class CapabilityGrounding(Contract):
    """Descriptive evidence, not a scientific claim of recurrence or reliability."""

    basis: Literal["reported_action", "reported_practice"]
    scope: Text
    observations: Annotated[tuple[LearningObservation, ...], Field(min_length=1, max_length=64)]
    limits: Annotated[tuple[Text, ...], Field(min_length=1, max_length=12)]


class CapabilityRecord(Contract):
    capability_id: Key
    version: Annotated[int, Field(ge=1)]
    definition_version: Annotated[int, Field(ge=1)]
    provider_object_id: ObjectId
    status: Literal["active", "retired"]
    definition: CapabilityDefinition
    # Read immutable v48 receipts unchanged. New writes accept descriptive grounding only.
    assessment: CapabilityGrounding | LearningMeaningAssessment
    episodes: Annotated[tuple[CapabilityEpisode, ...], Field(max_length=32)] = ()


class CapabilityChange(Contract):
    # New IDs are host-issued from publication_id + key; references use new:<key> at v1.
    key: Key = Field(
        description="Unique change key. Later changes in this batch may reference a created "
        "capability as new:<key> at version 1; the host returns its permanent ID."
    )
    operation: Literal["create", "revise", "episode", "retire"]
    capability_id: Key | None = None
    expected_version: Annotated[int, Field(ge=1)] | None = None
    provider_object_id: ObjectId
    definition: CapabilityDefinition | None = None
    assessment: CapabilityGrounding | None = None
    episode: CapabilityEpisode | None = Field(
        default=None,
        description="Dated execution/progress is distinct from the reusable definition. "
        "Include an initial episode in the SAME create change when supported; no second "
        "publication is needed. Later episode-only updates preserve the definition.",
    )


class CapabilityPublication(Contract):
    command_id: Key
    changes: Annotated[
        tuple[CapabilityChange, ...],
        Field(
            min_length=1,
            max_length=8,
            description="Ordered atomic batch: create child "
            "capabilities before a parent that references new:<child key> at version 1.",
        ),
    ]


class CapabilityUse(Contract):
    capability: CapabilityReference
    step_keys: Annotated[tuple[Key, ...], Field(min_length=1, max_length=24)]
    application: Text


class CapabilityView(Contract):
    record: CapabilityRecord
    needs_review: bool = False
    review_reasons: tuple[str, ...] = ()


class CapabilityReview(Contract):
    """Operating-understanding judgment, independent of the question's research effect."""

    disposition: Literal["published", "retained", "not_supported"]
    reason: Text
    observations: Annotated[tuple[LearningObservation, ...], Field(min_length=1, max_length=64)]
    capabilities: tuple[CapabilityReference, ...] = ()


def capability_observations(
    assessment: CapabilityGrounding | LearningMeaningAssessment,
) -> tuple[LearningObservation, ...]:
    if isinstance(assessment, CapabilityGrounding):
        return assessment.observations
    return tuple(ref for case in assessment.cases for ref in case.observations)


def validate_capability_review(
    review: CapabilityReview | None,
    *,
    statements: Mapping[str, str],
    views: tuple[CapabilityView, ...],
    writes: tuple[CapabilityReference, ...],
) -> None:
    if review is None:
        raise ValueError(
            "Review supported partial capabilities independently of the research effect: "
            "publish them, retain exact issued records, or explain why none is supported"
        )
    for ref in review.observations:
        if resolve_learning_quote(ref.quote, statements.get(ref.entry_version_id, "")) is None:
            raise ValueError("Capability review requires exact issued observed-State quotes")
    issued = {
        CapabilityReference(capability_id=v.record.capability_id, version=v.record.version)
        for v in views
        if v.record.status == "active" and not v.needs_review
    }
    if review.disposition == "published" and not writes:
        raise ValueError("Publish capabilities before claiming a published capability review")
    if review.disposition == "retained" and not review.capabilities:
        raise ValueError("Retained review must name exact issued capabilities")
    if not set(review.capabilities) <= issued:
        eligible = sorted((r.capability_id, r.version) for r in issued)
        raise ValueError(
            "Review only exact issued active capabilities without outstanding review. "
            f"Eligible references: {eligible}. Refresh stale support before claiming it reviewed."
        )
    if review.disposition == "not_supported" and (review.capabilities or writes):
        raise ValueError(
            "A not_supported review cannot accompany retained or published capabilities"
        )


def apply_capability_changes(
    publication: CapabilityPublication,
    *,
    publication_id: str,
    current: Mapping[str, CapabilityRecord],
    issued: Mapping[str, CapabilityRecord],
    statements: Mapping[str, str],
    owner_ids: frozenset[ObjectId],
) -> tuple[CapabilityRecord, ...]:
    """Validate a whole batch before publishing any record. Order permits micro -> macro.

    A reported action/practice may support a partial description. Exact quotes cannot
    certify semantic entailment; scope, limits and distinction from desired work matter.
    """
    keys = [change.key for change in publication.changes]
    if len(keys) != len(set(keys)):
        raise ValueError("Capability change keys must be unique")
    resolved = dict(issued)
    written: set[str] = set()
    result: list[CapabilityRecord] = []
    for change in publication.changes:
        identifier = change.capability_id
        old = current.get(identifier or "")
        if change.operation == "create":
            if identifier is not None or change.expected_version is not None:
                raise ValueError("Create uses a host-issued ID, without expected_version")
            identifier = (
                "capability:"
                + hashlib.sha256(f"{publication_id}:{change.key}".encode()).hexdigest()[:40]
            )
            if identifier in current:
                raise ValueError("Capability already exists")
        else:
            if old is None or identifier is None or identifier not in issued:
                raise ValueError("Read the exact existing capability before changing it")
            if change.expected_version != old.version or issued[identifier].version != old.version:
                raise ValueError("Stale capability version; read the current version and correct")
            if old.status != "active":
                raise ValueError("Retired capabilities cannot be changed")
            if change.provider_object_id != old.provider_object_id:
                raise ValueError("Capability provider cannot change")
        assert identifier is not None
        if identifier in written:
            raise ValueError("Change a capability at most once per publication")
        written.add(identifier)
        if change.provider_object_id not in owner_ids:
            raise ValueError("Capability provider must be an issued owner")
        if change.operation == "episode":
            if (
                change.definition is not None
                or change.assessment is not None
                or change.episode is None
            ):
                raise ValueError(
                    "Episode update cannot replace the reusable definition or assessment"
                )
            assert old is not None
            definition, assessment = old.definition, old.assessment
        else:
            if change.assessment is None:
                raise ValueError("Capability definition/lifecycle requires descriptive grounding")
            candidate_definition = change.definition or (
                old.definition if old is not None else None
            )
            if candidate_definition is None:
                raise ValueError("Capability creation requires an operating program")
            definition = candidate_definition
            if change.operation == "retire" and change.definition is not None:
                raise ValueError("Retirement preserves the historical definition")
            assessment = change.assessment
            for ref in assessment.observations:
                if (
                    resolve_learning_quote(ref.quote, statements.get(ref.entry_version_id, ""))
                    is None
                ):
                    raise ValueError(
                        "Capability grounding requires exact issued observed-State quotes"
                    )
        if change.operation in {"create", "revise"}:
            steps = []
            for step in definition.steps:
                component = step.component
                if component is not None:
                    child = resolved.get(component.capability_id)
                    if (
                        child is None
                        or child.version != component.version
                        or child.status != "active"
                    ):
                        raise ValueError(
                            "Program component must be an exact issued active capability; "
                            "read and copy its returned ID/version, or create a child earlier "
                            "in this batch and use new:<child change key> at version 1"
                        )

                    def check_composition(
                        candidate: CapabilityRecord, seen: set[str], root_id: str
                    ) -> None:
                        if candidate.capability_id == root_id or candidate.capability_id in seen:
                            raise ValueError("Capability composition cannot contain a cycle")
                        for nested in candidate.definition.steps:
                            if nested.component is not None:
                                descendant = resolved.get(nested.component.capability_id)
                                if descendant is None:
                                    raise ValueError(
                                        "Read the component closure before composing a program"
                                    )
                                if (
                                    descendant.version != nested.component.version
                                    or descendant.status != "active"
                                ):
                                    raise ValueError(
                                        "Program component closure must use exact issued active "
                                        "capabilities; read and correct the nested binding"
                                    )
                                check_composition(
                                    descendant, seen | {candidate.capability_id}, root_id
                                )

                    check_composition(child, set(), identifier)
                    component = CapabilityReference(
                        capability_id=child.capability_id, version=child.version
                    )
                steps.append(step.model_copy(update={"component": component}))
            definition = definition.model_copy(update={"steps": tuple(steps)})
            support = [ref for step in definition.steps for ref in step.support]
            support += [ref for edge in definition.handoffs for ref in edge.support]
        else:
            support = []
        episodes = list(old.episodes if old is not None else ())
        if change.episode is not None:
            if not set(change.episode.step_status) <= {step.key for step in definition.steps}:
                raise ValueError("Episode status must name actual program steps")
            support.extend(change.episode.support)
            episodes = [episode for episode in episodes if episode.key != change.episode.key]
            episodes.append(change.episode)
        for observation in support:
            if (
                resolve_learning_quote(
                    observation.quote, statements.get(observation.entry_version_id, "")
                )
                is None
            ):
                raise ValueError(
                    "Program/episode support requires an exact issued observed-State quote"
                )
        record = CapabilityRecord(
            capability_id=identifier,
            version=1 if old is None else old.version + 1,
            definition_version=(
                1 if old is None else old.definition_version + int(definition != old.definition)
            ),
            provider_object_id=change.provider_object_id,
            status="retired" if change.operation == "retire" else "active",
            definition=definition,
            assessment=assessment,
            episodes=tuple(episodes),
        )
        result.append(record)
        resolved[identifier] = record
        resolved[f"new:{change.key}"] = record
    return tuple(result)


CAPABILITY_GUIDANCE = """CAPABILITY MAPPING IS INDEPENDENT OF SCIENTIFIC CLAIM ADMISSION
Capabilities describe bounded work the company has performed or reports as existing practice;
Goals describe desired change. Before settling a selected question, review what supported work
mechanics can already be made legible, even when the question still needs an investigation or no
scientific belief is warranted. Record this judgment in capability_review. Read existing
capabilities before creating or changing one. Do not create duplicates or select a quota.
Review granularity within supported work, not just connections between different dated programs.
A macro describes a bounded outcome delivered by useful sub-capabilities. When sub-work has its
own supported inputs, output and responsibility or decision boundary, expose it as a capability
and reference it from the parent. Keep trivial local actions inline. Do not create aliases of the
same ability or split every step just to fill a hierarchy. Evidence for a bounded sequence may
support both its overall program and its sub-work; this does not claim independent repeated cases.
Do not join separate dated programs without supported composition, but do not require a complete
company Goal before describing a partial macro. Create children first; a later parent in the same
batch can reference capability_id="new:<child change key>", version=1. Existing children use their
exact issued permanent IDs/versions. Explain retained inline granularity when no useful supported
sub-capability exists. Never fabricate a relationship merely to produce a macro.
A program records concrete inputs, outputs, actors, steps, supported decision conditions and
handoffs, limits and unknowns. Compose macro steps from exact micro capabilities only where the
evidence supports their relationship. Partial programs are useful: one reported action or
explicitly described practice can support a bounded description. Use descriptive assessment
basis, scope, observations and limits. This does NOT require multiple independent cases,
falsification, novelty or proof of reliability. Those scientific gates still apply to learned
State conclusions, including rated ability and claims of recurrence or general effectiveness.
Do not turn a request into its fulfillment, a proposal into adopted practice, or an episode into
reliable end-to-end execution. For example, a confirmed purchasing decision and a request sent
to a supplier support a decision-to-request handoff, not receipt of goods or a reliable procurement
policy. Keep unsupported downstream work in unknowns/exclusions; never
invent a component or handoff to complete a diagram. Use existing inquiries for consequential gaps.
An inquiry and partial capabilities may be published in the SAME question. Episode progress and
reusable definitions are separate fields, not a requirement for separate tool calls. Include a
supported initial episode in its create change; reserve episode-only publications for later
updates. Finish by submitting the ordinary research effect; capability publication alone does not
settle the question. Knowledge conveys no current availability, authority,
accepted intent, commitment or permission to execute. A not_supported review is legitimate when
the observed material supports no bounded work description; cite its exact observations and explain
the limitation rather than treating unresolved scientific causality as a reason to discard
known work.
"""
