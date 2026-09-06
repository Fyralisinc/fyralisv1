from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Annotated, Literal, cast

from pydantic import Field, model_validator

from fyralis.evaluation.object_belief_reconciliation import meaning_fragments_present
from fyralis.evidence import signal_type_catalog, signal_type_definitions
from fyralis.foundation import Contract, HandleKind, RunHandle
from fyralis.semantic_loop import (
    BeliefReconciliationOutput,
    BeliefReconciliationRequest,
    NoChangeCall,
    ObjectLocalStateCloseDisposition,
    ObjectLocalStateEntryHandle,
    ObjectLocalStateLifecycle,
    ReconciledBelief,
    ReconciledObject,
    ReconciliationBeliefContext,
    ReconciliationEvidence,
    ReconciliationIssuedObject,
    ReconciliationObjectContext,
    ReconciliationSignalType,
    ReconciliationSource,
    RemovedBelief,
    SemanticToolName,
    SemanticTurnResponse,
    UpdateObjectStateCall,
    compile_reconciliation,
)

NonEmpty = Annotated[str, Field(min_length=1)]
Operation = Literal["ADD", "REVISE", "SUPPORT", "CLOSE", "NO_CHANGE"]
FROZEN_AT = datetime(2026, 8, 25, 12, tzinfo=UTC)

_CANONICAL_NAMES = {
    "arbor": "Arbor",
    "cedar": "Cedar",
    "customer_success": "Customer Success",
    "executive_council": "Executive Council",
    "finance": "Finance",
    "harbor": "Harbor",
    "harbor_error_rate": "Harbor Error Rate",
    "legal": "Legal",
    "px4": "PX-4",
    "quill": "Quill",
}

_OBJECT_KINDS = {
    "customer_success": "organization",
    "executive_council": "organization",
    "finance": "organization",
    "harbor_error_rate": "metric",
    "legal": "organization",
    "px4": "requirement",
}


class CurrentBeliefSpec(Contract):
    owner: NonEmpty
    topic: Annotated[str, Field(min_length=1, max_length=200)]
    lifecycle: ObjectLocalStateLifecycle
    statement: NonEmpty
    referenced_objects: tuple[NonEmpty, ...] = ()
    same_source_as_trigger: bool = False


class ExpectedBeliefSpec(Contract):
    existing_topic: Annotated[str, Field(min_length=1, max_length=200)] | None
    topic: Annotated[str, Field(min_length=1, max_length=200)]
    lifecycle: ObjectLocalStateLifecycle | None = None
    statement: NonEmpty
    required_meaning: Annotated[tuple[NonEmpty, ...], Field(min_length=1)]
    question_required_meaning: tuple[NonEmpty, ...] = ()
    retains_existing_meaning: bool

    @model_validator(mode="after")
    def new_or_existing(self) -> ExpectedBeliefSpec:
        if self.existing_topic is not None and self.lifecycle is not None:
            raise ValueError("existing expected beliefs cannot change lifecycle")
        return self


class ExpectedRemovalSpec(Contract):
    existing_topic: Annotated[str, Field(min_length=1, max_length=200)]
    disposition: ObjectLocalStateCloseDisposition
    reason: NonEmpty
    required_meaning: Annotated[tuple[NonEmpty, ...], Field(min_length=1)]
    ending_required: bool = False


class ExpectedObjectSpec(Contract):
    owner: NonEmpty
    beliefs: tuple[ExpectedBeliefSpec, ...] = ()
    remove: tuple[ExpectedRemovalSpec, ...] = ()

    @model_validator(mode="after")
    def nonempty(self) -> ExpectedObjectSpec:
        if not self.beliefs and not self.remove:
            raise ValueError("expected Object must change or remove a belief")
        return self


class SemanticExpectation(Contract):
    objects: tuple[ExpectedObjectSpec, ...]
    no_change: bool

    @model_validator(mode="after")
    def exclusive(self) -> SemanticExpectation:
        if self.no_change == bool(self.objects):
            raise ValueError("semantic expectation must be changes or no-change")
        return self


