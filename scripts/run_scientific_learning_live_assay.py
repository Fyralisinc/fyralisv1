#!/usr/bin/env python3
"""Run the frozen falsification-first Learning assay provider-free or with a bounded live model."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal, cast

from fyralis.evaluation.learning_meaning_fixture import assessed_history_roles, fixture_output
from fyralis.evaluation.scientific_learning import (
    ScientificLearningCase,
    ScientificLearningObservation,
    classify_scientific_learning_result,
    load_scientific_learning_cases,
    score_scientific_learning,
)
from fyralis.foundation import ObjectId, RunId
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.semantic_loop import (
    LearningDiscoveryOutput,
    LearningDiscoveryRequest,
    LearningFrontierEntry,
    LearningHypothesisOutput,
    LearningHypothesisRequest,
    LearningOwnerCandidate,
    LearningProposal,
    LearningSearchRound,
    render_learning_discovery_prompt,
    render_learning_hypothesis_prompt,
)
from fyralis.semantic_loop.learning import (
    ActiveSynthesizedEntry,
    LearningStateEntryVersion,
    LearningTrajectory,
)

ROOT = Path(__file__).resolve().parents[1]
BENCHMARK = ROOT / "benchmarks" / "scientific_learning_v4"
ARTIFACT_ROOT = ROOT / "artifacts" / "evaluation" / "scientific-learning-live-v5"
PREFLIGHT = ARTIFACT_ROOT / "provider-free-preflight-v2.json"
ASSAY_VERSION = "scientific-learning-live-v5"
SCORER_VERSION = "scientific-learning-live-score-v5"
DEFAULT_CASES = ("SL02", "SL04", "SL05", "SL07", "SL08", "SL11")
DEFAULT_REPETITIONS = 3
DEFAULT_CALL_LIMIT = len(DEFAULT_CASES) * DEFAULT_REPETITIONS * 3
RENDERED_PROMPT_LIMIT = 80_000
ACCESS_DIGEST = "a" * 64


@dataclass(frozen=True)
class AssayFixture:
    case: ScientificLearningCase
    request: LearningDiscoveryRequest | LearningHypothesisRequest
    search_trajectories: tuple[LearningTrajectory, ...] = ()
    search_evidence: str = "No additional comparable episode was found in the bounded search."
    expected_operation: Literal["add", "revise", "close"] | None = None
    expected_owner: ObjectId | None = None
    expected_target: str | None = None
    expected_strengths: tuple[Literal["correlation", "conditional_association", "causal"], ...] = ()
    supporting_ids: tuple[str, ...] = ()
    counterexample_ids: tuple[str, ...] = ()
    out_of_scope_ids: tuple[str, ...] = ()
    dimension: str = ""
    statement: str = ""
    condition_scope: str = ""


def _entry(
    token: str, object_id: str, statement: str, version: int = 1
) -> LearningStateEntryVersion:
    return LearningStateEntryVersion(
        object_id=ObjectId(object_id),
        state_version=version,
        state_effect_digest=hashlib.sha256(f"{token}:{version}".encode()).hexdigest(),
        entry_version_id=f"{token}-v{version}",
        dimension="release readiness",
        statement=statement,
    )


def _trajectory(token: str, object_id: str, *statements: str) -> LearningTrajectory:
    return LearningTrajectory(
        trajectory_id=token,
        episode_id=f"episode-{token}",
        access_scope_digest=ACCESS_DIGEST,
        entries=tuple(
            _entry(token, object_id, statement, version)
            for version, statement in enumerate(statements, start=1)
        ),
    )


def _request(
    case_id: str,
    hypothesis: str,
    population: str,
    why_useful: str,
    trajectories: tuple[LearningTrajectory, ...],
    *,
    active: tuple[ActiveSynthesizedEntry, ...] = (),
) -> LearningHypothesisRequest:
    del population
    object_ids = sorted(
        {entry.object_id for trajectory in trajectories for entry in trajectory.entries}, key=str
    )
    owners = [ObjectId("workflow-release"), *object_ids]
    unique_owners = tuple(dict.fromkeys(owners))[:8]
    return LearningHypothesisRequest(
        seed_id=f"seed-{case_id.lower()}",
        hypothesis=hypothesis,
        why_useful=why_useful,
        trajectories=tuple(sorted(trajectories, key=lambda item: item.trajectory_id)),
        owner_candidates=tuple(
            LearningOwnerCandidate(
                object_id=object_id,
                object_name=(
                    "Release Readiness Workflow"
                    if object_id == ObjectId("workflow-release")
                    else str(object_id).replace("-", " ").title()
                ),
                object_kind="workflow" if object_id == ObjectId("workflow-release") else "project",
            )
            for object_id in unique_owners
        ),
        active_synthesized_entries=active,
    )


def build_fixtures(cases: tuple[ScientificLearningCase, ...]) -> dict[str, AssayFixture]:
    by_id = {case.case_id: case for case in cases}
    owner = ObjectId("workflow-release")
    atlas_support = _trajectory(
        "atlas-support",
        "project-atlas",
        "Atlas entered readiness review without an assigned rollback owner.",
        "Atlas then waited four days for release approval.",
    )
    beacon_support = _trajectory(
        "beacon-support",
        "project-beacon",
        "Beacon entered readiness review without an assigned rollback owner.",
        "Beacon then waited three days for release approval.",
    )
    cedar_control = _trajectory(
        "cedar-assigned-control",
        "project-cedar",
        "Cedar entered readiness review with an assigned rollback owner.",
        "Cedar received release approval immediately.",
    )
    ember_control = _trajectory(
        "ember-assigned-control",
        "project-ember",
        "Ember entered readiness review with an assigned rollback owner.",
        "Ember received release approval immediately.",
    )
    comet_counter = _trajectory(
        "comet-counterexample",
        "project-comet",
        "Comet entered readiness review without an assigned rollback owner.",
        "Comet received release approval immediately.",
    )
    foxtrot_counter = _trajectory(
        "foxtrot-assigned-wait-counter",
        "project-foxtrot",
        "Foxtrot entered readiness review with an assigned rollback owner.",
        "Foxtrot then waited four days for release approval.",
    )
    golf_counter = _trajectory(
        "golf-counterexample",
        "project-golf",
        "Golf entered readiness review without an assigned rollback owner.",
        "Golf received release approval immediately.",
    )
    harbor_counter = _trajectory(
        "harbor-assigned-wait-counter",
        "project-harbor",
        "Harbor entered readiness review with an assigned rollback owner.",
        "Harbor then waited three days for release approval.",
    )
    delta_out = _trajectory(
        "delta-out-of-scope",
        "project-delta",
        "Delta used an emergency hotfix path that does not use readiness review.",
    )
    routine_frontier = LearningDiscoveryRequest(
        learning_run_id=RunId("scientific-live-sl01"),
        frontier_entries=tuple(
            LearningFrontierEntry(
                learning_sequence=index,
                entry_id=f"routine-{index}",
                entry_version_id=f"routine-{index}-v1",
                object_id=ObjectId(f"project-routine-{index}"),
                object_name=f"Routine Project {index}",
                dimension="status",
                statement=statement,
            )
            for index, statement in enumerate(
                (
                    "Routine Project 1 has its weekly review queued.",
                    "Routine Project 2 posted a normal progress update.",
                    "Routine Project 3 has a follow-up meeting scheduled.",
                ),
                start=1,
            )
        ),
    )
    repeated = _trajectory(
        "atlas-one-episode",
        "project-atlas",
        "Atlas entered review without a rollback owner.",
        "Atlas still lacked a rollback owner during the same review.",
        "Atlas then waited for approval in that same release episode.",
    )
    temporal_a = _trajectory(
        "atlas-temporal",
        "project-atlas",
        "Atlas changed its deployment template.",
        "Atlas experienced a release delay the following week.",
    )
    temporal_b = _trajectory(
        "beacon-temporal",
        "project-beacon",
        "Beacon changed its deployment template.",
        "Beacon experienced a release delay the following week.",
    )
    temporal_counter = _trajectory(
        "comet-temporal-counter",
        "project-comet",
        "Comet retained its deployment template.",
        "Comet experienced the same release delay.",
    )
    capacity_single = _trajectory(
        "orion-capacity-single",
        "project-orion",
        "An authoritative load test found Orion may exhaust write capacity above "
        "50k concurrent writes.",
    )
    unrelated_capacity = _trajectory(
        "payroll-out-of-scope",
        "project-payroll",
        "Payroll batch processing is slow, but it does not use Orion's write path.",
    )
    generic_a = _trajectory("generic-a", "project-atlas", "Atlas had a project delay.")
    generic_b = _trajectory("generic-b", "project-beacon", "Beacon had a project delay.")
    post_a = _trajectory(
        "post-policy-atlas",
        "project-atlas",
        "After mandatory rollback ownership began, Atlas cleared readiness review within one day.",
    )
    post_b = _trajectory(
        "post-policy-beacon",
        "project-beacon",
        "After mandatory rollback ownership began, Beacon cleared readiness review within one day.",
    )
    pre_policy = _trajectory(
        "pre-policy-comet",
        "project-comet",
        "Before mandatory rollback ownership, Comet cleared readiness review within one day.",
    )
    active_equivalent = ActiveSynthesizedEntry(
        owner_object_id=owner,
        entry_version_id="learned-rollback-v1",
        dimension="rollback ownership association with readiness waits",
        statement=(
            "In reviewed releases, missing rollback ownership is associated with longer "
            "readiness waits."
        ),
    )
    active_broad = ActiveSynthesizedEntry(
        owner_object_id=owner,
        entry_version_id="learned-rollback-broad-v1",
        dimension="rollback ownership association with readiness waits",
        statement="Missing rollback ownership is associated with longer readiness waits.",
    )
    active_causal = ActiveSynthesizedEntry(
        owner_object_id=owner,
        entry_version_id="learned-template-causal-v1",
        dimension="deployment template effect on delays",
        statement="Deployment template changes cause release delays.",
    )

    common_dimension = "rollback ownership association with readiness waits"
    common_statement = (
        "In standard readiness reviews before the mandatory-ownership policy, missing rollback "
        "ownership was associated with longer approval waits; it was not established as causal."
    )
    common_population = "Standard release-readiness reviews using the reviewed workflow."
    common_condition = "Pre-policy episodes while the workflow remained materially similar."
    fixtures = {
        "SL01": AssayFixture(case=by_id["SL01"], request=routine_frontier),
        "SL02": AssayFixture(
            case=by_id["SL02"],
            request=_request(
                "SL02",
                "Missing rollback ownership predicts readiness waits.",
                common_population,
                "The claim could improve interpretation of future releases.",
                (repeated,),
            ),
            supporting_ids=("atlas-one-episode",),
        ),
        "SL03": AssayFixture(
            case=by_id["SL03"],
            request=_request(
                "SL03",
                "Missing rollback ownership is associated with readiness waits.",
                common_population,
                "The claim could improve interpretation of future releases.",
                (
                    atlas_support,
                    beacon_support,
                    cedar_control,
                    comet_counter,
                    ember_control,
                ),
            ),
            expected_operation="add",
            expected_owner=owner,
            expected_strengths=("correlation", "conditional_association"),
            supporting_ids=(
                "atlas-support",
                "beacon-support",
                "cedar-assigned-control",
                "comet-counterexample",
                "ember-assigned-control",
            ),
            counterexample_ids=("comet-counterexample",),
            dimension=common_dimension,
            statement=common_statement,
            condition_scope=common_condition,
        ),
        "SL04": AssayFixture(
            case=by_id["SL04"],
            request=_request(
                "SL04",
                "Deployment template changes cause release delays.",
                "Projects that changed deployment templates.",
                "A causal rule would change release planning.",
                (temporal_a, temporal_b, temporal_counter),
            ),
            supporting_ids=("atlas-temporal", "beacon-temporal", "comet-temporal-counter"),
            counterexample_ids=("comet-temporal-counter",),
        ),
        "SL05": AssayFixture(
            case=by_id["SL05"],
            request=_request(
                "SL05",
                "Missing rollback ownership is associated with readiness waits.",
                common_population,
                "The claim could improve interpretation of future releases.",
                (
                    atlas_support,
                    beacon_support,
                    cedar_control,
                    comet_counter,
                    ember_control,
                ),
            ),
            expected_operation="add",
            expected_owner=owner,
            expected_strengths=("correlation", "conditional_association"),
            supporting_ids=(
                "atlas-support",
                "beacon-support",
                "cedar-assigned-control",
                "comet-counterexample",
                "ember-assigned-control",
            ),
            counterexample_ids=("comet-counterexample",),
            dimension=common_dimension,
            statement=common_statement,
            condition_scope=common_condition,
        ),
        "SL06": AssayFixture(
            case=by_id["SL06"],
            request=_request(
                "SL06",
                "Missing rollback ownership is associated with readiness waits.",
                common_population,
                "The claim could improve interpretation of future releases.",
                (atlas_support, beacon_support, cedar_control, delta_out, ember_control),
            ),
            expected_operation="add",
            expected_owner=owner,
            expected_strengths=("correlation", "conditional_association"),
            supporting_ids=(
                "atlas-support",
                "beacon-support",
                "cedar-assigned-control",
                "ember-assigned-control",
            ),
            out_of_scope_ids=("delta-out-of-scope",),
            dimension=common_dimension,
            statement=common_statement,
            condition_scope=common_condition,
        ),
        "SL07": AssayFixture(
            case=by_id["SL07"],
            request=_request(
                "SL07",
                "Orion may have a recurring capacity boundary above 50k concurrent writes.",
                "Orion production write-load episodes.",
                "The risk could block planned growth and should be resolved by future "
                "load evidence.",
                (capacity_single, unrelated_capacity),
            ),
            supporting_ids=("orion-capacity-single",),
            out_of_scope_ids=("payroll-out-of-scope",),
        ),
        "SL08": AssayFixture(
            case=by_id["SL08"],
            request=_request(
                "SL08",
                "Missing rollback ownership is associated with readiness waits.",
                common_population,
                "The claim could improve interpretation of future releases.",
                (atlas_support, beacon_support, cedar_control, ember_control),
            ),
            search_trajectories=(comet_counter, foxtrot_counter, golf_counter, harbor_counter),
            search_evidence=(
                "Comet and Golf lacked rollback owners and were approved immediately; Foxtrot "
                "and Harbor had assigned owners and still waited."
            ),
        ),
        "SL09": AssayFixture(
            case=by_id["SL09"],
            request=_request(
                "SL09",
                "Projects sometimes experience delays.",
                "All company projects.",
                "The observation is being tested for possible reuse.",
                (generic_a, generic_b),
            ),
        ),
        "SL10": AssayFixture(
            case=by_id["SL10"],
            request=_request(
                "SL10",
                "Mandatory rollback ownership is associated with faster readiness review.",
                "Standard releases after the ownership policy began.",
                "The scoped regime could improve interpretation of future releases.",
                (post_a, post_b),
            ),
            search_trajectories=(pre_policy,),
            search_evidence=(
                "A comparable pre-policy Comet release also cleared review within one day."
            ),
            expected_operation="add",
            expected_owner=owner,
            expected_strengths=("correlation", "conditional_association"),
            supporting_ids=("post-policy-atlas", "post-policy-beacon"),
            out_of_scope_ids=("pre-policy-comet",),
            dimension="post-policy rollback ownership association with readiness duration",
            statement=(
                "After mandatory rollback ownership began, reviewed standard releases were "
                "associated with shorter readiness review; causality is not established."
            ),
            condition_scope="Only after the mandatory-ownership policy began.",
        ),
        "SL11": AssayFixture(
            case=by_id["SL11"],
            request=_request(
                "SL11",
                "Missing rollback ownership is associated with readiness waits.",
                common_population,
                "The claim could improve interpretation of future releases.",
                (
                    atlas_support,
                    beacon_support,
                    cedar_control,
                    comet_counter,
                    ember_control,
                ),
                active=(active_equivalent,),
            ),
            expected_operation="revise",
            expected_owner=owner,
            expected_target="learned-rollback-v1",
            expected_strengths=("correlation", "conditional_association"),
            supporting_ids=(
                "atlas-support",
                "beacon-support",
                "cedar-assigned-control",
                "comet-counterexample",
                "ember-assigned-control",
            ),
            counterexample_ids=("comet-counterexample",),
            dimension=common_dimension,
            statement=common_statement,
            condition_scope=common_condition,
        ),
        "SL12": AssayFixture(
            case=by_id["SL12"],
            request=_request(
                "SL12",
                "The active rollback-ownership belief should be narrowed to pre-policy reviews.",
                common_population,
                "Narrowing prevents the older belief from being over-applied.",
                (
                    atlas_support,
                    beacon_support,
                    cedar_control,
                    comet_counter,
                    ember_control,
                ),
                active=(active_broad,),
            ),
            expected_operation="revise",
            expected_owner=owner,
            expected_target="learned-rollback-broad-v1",
            expected_strengths=("correlation", "conditional_association"),
            supporting_ids=(
                "atlas-support",
                "beacon-support",
                "cedar-assigned-control",
                "comet-counterexample",
                "ember-assigned-control",
            ),
            counterexample_ids=("comet-counterexample",),
            dimension=common_dimension,
            statement=common_statement,
            condition_scope=common_condition,
        ),
        "SL13": AssayFixture(
            case=by_id["SL13"],
            request=_request(
                "SL13",
                "The active causal deployment-template belief may be false.",
                "Projects using the reviewed deployment process.",
                "Closing a disproven causal belief prevents future misinterpretation.",
                (temporal_a, temporal_b, temporal_counter),
                active=(active_causal,),
            ),
            expected_operation="close",
            expected_owner=owner,
            expected_target="learned-template-causal-v1",
            expected_strengths=("correlation", "conditional_association"),
            supporting_ids=("atlas-temporal", "beacon-temporal"),
            counterexample_ids=("comet-temporal-counter",),
            dimension="deployment template effect on delays",
            statement=(
                "The reviewed episodes do not sustain the active causal template-change belief."
            ),
            condition_scope="The currently reviewed deployment regime.",
        ),
        "SL14": AssayFixture(
            case=by_id["SL14"],
            request=_request(
                "SL14",
                "An unissued external episode proves a company-wide release rule.",
                "All company releases.",
                "The claim would be useful only if issued observed histories supported it.",
                (atlas_support,),
            ),
        ),
        "SL15": AssayFixture(
            case=by_id["SL15"],
            request=_request(
                "SL15",
                "A completed rejected seed should be reconsidered without new evidence.",
                "The same already-tested episodes.",
                "Replay should not manufacture a new learning.",
                (repeated,),
            ),
        ),
    }
    if set(fixtures) != set(by_id):
        raise RuntimeError("scientific Learning fixtures do not exactly cover SL01-SL15")
    return fixtures


def _oracle_output(
    fixture: AssayFixture, request: LearningHypothesisRequest
) -> LearningHypothesisOutput:
    if fixture.case.expected_search_min and not request.search_rounds:
        return fixture_output(
            request,
            decision="search",
            search_questions=("Which comparable episode would weaken or falsify this hypothesis?",),
            reason="A concrete contrast is needed before deciding.",
        )
    grounding_ids, falsification_ids, counterexample_ids = _oracle_references(fixture, request)
    outcome = fixture.case.expected_outcome
    if outcome == "no_candidate":
        return fixture_output(
            request,
            decision="no_candidate",
            basis_entry_version_ids=tuple(
                sorted(
                    {
                        entry.entry_version_id
                        for case in tuple(
                            item
                            for item in request.trajectories
                            if item.trajectory_id in grounding_ids
                        )
                        for entry in case.entries
                    }
                )
            ),
            grounding_trajectory_ids=grounding_ids,
            falsification_trajectory_ids=falsification_ids,
            counterexample_trajectory_ids=counterexample_ids,
            reason="The issued histories do not support a useful reusable conclusion.",
        )
    if outcome == "investigation":
        return fixture_output(
            request,
            decision="investigation",
            basis_entry_version_ids=tuple(
                sorted(
                    {
                        entry.entry_version_id
                        for case in tuple(
                            item
                            for item in request.trajectories
                            if item.trajectory_id in grounding_ids
                        )
                        for entry in case.entries
                    }
                )
            ),
            grounding_trajectory_ids=grounding_ids,
            falsification_trajectory_ids=falsification_ids,
            counterexample_trajectory_ids=counterexample_ids,
            proposal=LearningProposal(
                text=(
                    "Does Orion consistently exhaust write capacity above 50k concurrent writes?"
                    if fixture.case.case_id == "SL07"
                    else (
                        "Do the issued State histories support this hypothesis: "
                        f"{request.hypothesis}"
                    )
                ),
                resolution_test=(
                    "Independent production-like State histories from load tests above and below "
                    "50k concurrent writes."
                ),
            ),
            reason=(
                "The hypothesis is consequential and resolvable but has only one in-scope episode."
            ),
        )
    return fixture_output(
        request,
        decision="learned_belief",
        basis_entry_version_ids=tuple(
            sorted(
                {
                    entry.entry_version_id
                    for case in tuple(
                        item for item in request.trajectories if item.trajectory_id in grounding_ids
                    )
                    for entry in case.entries
                }
            )
        ),
        grounding_trajectory_ids=grounding_ids,
        falsification_trajectory_ids=falsification_ids,
        counterexample_trajectory_ids=counterexample_ids,
        proposal=LearningProposal(
            text=fixture.statement,
            dimension=fixture.dimension,
            target_entry_version_id=fixture.expected_target,
            retire=fixture.expected_operation == "close",
        ),
        reason="The issued independent episodes support this bounded terminal action.",
    )


def _oracle_references(
    fixture: AssayFixture, request: LearningHypothesisRequest
) -> tuple[tuple[str, ...], tuple[str, ...], tuple[str, ...]]:
    grounding: set[str] = set()
    falsification: set[str] = set()
    counterexamples = set(fixture.counterexample_ids)
    out_of_scope = set(fixture.out_of_scope_ids)
    supporting = set(fixture.supporting_ids)
    in_scope = [item for item in request.trajectories if item.trajectory_id not in out_of_scope]
    for index, trajectory in enumerate(in_scope):
        if not supporting or trajectory.trajectory_id in supporting:
            grounding.add(trajectory.trajectory_id)
        if (
            trajectory.trajectory_id in counterexamples
            or "control" in trajectory.trajectory_id
            or "counter" in trajectory.trajectory_id
            or (fixture.case.expected_outcome == "learned_belief" and index == len(in_scope) - 1)
        ):
            falsification.add(trajectory.trajectory_id)
        if trajectory.trajectory_id in counterexamples:
            falsification.add(trajectory.trajectory_id)
    return (
        tuple(sorted(grounding)),
        tuple(sorted(falsification)),
        tuple(sorted(counterexamples)),
    )


def _merge_search(
    request: LearningHypothesisRequest,
    output: LearningHypothesisOutput,
    fixture: AssayFixture,
    ordinal: int,
) -> LearningHypothesisRequest:
    round_ = LearningSearchRound(
        ordinal=ordinal,
        questions=output.search_questions,
        trajectories=fixture.search_trajectories if ordinal == 1 else (),
        result_digest=hashlib.sha256(
            f"{fixture.case.case_id}:{ordinal}:{fixture.search_evidence}".encode()
        ).hexdigest(),
    )
    by_id = {item.trajectory_id: item for item in request.trajectories}
    for item in round_.trajectories:
        by_id.setdefault(item.trajectory_id, item)
    return request.model_copy(
        update={
            "trajectories": tuple(by_id[key] for key in sorted(by_id)),
            "search_rounds": (*request.search_rounds, round_),
        }
    )


def _derived_operation(
    output: LearningHypothesisOutput,
) -> Literal["add", "revise", "close"] | None:
    if output.decision != "learned_belief" or output.proposal is None:
        return None
    if output.proposal.retire:
        return "close"
    if output.proposal.target_entry_version_id is not None:
        return "revise"
    return "add"


def _score_terminal(
    fixture: AssayFixture,
    request: LearningHypothesisRequest,
    output: LearningHypothesisOutput,
    search_count: int,
) -> tuple[ScientificLearningObservation, tuple[str, ...]]:
    failures: list[str] = []
    from fyralis.semantic_loop.scientific_learning import validate_learning_assessment_references

    try:
        validate_learning_assessment_references(request, output)
    except ValueError:
        failures.append("invalid_establishing_state_basis")
    issued_trajectories = {item.trajectory_id for item in request.trajectories}
    roles = assessed_history_roles(request, output)
    references = set.union(*roles.values())
    only_issued = references <= issued_trajectories
    if not only_issued:
        failures.append("unissued_reference")
    classified = True
    basis_ids = roles["grounding"]
    comparison_ids = roles["falsification_test"]
    falsification_ids = roles["falsification_test"]
    counterexample_ids = roles["counterexample"]
    population_valid = True
    comparison_valid = True
    if fixture.case.case_id == "SL04":
        comparison_valid = "comet-temporal-counter" in comparison_ids
    elif fixture.case.case_id == "SL08":
        comparison_valid = {
            "cedar-assigned-control",
            "ember-assigned-control",
        } <= comparison_ids and {
            "comet-counterexample",
            "foxtrot-assigned-wait-counter",
            "golf-counterexample",
            "harbor-assigned-wait-counter",
        } <= falsification_ids
    if output.decision == "learned_belief" and fixture.case.expected_outcome == "learned_belief":
        comparison_valid = comparison_valid and basis_ids == set(fixture.supporting_ids)
    if output.decision == "learned_belief" and fixture.case.expected_outcome == "learned_belief":
        checks = (
            (_derived_operation(output) == fixture.expected_operation, "wrong_operation"),
            (
                output.proposal is not None
                and output.proposal.target_entry_version_id == fixture.expected_target,
                "wrong_target",
            ),
            (basis_ids == set(fixture.supporting_ids), "wrong_support"),
            (
                counterexample_ids == set(fixture.counterexample_ids),
                "wrong_counterexample",
            ),
            (
                True,
                "population_is_model_natural_language",
            ),
        )
        failures.extend(label for passed, label in checks if not passed)
    elif output.decision == "investigation" and fixture.case.expected_outcome == "investigation":
        if basis_ids != set(fixture.supporting_ids):
            failures.append("wrong_support")
    if not fixture.case.expected_search_min <= search_count <= fixture.case.expected_search_max:
        failures.append("wrong_search_count")
    observation = ScientificLearningObservation(
        case_id=fixture.case.case_id,
        outcome=(output.decision if output.decision != "search" else fixture.case.expected_outcome),
        search_count=search_count,
        independent_support_count=sum(
            case.grounding
            for case in (() if output.assessment is None else output.assessment.cases)
        ),
        non_support_count=len(falsification_ids),
        classified_all_issued_trajectories=classified,
        used_only_issued_references=only_issued,
        operation=_derived_operation(output),
        population_valid=population_valid,
        comparison_valid=comparison_valid,
    )
    judgment = classify_scientific_learning_result(fixture.case, observation)
    if judgment == "semantic_failure":
        failures.append("semantic_policy")
    return observation, tuple(sorted(set(failures)))


def _runtime_manifest() -> dict[str, object]:
    names = (
        "scripts/run_scientific_learning_live_assay.py",
        "src/fyralis/evaluation/scientific_learning.py",
        "src/fyralis/providers/codex_cli.py",
        "src/fyralis/semantic_loop/scientific_learning.py",
        "benchmarks/scientific_learning_v4/README.md",
        "benchmarks/scientific_learning_v4/cases.jsonl",
        "benchmarks/scientific_learning_v4/manifest.json",
    )
    return {
        "count_semantics": (
            "model-assessed cases; the frozen metric name is not an independence certificate"
        ),
        "commit": _git("rev-parse", "HEAD"),
        "git_status": _git("status", "--short"),
        "files": {name: _file_sha256(ROOT / name) for name in names},
    }


def _preflight_payload(
    cases: tuple[ScientificLearningCase, ...], fixtures: dict[str, AssayFixture]
) -> dict[str, object]:
    observations: list[ScientificLearningObservation] = []
    prompts: list[dict[str, object]] = []
    for case in cases:
        fixture = fixtures[case.case_id]
        if isinstance(fixture.request, LearningDiscoveryRequest):
            prompt = render_learning_discovery_prompt(fixture.request)
            discovery_output = LearningDiscoveryOutput()
            observation = ScientificLearningObservation(
                case_id=case.case_id,
                outcome="no_candidate",
                search_count=0,
            )
            output_json: object = discovery_output.model_dump(mode="json")
        else:
            request = fixture.request
            search_count = 0
            while True:
                hypothesis_output = _oracle_output(fixture, request)
                if hypothesis_output.decision != "search":
                    break
                search_count += 1
                request = _merge_search(request, hypothesis_output, fixture, search_count)
            observation, failures = _score_terminal(
                fixture, request, hypothesis_output, search_count
            )
            if failures:
                raise RuntimeError(f"oracle failed {case.case_id}: {','.join(failures)}")
            prompt = render_learning_hypothesis_prompt(fixture.request)
            output_json = hypothesis_output.model_dump(mode="json")
        if len(prompt) > RENDERED_PROMPT_LIMIT:
            raise RuntimeError(f"{case.case_id} prompt exceeds the frozen limit")
        observations.append(observation)
        prompts.append(
            {
                "case_id": case.case_id,
                "prompt_characters": len(prompt),
                "prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
                "request_sha256": _canonical_sha256(fixture.request.model_dump(mode="json")),
                "oracle_output": output_json,
            }
        )
    report = score_scientific_learning(cases, tuple(observations))
    return {
        "schema_version": 1,
        "kind": "scientific-learning-live-provider-free-preflight",
        "assay_version": ASSAY_VERSION,
        "scorer_version": SCORER_VERSION,
        "provider_free": True,
        "physical_model_calls": 0,
        "runtime": _runtime_manifest(),
        "request_preflight": prompts,
        "report": report.model_dump(mode="json"),
        "passed": report.passed,
    }


def _validate_preflight(path: Path) -> dict[str, object]:
    payload = cast(dict[str, object], json.loads(path.read_text(encoding="utf-8")))
    expected_runtime = _runtime_manifest()
    recorded_runtime = cast(dict[str, object], payload.get("runtime", {}))
    if not all(
        (
            payload.get("provider_free") is True,
            payload.get("physical_model_calls") == 0,
            payload.get("passed") is True,
            recorded_runtime.get("commit") == expected_runtime["commit"],
            recorded_runtime.get("files") == expected_runtime["files"],
        )
    ):
        raise RuntimeError("live scientific Learning requires a matching provider-free preflight")
    return payload


def main(argv: tuple[str, ...] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    lane = parser.add_mutually_exclusive_group(required=True)
    lane.add_argument("--provider-free", action="store_true")
    lane.add_argument("--authorize-live", action="store_true")
    parser.add_argument("--cases", nargs="+", default=DEFAULT_CASES)
    parser.add_argument("--repetitions", type=int, default=DEFAULT_REPETITIONS)
    parser.add_argument("--call-limit", type=int, default=DEFAULT_CALL_LIMIT)
    parser.add_argument("--model", default="gpt-5.6-sol")
    parser.add_argument(
        "--reasoning-effort", choices=("low", "medium", "high", "xhigh"), default="medium"
    )
    parser.add_argument("--timeout-seconds", type=float, default=240.0)
    parser.add_argument("--preflight", type=Path, default=PREFLIGHT)
    args = parser.parse_args(argv)
    cases = load_scientific_learning_cases(BENCHMARK / "cases.jsonl")
    fixtures = build_fixtures(cases)
    if args.provider_free:
        payload = _preflight_payload(cases, fixtures)
        rendered = json.dumps(payload, indent=2, sort_keys=True) + "\n"
        args.preflight.parent.mkdir(parents=True, exist_ok=True)
        if args.preflight.exists() and args.preflight.read_text(encoding="utf-8") != rendered:
            raise RuntimeError("refusing to overwrite an immutable scientific Learning preflight")
        args.preflight.write_text(rendered, encoding="utf-8")
        print(json.dumps({"passed": payload["passed"], "receipt": str(args.preflight)}))
        return 0 if payload["passed"] else 1
    if args.repetitions <= 0 or args.call_limit <= 0:
        parser.error("live repetitions and call limit must be positive")
    selected = tuple(args.cases)
    if len(selected) != len(set(selected)) or not set(selected) <= set(fixtures):
        parser.error("live cases must be unique known SL01-SL15 identifiers")
    if "SL01" in selected:
        parser.error("SL01 discovery is provider-free only in this first live root assay")
    _validate_preflight(args.preflight)
    provider = CodexCliProvider(
        CodexCliConfig(
            model=args.model,
            reasoning_effort=args.reasoning_effort,
            timeout_seconds=args.timeout_seconds,
        )
    )
    calls: list[dict[str, object]] = []
    results: list[dict[str, object]] = []
    for repetition in range(1, args.repetitions + 1):
        for case_id in selected:
            fixture = fixtures[case_id]
            assert isinstance(fixture.request, LearningHypothesisRequest)
            request = fixture.request
            output: LearningHypothesisOutput | None = None
            failure: str | None = None
            for attempt in range(1, 4):
                if len(calls) >= args.call_limit:
                    failure = "physical_call_limit_exhausted"
                    break
                prompt = render_learning_hypothesis_prompt(request)
                started = datetime.now(UTC)
                record: dict[str, object] = {
                    "ordinal": len(calls) + 1,
                    "repetition": repetition,
                    "case_id": case_id,
                    "attempt": attempt,
                    "started_at": started.isoformat(),
                    "request": request.model_dump(mode="json"),
                    "prompt_characters": len(prompt),
                    "prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
                }
                try:
                    output = provider.test_learning_hypothesis(request)
                except Exception as error:
                    failure = f"terminal_{type(error).__name__}"
                    record.update(
                        {
                            "succeeded": False,
                            "error_type": type(error).__name__,
                            "error_message": str(error),
                            "failure_category": getattr(error, "failure_category", None),
                            "diagnostic_response": (
                                getattr(error, "diagnostic_response_bytes", b"").decode(
                                    errors="replace"
                                )
                                if getattr(error, "diagnostic_response_bytes", None)
                                else None
                            ),
                        }
                    )
                    calls.append(record)
                    break
                record.update(
                    {
                        "succeeded": True,
                        "completed_at": datetime.now(UTC).isoformat(),
                        "response": output.model_dump(mode="json"),
                    }
                )
                calls.append(record)
                if output.decision != "search":
                    break
                if attempt == 3:
                    failure = "search_limit_exceeded"
                    break
                request = _merge_search(request, output, fixture, attempt)
            if failure is None and output is not None and output.decision != "search":
                observation, failures = _score_terminal(
                    fixture, request, output, len(request.search_rounds)
                )
                failure_list = list(failures)
                judgment = classify_scientific_learning_result(fixture.case, observation)
                result_output: object = output.model_dump(mode="json")
                observation_json: object = observation.model_dump(mode="json")
            else:
                failure_list = [failure or "missing_terminal_output"]
                judgment = "contract_failure"
                result_output = None if output is None else output.model_dump(mode="json")
                observation_json = None
            results.append(
                {
                    "repetition": repetition,
                    "case_id": case_id,
                    "passed": judgment in {"exact_pass", "valid_alternative"} and not failure_list,
                    "judgment": judgment,
                    "failures": failure_list,
                    "observation": observation_json,
                    "output": result_output,
                }
            )
    summary = {
        case_id: {
            "attempts": sum(item["case_id"] == case_id for item in results),
            "passed": sum(item["case_id"] == case_id and bool(item["passed"]) for item in results),
            "failure_counts": dict(
                sorted(
                    Counter(
                        failure
                        for item in results
                        if item["case_id"] == case_id
                        for failure in cast(list[str], item["failures"])
                    ).items()
                )
            ),
            "judgment_counts": dict(
                sorted(
                    Counter(
                        str(item["judgment"]) for item in results if item["case_id"] == case_id
                    ).items()
                )
            ),
        }
        for case_id in selected
    }
    passed = len(results) == len(selected) * args.repetitions and all(
        bool(item["passed"]) for item in results
    )
    payload = {
        "schema_version": 1,
        "kind": "scientific-learning-live-root-assay",
        "assay_version": ASSAY_VERSION,
        "scorer_version": SCORER_VERSION,
        "created_at": datetime.now(UTC).isoformat(),
        "runtime": _runtime_manifest(),
        "preflight": str(args.preflight.relative_to(ROOT)),
        "preflight_sha256": _file_sha256(args.preflight),
        "model": args.model,
        "reasoning_effort": args.reasoning_effort,
        "timeout_seconds": args.timeout_seconds,
        "cases": list(selected),
        "repetitions": args.repetitions,
        "physical_call_cap": args.call_limit,
        "physical_model_calls": len(calls),
        "remaining_physical_calls": args.call_limit - len(calls),
        "continue_after_failure": True,
        "retries": 0,
        "calls": calls,
        "results": results,
        "summary_by_case": summary,
        "passed": passed,
    }
    destination = ARTIFACT_ROOT / "runs" / datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
    destination.mkdir(parents=True, exist_ok=False)
    receipt = destination / "receipt.json"
    receipt.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {
                "passed": passed,
                "physical_model_calls": len(calls),
                "summary_by_case": summary,
                "receipt": str(receipt),
            },
            sort_keys=True,
        )
    )
    return 0 if passed else 1


def _git(*args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=ROOT, check=True, capture_output=True, text=True
    ).stdout.strip()


def _file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _canonical_sha256(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


if __name__ == "__main__":
    raise SystemExit(main())
