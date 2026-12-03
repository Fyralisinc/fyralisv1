"""Learning-owned capabilities: a bounded ability and its evidence-backed operating program.

This pure core confers no access, execution, Goal-intent or publication authority.
"""

import hashlib
import json
from collections.abc import Mapping
from typing import Annotated, Any, Literal

from pydantic import Field, field_validator, model_validator

from fyralis.foundation import Contract, ObjectId
from fyralis.semantic_loop.learning_assessment import (
    LearningMeaningAssessment,
    LearningObservation,
    LearningReadCoverage,
    Reference,
    resolve_learning_quote,
)

Text = Annotated[str, Field(min_length=1, max_length=2000)]
Key = Annotated[str, Field(min_length=1, max_length=200)]


class CapabilityPublicationRejected(ValueError):
    """Known input/admission rejection before any new capability rows are written."""

    def __init__(self, message: str, *, issues: tuple[dict[str, Any], ...] = ()) -> None:
        self.issues = issues
        super().__init__(message)


class CapabilitySupport(Contract):
    """Exact issued observed-State selection; old quoted support stays unchanged.

    A reference establishes provenance, not entailment. Scientific observations keep
    their independent mandatory quotation/case admission contract.
    """

    entry_version_id: Reference
    quote: Text | None = Field(default=None, exclude_if=lambda value: value is None)

    @model_validator(mode="before")
    @classmethod
    def legacy_observation(cls, value: Any) -> Any:
        if isinstance(value, LearningObservation):
            return value.model_dump()
        return value


class CapabilityReference(Contract):
    capability_id: Key
    version: Annotated[int, Field(ge=1)]


class CapabilityStep(Contract):
    key: Key
    action: Text = Field(
        description="Underlying work performed or described, not a retelling "
        "of its evidence. Use reporting when producing a report is itself the supported work."
    )
    role: Text
    inputs: Annotated[tuple[Text, ...], Field(max_length=12)] = ()
    outputs: Annotated[tuple[Text, ...], Field(max_length=12)] = ()
    # A macro step can invoke a supported micro capability. No arbitrary name matching.
    component: CapabilityReference | None = Field(
        default=None,
        description="Use null for a local action. For separately useful supported sub-work, "
        "reference its exact issued capability/version. To compose new capabilities in one "
        "batch, name its change with capability_id='new:<child change key>', "
        "version=1. A macro may be partial; its outcome need not complete a Goal.",
    )
    support: Annotated[tuple[CapabilitySupport, ...], Field(min_length=1, max_length=16)]


class CapabilityHandoff(Contract):
    source_step: Key
    target_step: Key
    condition: Text
    transferred: Text = Field(
        description="Source-supported resource, information or decision "
        "connecting these operating steps; shared actor/date alone establishes no handoff."
    )
    support: Annotated[tuple[CapabilitySupport, ...], Field(min_length=1, max_length=16)]


class CapabilityDefinition(Contract):
    name: Text = Field(
        description="Name the supported operating function and terminal output. Keep dated "
        "reports in the episode and evidence status in grounding. Preserve design-only "
        "boundaries; submission/request is not acceptance or fulfillment."
    )
    outcome: Text = Field(
        description="Output of performing this work, not a retrospective episode summary. "
        "Stop at the last source-supported step; do not imply downstream fulfillment."
    )
    inputs: Annotated[tuple[Text, ...], Field(max_length=12)] = ()
    outputs: Annotated[tuple[Text, ...], Field(max_length=12)] = ()
    conditions: Annotated[tuple[Text, ...], Field(max_length=12)] = Field(
        default=(),
        description="Preserve source-specific deployment, mode, compatibility and "
        "admission prerequisites here, not only in the working explanation or grounding limits.",
    )
    exclusions: Annotated[tuple[Text, ...], Field(max_length=12)] = ()
    unknowns: Annotated[tuple[Text, ...], Field(max_length=12)] = Field(
        default=(),
        description="Specific unverified facets after reconciling known partial progress. "
        "Preserve that progress in the episode; missing full validation does not erase it.",
    )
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
    """Authored episode; unversioned immutable legacy records have unknown provenance."""

    key: Key
    summary: Text = Field(
        description="Dated actions and material later progress, attributed "
        "to their actual actors. Distinguish reported progress, verified results and "
        "unproven causal/accepted handoff links; do not turn them into a reusable procedure."
    )
    step_status: dict[Key, Literal["reported_done", "blocked", "unknown"]]
    support: Annotated[tuple[CapabilitySupport, ...], Field(min_length=1, max_length=16)]


