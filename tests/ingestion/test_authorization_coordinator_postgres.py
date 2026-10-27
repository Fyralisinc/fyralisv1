from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import psycopg
import pytest

from fyralis.app.authorization import (
    AuthorizationCoordinator,
    InstallationAuthorizationV1,
    ItemLifecycleAuthorizationV1,
    PrimaryLifecycleAuthorizationV1,
    ScopeAuthorizationV1,
)
from fyralis.evidence import EvidenceLedger, SemanticRoute
from fyralis.foundation import FrozenClock, PrincipalContext, PrincipalId, TenantId
from tests.ingestion.test_coordinator_postgres import NOW, _ledger
from tests.ingestion.test_grounding_worker_postgres import _catalog, _seed_work, _worker

TENANT = TenantId("tenant-synthetic")


def _principal(*compartments: str, version: int = 1) -> PrincipalContext:
    return PrincipalContext(
        tenant_id=TENANT,
        principal_id=PrincipalId("semantic-worker"),
        compartments=frozenset(compartments),
        policy_version=version,
    )


def _ready_for_authorization(connection_factory) -> str:
    work_id = _seed_work(connection_factory)
    _catalog(connection_factory)
    result = _worker(connection_factory).run_batch(
        worker_id="grounder", limit=1, lease_until=NOW + timedelta(minutes=1)
    )
    assert result.completed_pending_authorization == 1
    return work_id


def _authorize_baseline(coordinator: AuthorizationCoordinator) -> None:
    coordinator.record_installation(
        InstallationAuthorizationV1(
            tenant_id=TENANT,
            source_instance_id="jira:synthetic",
            connector_installation_id="installation-synthetic",
            installation_generation=7,
            authority_version=1,
            active=True,
        )
    )
    for scope_kind, namespace, value in (
        ("installation", "connector.installation.id", "installation-synthetic"),
        ("primary", "jira.project.id", "10001"),
        ("item", "source.item.key", "20001"),
    ):
        coordinator.record_scope_access(
            ScopeAuthorizationV1(
                tenant_id=TENANT,
                source_instance_id="jira:synthetic",
                scope_kind=scope_kind,
                reference_namespace=namespace,
                reference_value=value,
                authority_version=1,
                access_state="allowed",
                required_compartments=frozenset({"jira.project:10001"}),
            )
        )
    coordinator.record_primary_lifecycle(
        PrimaryLifecycleAuthorizationV1(
            tenant_id=TENANT,
            source_instance_id="jira:synthetic",
            reference_namespace="jira.project.id",
            reference_value="10001",
            authority_version=1,
            lifecycle_state="active",
        )
    )
    coordinator.record_item_lifecycle(
        ItemLifecycleAuthorizationV1(
            tenant_id=TENANT,
            source_instance_id="jira:synthetic",
            source_item_key="20001",
            authority_version=1,
            lifecycle_state="active",
        )
    )


def test_only_complete_current_authority_promotes_and_exposes_evidence(
    postgres_database_url: str, connection_factory
) -> None:
    work_id = _ready_for_authorization(connection_factory)
    coordinator = AuthorizationCoordinator(connection_factory, clock=FrozenClock(NOW))
    _authorize_baseline(coordinator)
    principal = _principal("jira.project:10001")

    decision = coordinator.evaluate(
        tenant_id=TENANT, grounding_work_id=work_id, principal=principal
    )

    assert decision.decision == "READY_FOR_THINK"
    assert coordinator.route_is_currently_authorized(
        tenant_id=TENANT,
        route_event_id=decision.route_event_id,
        principal=principal,
    )
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(NOW))
    assert ledger.get(TENANT, decision.evidence_id, principal) is not None
    assert (
        len(
            ledger.claim_outbox(
                TENANT,
                "think-worker",
                1,
                NOW + timedelta(minutes=1),
                semantic_route=SemanticRoute.ASSIMILATE,
            )
        )
        == 1
    )
    with psycopg.connect(postgres_database_url) as connection:
        row = connection.execute(
            "SELECT current_state FROM ingestion.grounding_readiness_work"
        ).fetchone()
    assert row == ("READY_FOR_THINK",)


