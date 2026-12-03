"""Real shared host ownership/custody with injected cleanup faults; no providers."""

import pytest

from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.semantic_loop import SemanticRunLeaseLost
from tests.support.app_shared_identity_batch import CONFIG, TwoSources, counts, staged


@pytest.mark.parametrize("failure", [RuntimeError, KeyboardInterrupt, SemanticRunLeaseLost])
def test_native_host_keeps_primary_and_attempts_both_owner_releases(
    connection_factory, tenant, monkeypatch, failure
):
    app, ids, viewer = staged(
        connection_factory,
        tenant,
        ("Project Lantern will verify the supplier report before release.",),
    )
    primary = failure("controlled interrupted native host")
    attempts = []

    def forbidden(*args, **kwargs):
        raise AssertionError("Primary host failure precedes any provider dispatch")

    model = CodexCliProvider(CodexCliConfig(), runner=forbidden, tool_runner=forbidden)
    runner = SharedIdentityBatchRunner(app, model, CONFIG)
    assert runner.atomic_joint
    old_routes = app.evidence.release_outbox_batch
    old_tenant = app.assimilation_batches.release_tenant

    def prepare(session):
        raise primary

    def settlement(*args):
        attempts.append("settlement")
        raise OSError("controlled settlement sink")

    def routes(*args):
        attempts.append("routes")
        old_routes(*args)
        raise OSError("controlled route release sink")

    def release(*args):
        attempts.append("tenant")
        old_tenant(*args)
        raise OSError("controlled tenant release sink")

    monkeypatch.setattr(runner, "prepare_context", prepare)
    monkeypatch.setattr(app.assimilation_batches, "record_retryable_error", settlement)
    monkeypatch.setattr(app.evidence, "release_outbox_batch", routes)
    monkeypatch.setattr(app.assimilation_batches, "release_tenant", release)
    with pytest.raises(failure) as raised:
        runner.run(viewer, ids)
    assert raised.value is primary
    assert attempts == (
        ["settlement", "routes", "tenant"]
        if failure is RuntimeError
        else [
            "routes",
            "tenant",
        ]
    )
    assert len(primary.__notes__) == len(attempts)
    with connection_factory() as conn:
        assert conn.execute(
            "SELECT status FROM workflow_assimilation.batches WHERE tenant_id=%s",
            (str(tenant),),
        ).fetchall() == [("running",)]
        assert conn.execute(
            "SELECT lease_owner FROM workflow_assimilation.tenant_leases WHERE tenant_id=%s",
            (str(tenant),),
        ).fetchone() == (None,)
        assert conn.execute(
            "SELECT claimed_by FROM evidence.route_outbox WHERE tenant_id=%s",
            (str(tenant),),
        ).fetchall() == [(None,)]
        assert conn.execute(
            "SELECT count(*) FROM semantic_runs.object_local_state_effects"
        ).fetchone() == (0,)


def test_success_cleanup_fault_surfaces_then_saved_publication_replays_without_dispatch(
    connection_factory, tenant, monkeypatch
):
    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (
            "Start Project Lantern, a continuing supplier report review project.",
            "Project Lantern's delivery milestone is August7.",
        ),
    )
    model = TwoSources()
    runner = SharedIdentityBatchRunner(app, model, CONFIG)
    old_routes = app.evidence.release_outbox_batch
    old_tenant = app.assimilation_batches.release_tenant
    primary = OSError("controlled release fault after publication")
    attempted = []

    def routes(*args):
        attempted.append("routes")
        old_routes(*args)
        raise primary

    def release(*args):
        attempted.append("tenant")
        old_tenant(*args)
        raise RuntimeError("controlled second release failure")

    monkeypatch.setattr(app.evidence, "release_outbox_batch", routes)
    monkeypatch.setattr(app.assimilation_batches, "release_tenant", release)
    with pytest.raises(OSError) as raised:
        runner.run(viewer, ids)
    assert raised.value is primary and attempted == ["routes", "tenant"]
    assert any("RuntimeError" in note for note in primary.__notes__)
    before = counts(connection_factory)
    with connection_factory() as conn:
        assert conn.execute("SELECT status FROM workflow_assimilation.batches").fetchall() == [
            ("complete",),
        ]
    monkeypatch.setattr(app.evidence, "release_outbox_batch", old_routes)
    monkeypatch.setattr(app.assimilation_batches, "release_tenant", old_tenant)

    class Forbidden(TwoSources):
        def reconcile_identity_batch(self, *args, **kwargs):
            raise AssertionError("Saved publication must not repeat a model/tool operation")

    saved = SharedIdentityBatchRunner(app, Forbidden(), CONFIG).run(viewer, ids)
    assert saved.acknowledged and saved.replayed
    assert counts(connection_factory) == before and model.calls == 1