class CapabilityEpisodeVersion(CapabilityEpisode):
    """Host-bound definition used by this episode, never the current head by inference."""

    definition_version: Annotated[int, Field(ge=1)]


class CapabilityGrounding(Contract):
    """Descriptive evidence, not a scientific claim of recurrence or reliability."""

    basis: Literal["reported_action", "reported_practice", "documented_program"] = Field(
        description="reported_action: attributed performed work; reported_practice: explicitly "
        "reported operating practice; documented_program: described design/procedure whose "
        "operation is unproven. A design document alone does not establish performed work."
    )
    scope: Text
    observations: Annotated[tuple[CapabilitySupport, ...], Field(min_length=1, max_length=64)]
    limits: Annotated[tuple[Text, ...], Field(min_length=1, max_length=12)]


class CapabilityRecord(Contract):
    read_coverage: LearningReadCoverage | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    capability_id: Key
    version: Annotated[int, Field(ge=1)]
    definition_version: Annotated[int, Field(ge=1)]
    provider_object_id: ObjectId
    status: Literal["active", "retired"]
    definition: CapabilityDefinition
    # Read immutable v48 receipts unchanged. New writes accept descriptive grounding only.
    assessment: CapabilityGrounding | LearningMeaningAssessment
    episodes: Annotated[
        tuple[CapabilityEpisodeVersion | CapabilityEpisode, ...], Field(max_length=32)
    ] = ()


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

    @field_validator("episode")
    @classmethod
    def authored_episode(cls, value: CapabilityEpisode | None) -> CapabilityEpisode | None:
        if isinstance(value, CapabilityEpisodeVersion):
            raise ValueError("Episode definition_version is assigned by the host")
        return value


class CapabilityPublication(Contract):
    read_coverage: LearningReadCoverage | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    command_id: Key
    changes: Annotated[
        tuple[CapabilityChange, ...],
        Field(
            min_length=1,
            max_length=8,
            description="Atomic graph: reference a child created in this batch with "
            "new:<child key> at version 1. The host orders dependent writes.",
        ),
    ]


class CapabilityCreateInput(Contract):
    key: Key = Field(
        description="A local change name; parent components reference this new "
        "capability as new:<key> at version 1; the host returns its permanent ID."
    )
    operation: Literal["create"]
    provider_object_id: ObjectId
    definition: CapabilityDefinition
    assessment: CapabilityGrounding
    episode: CapabilityEpisode | None = Field(
        default=None,
        description="Dated execution/progress is distinct from the reusable definition. "
        "Include an initial episode in the SAME create change when supported; no second "
        "publication is needed. Later episode-only updates preserve the definition.",
    )


class CapabilityReviseInput(Contract):
    key: Key
    operation: Literal["revise"]
    target: CapabilityReference
    definition: CapabilityDefinition | None = None
    assessment: CapabilityGrounding
    episode: CapabilityEpisode | None = None


class CapabilityEpisodeInput(Contract):
    key: Key
    operation: Literal["episode"]
    target: CapabilityReference
    episode: CapabilityEpisode


class CapabilityRetireInput(Contract):
    key: Key
    operation: Literal["retire"]
    target: CapabilityReference


class CapabilityAuthoredPublication(Contract):
    """Small authored operations normalize into the existing canonical publication.

    The final alternative deliberately preserves already-issued flat authoring wire;
    it is not a second writer or an on-disk contract replacement.
    """

    read_coverage: LearningReadCoverage | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    command_id: Key
    changes: Annotated[
        tuple[
            CapabilityCreateInput
            | CapabilityReviseInput
            | CapabilityEpisodeInput
            | CapabilityRetireInput
            | CapabilityChange,
            ...,
        ],
        Field(min_length=1, max_length=8),
    ]


class CapabilityUse(Contract):
    capability: CapabilityReference
    step_keys: Annotated[tuple[Key, ...], Field(min_length=1, max_length=24)]
    application: Text


class CapabilityView(Contract):
    record: CapabilityRecord
    needs_review: bool = False
    review_reasons: tuple[str, ...] = ()