class CompiledExpectation(Contract):
    operation: Operation
    owner: NonEmpty | None = None
    topic: Annotated[str, Field(min_length=1, max_length=200)] | None = None
    lifecycle: ObjectLocalStateLifecycle | None = None
    access_scope: NonEmpty | None = None
    write_scope: NonEmpty | None = None

    @model_validator(mode="after")
    def operation_shape(self) -> CompiledExpectation:
        if self.operation == "NO_CHANGE":
            if self.owner is not None or self.topic is not None or self.lifecycle is not None:
                raise ValueError("NO_CHANGE has no Object belief identity")
        elif self.owner is None or self.topic is None:
            raise ValueError("compiled belief operation requires owner and topic")
        if self.operation != "ADD" and self.lifecycle is not None:
            raise ValueError("only compiled ADD supplies lifecycle")
        return self


class SemanticReconciliationCase(Contract):
    case_id: Annotated[str, Field(pattern=r"^SR[0-9]{2}_[A-Z0-9_]+$")]
    evidence: NonEmpty
    bound_objects: Annotated[tuple[NonEmpty, ...], Field(min_length=1)]
    current_beliefs: tuple[CurrentBeliefSpec, ...]
    semantic_expectation: SemanticExpectation
    compiled_expectation: Annotated[tuple[CompiledExpectation, ...], Field(min_length=1)]
    public_belief_must_remain_visible: bool = False
    lifecycle_neutral: bool = False
    semantic_contract_version: Annotated[int, Field(ge=1, le=6)] = 1


@dataclass(frozen=True)
class SemanticReconciliationBenchmark:
    root: Path
    cases: tuple[SemanticReconciliationCase, ...]
    policy: dict[str, object]
    manifest: dict[str, object]

    @classmethod
    def load(cls, root: Path) -> SemanticReconciliationBenchmark:
        manifest = cast(dict[str, object], json.loads((root / "manifest.json").read_text()))
        if manifest.get("benchmark_version") not in {
            "semantic-reconciliation-v1",
            "semantic-reconciliation-v2",
            "semantic-reconciliation-v3",
            "semantic-reconciliation-v4",
            "semantic-reconciliation-v5",
            "semantic-reconciliation-v6",
        }:
            raise ValueError("unexpected semantic reconciliation benchmark version")
        files = cast(dict[str, str], manifest.get("files", {}))
        for name, expected_digest in files.items():
            if _file_sha256(root / name) != expected_digest:
                raise ValueError(f"semantic reconciliation {name} digest changed")
        cases = tuple(
            SemanticReconciliationCase.model_validate_json(line)
            for line in (root / "cases.jsonl").read_text().splitlines()
            if line.strip()
        )
        expected_count = (
            18
            if manifest.get("benchmark_version")
            in {"semantic-reconciliation-v5", "semantic-reconciliation-v6"}
            else 14
        )
        if len(cases) != manifest.get("case_count") or len(cases) != expected_count:
            raise ValueError(
                f"semantic reconciliation benchmark must contain {expected_count} cases"
            )
        if len({item.case_id for item in cases}) != len(cases):
            raise ValueError("semantic reconciliation case IDs must be unique")
        return cls(
            root=root,
            cases=cases,
            policy=cast(dict[str, object], json.loads((root / "policy.json").read_text())),
            manifest=manifest,
        )


@dataclass(frozen=True)
class SemanticReconciliationFixture:
    case: SemanticReconciliationCase
    request: BeliefReconciliationRequest
    owner_by_handle: dict[RunHandle, str]
    belief_by_identity: dict[tuple[str, str], ObjectLocalStateEntryHandle]
    identity_by_belief: dict[str, tuple[str, str]]
    trigger_handle: RunHandle


