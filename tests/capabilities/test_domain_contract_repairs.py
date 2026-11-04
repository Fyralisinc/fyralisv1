"""Actual native answer and capability publication boundaries; providers forbidden by fixture."""

import hashlib
import json
from dataclasses import replace

import pytest

from fyralis.app.capability_requests import CapabilityReplyCommand, CapabilityReviewCommand
from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.semantic_loop.capabilities import (
    CapabilityChange,
    CapabilityEpisode,
    CapabilityEpisodeVersion,
    CapabilityPublication,
    CapabilityRecord,
    CapabilityReference,
    bind_legacy_episode_versions,
    normalize_native_capability_publication,
)
from fyralis.semantic_loop.capability_operations import (
    CapabilityOperationCommand,
    CapabilityRequestConflict,
    CreateCapabilityRequest,
)
from fyralis.semantic_loop.errors import SemanticRunConflict
from fyralis.semantic_loop.scientific_learning import (
    LearningHypothesisRequest,
    ScientificLearningSeedRequest,
)
from tests.capabilities.test_core import apply, create, observation
from tests.capabilities.test_operations_service import (
    CONFIRMED,
    OperationalIntake,
)
from tests.capabilities.test_operations_service import (
    operations_env as operations_env,
)
from tests.support.app_shared_identity_batch import CONFIG


def test_definition_revision_retains_episode_origin_and_author_cannot_set_host_binding():
    episode = CapabilityEpisode(
        key="shipment",
        summary="Reported deployment",
        step_status={"deploy": "reported_done"},
        support=(observation(),),
    )
    (first,) = apply((create().model_copy(update={"episode": episode}),))
    assert isinstance(first.episodes[0], CapabilityEpisodeVersion)
    changed = first.definition.model_copy(
        update={"steps": (first.definition.steps[0].model_copy(update={"key": "review"}),)}
    )
    revise = CapabilityChange(
        key="rename",
        operation="revise",
        capability_id=first.capability_id,
        expected_version=1,
        provider_object_id=first.provider_object_id,
        definition=changed,
        assessment=first.assessment,
    )
    (second,) = apply(
        (revise,), current={first.capability_id: first}, issued={first.capability_id: first}
    )
    assert second.definition_version == 2
    assert second.episodes[0].definition_version == 1 and second.episodes[0].step_status == {
        "deploy": "reported_done"
    }
    with pytest.raises(ValueError, match="host"):
        CapabilityChange(
            key="forged",
            operation="episode",
            provider_object_id=first.provider_object_id,
            episode=first.episodes[0],
        )
    with pytest.raises(ValueError, match="Extra inputs"):
        CapabilityChange.model_validate_json(
            json.dumps(
                {
                    "key": "forged",
                    "operation": "episode",
                    "provider_object_id": str(first.provider_object_id),
                    "episode": first.episodes[0].model_dump(mode="json"),
                }
            )
        )
    assert (
        "definition_version"
        not in CapabilityPublication.model_json_schema()["$defs"]["CapabilityEpisode"]["properties"]
    )
    legacy = first.model_dump(mode="json")
    legacy["episodes"][0].pop("definition_version")
    old = CapabilityRecord.model_validate_json(json.dumps(legacy))
    assert old.model_dump(mode="json") == legacy
    assert "definition_version" not in old.episodes[0].model_dump()
    assert bind_legacy_episode_versions(old, ()).episodes == old.episodes  # Unknown, never guessed.
    assert bind_legacy_episode_versions(old, (old,)).episodes[0].definition_version == 1