@pytest.mark.parametrize(
    ("access_state", "required_compartments"),
    (
        ("revoked", frozenset()),
        ("allowed", frozenset({"jira.project:10001", "jira.group:restricted"})),
    ),
)
def test_permission_revocation_or_narrowing_fences_route_and_stored_evidence(
    access_state: str,
    required_compartments: frozenset[str],
    connection_factory,
) -> None:
    work_id = _ready_for_authorization(connection_factory)
    coordinator = AuthorizationCoordinator(connection_factory, clock=FrozenClock(NOW))
    _authorize_baseline(coordinator)
    principal = _principal("jira.project:10001")
    ready = coordinator.evaluate(tenant_id=TENANT, grounding_work_id=work_id, principal=principal)
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT evidence.document_evidence_visible_at(%s, %s, %s, %s, 0, 0)",
            (
                str(TENANT),
                str(ready.evidence_id),
                str(principal.principal_id),
                sorted(principal.compartments),
            ),
        ).fetchone() == (True,)

    coordinator.record_scope_access(
        ScopeAuthorizationV1(
            tenant_id=TENANT,
            source_instance_id="jira:synthetic",
            scope_kind="primary",
            reference_namespace="jira.project.id",
            reference_value="10001",
            authority_version=2,
            access_state=access_state,
            required_compartments=required_compartments,
        )
    )

    assert not coordinator.route_is_currently_authorized(
        tenant_id=TENANT, route_event_id=ready.route_event_id, principal=principal
    )
    assert (
        EvidenceLedger(connection_factory, clock=FrozenClock(NOW)).get(
            TENANT, ready.evidence_id, principal
        )
        is None
    )
    assert (
        _ledger(connection_factory).claim_outbox(
            TENANT, "think-worker", 1, NOW + timedelta(minutes=1)
        )
        == ()
    )
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT evidence.document_evidence_visible_at(%s, %s, %s, %s, 0, 0)",
            (
                str(TENANT),
                str(ready.evidence_id),
                str(principal.principal_id),
                sorted(principal.compartments),
            ),
        ).fetchone() == (False,)


@pytest.mark.parametrize("operation", ("deleted", "retracted", "moved"))
def test_item_lifecycle_changes_park_and_fence_ready_work(
    operation: str, connection_factory
) -> None:
    work_id = _ready_for_authorization(connection_factory)
    coordinator = AuthorizationCoordinator(connection_factory, clock=FrozenClock(NOW))
    _authorize_baseline(coordinator)
    principal = _principal("jira.project:10001")
    ready = coordinator.evaluate(tenant_id=TENANT, grounding_work_id=work_id, principal=principal)

    coordinator.record_item_lifecycle(
        ItemLifecycleAuthorizationV1(
            tenant_id=TENANT,
            source_instance_id="jira:synthetic",
            source_item_key="20001",
            authority_version=2,
            lifecycle_state=operation,
            destination_reference_namespace=("jira.project.id" if operation == "moved" else None),
            destination_reference_value="10002" if operation == "moved" else None,
        )
    )

    assert not coordinator.route_is_currently_authorized(
        tenant_id=TENANT, route_event_id=ready.route_event_id, principal=principal
    )


def test_project_removal_and_installation_generation_change_fence_routes(
    connection_factory,
) -> None:
    work_id = _ready_for_authorization(connection_factory)
    coordinator = AuthorizationCoordinator(connection_factory, clock=FrozenClock(NOW))
    _authorize_baseline(coordinator)
    principal = _principal("jira.project:10001")
    ready = coordinator.evaluate(tenant_id=TENANT, grounding_work_id=work_id, principal=principal)

    coordinator.record_primary_lifecycle(
        PrimaryLifecycleAuthorizationV1(
            tenant_id=TENANT,
            source_instance_id="jira:synthetic",
            reference_namespace="jira.project.id",
            reference_value="10001",
            authority_version=2,
            lifecycle_state="removed",
        )
    )
    assert not coordinator.route_is_currently_authorized(
        tenant_id=TENANT, route_event_id=ready.route_event_id, principal=principal
    )

    coordinator.record_installation(
        InstallationAuthorizationV1(
            tenant_id=TENANT,
            source_instance_id="jira:synthetic",
            connector_installation_id="installation-synthetic",
            installation_generation=8,
            authority_version=2,
            active=True,
        )
    )
    decision = coordinator.evaluate(
        tenant_id=TENANT, grounding_work_id=work_id, principal=principal
    )
    assert decision.decision == "ACCESS_PARKED"


