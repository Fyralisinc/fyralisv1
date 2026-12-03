import json
import subprocess
from pathlib import Path
from typing import Any

import pytest

from fyralis.foundation import ObjectId
from fyralis.providers import CodexCliConfig, CodexCliProtocolError, CodexCliProvider
from fyralis.semantic_loop.learning import (
    ActiveSynthesizedEntry,
    LearningStateEntryVersion,
    LearningTrajectory,
)
from fyralis.semantic_loop.scientific_learning import (
    LearningHypothesisBatchOutput,
    LearningHypothesisBatchResult,
    LearningHypothesisOutput,
    LearningHypothesisRequest,
    LearningOwnerCandidate,
    LearningProposal,
    LearningSearchRound,
    batch_learning_hypothesis_requests,
    render_learning_hypothesis_batch_prompt,
    render_learning_hypothesis_prompt,
)
from fyralis_evaluation.learning_meaning_fixture import fixture_output


def _trajectory(trajectory_id: str, object_id: str, statement: str) -> LearningTrajectory:
    return LearningTrajectory(
        trajectory_id=trajectory_id,
        episode_id=f"episode:{object_id}",
        access_scope_digest="0" * 64,
        entries=(
            LearningStateEntryVersion(
                object_id=ObjectId(object_id),
                state_version=1,
                state_effect_digest=object_id.removeprefix("project-").zfill(64),
                entry_version_id=f"{trajectory_id}-v1",
                dimension="current status",
                statement=statement,
            ),
        ),
    )


def _request(
    seed_id: str,
    owner_id: str,
    trajectories: tuple[LearningTrajectory, ...],
) -> LearningHypothesisRequest:
    return LearningHypothesisRequest(
        seed_id=seed_id,
        hypothesis=f"Hypothesis for {seed_id}.",
        why_useful="The result could improve future project interpretation.",
        trajectories=trajectories,
        owner_candidates=(
            LearningOwnerCandidate(
                object_id=ObjectId(owner_id),
                object_name=f"Owner {owner_id}",
                object_kind="system",
            ),
        ),
    )


def _no_candidate(request: LearningHypothesisRequest, reason: str) -> LearningHypothesisOutput:
    return fixture_output(
        request,
        decision="no_candidate",
        basis_entry_version_ids=tuple(
            sorted(
                {entry.entry_version_id for case in request.trajectories for entry in case.entries}
            )
        ),
        grounding_trajectory_ids=tuple(item.trajectory_id for item in request.trajectories),
        reason=reason,
    )


def test_codex_cli_batches_two_hypotheses_in_one_strict_structured_invocation() -> None:
    first = _trajectory("trajectory-1", "project-1", "Project one is active.")
    shared = _trajectory(
        "trajectory-shared",
        "project-2",
        "Shared workflow evidence appears once.",
    )
    second = _trajectory("trajectory-2", "project-3", "Project three is blocked.")
    individual = (
        _request("seed-1", "workflow-1", (first, shared)),
        _request("seed-2", "workflow-2", (second, shared)),
    )
    batch = batch_learning_hypothesis_requests(individual)
    expected = LearningHypothesisBatchOutput(
        results=(
            LearningHypothesisBatchResult(
                seed_id="seed-1",
                output=_no_candidate(individual[0], "The first pattern was falsified."),
            ),
            LearningHypothesisBatchResult(
                seed_id="seed-2",
                output=_no_candidate(individual[1], "The second pattern was independently weak."),
            ),
        )
    )
    invocations: list[tuple[tuple[str, ...], str]] = []

    def runner(
        command: tuple[str, ...],
        prompt: str,
        _workspace: Path,
        _timeout: float,
    ) -> subprocess.CompletedProcess[str]:
        invocations.append((command, prompt))
        schema_path = Path(command[command.index("--output-schema") + 1])
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
        results = schema["properties"]["results"]
        assert results["minItems"] == results["maxItems"] == len(individual)
        result_schema = results["items"]["anyOf"][0]["properties"]
        assert result_schema["seed_id"] == {"type": "string", "const": "seed-1"}
        assert "learned_belief" not in result_schema["output"]["properties"]["decision"]["enum"]
        assessment = result_schema["output"]["properties"]["assessment"]["anyOf"][0]
        assert "maxItems" not in assessment["properties"]["cases"]
        assert "grounding_trajectory_ids" not in result_schema["output"]["properties"]
        response_path = Path(command[command.index("--output-last-message") + 1])
        response_path.write_text(expected.model_dump_json(), encoding="utf-8")
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    actual = CodexCliProvider(CodexCliConfig(), runner=runner).test_learning_hypotheses(batch)

    assert actual == expected
    assert len(invocations) == 1
    assert invocations[0][1].count("Shared workflow evidence appears once.") == 1


