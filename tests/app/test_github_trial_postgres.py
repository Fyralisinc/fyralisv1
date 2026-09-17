import hashlib
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

import psycopg
import pytest
from psycopg import Connection

from fyralis.app import source_trial
from fyralis.app.source_trial import (
    TrialImportLimitsV1,
    TrialLiveThinkControllerV1,
    TrialScriptedThinkControllerV1,
    TrialSourceImportError,
    TrialThinkControlsV1,
    TrialThinkPlannerV1,
)
from fyralis.app.source_trial_github import GitHubTrialGrounderV1, GitHubTrialImporterV1
from fyralis.connectors.github import GitHubCollectionV1
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock, TenantId
from fyralis.ingestion import (
    EvidenceStoredPendingGroundingV1,
    IngestionCoordinator,
    NormalizedDeliveryV1,
)
from fyralis.objects import ObjectKind
from fyralis.providers import CodexCliConfig
from fyralis.semantic_loop import NoChangeCall, SemanticTurnRequest, SemanticTurnResponse
from tests.connectors.test_github_normalization_adapter import (
    descriptor,
    normalized,
    outcome,
    page,
    trusted,
)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _outputs(tmp_path: Path):
    return normalized(
        tmp_path,
        (
            outcome(page("work_items.json", GitHubCollectionV1.WORK_ITEMS)),
            outcome(page("issue_comments.json", GitHubCollectionV1.ISSUE_COMMENTS)),
            outcome(
                page(
                    "pull_reviews.json",
                    GitHubCollectionV1.PULL_REVIEWS,
                    parent_number=94,
                )
            ),
            outcome(page("review_comments.json", GitHubCollectionV1.REVIEW_COMMENTS)),
        ),
    )


def _route_counts(database_url: str) -> tuple[int, int, int]:
    with psycopg.connect(database_url) as connection:
        row = connection.execute(
            """
            SELECT
              count(*) FILTER (WHERE route.status = 'pending'),
              count(*) FILTER (WHERE readiness.current_decision = 'READY_FOR_THINK'),
              count(*) FILTER (WHERE work.current_state = 'ACCESS_PARKED')
            FROM evidence.route_outbox AS route
            LEFT JOIN evidence.route_readiness AS readiness
              ON readiness.tenant_id = route.tenant_id
             AND readiness.route_event_id = route.event_id
            LEFT JOIN ingestion.grounding_readiness_work AS work
              ON work.tenant_id = route.tenant_id
             AND work.route_event_id = route.event_id
            """
        ).fetchone()
    assert row is not None
    return int(row[0]), int(row[1]), int(row[2])


class _RecordingNoChangeModel:
    def __init__(self) -> None:
        self.requests: list[SemanticTurnRequest] = []

    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
        self.requests.append(request)
        return SemanticTurnResponse(calls=(NoChangeCall(reason="provider-free live GitHub proof"),))


def test_repository_object_kind_is_persistable(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
) -> None:
    from fyralis.objects import ObjectRegistry, RegisterObjectRequest, SourceReferenceInput

    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    registered = ObjectRegistry(connection_factory, ledger, clock=FrozenClock(instant)).register(
        RegisterObjectRequest(
            tenant_id=TenantId("tenant-synthetic"),
            kind=ObjectKind.REPOSITORY,
            canonical_name="GitHub Repository 501",
            source_reference=SourceReferenceInput(
                source_instance_id="github:synthetic",
                namespace="github.repository.id",
                value="501",
            ),
        ),
        "github-repository-kind-proof",
    )

    assert registered.object.kind is ObjectKind.REPOSITORY


def test_github_coordinator_stores_evidence_behind_grounding_readiness(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tmp_path: Path,
) -> None:
    output = _outputs(tmp_path)[0]
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    ledger.register_source(descriptor())
    result = IngestionCoordinator(
        connection_factory,
        ledger,
        clock=lambda: instant,
        accepted_normalizer_version="github-work-v1",
        source_grounding_policy_version="github-repository-v1",
    ).coordinate_github_v1(
        NormalizedDeliveryV1(
            cluster_id="github-direct-local-v1",
            stream_name=output.stream_name,
            partition=0,
            offset=0,
            envelope_bytes=output.payload,
        ),
        authority=trusted(),
        active_descriptor=descriptor(),
    )

    assert isinstance(result, EvidenceStoredPendingGroundingV1)
    assert (
        ledger.claim_outbox_events(
            TenantId("tenant-synthetic"),
            (result.route_event_id,),
            "premature-worker",
            instant.replace(year=instant.year + 1),
        )
        == ()
    )


