"""Controlled registry merge versus actual host grant publication; no external calls."""

from concurrent.futures import ThreadPoolExecutor, TimeoutError
from datetime import timedelta
from threading import Event

import pytest

from fyralis.foundation import FrozenClock
from fyralis.objects import (
    MergeObjectsRequest,
    ObjectMergeConflict,
    ObjectPublicationFence,
    ObjectRegistry,
)
from fyralis.tools import PostgresToolAuthority, ToolGrant, ToolRef
from tests.support.objects_postgres_registry import _principal, _register


def _setup(registry, connect, tenant, instant):
    source = _register(registry, tenant, "Legacy resource", "writer-source").object
    target = _register(registry, tenant, "Current resource", "writer-target").object
    principal = _principal(tenant)
    authority = PostgresToolAuthority(
        connect,
        publication_fence=ObjectPublicationFence(),
        can_manage=lambda viewer, scope: viewer == principal and scope == tenant,
    )
    grant = ToolGrant(
        grant_id="explicit-resource-grant",
        issuer_id=str(principal.principal_id),
        tenant_id=tenant,
        principal_id=principal.principal_id,
        tool=ToolRef(tool_id="fixture.resource.read", version=1),
        connection_id="fixture",
        connection_generation=1,
        effect="read",
        resource_ids=frozenset({str(source.object_id)}),
        valid_until=instant + timedelta(days=1),
    )
    merge = MergeObjectsRequest(
        tenant_id=tenant,
        source_object_id=source.object_id,
        target_object_id=target.object_id,
        expected_object_registry_version=registry.object_registry_version(tenant),
    )
    return authority, principal, grant, merge


def test_writer_wins_merge_waits_then_rejects_and_original_grant_stays_exact(
    object_registry,
    connection_factory,
    tenant,
    instant,
    monkeypatch,
):

    authority, principal, grant, merge = _setup(
        object_registry,
        connection_factory,
        tenant,
        instant,
    )
    locked, release = Event(), Event()
    guard = authority.publication_fence.check

    def paused(*args):
        guard(*args)
        locked.set()
        assert release.wait(10), "test did not release the grant transaction"

    monkeypatch.setattr(authority.publication_fence, "check", paused)
    with ThreadPoolExecutor(max_workers=2) as pool:
        publication = pool.submit(authority.put_grant, principal, grant, expected=None)
        assert locked.wait(10), "grant did not reach its locked publication boundary"
        merging = pool.submit(object_registry.merge, merge, "concurrent-merge")
        try:
            with pytest.raises(TimeoutError):
                merging.result(timeout=0.1)
        finally:
            release.set()
        assert publication.result(timeout=10) is None
        with pytest.raises(ObjectMergeConflict, match=r"tool_execution\.grants"):
            merging.result(timeout=10)
    assert authority.grant(principal, grant.tool) == grant
    with connection_factory() as c:
        assert c.execute("SELECT count(*) FROM objects.object_merges").fetchone() == (0,)
        assert c.execute(
            "SELECT payload_json FROM tool_execution.authority_events WHERE kind='grant'"
        ).fetchone() == (grant.model_dump_json(),)
    before = object_registry.object_registry_version(tenant)
    authority.put_grant(principal, grant, expected=None)
    assert object_registry.object_registry_version(tenant) == before


def test_merge_wins_grant_waits_then_rejects_without_installing_authority(
    object_registry,
    evidence_ledger,
    connection_factory,
    tenant,
    instant,
):
    authority, principal, grant, merge = _setup(
        object_registry,
        connection_factory,
        tenant,
        instant,
    )
    locked, release = Event(), Event()

    class Pause:
        def hit(self, point):
            if point == "after_object_merge_insert":
                locked.set()
                assert release.wait(10), "test did not release the merge transaction"

    registry = ObjectRegistry(
        connection_factory,
        evidence_ledger,
        clock=FrozenClock(instant),
        fault_injector=Pause(),
    )
    with ThreadPoolExecutor(max_workers=2) as pool:
        merging = pool.submit(registry.merge, merge, "concurrent-merge")
        assert locked.wait(10), "merge did not reach its locked append boundary"
        publication = pool.submit(authority.put_grant, principal, grant, expected=None)
        try:
            with pytest.raises(TimeoutError):
                publication.result(timeout=0.1)
        finally:
            release.set()
        result = merging.result(timeout=10)
        with pytest.raises(ValueError, match=r"already merged.*explicitly reauthorize"):
            publication.result(timeout=10)
    assert result.representative.object_id == merge.target_object_id
    assert authority.grant(principal, grant.tool) is None
    with connection_factory() as c:
        assert c.execute("SELECT count(*) FROM tool_execution.grants").fetchone() == (0,)
        assert c.execute("SELECT count(*) FROM tool_execution.authority_events").fetchone() == (0,)

    # A host can explicitly review and issue the corrected target; no authority
    # was transferred by the merge or inferred from the old source identity.
    corrected = grant.model_copy(update={"resource_ids": frozenset({str(merge.target_object_id)})})
    authority.put_grant(principal, corrected, expected=None)
    assert authority.grant(principal, grant.tool) == corrected


def test_exact_historical_grant_read_and_replay_do_not_redirect_merged_source(
    object_registry,
    connection_factory,
    tenant,
    instant,
):
    authority, principal, grant, merge = _setup(
        object_registry,
        connection_factory,
        tenant,
        instant,
    )
    object_registry.merge(merge, "prior-runtime-merge")
    # Reproduce a persisted pre-gate combination without relaxing either writer.
    with connection_factory() as c:
        c.execute(
            "INSERT INTO tool_execution.grants VALUES (%s,%s,%s,%s,%s)",
            (
                tenant,
                str(principal.principal_id),
                grant.tool.tool_id,
                grant.tool.version,
                grant.model_dump_json(),
            ),
        )
    assert authority.grant(principal, grant.tool) == grant
    authority.put_grant(principal, grant, expected=None)
    assert authority.grant(principal, grant.tool).resource_ids == frozenset(
        {str(merge.source_object_id)}
    )
    with connection_factory() as c:
        assert c.execute("SELECT count(*) FROM tool_execution.authority_events").fetchone() == (0,)