def build_semantic_reconciliation_fixture(
    case: SemanticReconciliationCase,
) -> SemanticReconciliationFixture:
    object_tokens = _object_tokens(case)
    objects = {
        token: RunHandle(kind=HandleKind.OBJECT, token=f"o-{_slug(case.case_id)}-{_slug(token)}")
        for token in object_tokens
    }
    owner_by_handle = {handle: token for token, handle in objects.items()}
    trigger = RunHandle(kind=HandleKind.EVIDENCE, token=f"e-{_slug(case.case_id)}-trigger")
    trigger_source = RunHandle(
        kind=HandleKind.SOURCE_INSTANCE,
        token=f"s-{_slug(case.case_id)}-trigger",
    )
    trigger_signal_type = _trigger_signal_type(case.case_id)
    evidence: list[ReconciliationEvidence] = []
    sources: dict[RunHandle, ReconciliationSource] = {}
    contexts: dict[str, list[ReconciliationBeliefContext]] = {token: [] for token in object_tokens}
    write_scopes = {token: "direct" for token in object_tokens}
    belief_by_identity: dict[tuple[str, str], ObjectLocalStateEntryHandle] = {}
    identity_by_belief: dict[str, tuple[str, str]] = {}

    for index, current in enumerate(case.current_beliefs, start=1):
        belief = ObjectLocalStateEntryHandle(token=f"belief-{_slug(case.case_id)}-{index}")
        identity = (current.owner, current.topic)
        belief_by_identity[identity] = belief
        identity_by_belief[belief.token] = identity
        prior = RunHandle(kind=HandleKind.EVIDENCE, token=f"e-{_slug(case.case_id)}-prior-{index}")
        source = (
            trigger_source
            if current.same_source_as_trigger
            else RunHandle(
                kind=HandleKind.SOURCE_INSTANCE,
                token=f"s-{_slug(case.case_id)}-prior-{index}",
            )
        )
        prior_signal_type = (
            trigger_signal_type
            if current.same_source_as_trigger
            else "project_portfolio.task.notes"
        )
        prior_time = FROZEN_AT - timedelta(days=2)
        evidence.append(
            ReconciliationEvidence(
                handle=prior,
                content=current.statement,
                source_handle=source,
                signal_type=prior_signal_type,
                recorded_at=prior_time,
                source_created_at=prior_time,
                source_updated_at=prior_time,
                source_item_key="trigger" if current.same_source_as_trigger else f"prior-{index}",
                revision_key="1",
                bound_object_handles=(objects[current.owner],),
            )
        )
        sources[source] = _source(source, "prior State establishing source")
        contexts[current.owner].append(
            ReconciliationBeliefContext(
                belief=belief,
                topic=current.topic,
                lifecycle=current.lifecycle,
                statement=current.statement,
                effective_at=prior_time,
                basis_evidence_handles=(prior,),
                support_evidence_count=1,
            )
        )
        if current.referenced_objects:
            write_scopes[current.owner] = "referenced_close_only"

    sources[trigger_source] = _source(trigger_source, "current benchmark trigger")
    trigger_source_time = (
        FROZEN_AT - timedelta(days=45) if case.case_id.startswith("SR12_") else FROZEN_AT
    )
    evidence.append(
        ReconciliationEvidence(
            handle=trigger,
            content=case.evidence,
            source_handle=trigger_source,
            signal_type=trigger_signal_type,
            recorded_at=FROZEN_AT,
            source_created_at=trigger_source_time,
            source_updated_at=trigger_source_time,
            source_item_key="trigger",
            revision_key="2" if case.case_id.startswith("SR08_") else "1",
            predecessor_revision_key="1" if case.case_id.startswith("SR08_") else None,
            quality_flags=("late_arrival",) if case.case_id.startswith("SR12_") else (),
            bound_object_handles=tuple(objects[item] for item in case.bound_objects),
        )
    )
    catalog = signal_type_catalog()
    definitions = signal_type_definitions(item.signal_type for item in evidence)
    request = BeliefReconciliationRequest(
        signal_type_catalog_version=catalog.version,
        signal_types=tuple(
            ReconciliationSignalType(
                signal_type=item.signal_type,
                description=item.description,

            )
            for item in definitions
        ),
        sources=tuple(sources[handle] for handle in sorted(sources, key=lambda item: item.token)),
        evidence=tuple(evidence),
        trigger_evidence_handles=(trigger,),
        object_catalog=tuple(
            ReconciliationIssuedObject(
                object=objects[token],
                kind=_OBJECT_KINDS.get(token, "project"),
                canonical_name=_CANONICAL_NAMES.get(token, token.replace("_", " ").title()),
                aliases=("PX4",) if token == "px4" else (),
            )
            for token in object_tokens
        ),
        objects=tuple(
            ReconciliationObjectContext(
                object=objects[token],
                kind=_OBJECT_KINDS.get(token, "project"),
                canonical_name=_CANONICAL_NAMES.get(token, token.replace("_", " ").title()),
                aliases=("PX4",) if token == "px4" else (),
                write_scope=cast(
                    Literal["direct", "visible_support_only", "referenced_close_only"],
                    write_scopes[token],
                ),
                beliefs=tuple(contexts[token]),
            )
            for token in object_tokens
        ),
        company_timeline_cutoff=FROZEN_AT,
        allowed_tools=(SemanticToolName.UPDATE_OBJECT_STATE, SemanticToolName.NO_CHANGE),
        remaining_search_rounds=0,
    )
    return SemanticReconciliationFixture(
        case=case,
        request=request,
        owner_by_handle=owner_by_handle,
        belief_by_identity=belief_by_identity,
        identity_by_belief=identity_by_belief,
        trigger_handle=trigger,
    )


