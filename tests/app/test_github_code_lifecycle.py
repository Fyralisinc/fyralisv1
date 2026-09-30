from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from fyralis.app.github_code_lifecycle import (
    GitHubCodeLifecycleCoordinatorV1,
    GitHubOpenPullInventoryV1,
    build_github_open_pull_inventory_v1,
)
from fyralis.connectors.github import (
    GitHubCollectionV1,
    GitHubGovernedAcquisitionWorker,
    GitHubResourceClientV1,
    github_acquisition_installation_v1,
    github_collection_resource_v1,
)
from fyralis.connectors.runtime import (
    AcquisitionLaneV1,
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    PostgresAcquisitionState,
)
from tests.app.test_github_code_snapshot_custody import _authority
from tests.connectors.test_github_acquisition_runtime import (
    config,
    credential,
    mock_github,
)

NOW = datetime(2026, 10, 1, 14, 0, tzinfo=UTC)
_WORK_PAGE_BYTES = (
    Path(__file__).parents[1]
    / "connectors"
    / "fixtures"
    / "github"
    / "normalization_v1"
    / "work_items.json"
).read_bytes()
WORK_PAGE = json.dumps(
    [{**item, "state": "open"} for item in json.loads(_WORK_PAGE_BYTES)],
    ensure_ascii=False,
    separators=(",", ":"),
    sort_keys=True,
).encode()


def _completed_open_inventory(connection_factory):
    first_page = WORK_PAGE
    with mock_github([(200, {}, first_page), (200, {}, b"[]")]) as (base_url, _):
        configuration = config(base_url)
        installation = github_acquisition_installation_v1(
            configuration.authority,
            authority_digest="7" * 64,
            credential_reference="secret://synthetic/github/token",
        )
        resource = github_collection_resource_v1(
            installation,
            authority=configuration.authority,
            repository_id=501,
            collection=GitHubCollectionV1.OPEN_WORK_ITEMS,
        )
        state = PostgresAcquisitionState(connection_factory)
        state.register_installation(installation, now=NOW)
        state.register_resource(resource, now=NOW)
        objects = InMemoryRawObjectStore()
        worker = GitHubGovernedAcquisitionWorker(
            state=state,
            installation=installation,
            client=GitHubResourceClientV1(
                configuration,
                credential(),
                current_authority=lambda: configuration.authority,
            ),
            objects=objects,
            broker=InMemoryRawBroker(),
            owner_id="github-open-inventory",
        )
        worker.process_one(now=NOW)
        worker.process_one(now=NOW + timedelta(seconds=1))
    return state, installation, resource, objects


def test_latest_complete_open_cycle_builds_exact_pull_inventory(connection_factory) -> None:
    state, installation, resource, objects = _completed_open_inventory(connection_factory)

    attempts = state.completed_cycle_attempts(installation, resource)
    inventory = build_github_open_pull_inventory_v1(
        installation,
        resource,
        attempts,
        objects=objects,
    )

    assert len(attempts) == 2
    assert tuple(attempt.cursor_version_before for attempt in attempts) == (0, 1)
    assert inventory.repository_id == 501
    assert inventory.open_pull_numbers == (94,)
    assert inventory.terminal_cursor_version == 2


def test_latest_complete_cycle_excludes_the_previous_inventory(connection_factory) -> None:
    first_cycle = json.dumps(
        [
            {key: value for key, value in item.items() if key != "pull_request"}
            for item in json.loads(WORK_PAGE)
        ],
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    ).encode()
    replacement = json.dumps(
        [
            {**item, "number": 105 if item.get("pull_request") is not None else item["number"]}
            for item in json.loads(WORK_PAGE)
        ],
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    ).encode()
    with mock_github(
        [(200, {}, first_cycle), (200, {}, b"[]"), (200, {}, replacement), (200, {}, b"[]")]
    ) as (base_url, _):
        configuration = config(base_url)
        installation = github_acquisition_installation_v1(
            configuration.authority,
            authority_digest="9" * 64,
            credential_reference="secret://synthetic/github/token",
        )
        resource = github_collection_resource_v1(
            installation,
            authority=configuration.authority,
            repository_id=501,
            collection=GitHubCollectionV1.OPEN_WORK_ITEMS,
        )
        state = PostgresAcquisitionState(connection_factory)
        state.register_installation(installation, now=NOW)
        state.register_resource(resource, now=NOW)
        objects = InMemoryRawObjectStore()
        worker = GitHubGovernedAcquisitionWorker(
            state=state,
            installation=installation,
            client=GitHubResourceClientV1(
                configuration,
                credential(),
                current_authority=lambda: configuration.authority,
            ),
            objects=objects,
            broker=InMemoryRawBroker(),
            owner_id="github-latest-open-inventory",
        )
        for offset in (0, 1, 301, 302):
            worker.process_one(now=NOW + timedelta(seconds=offset))

    attempts = state.completed_cycle_attempts(installation, resource)
    inventory = build_github_open_pull_inventory_v1(
        installation,
        resource,
        attempts,
        objects=objects,
    )

    assert tuple(attempt.cursor_version_before for attempt in attempts) == (2, 3)
    assert inventory.open_pull_numbers == (105,)
    assert inventory.terminal_cursor_version == 4