def _reference_request(ordinal: int) -> LearningHypothesisRequest:
    request = _request(
        f"seed-{ordinal}",
        f"workflow-{ordinal}",
        tuple(_trajectory(f"t-{ordinal}-{i}", f"project-{i}", "Approved.") for i in (1, 2)),
    )
    return request.model_copy(
        update={
            "search_rounds": (
                LearningSearchRound(
                    ordinal=1,
                    questions=("What would contradict the approval association?",),
                    trajectories=request.trajectories,
                    result_digest="0" * 64,
                ),
            ),
            "active_synthesized_entries": (
                ActiveSynthesizedEntry(
                    owner_object_id=ObjectId(f"workflow-{ordinal}"),
                    entry_version_id=f"synth-{ordinal}",
                    dimension="approval condition",
                    statement="The condition is associated with approval.",
                ),
            ),
        }
    )


def _learned_output(request: LearningHypothesisRequest) -> dict[str, Any]:
    return fixture_output(
        request,
        decision="learned_belief",
        basis_entry_version_ids=tuple(
            sorted(
                {entry.entry_version_id for case in request.trajectories for entry in case.entries}
            )
        ),
        grounding_trajectory_ids=tuple(item.trajectory_id for item in request.trajectories),
        falsification_trajectory_ids=(request.trajectories[-1].trajectory_id,),
        proposal=LearningProposal(
            text="The association remains scoped.",
            dimension="approval condition",
            target_entry_version_id=request.active_synthesized_entries[0].entry_version_id,
        ),
        reason="Supported.",
    ).model_dump(mode="json")


@pytest.mark.parametrize("batched", [False, True])
@pytest.mark.parametrize(
    "fault",
    ["none", "trajectory", "missing", "duplicate", "target", "basis_foreign", "basis_missing"],
)
def test_provider_validates_issued_and_complete_references(
    batched: bool,
    fault: str,
) -> None:
    first, second = _reference_request(1), _reference_request(2)
    payload = _learned_output(first)
    if fault in {"basis_foreign", "trajectory"}:
        payload["assessment"]["cases"][0]["observations"][0]["entry_version_id"] = (
            second.trajectories[0].entries[0].entry_version_id
        )
    elif fault == "basis_missing":
        payload.pop("assessment")
    elif fault == "missing":
        payload["assessment"]["cases"][0]["observations"] = []
    elif fault == "duplicate":
        ref = payload["assessment"]["cases"][0]["observations"][0]
        payload["assessment"]["cases"][0]["observations"].append(ref)
    elif fault == "target":
        payload["proposal"]["target_entry_version_id"] = second.active_synthesized_entries[
            0
        ].entry_version_id
    response = (
        {
            "results": [
                {"seed_id": first.seed_id, "output": payload},
                {"seed_id": second.seed_id, "output": _learned_output(second)},
            ]
        }
        if batched
        else payload
    )
    raw = json.dumps(response).encode()

    def runner(
        command: tuple[str, ...], prompt: str, workspace: Path, timeout: float
    ) -> subprocess.CompletedProcess[str]:
        Path(command[command.index("--output-last-message") + 1]).write_bytes(raw)
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    provider = CodexCliProvider(CodexCliConfig(), runner=runner)
    if fault == "none":
        if batched:
            result = provider.test_learning_hypotheses(
                batch_learning_hypothesis_requests((first, second))
            )
            assert result.results[0].output.proposal is not None
            assert result.results[0].output.proposal.target_entry_version_id == "synth-1"
        else:
            result = provider.test_learning_hypothesis(first)
            assert result.proposal is not None
            assert result.proposal.target_entry_version_id == "synth-1"
        return
    with pytest.raises(CodexCliProtocolError) as caught:
        if batched:
            provider.test_learning_hypotheses(batch_learning_hypothesis_requests((first, second)))
        else:
            provider.test_learning_hypothesis(first)
    assert caught.value.diagnostic_response_bytes == raw


@pytest.mark.parametrize("batched", [False, True])
def test_provider_accepts_omitted_issued_target_for_trusted_inheritance(
    batched: bool,
) -> None:
    first, second = _reference_request(1), _reference_request(2)
    payload = _learned_output(first)
    payload["proposal"]["target_entry_version_id"] = None
    response = (
        {
            "results": [
                {"seed_id": first.seed_id, "output": payload},
                {"seed_id": second.seed_id, "output": _learned_output(second)},
            ]
        }
        if batched
        else payload
    )
    raw = json.dumps(response).encode()

    def runner(
        command: tuple[str, ...], prompt: str, workspace: Path, timeout: float
    ) -> subprocess.CompletedProcess[str]:
        Path(command[command.index("--output-last-message") + 1]).write_bytes(raw)
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    provider = CodexCliProvider(CodexCliConfig(), runner=runner)
    output = (
        provider.test_learning_hypotheses(batch_learning_hypothesis_requests((first, second)))
        .results[0]
        .output
        if batched
        else provider.test_learning_hypothesis(first)
    )

    assert output.proposal is not None
    assert output.proposal.target_entry_version_id is None