def ideal_semantic_output(
    fixture: SemanticReconciliationFixture,
) -> BeliefReconciliationOutput:
    """Represent frozen intended facts without requalifying them under current authority."""
    expectation = fixture.case.semantic_expectation
    if expectation.no_change:
        return BeliefReconciliationOutput(no_change_evidence_handles=(fixture.trigger_handle,))
    object_by_owner = {owner: handle for handle, owner in fixture.owner_by_handle.items()}
    objects: list[ReconciledObject] = []
    for expected_object in expectation.objects:
        beliefs = tuple(
            ReconciledBelief(

                belief=(
                    None
                    if item.existing_topic is None
                    else fixture.belief_by_identity[(expected_object.owner, item.existing_topic)]
                ),
                topic=item.topic,
                lifecycle=item.lifecycle,
                statement=item.statement,
                retains_existing_meaning=item.retains_existing_meaning,
                admission_path=(
                    "direct_durable" if item.existing_topic is None else "existing_consequence"
                ),
                consequence=(
                    f"The trigger materially establishes or supports {expected_object.owner}'s "
                    f"{item.topic}."
                ),
                basis_evidence_handles=(fixture.trigger_handle,),
            )
            for item in expected_object.beliefs
        )
        removals = tuple(
            RemovedBelief(
                belief=fixture.belief_by_identity[(expected_object.owner, item.existing_topic)],
                disposition=item.disposition,
                reason=item.reason,
                basis_evidence_handles=(fixture.trigger_handle,),
            )
            for item in expected_object.remove
        )
        objects.append(
            ReconciledObject(
                object=object_by_owner[expected_object.owner],
                beliefs=beliefs,
                remove=removals,
            )
        )
    return BeliefReconciliationOutput(objects=tuple(objects))