def test_incomplete_open_cycle_cannot_retire_overlays(connection_factory) -> None:
    first_page = WORK_PAGE
    with mock_github([(200, {}, first_page)]) as (base_url, _):
        configuration = config(base_url)
        installation = github_acquisition_installation_v1(
            configuration.authority,
            authority_digest="8" * 64,
            credential_reference="secret://synthetic/github/token",
        )
        resource = github_collection_resource_v1(
            installation,
            authority=configuration.authority,
            repository_id=501,
            collection=GitHubCollectionV1.OPEN_WORK_ITEMS,
        )
        state = PostgresAcquisitionState(connection_factory)
        state.register_installation(installation, now=NOW)
        state.register_resource(resource, now=NOW)
        worker = GitHubGovernedAcquisitionWorker(
            state=state,
            installation=installation,
            client=GitHubResourceClientV1(
                configuration,
                credential(),
                current_authority=lambda: configuration.authority,
            ),
            objects=InMemoryRawObjectStore(),
            broker=InMemoryRawBroker(),
            owner_id="github-incomplete-inventory",
        )
        worker.process_one(now=NOW)

    with pytest.raises(Exception, match="complete cycle"):
        state.completed_cycle_attempts(installation, resource)


def test_open_inventory_rejects_raw_object_tamper(connection_factory) -> None:
    state, installation, resource, _objects = _completed_open_inventory(connection_factory)

    class TamperedObjects:
        def read(self, _key: str) -> bytes:
            return b"[]"

    with pytest.raises(ValueError, match="integrity verification"):
        build_github_open_pull_inventory_v1(
            installation,
            resource,
            state.completed_cycle_attempts(installation, resource),
            objects=TamperedObjects(),
        )


def test_open_inventory_rejects_non_live_resource_semantics(connection_factory) -> None:
    state, installation, resource, objects = _completed_open_inventory(connection_factory)

    with pytest.raises(ValueError, match="open-work resource"):
        build_github_open_pull_inventory_v1(
            installation,
            resource.model_copy(update={"lane": AcquisitionLaneV1.BACKFILL}),
            state.completed_cycle_attempts(installation, resource),
            objects=objects,
        )


class _CodeService:
    def __init__(self) -> None:
        self.authorities = []

    def reconcile_access(self, authority) -> None:
        self.authorities.append(authority)


class _Overlays:
    def __init__(self) -> None:
        self.calls = []

    def reconcile(self, authority, *, open_pulls):
        self.calls.append((authority, open_pulls))
        return 3


def test_lifecycle_requires_every_allowed_repository_before_reconciling() -> None:
    service = _CodeService()
    overlays = _Overlays()
    coordinator = GitHubCodeLifecycleCoordinatorV1(service, overlays)
    inventory = GitHubOpenPullInventoryV1(
        tenant_id="tenant-code-custody",
        source_instance_id="github:custody",
        connector_installation_id="installation-custody",
        repository_id=501,
        installation_generation=3,
        open_pull_numbers=(94,),
        terminal_cursor_version=2,
        capture_ids=("1" * 32,),
        page_digests=("2" * 64,),
    )
    authority = _authority(repositories=(501, 902))

    with pytest.raises(ValueError, match="complete allowed-Repository inventory"):
        coordinator.reconcile(authority, inventories=(inventory,))
    assert service.authorities == []
    assert overlays.calls == []


def test_lifecycle_reconciles_heads_before_overlay_inventory() -> None:
    service = _CodeService()
    overlays = _Overlays()
    coordinator = GitHubCodeLifecycleCoordinatorV1(service, overlays)
    first = GitHubOpenPullInventoryV1(
        tenant_id="tenant-code-custody",
        source_instance_id="github:custody",
        connector_installation_id="installation-custody",
        repository_id=501,
        installation_generation=3,
        open_pull_numbers=(94, 101),
        terminal_cursor_version=4,
        capture_ids=("3" * 32,),
        page_digests=("4" * 64,),
    )
    second = GitHubOpenPullInventoryV1(
        tenant_id="tenant-code-custody",
        source_instance_id="github:custody",
        connector_installation_id="installation-custody",
        repository_id=902,
        installation_generation=3,
        open_pull_numbers=(12,),
        terminal_cursor_version=7,
        capture_ids=("5" * 32,),
        page_digests=("6" * 64,),
    )

    receipt = coordinator.reconcile(
        _authority(repositories=(501, 902)), inventories=(first, second)
    )

    assert len(service.authorities) == 1
    assert overlays.calls[0][1] == ((501, 94), (501, 101), (902, 12))
    assert receipt.retired_overlay_count == 3
    assert receipt.repository_ids == (501, 902)


def test_inactive_authority_retires_every_repository_and_overlay() -> None:
    service = _CodeService()
    overlays = _Overlays()
    coordinator = GitHubCodeLifecycleCoordinatorV1(service, overlays)
    authority = _authority(repositories=()).model_copy(update={"active": False})

    receipt = coordinator.reconcile(authority, inventories=())

    assert service.authorities == [authority]
    assert overlays.calls == [(authority, ())]
    assert receipt.repository_ids == ()
    assert receipt.open_pulls == ()
