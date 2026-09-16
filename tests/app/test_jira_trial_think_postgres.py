import hashlib
from collections.abc import Callable
from datetime import timedelta
from pathlib import Path

import psycopg
import pytest
from psycopg import Connection
from pydantic import ValidationError

from fyralis.app import source_trial
from fyralis.app.compose import compose_runtime
from fyralis.app.source_trial import (
    TrialImportLimitsV1,
    TrialScriptedThinkControllerV1,
    TrialSourceImportError,
    TrialThinkControlsV1,
    TrialThinkPlannerV1,
)
from fyralis.app.source_trial_jira import JiraTrialSourceImporterV3
from fyralis.foundation import FrozenClock, PrincipalContext, PrincipalId, TenantId
from fyralis.ingestion import NormalizedObservationV2
from fyralis.semantic_loop import NoChangeCall, SemanticTurnRequest, SemanticTurnResponse
from tests.app.test_jira_trial_import_postgres import _observation, _replace, _spool


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _comment_copy(value: NormalizedObservationV2, ordinal: int) -> NormalizedObservationV2:
    payload = value.payload
    if payload.kind != "jira_comment":
        raise AssertionError("comment fixture required")
    updated_at = payload.updated_at + timedelta(seconds=ordinal)
    comment_id = str(30_001 + ordinal)
    revision = updated_at.isoformat(timespec="microseconds")
    data = value.model_dump(mode="python")
    data.update(
        provider_item_id=f"jira:comment:{comment_id}",
        provider_revision_id=revision,
        immutable_event_id=f"jira:comment:{comment_id}:{revision}",
        source_created_at=updated_at,
        source_updated_at=updated_at,
        payload=payload.model_copy(
            update={
                "comment_id": comment_id,
                "created_at": updated_at,
                "updated_at": updated_at,
            }
        ),
    )
    return NormalizedObservationV2.model_validate(data, strict=True)


def _route_counts(database_url: str) -> tuple[int, int]:
    with psycopg.connect(database_url) as connection:
        row = connection.execute(
            """
            SELECT
              count(*) FILTER (WHERE status = 'pending'),
              count(*) FILTER (WHERE status = 'published')
            FROM evidence.route_outbox
            """
        ).fetchone()
    assert row is not None
    return int(row[0]), int(row[1])


def test_jira_preflight_requires_exact_digest_and_both_primary_bindings(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    postgres_database_url: str,
    instant,
    tmp_path: Path,
) -> None:
    spool = _spool(
        tmp_path / "spool",
        (_observation("jira_comment.json"), _observation("jira_issue.json")),
    )
    import_path = tmp_path / "import.json"
    imported = JiraTrialSourceImporterV3(connection_factory, clock=FrozenClock(instant)).run(
        spool,
        import_path,
        limits=TrialImportLimitsV1(assimilation_batch_size=2),
    )
    controls = TrialThinkControlsV1(assimilation_batch_size=2)

    with pytest.raises(TrialSourceImportError, match="digest does not match"):
        TrialThinkPlannerV1(connection_factory).freeze(
            import_path, "0" * 64, controls, tmp_path / "wrong.json"
        )

    preflight_path = tmp_path / "preflight.json"
    plan = TrialThinkPlannerV1(connection_factory).freeze(
        import_path,
        _sha256(import_path),
        controls,
        preflight_path,
    )

    assert plan.schema_version == "trial-think-preflight-v2"
    assert plan.corpus_digest == imported.corpus_digest
    assert plan.binding_count == 7
    assert tuple(len(batch.evidence_ids) for batch in plan.batches) == (2,)
    assert plan.batches[0].mandatory_context_characters > plan.batches[0].trigger_characters
    assert _route_counts(postgres_database_url) == (2, 0)
    assert "Café deployment" not in preflight_path.read_text(encoding="utf-8")

    with psycopg.connect(postgres_database_url) as connection:
        connection.execute(
            """
            UPDATE objects.evidence_binding_decisions
            SET resolver_version = 'untrusted-test-resolver'
            WHERE binding_id = (
              SELECT binding_id
              FROM objects.evidence_binding_decisions
              WHERE resolver_version = 'trial-jira-issue-source-reference-v1'
              ORDER BY binding_id
              LIMIT 1
            )
            """
        )
        connection.commit()
    with pytest.raises(TrialSourceImportError, match="does not cover"):
        TrialThinkPlannerV1(connection_factory).freeze(
            import_path,
            _sha256(import_path),
            controls,
            tmp_path / "missing-required-binding.json",
        )