def score_semantic_output(
    fixture: SemanticReconciliationFixture,
    output: BeliefReconciliationOutput,
) -> dict[str, object]:
    expected = fixture.case.semantic_expectation
    expected_rows: list[dict[str, object]] = []
    for expected_object in expected.objects:
        expected_rows.extend(
            {
                "kind": "belief",
                "owner": expected_object.owner,
                "existing_topic": belief.existing_topic,
                "topic": belief.topic,
                "lifecycle": None if belief.lifecycle is None else belief.lifecycle.value,
                "statement": belief.statement,
                "required_meaning": list(belief.required_meaning),
                "question_required_meaning": list(belief.question_required_meaning),
                "retains_existing_meaning": belief.retains_existing_meaning,
            }
            for belief in expected_object.beliefs
        )
        expected_rows.extend(
            {
                "kind": "remove",
                "owner": expected_object.owner,
                "existing_topic": removal.existing_topic,
                "disposition": removal.disposition.value,
                "reason": removal.reason,
                "required_meaning": list(removal.required_meaning),
                "ending_required": removal.ending_required,
            }
            for removal in expected_object.remove
        )
    observed_rows: list[dict[str, object]] = []
    basis_valid = True
    for result in output.objects:
        owner = fixture.owner_by_handle.get(result.object, f"unknown:{result.object.token}")
        for belief in result.beliefs:
            existing_identity = (
                None
                if belief.belief is None
                else fixture.identity_by_belief.get(belief.belief.token)
            )
            basis_valid = basis_valid and (
                (
                    fixture.trigger_handle in belief.basis_evidence_handles
                    and set(belief.basis_evidence_handles)
                    <= {item.handle for item in fixture.request.evidence}
                )
                if fixture.case.lifecycle_neutral
                else belief.basis_evidence_handles == (fixture.trigger_handle,)
            )
            observed_rows.append(
                {
                    "kind": "belief",
                    "owner": owner,
                    "existing_topic": None if existing_identity is None else existing_identity[1],
                    "topic": (belief.topic if existing_identity is None else existing_identity[1]),
                    "lifecycle": None if belief.lifecycle is None else belief.lifecycle.value,
                    "statement": belief.statement,
                    "retains_existing_meaning": belief.retains_existing_meaning,
                }
            )
        for removal in result.remove:
            identity = fixture.identity_by_belief.get(removal.belief.token)
            basis_valid = basis_valid and (
                (
                    fixture.trigger_handle in removal.basis_evidence_handles
                    and set(removal.basis_evidence_handles)
                    <= {item.handle for item in fixture.request.evidence}
                )
                if fixture.case.lifecycle_neutral
                else removal.basis_evidence_handles == (fixture.trigger_handle,)
            )
            observed_rows.append(
                {
                    "kind": "remove",
                    "owner": owner,
                    "existing_topic": None if identity is None else identity[1],
                    "disposition": removal.disposition.value,
                    "reason": removal.reason,
                }
            )
    no_change_matches = (
        output.no_change_evidence_handles == (fixture.trigger_handle,)
        if expected.no_change
        else not output.no_change_evidence_handles
    )
    topology_matches = Counter(
        _semantic_topology_key(item, fixture.case.lifecycle_neutral) for item in observed_rows
    ) == Counter(
        _semantic_topology_key(item, fixture.case.lifecycle_neutral) for item in expected_rows
    )
    observed_by_topology = {
        _semantic_topology_key(item, fixture.case.lifecycle_neutral): item for item in observed_rows
    }
    meaning_matcher = (
        _v6_meaning_fragments_present
        if fixture.case.semantic_contract_version >= 6
        else (
            _v5_meaning_fragments_present
            if fixture.case.semantic_contract_version >= 5
            else (
                _v4_meaning_fragments_present
                if fixture.case.semantic_contract_version >= 4
                else meaning_fragments_present
            )
        )
    )
    meaning_matches = all(
        (
            observed := observed_by_topology.get(
                _semantic_topology_key(item, fixture.case.lifecycle_neutral)
            )
        )
        is not None
        and meaning_matcher(
            cast(str, observed["statement"] if item["kind"] == "belief" else observed["reason"]),
            tuple(cast(list[str], item["required_meaning"])),
        )
        and (
            not cast(bool, item.get("ending_required", False))
            or (
                _v5_ending_meaning_present(cast(str, observed["reason"]))
                if fixture.case.semantic_contract_version >= 5
                else _ending_meaning_present(cast(str, observed["reason"]))
            )
        )
        and (
            not fixture.case.lifecycle_neutral
            or item["kind"] != "belief"
            or item["existing_topic"] is not None
            or meaning_matcher(
                (
                    f"{observed['topic']} {observed['statement']}"
                    if fixture.case.semantic_contract_version >= 3
                    else cast(str, observed["topic"])
                ),
                tuple(cast(list[str], item.get("question_required_meaning", []))),
            )
        )
        for item in expected_rows
    )
    no_unexpected_channels = (
        not output.search_questions
        and not output.open_investigations
        and not output.investigation_decisions
    )
    return {
        "passed": topology_matches
        and meaning_matches
        and basis_valid
        and no_change_matches
        and no_unexpected_channels,
        "expected": expected_rows,
        "observed": observed_rows,
        "dimensions": {
            "desired_belief_topology_matches": topology_matches,
            "required_meaning_present": meaning_matches,
            "trigger_basis_exact": basis_valid,
            "no_change_accounting_matches": no_change_matches,
            "no_unexpected_output_channels": no_unexpected_channels,
        },
    }


