"""Initial native roots are determined before the single full retrieval packet."""

import pytest

from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.semantic_loop import RunCapability
from tests.app.test_atomic_joint_validator import SOURCE, AtomicProposalModel
from tests.retrieval.conftest import register_object
from tests.support.app_shared_identity_batch import CONFIG, staged


def test_initial_native_nomination_bootstraps_once_then_publishes_and_replays(
    connection_factory,
    tenant,
    monkeypatch,
):
    app, sources, principal = staged(
        connection_factory,
        tenant,
        ("Operations Team reviewed this. " + SOURCE,),
        write_capabilities=frozenset({RunCapability.OBJECT_STATE, RunCapability.GOAL}),
    )
    operations = register_object(app.objects, tenant, "Operations Team", "initial-operations")
    packets, events = [], []
    original_bootstrap = app.retrieval.bootstrap

    def bootstrap(tenant_id, viewer, request, **kwargs):
        events.append("bootstrap")
        packets.append(request)
        return original_bootstrap(tenant_id, viewer, request, **kwargs)

    monkeypatch.setattr(app.retrieval, "bootstrap", bootstrap)

    class Model(AtomicProposalModel):
        def propose_atomic_joint_batch(self, *args, **kwargs):
            events.append("model")
            assert len(packets) == 1
            assert operations.object_id in packets[0].object_ids
            assert packets[0].snapshot is not None
            assert events[:3] == ["nomination", "bootstrap", "session"]
            return super().propose_atomic_joint_batch(*args, **kwargs)

    model = Model()
    runner = SharedIdentityBatchRunner(app, model, CONFIG)
    nominate, begin = runner._nominate_initial_sources, runner.sessions.begin

    def nomination(*args, **kwargs):
        events.append("nomination")
        return nominate(*args, **kwargs)

    def session(*args, **kwargs):
        events.append("session")
        return begin(*args, **kwargs)

    monkeypatch.setattr(runner, "_nominate_initial_sources", nomination)
    monkeypatch.setattr(runner.sessions, "begin", session)
    completed = runner.run(principal, sources)
    assert completed.acknowledged
    assert events.count("nomination") == 1
    with connection_factory() as connection:
        before = connection.execute(
            "SELECT count(*) FROM semantic_runs.object_local_state_entry_versions"
        ).fetchone()
    assert runner.run(principal, sources).replayed
    assert model.calls == 1
    with connection_factory() as connection:
        assert (
            connection.execute(
                "SELECT count(*) FROM semantic_runs.object_local_state_entry_versions"
            ).fetchone()
            == before
        )


@pytest.mark.parametrize("boundary", ["nomination", "bootstrap"])
def test_failed_initial_preparation_does_not_save_a_session_or_invoke_model(
    connection_factory,
    tenant,
    monkeypatch,
    boundary,
):
    app, sources, principal = staged(connection_factory, tenant, (SOURCE,))
    model = AtomicProposalModel()
    runner = SharedIdentityBatchRunner(app, model, CONFIG)

    def fail(*args, **kwargs):
        raise ValueError("initial preparation interrupted")

    if boundary == "nomination":
        monkeypatch.setattr(runner, "_nominate_initial_sources", fail)
    else:
        monkeypatch.setattr(app.retrieval, "bootstrap", fail)
    with pytest.raises(ValueError, match="initial preparation interrupted"):
        runner.run(principal, sources)
    assert model.calls == 0
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT count(*) FROM workflow_assimilation.shared_identity_sessions"
        ).fetchone() == (0,)
