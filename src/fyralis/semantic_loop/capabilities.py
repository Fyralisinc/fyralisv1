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
    assess_learning_meaning,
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
    component: CapabilityReference | None = None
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


class CapabilityRecord(Contract):
    capability_id: Key
    version: Annotated[int, Field(ge=1)]
    definition_version: Annotated[int, Field(ge=1)]
    provider_object_id: ObjectId
    status: Literal["active", "retired"]
    definition: CapabilityDefinition
    assessment: LearningMeaningAssessment
    episodes: Annotated[tuple[CapabilityEpisode, ...], Field(max_length=32)] = ()


class CapabilityChange(Contract):
    # New IDs are host-issued from publication_id + key; references use new:<key> at v1.
    key: Key
    operation: Literal["create", "revise", "episode", "retire"]
    capability_id: Key | None = None
    expected_version: Annotated[int, Field(ge=1)] | None = None
    provider_object_id: ObjectId
    definition: CapabilityDefinition | None = None
    assessment: LearningMeaningAssessment | None = None
    episode: CapabilityEpisode | None = None


class CapabilityPublication(Contract):
    command_id: Key
    changes: Annotated[tuple[CapabilityChange, ...], Field(min_length=1, max_length=8)]


class CapabilityUse(Contract):
    capability: CapabilityReference
    step_keys: Annotated[tuple[Key, ...], Field(min_length=1, max_length=24)]
    application: Text


class CapabilityView(Contract):
    record: CapabilityRecord
    needs_review: bool = False
    review_reasons: tuple[str, ...] = ()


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

    Scientific assessments retain the existing case/falsification gate. Valid quotes and
    declared cases do not certify the model's semantic judgment or case independence.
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
                raise ValueError("Capability definition/lifecycle requires a meaning assessment")
            candidate_definition = change.definition or (
                old.definition if old is not None else None
            )
            if candidate_definition is None:
                raise ValueError("Capability creation requires an operating program")
            definition = candidate_definition
            if change.operation == "retire" and change.definition is not None:
                raise ValueError("Retirement preserves the historical definition")
            assessment = change.assessment
            operation: Literal["add", "revise", "close"] = (
                "add"
                if change.operation == "create"
                else "close"
                if change.operation == "retire"
                else "revise"
            )
            assessed = assess_learning_meaning(
                assessment,
                observed_statements=statements,
                related_entry_ids=frozenset(statements),
                owner_ids=owner_ids,
                operation=operation,
                target_entry_version_id=identifier if old is not None else None,
                target_owner_id=old.provider_object_id if old is not None else None,
            )
            if assessed.rejection_reasons:
                raise ValueError("Capability assessment: " + ", ".join(assessed.rejection_reasons))
            if (
                change.operation == "create"
                and assessment.owner_object_id != change.provider_object_id
            ):
                raise ValueError("Capability assessment owner must be its provider")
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
                            "Program component must be an exact issued active capability"
                        )

                    def check_composition(
                        candidate: CapabilityRecord, seen: set[str], root_id: str
                    ) -> None:
                        if candidate.capability_id == root_id:
                            raise ValueError("Capability composition cannot contain a cycle")
                        if candidate.capability_id in seen:
                            return
                        for nested in candidate.definition.steps:
                            if nested.component is not None:
                                if nested.component.capability_id == root_id:
                                    raise ValueError(
                                        "Capability composition cannot contain a cycle"
                                    )
                                descendant = resolved.get(nested.component.capability_id)
                                if descendant is None:
                                    raise ValueError(
                                        "Read the component closure before composing a program"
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


CAPABILITY_GUIDANCE = (
    "Capabilities are demonstrated, bounded things the company can already "
    "do;\nGoals are desired outcomes. Use Learning to compose evidence into "
    "reusable operating understanding,\nnot to relabel a roadmap as an existing "
    "ability. Read existing capabilities before creating or\nchanging one. A "
    "capability's program records concrete inputs, outputs, actors, steps, "
    "supported\nconditional handoffs, limits and unknowns. Macro steps reference "
    "exact micro capabilities; do not\ninvent links because two topics sound "
    "related. Publication requires the ordinary scientific\nmeaning assessment, "
    "including real grounding cases and falsification; multiple records about "
    "one\nincident are not multiple cases. Incomplete programs are allowed when "
    "their demonstrated scope is\nexplicit. Missing evidence is unknown, never "
    "failure or success. Publish episode progress separately\nfrom changes to the "
    "reusable program. Capability records convey knowledge, not current "
    "availability,\nauthority, accepted intent, a commitment or permission to "
    "execute. Use existing inquiry tools for\nmaterial unknowns. Never create a "
    "parallel list of questions or promote a Goal into demonstrated ability.\n"
)