def normalize_capability_publication(
    payload: dict[str, Any], views: tuple[CapabilityView, ...]
) -> CapabilityPublication:
    """Bind metadata from an exact issued record, never from the latest DB head."""
    authored = CapabilityAuthoredPublication.model_validate_json(json.dumps(payload))
    issued = {(view.record.capability_id, view.record.version): view.record for view in views}
    changes = []
    for index, change in enumerate(authored.changes):
        if isinstance(change, CapabilityChange):
            changes.append(change)
            continue
        if isinstance(change, CapabilityCreateInput):
            changes.append(CapabilityChange(**change.model_dump()))
            continue
        record = issued.get((change.target.capability_id, change.target.version))
        if record is None:
            message = "Select an exact issued capability ID/version before changing it"
            raise CapabilityPublicationRejected(
                message,
                issues=(
                    {
                        "code": "capability_target_not_issued",
                        "message": message,
                        "path": f"/changes/{index}/target",
                        "target": change.target.model_dump(),
                    },
                ),
            )
        values = change.model_dump(exclude={"target"})
        changes.append(
            CapabilityChange(
                **values,
                capability_id=record.capability_id,
                expected_version=record.version,
                provider_object_id=record.provider_object_id,
            )
        )
    return CapabilityPublication(
        command_id=authored.command_id,
        changes=tuple(changes),
        read_coverage=authored.read_coverage,
    )


def capability_model_schema(*, legacy: bool = False) -> dict[str, Any]:
    """Current authors supply meaning; old saved contracts retain their exact wire."""
    schema = CapabilityAuthoredPublication.model_json_schema()
    if not legacy:
        schema["description"] = (
            "Atomic authored capability changes. The host binds replay identity "
            "and orders dependencies."
        )
        del schema["properties"]["command_id"]
        schema["required"].remove("command_id")
        # The flat alternative is a historical canonical/internal input, not a
        # current authoring interface that asks for host-known metadata again.
        items = schema["properties"]["changes"]["items"]
        items["anyOf"] = [
            alternative
            for alternative in items["anyOf"]
            if alternative.get("$ref") != "#/$defs/CapabilityChange"
        ]
    return schema