def test_delayed_named_answer_after_cancellation_learns_links_and_replays_without_reopening(
    operations_env,
):
    e = operations_env
    request = e.app.capability_requests.create(
        e.origin, CreateCapabilityRequest(command_id="delayed-request", terms=e.terms)
    ).request
    request = e.app.capability_requests.assess(
        e.planner,
        request.request_id,
        CapabilityReviewCommand(
            command_id="issue-delayed-question", expected_version=request.version
        ),
    ).request
    assert request.assessment.question_id
    request = e.app.capability_requests.operate(
        e.origin,
        request.request_id,
        CapabilityOperationCommand(
            command_id="cancel-before-reply",
            expected_version=request.version,
            action="cancel",
            reason="Customer cancelled while planner checked.",
        ),
    ).request
    assert request.status == "cancelled"
    command = CapabilityReplyCommand(
        command_id="late-answer",
        expected_version=request.version,
        response_text="CementCo: "
        + CONFIRMED
        + " 120 tonnes were unallocated; the booking was confirmed before cancellation.",
    )
    intake = OperationalIntake()
    runner = SharedIdentityBatchRunner(e.app, intake, CONFIG)
    calls_before = e.learning.calls, intake.calls
    with pytest.raises(CapabilityRequestConflict, match="Request changed"):
        e.app.capability_requests.answer(
            e.planner,
            request.request_id,
            command.model_copy(update={"expected_version": request.version - 1}),
            runner=runner,
        )
    assert (e.learning.calls, intake.calls) == calls_before
    with pytest.raises(PermissionError):
        e.app.capability_requests.answer(e.loader, request.request_id, command, runner=runner)
    result = e.app.capability_requests.answer(e.planner, request.request_id, command, runner=runner)
    assert result.request.status == "cancelled"
    assert result.request.assessment == request.assessment
    assert result.request.feedback is not None
    assert (
        result.request.commitment == request.commitment
        and result.request.acceptance == request.acceptance
    )
    assert len(result.request.evidence_ids) == len(request.evidence_ids) + 1
    evidence_id = result.request.evidence_ids[-1]
    original = e.app.evidence.get(e.tenant, evidence_id, e.planner)
    assert original is not None and command.response_text in original.candidate.content
    calls = e.learning.calls, intake.calls
    cold = e.compose().capability_requests
    replay = cold.answer(e.planner, request.request_id, command, runner=runner)
    assert replay.replayed and replay.request == result.request
    assert (e.learning.calls, intake.calls) == calls
    with e.connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['revoked'] WHERE evidence_id=%s",
            (str(evidence_id),),
        )
    with pytest.raises(PermissionError):
        cold.answer(e.planner, request.request_id, command, runner=runner)
    assert (e.learning.calls, intake.calls) == calls
    with e.connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY[]::text[] WHERE evidence_id=%s",
            (str(evidence_id),),
        )
    restored = e.compose().capability_requests
    replay = restored.answer(e.planner, request.request_id, command, runner=runner)
    assert replay.replayed and replay.request == result.request
    assert restored.get(e.planner, request.request_id) == result.request
    assert restored.history(e.planner, request.request_id)[-1] == result.request
    assert (e.learning.calls, intake.calls) == calls


