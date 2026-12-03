"""Reviewed teaching publishes through native State/Learning without another model contact."""

from contextlib import contextmanager
from dataclasses import replace

import pytest

from fyralis.app.demonstrations import TeachingCapture, TeachingStep
from fyralis.app.human_goal_evidence import append_human_report
from fyralis.app.workflow_learning import WorkflowLearningPublisher
from fyralis.execution import WorkNotFound
from fyralis.foundation import PrincipalId, RunId
from fyralis.semantic_loop import learning_compat
from fyralis.semantic_loop.errors import SemanticRunConflict
from fyralis.semantic_loop.scientific_learning import (
    PostgresScientificLearningLoop,
    ScientificLearningFrontierRequest,
)
from fyralis.tools import canonical_json
from tests.execution.test_workflow_authoring_native import (
    execute_workflow_trial,
    native_gate_company,
    repository_draft,
    repository_profiles,
)


def prepare_promotion(connect, directory, tenant, instant):
    app, host, principal, _, seeded, _ = native_gate_company(connect, directory, tenant, instant)
    draft = repository_draft(str(seeded.company.object_id))
    trial = execute_workflow_trial(
        host,
        principal,
        draft,
        profiles=repository_profiles(),
        values={"branch": "fyralis/learning-proof", "output": "reviewed-repository-packet.json"},
        command_id="workflow-learning-trial",
    )
    # The G0 helper supplies the trial admission policy; native action readback must use
    # that same Work service rather than the fixture's unrelated installed-method policy.
    host.work = trial.service
    app = replace(app, work=trial.service)
    teaching = app.demonstrations.capture(
        principal,
        TeachingCapture(
            command_id="workflow-learning-teaching",
            provider_object_id=seeded.company.object_id,
            demonstrator_object_id=seeded.actor.object_id,
            scope=draft.limits.scope,
            narration="I reviewed this local method and completed its independently checked trial.",
            artifacts=(trial.proposal,),
            steps=tuple(
                TeachingStep(
                    key=step.key,
                    action=step.action,
                    artifact_indexes=(0,),
                    rationale="The exact reviewed method was locally demonstrated.",
                    meaning="observed_practice",
                )
                for step in draft.method.steps
            ),
            action_command_ids=tuple(result.command_id for result in trial.frame.results),
        ),
    )
    text = canonical_json(
        {
            "kind": "workflow_future_use",
            "draft_digest": draft.digest,
            "trial_work_id": trial.frame.request.command_id,
            "scope": draft.limits.scope,
            "authenticated_principal_id": str(principal.principal_id),
            "provider_object_id": draft.provider_object_id,
            "actor_object_id": str(seeded.actor.object_id),
            "teaching_evidence_id": str(teaching),
        }
    )
    snapshot = app.retrieval.freeze_snapshot(tenant, principal, RunId("workflow-consent-proof"))
    grant = app.demonstrations.authorize(principal, seeded.company.object_id)
    with connect() as connection:

        @contextmanager
        def borrowed():
            yield connection

        consent = append_human_report(
            borrowed,
            connection,
            principal,
            grant,
            clock=host.clock,
            kind="demonstration",
            command="workflow-learning-consent",
            text=text,
            attributes=(("authenticated_principal_id", str(principal.principal_id)),),
            evidence_ids=(teaching,),
            object_ids=(seeded.company.object_id, seeded.actor.object_id),
            snapshot=snapshot,
        ).evidence
    return app, host, principal, draft, trial, teaching, consent