def test_same_authority_version_with_different_content_is_rejected(
    connection_factory,
) -> None:
    _ready_for_authorization(connection_factory)
    coordinator = AuthorizationCoordinator(connection_factory, clock=FrozenClock(NOW))
    _authorize_baseline(coordinator)

    with pytest.raises(ValueError, match="authority version conflict"):
        coordinator.record_scope_access(
            ScopeAuthorizationV1(
                tenant_id=TENANT,
                source_instance_id="jira:synthetic",
                scope_kind="primary",
                reference_namespace="jira.project.id",
                reference_value="10001",
                authority_version=1,
                access_state="revoked",
                required_compartments=frozenset(),
            )
        )


def test_batched_item_lifecycle_rolls_back_every_head_on_stale_member(
    connection_factory,
) -> None:
    coordinator = AuthorizationCoordinator(connection_factory, clock=FrozenClock(NOW))
    coordinator.record_item_lifecycle(
        ItemLifecycleAuthorizationV1(
            tenant_id=TENANT,
            source_instance_id="jira:synthetic",
            source_item_key="item-b",
            authority_version=3,
            lifecycle_state="active",
        )
    )

    with pytest.raises(ValueError, match="authority version is stale"):
        coordinator.record_item_lifecycle_batch(
            (
                ItemLifecycleAuthorizationV1(
                    tenant_id=TENANT,
                    source_instance_id="jira:synthetic",
                    source_item_key="item-a",
                    authority_version=2,
                    lifecycle_state="retracted",
                ),
                ItemLifecycleAuthorizationV1(
                    tenant_id=TENANT,
                    source_instance_id="jira:synthetic",
                    source_item_key="item-b",
                    authority_version=2,
                    lifecycle_state="retracted",
                ),
            )
        )

    with connection_factory() as connection:
        assert connection.execute(
            "SELECT source_item_key, authority_version, lifecycle_state "
            "FROM ingestion.item_lifecycle_heads "
            "WHERE tenant_id=%s AND source_instance_id=%s ORDER BY source_item_key",
            (str(TENANT), "jira:synthetic"),
        ).fetchall() == [("item-b", 3, "active")]


def test_concurrent_authority_updates_cannot_replace_a_newer_head(connection_factory) -> None:
    _ready_for_authorization(connection_factory)
    coordinator = AuthorizationCoordinator(connection_factory, clock=FrozenClock(NOW))
    coordinator.record_installation(
        InstallationAuthorizationV1(
            tenant_id=TENANT,
            source_instance_id="jira:synthetic",
            connector_installation_id="installation-synthetic",
            installation_generation=7,
            authority_version=1,
            active=True,
        )
    )

    def update(version: int) -> None:
        coordinator.record_installation(
            InstallationAuthorizationV1(
                tenant_id=TENANT,
                source_instance_id="jira:synthetic",
                connector_installation_id="installation-synthetic",
                installation_generation=version + 6,
                authority_version=version,
                active=True,
            )
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(update, version) for version in (2, 3)]
    errors = [future.exception() for future in futures if future.exception() is not None]
    assert all(isinstance(error, ValueError) and "stale" in str(error) for error in errors)

    with connection_factory() as connection:
        head = connection.execute(
            "SELECT authority_version, installation_generation "
            "FROM ingestion.installation_authorization_heads "
            "WHERE tenant_id = %s AND source_instance_id = %s",
            (str(TENANT), "jira:synthetic"),
        ).fetchone()
    assert head == (3, 9)