def test_native_episode_history_binding_old_bytes_replay_and_revoked_sources(
    operations_env, monkeypatch
):
    from fyralis.semantic_loop import capability_store as module

    e = operations_env
    run_original = e.learning.run_learning_pass_with_tools
    apply_original = module.apply_capability_changes
    captured = []
    fired = False

    def old_format(*args, **kwargs):
        records = apply_original(*args, **kwargs)
        result = []
        for record in records:
            raw = record.model_dump(mode="json")
            for episode in raw["episodes"]:
                episode.pop("definition_version", None)
            result.append(CapabilityRecord.model_validate_json(json.dumps(raw)))
        return tuple(result)

    def run(request, select, prepare, **options):
        def prepared(identifier):
            q = prepare(identifier)

            def explain(text):
                nonlocal fired
                result = q.explain(text)
                if fired:
                    return result
                fired = True
                record = max(
                    (v.record for v in q.current().capability_context), key=lambda v: v.version
                )
                step = record.definition.steps[0]
                episode = CapabilityEpisode(
                    key="historical",
                    summary="Reported bounded work",
                    step_status={step.key: "reported_done"},
                    support=step.support,
                )
                publication = CapabilityPublication(
                    command_id="legacy-episode",
                    changes=(
                        CapabilityChange(
                            key="history",
                            operation="episode",
                            capability_id=record.capability_id,
                            expected_version=record.version,
                            provider_object_id=record.provider_object_id,
                            episode=episode,
                        ),
                    ),
                )
                # Historical replay consumes the canonical command received by
                # the writer, including the current host's bound replay identity.
                canonical = normalize_native_capability_publication(
                    publication.model_dump(mode="json"),
                    q.current().capability_context,
                    read_coverage=q.current().read_coverage,
                )
                captured.append((canonical, q.current()))
                monkeypatch.setattr(module, "apply_capability_changes", old_format)
                q.publish_capabilities(publication.model_dump(mode="json"))
                monkeypatch.setattr(module, "apply_capability_changes", apply_original)
                record = max(
                    (v.record for v in q.current().capability_context), key=lambda v: v.version
                )
                renamed = record.definition.model_copy(
                    update={
                        "steps": (
                            step.model_copy(update={"key": "review"}),
                            *record.definition.steps[1:],
                        )
                    }
                )
                q.explain(
                    "Retain the historical episode under its original program; "
                    "rename the reusable step only."
                )
                q.publish_capabilities(
                    CapabilityPublication(
                        command_id="rename-definition",
                        changes=(
                            CapabilityChange(
                                key="rename",
                                operation="revise",
                                capability_id=record.capability_id,
                                expected_version=record.version,
                                provider_object_id=record.provider_object_id,
                                definition=renamed,
                                assessment=record.assessment,
                            ),
                        ),
                    ).model_dump(mode="json")
                )
                record = max(
                    (v.record for v in q.current().capability_context), key=lambda v: v.version
                )
                q.explain(
                    "A later reported episode refers to the revised program, not the earlier step."
                )
                q.publish_capabilities(
                    CapabilityPublication(
                        command_id="new-episode",
                        changes=(
                            CapabilityChange(
                                key="current",
                                operation="episode",
                                capability_id=record.capability_id,
                                expected_version=record.version,
                                provider_object_id=record.provider_object_id,
                                episode=CapabilityEpisode(
                                    key="later",
                                    summary="Later reported work",
                                    step_status={"review": "unknown"},
                                    support=step.support,
                                ),
                            ),
                        ),
                    ).model_dump(mode="json")
                )
                return result

            return replace(q, explain=explain)

        return run_original(request, select, prepared, **options)

    monkeypatch.setattr(e.learning, "run_learning_pass_with_tools", run)
    request = e.app.capability_requests.create(
        e.origin, CreateCapabilityRequest(command_id="episode-history-request", terms=e.terms)
    ).request
    e.app.capability_requests.assess(
        e.planner,
        request.request_id,
        CapabilityReviewCommand(
            command_id="episode-history-review", expected_version=request.version
        ),
    )
    identifier = e.learning.record.capability_id
    current = e.app.capabilities.current(e.origin, identifier).record
    assert current.version == 4 and current.definition_version == 2
    assert [episode.definition_version for episode in current.episodes] == [1, 2]
    assert "review" not in current.episodes[0].step_status
    old_reference = CapabilityReference(capability_id=identifier, version=2)
    historical = e.app.capabilities.get(e.origin, old_reference).record
    old_bytes = historical.model_dump_json()
    assert "definition_version" not in historical.episodes[0].model_dump()
    with e.connection_factory() as connection:
        row = connection.execute(
            "SELECT request,context,records,basis_digest FROM "
            "semantic_runs.capability_publications WHERE command_digest=%s",
            (hashlib.sha256(captured[0][0].model_dump_json().encode()).hexdigest(),),
        ).fetchone()
    native_request = ScientificLearningSeedRequest.model_validate_json(json.dumps(row[0]))
    native_context = LearningHypothesisRequest.model_validate_json(json.dumps(row[1]))
    cold = e.compose().capabilities
    replay = cold.publish(
        e.origin,
        native_request,
        native_context,
        captured[0][0],
        statements={},
        owner_ids=frozenset(),
    )
    assert replay[0].model_dump_json() == old_bytes
    assert cold.current(e.origin, identifier).record == current
    with e.connection_factory() as connection:
        assert connection.execute(
            "SELECT records,basis_digest FROM semantic_runs.capability_publications "
            "WHERE command_digest=%s",
            (hashlib.sha256(captured[0][0].model_dump_json().encode()).hexdigest(),),
        ).fetchone() == (row[2], row[3])
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['revoked'] WHERE evidence_id=%s",
            (str(e.stock.evidence_id),),
        )
    with pytest.raises((PermissionError, SemanticRunConflict)):
        cold.get(e.origin, old_reference)
    with pytest.raises((PermissionError, SemanticRunConflict)):
        cold.publish(
            e.origin,
            native_request,
            native_context,
            captured[0][0],
            statements={},
            owner_ids=frozenset(),
        )

    with e.connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY[]::text[] WHERE evidence_id=%s",
            (str(e.stock.evidence_id),),
        )
    assert cold.get(e.origin, old_reference).record.model_dump_json() == old_bytes
    assert cold.current(e.origin, identifier).record == current