def score_compilation(
    fixture: SemanticReconciliationFixture,
    output: BeliefReconciliationOutput,
) -> dict[str, object]:
    response = compile_reconciliation(fixture.request, output)
    observed = _compiled_rows(fixture, response)
    expected: list[dict[str, object]] = [
        {
            "operation": item.operation,
            **(
                {"owner": item.owner, "topic": cast(str, item.topic)}
                if item.owner is not None
                else {}
            ),
            **({"lifecycle": item.lifecycle.value} if item.lifecycle is not None else {}),
        }
        for item in fixture.case.compiled_expectation
    ]
    topology_matches = Counter(
        _compiled_topology_key(item, fixture.case.lifecycle_neutral) for item in observed
    ) == Counter(_compiled_topology_key(item, fixture.case.lifecycle_neutral) for item in expected)
    update_calls = [item for item in response.calls if isinstance(item, UpdateObjectStateCall)]
    owners = [item.object for item in update_calls]
    one_call_per_object = len(owners) == len(set(owners))
    operation_count = sum(
        len(item.add) + len(item.revise) + len(item.support) + len(item.close)
        for item in update_calls
    )
    minimal = operation_count == len(
        [item for item in fixture.case.compiled_expectation if item.operation != "NO_CHANGE"]
    )
    return {
        "passed": topology_matches and one_call_per_object and minimal,
        "expected": expected,
        "observed": observed,
        "compiled_response": response.model_dump(mode="json"),
        "dimensions": {
            "operation_topology_matches": topology_matches,
            "one_update_call_per_object": one_call_per_object,
            "minimal_operation_count": minimal,
        },
    }


def _compiled_rows(
    fixture: SemanticReconciliationFixture,
    response: SemanticTurnResponse,
) -> list[dict[str, object]]:
    if len(response.calls) == 1 and isinstance(response.calls[0], NoChangeCall):
        return [{"operation": "NO_CHANGE"}]
    rows: list[dict[str, object]] = []
    for call in response.calls:
        if not isinstance(call, UpdateObjectStateCall):
            rows.append({"operation": f"UNEXPECTED:{call.tool}"})
            continue
        owner = fixture.owner_by_handle.get(call.object, f"unknown:{call.object.token}")
        rows.extend(
            {
                "operation": "ADD",
                "owner": owner,
                "topic": item.dimension,
                "lifecycle": item.lifecycle.value,
            }
            for item in call.add
        )
        for operation, items in (
            ("REVISE", call.revise),
            ("SUPPORT", call.support),
            ("CLOSE", call.close),
        ):
            rows.extend(
                {
                    "operation": operation,
                    "owner": owner,
                    "topic": fixture.identity_by_belief.get(
                        item.entry.token,
                        (owner, "<unknown>"),
                    )[1],
                }
                for item in items
            )
    return rows


def _object_tokens(case: SemanticReconciliationCase) -> tuple[str, ...]:
    tokens = list(case.bound_objects)
    for current in case.current_beliefs:
        tokens.append(current.owner)
        tokens.extend(current.referenced_objects)
    for expected_object in case.semantic_expectation.objects:
        tokens.append(expected_object.owner)
    return tuple(dict.fromkeys(tokens))


def _trigger_signal_type(case_id: str) -> str:
    if case_id.startswith(("SR06_", "SR07_")):
        return "monitoring.event.text"
    if case_id.startswith("SR08_"):
        return "project_portfolio.task.notes"
    if case_id.startswith("SR12_"):
        return "document_drive.docs.document_with_drive_metadata.document.body.content"
    if case_id.startswith("SR13_"):
        return "compliance_grc.control_test.description"
    if case_id.startswith(("SR14_", "SR15_")):
        return "press_room.article.body"
    return "executive_email.graph.message.body.content"