def test_github_import_exactly_grounds_repository_and_source_scoped_actors(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    postgres_database_url: str,
    instant: datetime,
    tmp_path: Path,
) -> None:
    receipt_path = tmp_path / "import.json"
    receipt = GitHubTrialImporterV1(connection_factory, clock=FrozenClock(instant)).run(
        _outputs(tmp_path / "capture"),
        authority=trusted(),
        active_descriptor=descriptor(),
        receipt_path=receipt_path,
        limits=TrialImportLimitsV1(assimilation_batch_size=5),
    )

    assert receipt.evidence_count == 5
    assert receipt.object_count == 4
    assert receipt.repository_binding_count == 5
    assert receipt.actor_binding_count == 5
    assert receipt.binding_count == 10
    assert receipt.ready_routes == 5
    assert _route_counts(postgres_database_url) == (5, 5, 0)
    assert "Café retry policy" not in receipt_path.read_text(encoding="utf-8")
    with psycopg.connect(postgres_database_url) as connection:
        references = connection.execute(
            """
            SELECT object.object_kind, reference.reference_namespace,
                   reference.reference_value, reference.source_instance_id
            FROM objects.object_source_refs AS reference
            JOIN objects.objects AS object
              ON object.tenant_id = reference.tenant_id
             AND object.object_id = reference.object_id
            ORDER BY reference.reference_namespace, reference.reference_value
            """
        ).fetchall()
    assert references == [
        ("repository", "github.repository.id", "501", "github:synthetic"),
        ("person", "github.user.id", "78241", "github:synthetic"),
        ("person", "github.user.id", "78242", "github:synthetic"),
        ("person", "github.user.id", "78243", "github:synthetic"),
    ]

    replay = GitHubTrialImporterV1(connection_factory, clock=FrozenClock(instant)).run(
        _outputs(tmp_path / "capture"),
        authority=trusted(),
        active_descriptor=descriptor(),
        receipt_path=receipt_path,
        limits=TrialImportLimitsV1(assimilation_batch_size=5),
    )
    assert replay == receipt


def test_access_narrowing_parks_ready_routes_and_blocks_preflight(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    postgres_database_url: str,
    instant: datetime,
    tmp_path: Path,
) -> None:
    receipt_path = tmp_path / "import.json"
    GitHubTrialImporterV1(connection_factory, clock=FrozenClock(instant)).run(
        _outputs(tmp_path / "capture"),
        authority=trusted(),
        active_descriptor=descriptor(),
        receipt_path=receipt_path,
        limits=TrialImportLimitsV1(assimilation_batch_size=5),
    )
    narrowed = trusted().model_copy(update={"accepted_repository_access": ()})
    GitHubTrialGrounderV1(connection_factory, clock=FrozenClock(instant)).run(narrowed)

    assert _route_counts(postgres_database_url) == (5, 0, 5)
    with pytest.raises(TrialSourceImportError, match="current GitHub access"):
        TrialThinkPlannerV1(connection_factory).freeze(
            receipt_path,
            _sha256(receipt_path),
            TrialThinkControlsV1(assimilation_batch_size=5),
            tmp_path / "preflight.json",
            github_authority=narrowed,
        )

    allowlist_narrowed = trusted().model_copy(
        update={"allowed_repository_ids": (999,), "accepted_repository_access": ()}
    )
    with pytest.raises(TrialSourceImportError, match="current GitHub access"):
        TrialThinkPlannerV1(connection_factory).freeze(
            receipt_path,
            _sha256(receipt_path),
            TrialThinkControlsV1(assimilation_batch_size=5),
            tmp_path / "allowlist-blocked-preflight.json",
            github_authority=allowlist_narrowed,
        )


def test_installation_generation_change_parks_previously_ready_routes(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    postgres_database_url: str,
    instant: datetime,
    tmp_path: Path,
) -> None:
    GitHubTrialImporterV1(connection_factory, clock=FrozenClock(instant)).run(
        _outputs(tmp_path / "capture"),
        authority=trusted(),
        active_descriptor=descriptor(),
        receipt_path=tmp_path / "import.json",
        limits=TrialImportLimitsV1(assimilation_batch_size=5),
    )

    GitHubTrialGrounderV1(connection_factory, clock=FrozenClock(instant)).run(trusted(generation=8))

    assert _route_counts(postgres_database_url) == (5, 0, 5)