def normalize_native_capability_publication(
    payload: dict[str, Any],
    views: tuple[CapabilityView, ...],
    *,
    read_coverage: LearningReadCoverage | None = None,
) -> CapabilityPublication:
    """Bind a deterministic command to normalized meaning and its exact issued basis.

    A retry of the same authored operation, including a reordered local graph,
    reaches the same durable receipt. A changed operation or issued version has
    another identity. The enclosing store already binds tenant, principal and seed.
    Historical internal callers keep normalize_capability_publication unchanged.
    """
    publication = normalize_capability_publication({**payload, "command_id": "host-pending"}, views)
    publication = publication.model_copy(
        update={
            "changes": tuple(sorted(publication.changes, key=lambda change: change.key)),
            "read_coverage": publication.read_coverage or read_coverage,
        }
    )
    content = publication.model_dump(mode="json", exclude={"command_id"})
    command_id = (
        "native-capability:"
        + hashlib.sha256(
            json.dumps(content, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()[:40]
    )
    return publication.model_copy(update={"command_id": command_id})


def validate_capability_support(
    publication: CapabilityPublication, statements: Mapping[str, str]
) -> None:
    """Cheap authored-input checks; current rights/CAS/consistency stay with admission."""
    try:
        _ordered_capability_changes(publication)
    except ValueError as error:
        raise CapabilityPublicationRejected(
            str(error),
            issues=(
                {"code": "capability_structure_invalid", "path": "/changes", "message": str(error)},
            ),
        ) from error
    for index, change in enumerate(publication.changes):
        refs: list[tuple[str, CapabilitySupport | LearningObservation]] = []
        root = f"/changes/{index}"
        if change.assessment is not None:
            refs.extend(
                (f"{root}/assessment/observations/{i}", ref)
                for i, ref in enumerate(change.assessment.observations)
            )
        if change.definition is not None:
            refs.extend(
                (f"{root}/definition/steps/{i}/support/{j}", ref)
                for i, step in enumerate(change.definition.steps)
                for j, ref in enumerate(step.support)
            )
            refs.extend(
                (f"{root}/definition/handoffs/{i}/support/{j}", ref)
                for i, edge in enumerate(change.definition.handoffs)
                for j, ref in enumerate(edge.support)
            )
        if change.episode is not None:
            refs.extend(
                (f"{root}/episode/support/{i}", ref) for i, ref in enumerate(change.episode.support)
            )
        for path, ref in refs:
            statement = statements.get(ref.entry_version_id)
            unknown = statement is None
            if statement is None or (
                ref.quote is not None and resolve_learning_quote(ref.quote, statement) is None
            ):
                message = (
                    "Select an issued observed-State support reference"
                    if unknown
                    else "Support requires an exact issued observed-State quote; "
                    "original Evidence wording is a different support view. Omit quote to select "
                    "the issued State directly."
                )
                raise CapabilityPublicationRejected(
                    message,
                    issues=(
                        {
                            "code": "capability_support_not_issued"
                            if unknown
                            else "capability_support_view_mismatch",
                            "message": message,
                            "path": f"{path}/entry_version_id" if unknown else f"{path}/quote",
                            "entry_version_id": ref.entry_version_id,
                            "support_view": "observed-State",
                        },
                    ),
                )


class CapabilityReview(Contract):
    """Operating-understanding judgment, independent of the question's research effect."""

    disposition: Literal["published", "retained", "not_supported"]
    reason: Text
    observations: Annotated[tuple[CapabilitySupport, ...], Field(min_length=1, max_length=64)]
    capabilities: tuple[CapabilityReference, ...] = ()

    @classmethod
    def from_committed(
        cls, writes: tuple[CapabilityReference, ...], views: tuple["CapabilityView", ...]
    ) -> "CapabilityReview | None":
        """Report committed receipt truth, never infer operational suitability."""
        if not writes:
            return None
        records = {
            CapabilityReference(
                capability_id=v.record.capability_id, version=v.record.version
            ): v.record
            for v in views
        }
        if not set(writes) <= records.keys():
            raise ValueError("Recover the exact committed capability receipts before finalization")
        refs = tuple(
            dict.fromkeys(
                CapabilitySupport(entry_version_id=ref.entry_version_id, quote=ref.quote)
                # Full authored grounding stays in each immutable publication record.
                for write in writes
                for ref in capability_observations(records[write].assessment)[:1]
            )
        )
        return cls(
            disposition="published",
            capabilities=writes,
            observations=refs,
            reason="Reports the exact committed publications. Their immutable assessments retain "
            "the authored operating account, scope and limits; publication does not certify "
            "current availability or execution readiness.",
        )


def capability_observations(
    assessment: CapabilityGrounding | LearningMeaningAssessment,
) -> tuple[CapabilitySupport | LearningObservation, ...]:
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
    # A committed receipt can preserve an earlier definition/assessment while a
    # later question adds an episode or retires the capability. Those exact saved
    # observations belong to the publication's already-authorized historical basis,
    # not to the later question's newly authored State. Other review support still
    # requires the ordinary current-question checks below.
    committed = (
        CapabilityReview.from_committed(writes, views)
        if review.disposition == "published" and writes and review.capabilities == writes
        else None
    )
    committed_support = committed is not None and review.observations == committed.observations
    for ref in review.observations:
        if not committed_support and (
            ref.entry_version_id not in statements
            or (
                ref.quote is not None
                and resolve_learning_quote(ref.quote, statements[ref.entry_version_id]) is None
            )
        ):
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
    # "Published" reports committed receipts, including honest historical/partial maps
    # still marked for review. It does not certify their present execution suitability.
    # Retained is a separate judgment and must still select exact fresh active views.
    eligible = set(writes) if review.disposition == "published" else issued
    if not set(review.capabilities) <= eligible:
        references = sorted((r.capability_id, r.version) for r in eligible)
        raise ValueError(
            "Name exact committed writes for a published review; retained reviews require "
            "exact issued active capabilities without outstanding review. "
            f"Eligible references: {references}. Refresh stale support before retaining it."
        )
    if review.disposition == "not_supported" and (review.capabilities or writes):
        raise ValueError(
            "A not_supported review cannot accompany retained or published capabilities"
        )


def _ordered_capability_changes(
    publication: CapabilityPublication,
) -> tuple[CapabilityChange, ...]:
    """Check/order only the authored local graph; no current-record authority implied."""
    keys = [change.key for change in publication.changes]
    if len(keys) != len(set(keys)):
        raise ValueError("Capability change keys must be unique")
    targets = [change.capability_id for change in publication.changes if change.capability_id]
    if len(targets) != len(set(targets)):
        raise ValueError("Change a capability at most once per publication")
    changes = {change.key: change for change in publication.changes}
    ordered: list[CapabilityChange] = []
    visiting: set[str] = set()
    visited: set[str] = set()

    def visit(key: str) -> None:
        if key in visiting:
            raise ValueError("Capability composition cannot contain a cycle")
        if key in visited:
            return
        visiting.add(key)
        change = changes[key]
        dependencies = set()
        if change.definition is not None:
            for step in change.definition.steps:
                ref = step.component
                if ref is not None and ref.capability_id.startswith("new:"):
                    child_key = ref.capability_id[4:]
                    child = changes.get(child_key)
                    if child is None or child.operation != "create" or ref.version != 1:
                        raise ValueError(
                            "Program component must be an exact issued active capability; "
                            "a new:<key> reference must name a child created in this batch at v1"
                        )
                    dependencies.add(child_key)
        for dependency in sorted(dependencies):
            visit(dependency)
        visiting.remove(key)
        visited.add(key)
        ordered.append(change)

    for key in sorted(changes):
        visit(key)
    return tuple(ordered)


def apply_capability_changes(
    publication: CapabilityPublication,
    *,
    publication_id: str,
    current: Mapping[str, CapabilityRecord],
    issued: Mapping[str, CapabilityRecord],
    statements: Mapping[str, str],
    owner_ids: frozenset[ObjectId],
) -> tuple[CapabilityRecord, ...]:
    """Validate a complete graph, then apply its dependencies before their parents.

    A reported action/practice may support a partial description. Exact quotes cannot
    certify semantic entailment; scope, limits and distinction from desired work matter.
    """
    ordered = _ordered_capability_changes(publication)
    resolved = dict(issued)
    written: set[str] = set()
    result: list[CapabilityRecord] = []
    for change in ordered:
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
        elif change.operation == "retire" and change.assessment is None:
            if change.definition is not None or change.episode is not None:
                raise ValueError("Retirement preserves the historical definition and episodes")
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
                if ref.entry_version_id not in statements or (
                    ref.quote is not None
                    and resolve_learning_quote(ref.quote, statements[ref.entry_version_id]) is None
                ):
                    raise ValueError(
                        "Capability grounding requires exact issued observed-State quotes"
                    )
        if change.operation in {"create", "revise"}:
            if (
                isinstance(assessment, CapabilityGrounding)
                and assessment.basis == "documented_program"
                and not (definition.unknowns or definition.exclusions)
            ):
                raise ValueError(
                    "A documented program requires definition unknowns/exclusions "
                    "separating its described mode and supported prerequisites "
                    "from unproven operation or downstream fulfillment"
                )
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
                            "select its issued reference, or create a child "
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
            # Omitted definition means preserve the exact existing definition.
            # Its support stays in the authorized capability input closure; it is
            # not new authored support merely because the assessment changes.
            support = (
                [ref for step in definition.steps for ref in step.support]
                + [ref for edge in definition.handoffs for ref in edge.support]
                if change.definition is not None
                else []
            )
        else:
            support = []
        definition_version = (
            1 if old is None else old.definition_version + int(definition != old.definition)
        )
        episodes = list(old.episodes if old is not None else ())
        if change.episode is not None:
            if not set(change.episode.step_status) <= {step.key for step in definition.steps}:
                raise ValueError("Episode status must name actual program steps")
            support.extend(change.episode.support)
            episodes = [episode for episode in episodes if episode.key != change.episode.key]
            episodes.append(
                CapabilityEpisodeVersion(
                    **change.episode.model_dump(), definition_version=definition_version
                )
            )
        for observation in support:
            if observation.entry_version_id not in statements or (
                observation.quote is not None
                and resolve_learning_quote(
                    observation.quote, statements[observation.entry_version_id]
                )
                is None
            ):
                raise ValueError(
                    "Program/episode support requires an exact issued observed-State quote"
                )
        record = CapabilityRecord(
            read_coverage=publication.read_coverage or (old.read_coverage if old else None),
            capability_id=identifier,
            version=1 if old is None else old.version + 1,
            definition_version=definition_version,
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


def bind_legacy_episode_versions(
    record: CapabilityRecord, history: tuple[CapabilityRecord, ...]
) -> CapabilityRecord:
    """Recover origin from immutable versions for a NEW write; never rewrite old receipts.

    A retained legacy episode binds to its first appearance in the latest uninterrupted
    equal-payload run. Missing history stays explicitly unversioned/unknown.
    """
    origins: dict[str, CapabilityEpisodeVersion] = {}
    previous: dict[str, CapabilityEpisode] = {}
    for version in sorted(history, key=lambda value: value.version):
        if version.capability_id != record.capability_id or version.version > record.version:
            continue
        present = {}
        for episode in version.episodes:
            present[episode.key] = episode
            if isinstance(episode, CapabilityEpisodeVersion):
                origins[episode.key] = episode
            elif previous.get(episode.key) != episode:
                origins[episode.key] = CapabilityEpisodeVersion(
                    **episode.model_dump(), definition_version=version.definition_version
                )
        origins = {key: value for key, value in origins.items() if key in present}
        previous = present
    return record.model_copy(
        update={
            "episodes": tuple(
                episode
                if isinstance(episode, CapabilityEpisodeVersion)
                else origins.get(episode.key, episode)
                for episode in record.episodes
            )
        }
    )


CAPABILITY_GUIDANCE = """CAPABILITY MAPPING IS INDEPENDENT OF SCIENTIFIC CLAIM ADMISSION
Capability assessment, program/episode support and capability_review observations select an
issued observed-State entry with {entry_version_id}. You need not reproduce its wording.
If you include a legacy quote, it must quote that State, not its original Evidence source.
Scientific assessment and human-routing observation contracts still require their own quotes.
For revise, episode or retire, select the exact issued C reference as target. The host binds
its provider/version and publication identity. Author only the applicable changed meaning.
Retire needs only the target and preserves its historical definition, assessment and episodes.
Stored episodes carry a host-bound definition_version: interpret their step keys against that
version, not a later program. An unversioned legacy episode has unknown definition provenance.
Author only episode content; the host assigns its definition version.
Capabilities describe bounded work the company has performed, reports as existing practice,
or documents as a design/procedure with operation explicitly unproven;
Goals describe desired change. Before settling a selected question, review what supported work
mechanics can already be made legible, even when the question still needs an investigation or no
scientific belief is warranted. If none was published, record retained/not_supported in
capability_review. After publication omit that field; the host binds its committed receipts.
Read existing
capabilities before creating or changing one. Do not create duplicates or select a quota.
Review granularity within supported work, not just connections between different dated programs.
A macro describes a bounded outcome delivered by useful sub-capabilities. When sub-work has its
own supported inputs, output and responsibility or decision boundary, expose it as a capability
and reference it from the parent. Keep trivial local actions inline. Do not create aliases of the
same ability or split every step just to fill a hierarchy. Evidence for a bounded sequence may
support both its overall program and its sub-work; this does not claim independent repeated cases.
Do not join separate dated programs without supported composition, but do not require a complete
company Goal before describing a partial macro. The host orders dependencies; a parent in the same
batch can select component="new:<child change key>". Existing children use their issued C
references; the host binds their exact versions. Explain retained inline granularity when no useful
supported sub-capability exists. Never fabricate a relationship merely to produce a macro.
Operating function, episode, evidence status are separate. The definition describes useful work:
its inputs, actions, terminal output, actors and supported decision/handoff relationships.
The episode records dated performance and partial downstream progress. Grounding carries the
reported/unverified basis. Do not substitute "report that someone did X" for the underlying X;
use a reporting capability when reporting itself is the supported function. Keep unrelated
same-person activities separate unless evidence connects their outputs and inputs; no hierarchy
or publication quota is required. A not_supported review is valid when no useful work map emerges.
Before publishing, use the existing working account to reconcile each outcome and unknown with
relevant already-read observations, including later progress by other actors. This is not a
verdict for every record or a request for another scan. For example, an applied database change
and explorer setup handoff followed by a colleague's reported public exposure support both the
handoff and that later progress. Preserve public exposure in the episode; keep functional
validation, exact handoff completion and causation unverified when unsupported. Do not collapse
these distinct facts into "outcome unknown" or upgrade them into verified end-to-end success.
Compose exact micro capabilities only where supported. One reported action or described practice
can support a partial program with explicit scope/limits; multiple cases, falsification, novelty
and reliability proof remain requirements of scientific claims, not descriptive work mapping.
Use documented_program when the support describes an architecture, proposed or documented
procedure without establishing its operation. Keep source-supported deployment/mode/compatibility
prerequisites in definition.conditions; leave it empty when no prerequisite is established.
Keep unproven operation/downstream work in definition.unknowns or
exclusions. Do not hide these qualifications only in the working explanation or assessment.
For example, a private commitment-only implementation and a full-data-availability design must
remain distinct; a proof failure does not establish successful proving. Name and outcome must
stop at the last supported step: submitting an account update is not its acceptance/commitment.
A parent must retain material child conditions and limitations; composition cannot upgrade the
child's evidence basis or extend its supported terminal output.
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
