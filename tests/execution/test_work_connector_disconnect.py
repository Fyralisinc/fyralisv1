"""A host disconnect and reconnect can occur between reservation and provider egress."""

from dataclasses import replace
from datetime import timedelta

import pytest

from fyralis.execution import PostgresWorkStore, WorkDecision, WorkRunner, WorkService
from fyralis.foundation import AccessLabel, FrozenClock
from fyralis.objects.postgres import ObjectPublicationFence
from fyralis.tools import (
    PostgresActionExecutor,
    PostgresToolAuthority,
    ToolDispatcher,
    ToolRejected,
    ToolResource,
)
from fyralis.tools.reconciliation import confirmed_readback
from tests.execution.test_runner import Script, frame
from tests.tools.test_dispatch import NOW, P, request, setup


@pytest.mark.parametrize(
    "cut", ["reservation", "egress", "acknowledged", "crash", "rotation", "legacy", "replacement"]
)
def test_reserved_write_after_connector_generation_changes(connection_factory, cut):
    _, state, binding = setup("write")
    authority = PostgresToolAuthority(
        connection_factory,
        can_manage=lambda p, t: p == P,
        publication_fence=ObjectPublicationFence(),
    )
    identity = cut
    original = state["connection"].model_copy(update={"connection_id": identity})
    state["resources"] = (
        ToolResource(
            connection_id=identity,
            resource_id="F-1",
            role="target",
            label=AccessLabel(tenant_id=P.tenant_id),
        ),
    )
    binding = replace(binding, connection_id=identity)
    existing = authority.grant(P, binding.ref)
    grant = state["grant"].model_copy(
        update={"issuer_id": str(P.principal_id), "connection_id": identity}
    )
    authority.put_connection(P, original)
    authority.put_grant(P, grant, expected=existing)

    def open_dispatcher():
        result = ToolDispatcher(
            connections=lambda key: authority.connection(P.tenant_id, key),
            grants=authority.grant,
            effects=PostgresActionExecutor(connection_factory),
            clock=FrozenClock(NOW),
            disconnected_since=authority.disconnected_since,
        )
        result.register(binding)
        return result

    work_id = "write-after-" + cut
    store = PostgresWorkStore(connection_factory)
    switched = False

    def rotate():
        nonlocal switched
        if switched:
            return
        switched = True
        prior = store.read(P, work_id)
        assert prior.pending is not None
        assert len(state["calls"]) == int(cut in {"acknowledged", "crash"})
        if cut != "rotation":
            authority.put_connection(
                P, original.model_copy(update={"generation": 2, "active": False})
            )
        generation = 2 if cut == "rotation" else 3
        changes = {"generation": generation}
        if cut == "replacement":
            changes["actor_id"] = "alternate-provider-account"
        authority.put_connection(P, original.model_copy(update=changes))
        authority.put_grant(
            P,
            grant.model_copy(update={"connection_generation": generation}),
            expected=grant,
        )

    provider, applied, reads = binding.invoke, {}, []

    class HostStopped(BaseException):
        pass

    def at_egress(ctx, arguments):
        if cut == "egress":
            rotate()
        ctx.check_dispatch()
        output = provider(ctx, arguments)
        applied[ctx.command_id] = (ctx.connection, arguments, output)
        if cut in {"acknowledged", "crash"}:
            ctx.acknowledge('{"acknowledged":"provider-receipt"}')
            if cut == "crash":
                raise HostStopped
            rotate()
            ctx.check_dispatch()
        return output

    def inspect_original(ctx, arguments):
        reads.append(ctx.command_id)
        account, original_arguments, output = applied[ctx.command_id]
        assert arguments == original_arguments
        assert (account.connection_id, account.provider, account.actor_id) == (
            ctx.connection.connection_id,
            ctx.connection.provider,
            ctx.connection.actor_id,
        )
        return output

    binding = replace(binding, invoke=at_egress, reconcile=confirmed_readback(inspect_original))

    class DisconnectAtReservation(WorkRunner):
        def dispatch(self, principal, frame, *args, **kwargs):
            if cut not in {"egress", "acknowledged", "crash"}:
                rotate()
            return super().dispatch(principal, frame, *args, **kwargs)

        def decide(self, *args, **kwargs):
            selected = super().decide(*args, **kwargs)
            if cut == "legacy":
                # Historical frames predate the native reservation checkpoint.
                return selected.model_copy(update={"write_connection_pins": {}})
            return selected

    runner = DisconnectAtReservation(
        open_dispatcher(),
        Script(
            [
                WorkDecision(kind="invoke", invocation=request(command="deliver")),
            ]
        ),
        clock=FrozenClock(NOW),
    )
    work = WorkService(store, runner, authorize=lambda p, r: p == P)
    work.submit(P, frame(command_id=work_id).request)
    if cut == "crash":
        with pytest.raises(HostStopped):
            work.tick(P, work_id)
        still_pending = store.read(P, work_id)
        assert still_pending.pending is not None and not still_pending.results
        assert (
            PostgresActionExecutor(connection_factory).dispatch_state(
                P, still_pending.pending.command_id
            )
            == "submitted"
        )
        rotate()
        runner = WorkRunner(
            open_dispatcher(),
            Script([]),
            clock=FrozenClock(NOW + timedelta(minutes=10)),
        )
        work = WorkService(store, runner, authorize=lambda p, r: p == P)
    after = work.tick(P, work_id)
    if cut in {"acknowledged", "crash"}:
        assert after.status == "needs_attention" and after.pending is not None
        if cut == "acknowledged":
            assert after.results[-1].status == "uncertain"
            assert after.write_connection_hold is None
        else:
            assert not after.results and after.write_connection_hold == after.pending.command_id
            with pytest.raises(ToolRejected, match="Reconcile the exact saved action"):
                work.control(
                    P,
                    work_id,
                    command_id="resume-unsettled",
                    expected_version=after.version,
                    kind="resume",
                )
        work.control(
            P,
            work_id,
            command_id="read-original",
            expected_version=after.version,
            kind="reconcile",
        )
        after = work.read(P, work_id)
        assert after.pending is None
    elif cut in {"reservation", "egress", "replacement", "legacy"}:
        assert state["calls"] == [] and after.status == "needs_attention"
        assert after.write_connection_hold is not None
        if cut == "egress":
            assert after.pending is None and after.results[-1].status == "rejected"
            assert after.results[-1].feedback.code == "write_disconnected_before_send"
            assert (
                PostgresActionExecutor(connection_factory).dispatch_state(
                    P, after.write_connection_hold
                )
                == "failed"
            )
        else:
            assert after.pending is not None
            if cut == "legacy":
                assert original.actor_id in after.messages[-1]
            assert (
                PostgresActionExecutor(connection_factory).dispatch_state(
                    P, after.write_connection_hold
                )
                is None
            )
        correction = request(command="correction").model_copy(
            update={"corrects_command_id": "deliver"}
        )
        restarted = WorkRunner(
            open_dispatcher(),
            Script([WorkDecision(kind="invoke", invocation=correction)] if cut == "egress" else []),
            clock=FrozenClock(NOW),
        )
        work = WorkService(store, restarted, authorize=lambda p, r: p == P)
        assert work.tick(P, work_id) == after  # Worker scans cannot resume a held write.
        if cut == "replacement":
            with pytest.raises(ToolRejected, match="Restore the original account"):
                work.control(
                    P,
                    work_id,
                    command_id="review-other",
                    expected_version=after.version,
                    kind="resume",
                )
            assert work.read(P, work_id) == after and not state["calls"]
            authority.put_connection(P, original.model_copy(update={"generation": 4}))
            authority.put_grant(
                P,
                grant.model_copy(update={"connection_generation": 4}),
                expected=authority.grant(P, binding.ref),
            )
        work.control(
            P,
            work_id,
            command_id="resume-destination",
            expected_version=after.version,
            kind="resume",
        )
        after = work.tick(P, work_id)
    assert len(state["calls"]) == 1 and after.results[-1].status == "completed"
    assert list(applied) == state["calls"] == [after.results[-1].command_id]
    assert reads == (state["calls"] if cut in {"acknowledged", "crash"} else [])
    assert store.read(P, work_id) == after
    assert after.tool_calls == after.model_calls == (2 if cut == "egress" else 1)