def test_jira_scripted_think_exposes_project_issue_and_actor_context_and_resumes(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    postgres_database_url: str,
    instant,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    comment = _observation("jira_comment.json")
    spool = _spool(
        tmp_path / "spool",
        (
            comment,
            _comment_copy(comment, 1),
            _comment_copy(comment, 2),
            _observation("jira_issue.json"),
        ),
    )
    import_path = tmp_path / "import.json"
    JiraTrialSourceImporterV3(connection_factory, clock=FrozenClock(instant)).run(
        spool,
        import_path,
        limits=TrialImportLimitsV1(assimilation_batch_size=2),
    )
    preflight_path = tmp_path / "preflight.json"
    plan = TrialThinkPlannerV1(connection_factory).freeze(
        import_path,
        _sha256(import_path),
        TrialThinkControlsV1(assimilation_batch_size=2),
        preflight_path,
    )
    assert tuple(len(batch.evidence_ids) for batch in plan.batches) == (2, 2)

    requests: list[SemanticTurnRequest] = []

    def deliberate(_self: object, request: SemanticTurnRequest) -> SemanticTurnResponse:
        requests.append(request)
        return SemanticTurnResponse(calls=(NoChangeCall(reason="provider-free Jira proof"),))

    monkeypatch.setattr(source_trial._ProviderFreeNoChangeModel, "deliberate", deliberate)
    controller = TrialScriptedThinkControllerV1(connection_factory, clock=FrozenClock(instant))
    first = controller.run(
        preflight_path,
        _sha256(preflight_path),
        tmp_path / "first.json",
        batch_limit=1,
    )
    resumed = controller.run(
        preflight_path,
        _sha256(preflight_path),
        tmp_path / "resumed.json",
        batch_limit=5,
    )

    assert first.completed_batches == resumed.completed_batches == 1
    assert first.remaining_planned_batches == 1
    assert resumed.remaining_planned_batches == 0
    assert first.model_calls_external == resumed.model_calls_external == 0
    assert first.state_effect_count == resumed.state_effect_count == 0
    assert _route_counts(postgres_database_url) == (0, 4)
    assert len(requests) == 2
    assert {
        source.source_type for request in requests for source in request.context.source_context
    } == {"jira"}
    names = {
        item.canonical_name for request in requests for item in request.context.resolved_objects
    }
    assert names == {
        "Jira Project 10001",
        "Jira Issue 20001",
        "Jira user account-assignee",
        "Jira user account-commenter",
        "Jira user account-reporter",
    }
    assert all(
        evidence.bound_object_handles
        for request in requests
        for evidence in request.context.visible_evidence
        if evidence.handle in request.context.trigger.evidence_handles
    )
    assert "Café deployment" not in (tmp_path / "resumed.json").read_text(encoding="utf-8")


def test_trial_think_rejects_size_one_before_any_route_can_be_claimed() -> None:
    with pytest.raises(ValidationError, match="greater than or equal to 2"):
        TrialThinkControlsV1(assimilation_batch_size=1)


def test_jira_issue_revision_enters_and_completes_provider_free_reconciliation(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    postgres_database_url: str,
    instant,
    tmp_path: Path,
) -> None:
    issue = _observation("jira_issue.json")
    initial_spool = _spool(
        tmp_path / "initial-spool",
        (_observation("jira_comment.json"), issue),
    )
    initial_import = tmp_path / "initial-import.json"
    JiraTrialSourceImporterV3(connection_factory, clock=FrozenClock(instant)).run(
        initial_spool,
        initial_import,
        limits=TrialImportLimitsV1(assimilation_batch_size=2),
    )
    preflight = tmp_path / "preflight.json"
    TrialThinkPlannerV1(connection_factory).freeze(
        initial_import,
        _sha256(initial_import),
        TrialThinkControlsV1(assimilation_batch_size=2),
        preflight,
    )
    TrialScriptedThinkControllerV1(connection_factory, clock=FrozenClock(instant)).run(
        preflight,
        _sha256(preflight),
        tmp_path / "initial-think.json",
        batch_limit=1,
    )

    revised = _replace(
        issue,
        issue_key="SAFE-2",
        updated_at=issue.source_updated_at + timedelta(minutes=5),
    )
    revision_spool = _spool(tmp_path / "revision-spool", (revised,), marker="b")
    revision_receipt = JiraTrialSourceImporterV3(
        connection_factory, clock=FrozenClock(instant)
    ).run(revision_spool, tmp_path / "revision-import.json")
    assert revision_receipt.pending_routes == 1

    local_requests: list[SemanticTurnRequest] = []

    class ProviderFreeNoChange:
        def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
            local_requests.append(request)
            return SemanticTurnResponse(
                calls=(NoChangeCall(reason="provider-free Jira revision proof"),)
            )

    application = compose_runtime(
        connection_factory, ProviderFreeNoChange(), clock=FrozenClock(instant)
    )
    tenant_id = TenantId("tenant-synthetic")
    principal = PrincipalContext(
        tenant_id=tenant_id,
        principal_id=PrincipalId("jira-t4-reconciliation"),
        policy_version=1,
    )
    scope = application.reconciliation.route_evidence_once(
        tenant_id, principal, "jira-t4-reconciliation"
    )

    assert scope is not None
    assert not scope.targets
    results = application.reconciliation.work_once(tenant_id, principal, "jira-t4-reconciliation")
    assert results
    assert all(item.scope.status.value == "complete" for item in results)
    assert len(local_requests) == 1
    assert _route_counts(postgres_database_url) == (0, 3)