@pytest.mark.parametrize("fault", ["missing", "extra", "duplicate", "reordered", "unknown"])
def test_provider_retains_exact_seed_accounting(fault: str) -> None:
    requests = (_reference_request(1), _reference_request(2))
    results = [{"seed_id": item.seed_id, "output": _learned_output(item)} for item in requests]
    if fault == "missing":
        results.pop()
    elif fault == "extra":
        results.append(results[0])
    elif fault == "duplicate":
        results[1] = results[0]
    elif fault == "reordered":
        results.reverse()
    else:
        results[0]["seed_id"] = "unissued-seed"
    raw = json.dumps({"results": results}).encode()

    def runner(
        command: tuple[str, ...], prompt: str, workspace: Path, timeout: float
    ) -> subprocess.CompletedProcess[str]:
        Path(command[command.index("--output-last-message") + 1]).write_bytes(raw)
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    with pytest.raises(CodexCliProtocolError) as caught:
        CodexCliProvider(CodexCliConfig(), runner=runner).test_learning_hypotheses(
            batch_learning_hypothesis_requests(requests)
        )
    assert caught.value.diagnostic_response_bytes == raw


def test_assessment_schema_is_stable_and_authority_remains_request_relative() -> None:
    schemas: dict[bool, list[bytes]] = {False: [], True: []}
    shapes: dict[bool, list[str]] = {False: [], True: []}
    requests = tuple(_reference_request(i) for i in range(1, 5))
    for batched in (False, True):
        for count in (1, 2, 4):
            selected = requests[:count]
            if count == 1:
                selected = (
                    selected[0].model_copy(
                        update={
                            "trajectories": selected[0].trajectories[:1],
                            "active_synthesized_entries": (),
                        }
                    ),
                )
            if count == 4:
                selected = (
                    *selected[:-1],
                    selected[-1].model_copy(
                        update={
                            "search_rounds": (
                                LearningSearchRound(
                                    ordinal=1,
                                    questions=("What contradicts this?",),
                                    result_digest="0" * 64,
                                ),
                            ),
                        }
                    ),
                )
            batch = batch_learning_hypothesis_requests(selected)
            response = LearningHypothesisBatchOutput(
                results=tuple(
                    LearningHypothesisBatchResult(
                        seed_id=item.seed_id,
                        output=LearningHypothesisOutput(
                            decision="search",
                            search_questions=("What contradicts this?",),
                            reason="Need evidence.",
                        ),
                    )
                    for item in selected
                )
            )

            expected_prompt = (
                render_learning_hypothesis_batch_prompt(batch)
                if batched
                else render_learning_hypothesis_prompt(
                    selected[-1],
                    exploratory=not selected[-1].search_rounds
                    and selected[-1].target_entry_version_id is None
                    and selected[-1].repair is None,
                )
            )
            raw = (
                response.model_dump_json()
                if batched
                else response.results[-1].output.model_dump_json()
            )

            def runner(
                command: tuple[str, ...],
                prompt: str,
                workspace: Path,
                timeout: float,
                *,
                expected_prompt: str = expected_prompt,
                raw: str = raw,
                captured: list[bytes] = schemas[batched],
            ) -> subprocess.CompletedProcess[str]:
                captured.append(Path(command[command.index("--output-schema") + 1]).read_bytes())
                assert prompt == expected_prompt
                Path(command[command.index("--output-last-message") + 1]).write_text(raw)
                return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

            provider = CodexCliProvider(CodexCliConfig(), runner=runner)
            if batched:
                provider.test_learning_hypotheses(batch)
            else:
                provider.test_learning_hypothesis(selected[-1])
            schema = json.loads(schemas[batched][-1])
            if batched:
                items = schema["properties"]["results"]["items"]
                output = items.get("anyOf", [items])[0]["properties"]["output"]
            else:
                output = schema
            assert "assessment" in output["properties"]
            assert "grounding_trajectory_ids" not in output["properties"]
            shapes[batched].append(json.dumps(output["properties"]["assessment"], sort_keys=True))
        assert len(set(shapes[batched])) == 1
        if not batched:
            assert len(set(schemas[batched])) == 1
        for request in requests:
            for identifier in (
                str(request.owner_candidates[0].object_id),
                request.active_synthesized_entries[0].entry_version_id,
            ):
                assert identifier.encode() not in schemas[batched][0]
