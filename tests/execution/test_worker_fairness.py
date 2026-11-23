"""Native bounded polling with inaccessible prefixes; no remote/model providers."""

from datetime import timedelta

from fyralis.app.company_work_installation import CompanyWorkInstallation
from fyralis.execution import (
    MaintainedCondition,
    NativeSlotResolver,
    PostgresWorkStore,
    WorkDecision,
    WorkRunner,
    WorkService,
    WorkWorker,
)
from fyralis.foundation import AccessLabel, FrozenClock, PrincipalId, TenantId
from tests.execution.test_runner import Script, frame
from tests.tools.test_dispatch import NOW, P, request, setup


class ForbiddenModel:
    def next(self, context):
        raise AssertionError("Saved observer/readback must not contact a model")


def rows(connect):
    with connect() as conn:
        return conn.execute(
            "SELECT to_jsonb(w) FROM tool_execution.work w "
            "WHERE (tenant_id,principal_id)<>(%s,%s) ORDER BY tenant_id,principal_id,work_id",
            (str(P.tenant_id), str(P.principal_id)),
        ).fetchall()


def test_native_worker_progress_skips_foreign_and_revoked_preserves_rows_and_reopens(
    connection_factory,
):
    dispatcher, state, _ = setup()
    model = Script(
        [
            WorkDecision(
                kind="invoke", invocation=request('{"resource_id":"F-1","count":2}', command="read")
            ),
            WorkDecision(kind="complete", evidence_commands=("read",)),
        ]
    )
    store = PostgresWorkStore(connection_factory)
    work = WorkService(
        store,
        WorkRunner(dispatcher, model, clock=FrozenClock(NOW)),
        authorize=lambda p, r: p == P,
    )
    foreign = P.model_copy(update={"tenant_id": TenantId("0-foreign")})
    revoked = P.model_copy(
        update={
            "principal_id": PrincipalId("a-revoked"),
            "compartments": frozenset({"security", "no-longer-readable"}),
        }
    )
    command = frame(command_id="same-id").request
    store.submit(foreign, command)
    store.submit(
        revoked,
        command,
        labels=(
            AccessLabel(
                tenant_id=P.tenant_id,
                required_compartments=frozenset({"no-longer-readable"}),
            ),
        ),
    )
    work.submit(P, command)
    with connection_factory() as conn:
        conn.execute("UPDATE tool_execution.work SET updated_at=%s", (NOW,))
    untouched = rows(connection_factory)
    resolved = []

    def resolve(tenant, actor):
        resolved.append((tenant, actor))
        if tenant != P.tenant_id:
            return None
        return (
            P
            if actor == P.principal_id
            else revoked.model_copy(update={"compartments": P.compartments})
        )

    worker = WorkWorker(work, principal=resolve)
    assert worker.run_once(limit=1) == ()
    assert worker.run_once(limit=1) == ()
    assert not model.contexts
    invoked = worker.run_once(limit=1)
    assert len(invoked) == 1 and invoked[0].tool_calls == 1
    followups = [worker.run_once(limit=1) for _ in range(3)]
    complete = next(result[0] for result in followups if result)
    assert complete.status == "completed" and len(model.contexts) == 2
    assert len(resolved) == 6 and rows(connection_factory) == untouched
    assert len(state["calls"]) == 1
    restarted = WorkService(
        PostgresWorkStore(connection_factory),
        WorkRunner(dispatcher, ForbiddenModel(), clock=FrozenClock(NOW)),
        authorize=lambda p, r: p == P,
    )
    assert restarted.read_saved(P, "same-id") == complete
    # Wrapping remains bounded and does not regain access to the skipped rows.
    restored_worker = WorkWorker(restarted, principal=resolve)
    for _ in range(4):
        assert restored_worker.run_once(limit=1) == ()
    assert rows(connection_factory) == untouched and len(state["calls"]) == 1


def test_installed_observation_poll_rotates_without_touching_foreign_work(
    connection_factory,
    tmp_path,
    monkeypatch,
):
    dispatcher, _, _ = setup()
    work = WorkService(
        PostgresWorkStore(connection_factory),
        WorkRunner(dispatcher, ForbiddenModel(), clock=FrozenClock(NOW)),
        authorize=lambda p, r: p == P,
    )
    mandate = MaintainedCondition(
        subject_ids=("supplier-report",),
        fresh_for_seconds=3600,
        ends_at=NOW + timedelta(hours=1),
        max_repairs=1,
    )
    command = frame(
        command_id="maintained",
        maintenance=mandate,
        checks=(
            frame()
            .request.checks[0]
            .model_copy(
                update={
                    "depends_on_resource_ids": frozenset({"supplier-report"}),
                }
            ),
        ),
    ).request
    foreign = P.model_copy(update={"tenant_id": TenantId("0-foreign")})
    work.store.submit(foreign, command)
    work.submit(P, command)
    with connection_factory() as conn:
        conn.execute("UPDATE tool_execution.work SET updated_at=%s", (NOW,))
    untouched = rows(connection_factory)
    host = CompanyWorkInstallation(
        connection_factory,
        tenant_id=P.tenant_id,
        model=ForbiddenModel(),
        workspaces={"local": (tmp_path, AccessLabel(tenant_id=P.tenant_id))},
        authority=lambda p, c: None,
        references=NativeSlotResolver(candidates=lambda p: (), current=lambda p, r: False),
        reference_authorized=lambda p, r: False,
        authorize_binding=lambda p, b: False,
        can_manage=lambda p, t: p.tenant_id == t,
        clock=FrozenClock(NOW),
    )
    host.work = work
    observed = []
    native_observe = host.observe

    def observe(principal, work_id):
        observed.append((principal, work_id))
        return native_observe(principal, work_id)

    monkeypatch.setattr(host, "observe", observe)
    worker = host.worker(
        principal=lambda t, a: P if (t, a) == (P.tenant_id, P.principal_id) else None
    )
    assert worker.before_poll is not None
    worker.before_poll(1)
    assert observed == []
    worker.before_poll(1)
    assert observed == [(P, "maintained")]
    worker.before_poll(1)
    worker.before_poll(1)
    assert len(observed) == 2 and rows(connection_factory) == untouched
    current = work.read(P, "maintained")
    stopped = work.control(
        P, "maintained", command_id="stop", expected_version=current.version, kind="cancel"
    )
    for _ in range(3):
        worker.before_poll(1)
    assert len(observed) == 2 and work.read_saved(P, "maintained") == stopped