def test_reviewed_method_native_publication_replays_without_contacts_or_ordinary_checkpoint_changes(
    connection_factory,
    tmp_path,
    tenant,
    instant,
):
    app, host, principal, draft, trial, teaching, consent = prepare_promotion(
        connection_factory, tmp_path, tenant, instant
    )
    with connection_factory() as connection:
        prior = connection.execute(
            "SELECT learning_scope,last_processed_learning_sequence FROM "
            "semantic_runs.learning_checkpoints ORDER BY learning_scope"
        ).fetchall()
    publisher = WorkflowLearningPublisher(app, clock=host.clock)
    arguments = dict(
        draft=draft,
        teaching_evidence_id=teaching,
        trial_work_id=trial.frame.request.command_id,
        consent_evidence_id=consent.evidence_id,
        command_id="save-reviewed-method",
    )
    first = publisher.publish(principal, **arguments)
    assert first.version == 1 and first.definition.outcome == draft.outcome.description
    assert first.assessment.basis == "reported_action"
    assert "general reliability" in first.assessment.limits[0]
    replay = publisher.publish(principal, **arguments)
    assert replay == first
    with connection_factory() as connection:
        checkpoints = connection.execute(
            "SELECT learning_scope,last_processed_learning_sequence FROM "
            "semantic_runs.learning_checkpoints ORDER BY learning_scope"
        ).fetchall()
        batches = connection.execute(
            "SELECT model_request FROM semantic_runs.learning_batches "
            "WHERE learning_scope LIKE 'workflow_authoring:%'"
        ).fetchall()
    assert [row for row in checkpoints if not row[0].startswith("workflow_authoring:")] == prior
    assert len(batches) == 1 and len(batches[0][0]["frontier_entries"]) == 1
    assert batches[0][0]["pending_work_claims"] == []
    targeted = PostgresScientificLearningLoop(
        connection_factory,
        object(),
        app.object_states,
        app.learning,
        app.investigations,
        clock=host.clock,
        retrieval=app.retrieval,
    )
    # Unknown/denied exact sources cannot create a checkpoint or fall back to company intake.
    with pytest.raises(PermissionError, match="current teaching observations"):
        learning_compat.run_frontier_once(
            targeted,
            ScientificLearningFrontierRequest(
                tenant_id=tenant,
                principal=principal,
                learning_run_id=RunId("missing-teaching"),
                learning_scope="workflow_authoring:missing-teaching",
                source_entry_version_ids=("unavailable-source",),
            ),
        )
    with connection_factory() as connection:
        assert (
            connection.execute(
                "SELECT 1 FROM semantic_runs.learning_checkpoints "
                "WHERE learning_scope='workflow_authoring:missing-teaching'"
            ).fetchone()
            is None
        )


def test_exact_teaching_frontier_preserves_old_bytes_and_rejects_ordinary_scope(tenant):
    from tests.retrieval.conftest import principal

    original = ScientificLearningFrontierRequest(
        tenant_id=tenant,
        principal=principal(tenant),
        learning_run_id=RunId("old"),
        learning_scope="company",
    )
    assert "source_entry_version_ids" not in original.model_dump_json()
    with pytest.raises(ValueError, match="fresh workflow_authoring"):
        ScientificLearningFrontierRequest(
            tenant_id=tenant,
            principal=principal(tenant),
            learning_run_id=RunId("wrong"),
            learning_scope="company",
            source_entry_version_ids=("private-source",),
        )


def test_distinct_native_learning_principal_preserves_operator_actions_and_source_disclosure(
    connection_factory,
    tmp_path,
    tenant,
    instant,
):
    app, host, principal, draft, trial, teaching, consent = prepare_promotion(
        connection_factory, tmp_path, tenant, instant
    )
    knowledge = principal.model_copy(
        update={
            "principal_id": PrincipalId("company-learning"),
        }
    )
    app.capability_execution.capability_reader = lambda operator: knowledge
    app.capability_execution.disclose_capability = (
        app.capability_inquiries.authorize_capability_disclosure
    )
    publisher = WorkflowLearningPublisher(app, clock=host.clock)
    arguments = dict(
        draft=draft,
        teaching_evidence_id=teaching,
        trial_work_id=trial.frame.request.command_id,
        consent_evidence_id=consent.evidence_id,
        command_id="save-under-native-learning-principal",
    )
    record = publisher.publish(principal, **arguments)
    assert app.capability_execution._current(principal, record.capability_id).record == record
    assert host.work.read_saved(principal, trial.frame.request.command_id) == trial.frame
    with pytest.raises((PermissionError, WorkNotFound)):
        host.work.read_saved(knowledge, trial.frame.request.command_id)
    # Controlled authority fault on this owned native source; restore exactly afterwards.
    with connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['withheld-qualification'] "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (str(tenant), str(consent.evidence_id)),
        )
    with pytest.raises((PermissionError, SemanticRunConflict)):
        app.capability_execution._current(principal, record.capability_id)
    with pytest.raises(PermissionError, match="consent is unavailable"):
        publisher.publish(principal, **arguments)
    with connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY[]::text[] "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (str(tenant), str(consent.evidence_id)),
        )
    assert publisher.publish(principal, **arguments) == record
    assert app.capability_execution._current(principal, record.capability_id).record == record