def test_github_provider_free_think_uses_current_access_and_exact_objects(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    postgres_database_url: str,
    instant: datetime,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    receipt_path = tmp_path / "import.json"
    GitHubTrialImporterV1(connection_factory, clock=FrozenClock(instant)).run(
        _outputs(tmp_path / "capture"),
        authority=trusted(),
        active_descriptor=descriptor(),
        receipt_path=receipt_path,
        limits=TrialImportLimitsV1(assimilation_batch_size=5),
    )
    preflight_path = tmp_path / "preflight.json"
    plan = TrialThinkPlannerV1(connection_factory).freeze(
        receipt_path,
        _sha256(receipt_path),
        TrialThinkControlsV1(assimilation_batch_size=5),
        preflight_path,
        github_authority=trusted(),
    )
    assert plan.schema_version == "trial-think-preflight-v3"
    assert plan.principal_compartments == ("github.repository:501",)

    requests: list[SemanticTurnRequest] = []

    def deliberate(_self: object, request: SemanticTurnRequest) -> SemanticTurnResponse:
        requests.append(request)
        return SemanticTurnResponse(calls=(NoChangeCall(reason="provider-free GitHub proof"),))

    monkeypatch.setattr(source_trial._ProviderFreeNoChangeModel, "deliberate", deliberate)
    result = TrialScriptedThinkControllerV1(connection_factory, clock=FrozenClock(instant)).run(
        preflight_path,
        _sha256(preflight_path),
        tmp_path / "think.json",
        batch_limit=1,
        github_authority=trusted(),
    )

    assert result.completed_batches == 1
    assert result.model_calls_external == 0
    assert result.state_effect_count == 0
    assert len(requests) == 1
    assert len(requests[0].context.visible_evidence) == 5
    assert {item.kind for item in requests[0].context.resolved_objects} == {
        ObjectKind.REPOSITORY,
        ObjectKind.PERSON,
    }
    assert _route_counts(postgres_database_url) == (0, 5, 0)

    narrowed = trusted().model_copy(update={"accepted_repository_access": ()})
    with pytest.raises(TrialSourceImportError, match="current GitHub access"):
        TrialScriptedThinkControllerV1(connection_factory, clock=FrozenClock(instant)).run(
            preflight_path,
            _sha256(preflight_path),
            tmp_path / "blocked.json",
            batch_limit=1,
            github_authority=narrowed,
        )


def test_github_live_think_requires_current_access_and_uses_v3_compartments(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tmp_path: Path,
) -> None:
    import_path = tmp_path / "import-live.json"
    GitHubTrialImporterV1(connection_factory, clock=FrozenClock(instant)).run(
        _outputs(tmp_path / "capture-live"),
        authority=trusted(),
        active_descriptor=descriptor(),
        receipt_path=import_path,
        limits=TrialImportLimitsV1(assimilation_batch_size=5),
    )
    preflight_path = tmp_path / "preflight-live.json"
    plan = TrialThinkPlannerV1(connection_factory).freeze(
        import_path,
        _sha256(import_path),
        TrialThinkControlsV1(assimilation_batch_size=5),
        preflight_path,
        github_authority=trusted(),
    )
    model = _RecordingNoChangeModel()
    controller = TrialLiveThinkControllerV1(
        connection_factory,
        config=CodexCliConfig(model="gpt-test-codex", reasoning_effort="medium"),
        model=model,
        clock=FrozenClock(instant),
    )

    narrowed = trusted().model_copy(update={"accepted_repository_access": ()})
    with pytest.raises(TrialSourceImportError, match="current GitHub access"):
        controller.run(
            preflight_path,
            _sha256(preflight_path),
            tmp_path / "blocked-live.json",
            data_egress_acknowledged=True,
            acknowledged_physical_call_ceiling=plan.physical_call_ceiling,
            batch_limit=1,
            github_authority=narrowed,
        )
    assert model.requests == []

    receipt = controller.run(
        preflight_path,
        _sha256(preflight_path),
        tmp_path / "live.json",
        data_egress_acknowledged=True,
        acknowledged_physical_call_ceiling=plan.physical_call_ceiling,
        batch_limit=1,
        github_authority=trusted(),
    )

    assert receipt.completed_batches == 1
    assert len(model.requests) == 1
    assert len(model.requests[0].context.visible_evidence) == 5