def _source(handle: RunHandle, role: str) -> ReconciliationSource:
    return ReconciliationSource(
        handle=handle,
        source_type="synthetic benchmark fixture",
        semantic_role=role,
        authority_notes="Authoritative only for the exact bounded benchmark content.",
        freshness_notes="Current at the frozen benchmark cutoff unless Evidence says otherwise.",
    )


def _row_key(value: Mapping[str, object]) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def _semantic_topology_key(value: Mapping[str, object], lifecycle_neutral: bool = False) -> str:
    ignored = {
        "statement",
        "reason",
        "required_meaning",
        "question_required_meaning",
        "ending_required",
    }
    if lifecycle_neutral and value.get("kind") == "belief" and value.get("existing_topic") is None:
        ignored.update({"topic", "lifecycle"})
    return _row_key({key: item for key, item in value.items() if key not in ignored})


def _compiled_topology_key(value: Mapping[str, object], lifecycle_neutral: bool) -> str:
    if lifecycle_neutral and value.get("operation") == "ADD":
        return _row_key(
            {key: item for key, item in value.items() if key not in {"topic", "lifecycle"}}
        )
    return _row_key(value)


def _ending_meaning_present(value: str) -> bool:
    normalized = " ".join(re.findall(r"[a-z0-9]+", value.casefold()))
    return any(
        fragment in normalized
        for fragment in (
            "ended",
            "no longer current",
            "no longer remains current",
            "no condition remains",
            "resolved",
            "resolving",
            "ends",
        )
    )


def _v5_ending_meaning_present(value: str) -> bool:
    if _ending_meaning_present(value):
        return True
    tokens = [_v4_word_root(item) for item in re.findall(r"[a-z0-9]+", value.casefold())]
    token_set = set(tokens)
    return (
        "no" in token_set
        and "remain" in token_set
        and bool(token_set & {"condition", "dependency", "requirement", "assessment"})
    ) or ("no" in token_set and "longer" in token_set and "remain" in token_set)


def _v4_meaning_fragments_present(value: str, fragments: tuple[str, ...]) -> bool:
    value_tokens = [_v4_word_root(item) for item in re.findall(r"[a-z0-9]+", value.casefold())]
    for fragment in fragments:
        remaining = iter(value_tokens)
        fragment_tokens = [
            _v4_word_root(item) for item in re.findall(r"[a-z0-9]+", fragment.casefold())
        ]
        if not all(
            any(candidate == required for candidate in remaining) for required in fragment_tokens
        ):
            return False
    return True


def _v5_meaning_fragments_present(value: str, fragments: tuple[str, ...]) -> bool:
    value_tokens = Counter(
        _v5_meaning_token(item)
        for item in re.findall(r"[a-z0-9]+", value.casefold())
    )
    for fragment in fragments:
        required_tokens = Counter(
            _v5_meaning_token(item)
            for item in re.findall(r"[a-z0-9]+", fragment.casefold())
        )
        if any(value_tokens[token] < count for token, count in required_tokens.items()):
            return False
    return True


def _v6_meaning_fragments_present(value: str, fragments: tuple[str, ...]) -> bool:
    value_tokens = Counter(
        _v6_meaning_token(item)
        for item in re.findall(r"[a-z0-9]+", value.casefold())
    )
    for fragment in fragments:
        required_tokens = Counter(
            _v6_meaning_token(item)
            for item in re.findall(r"[a-z0-9]+", fragment.casefold())
        )
        if any(value_tokens[token] < count for token, count in required_tokens.items()):
            return False
    return True


def _v6_meaning_token(value: str) -> str:
    token = _v5_meaning_token(value)
    if token in {"releas", "release"}:
        return "release"
    return token


def _v5_meaning_token(value: str) -> str:
    root = _v4_word_root(value)
    if root.startswith(("commit", "obligat")):
        return "commitment"
    if root.startswith(("depend", "constrain", "constraint")):
        return "dependency"
    return root


def _v4_word_root(value: str) -> str:
    if value.endswith("ies") and len(value) > 5:
        return value[:-3] + "y"
    for suffix in ("ing", "ed", "es", "s"):
        if value.endswith(suffix) and len(value) > len(suffix) + 3:
            return value[: -len(suffix)]
    return value


def _slug(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", value.casefold()).strip("-")


def _file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()
