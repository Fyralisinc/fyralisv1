import json
from datetime import timedelta

import pytest

from fyralis.app import compose_runtime
from fyralis.app.company_work_installation import CompanyWorkInstallation
from fyralis.app.operational_accounts import OperationalAccount, operational_bindings
from fyralis.app.work_replies import WorkReplyIntake
from fyralis.execution import CompletionCheck, WorkDecision, WorkRequest, WorkWait, operation_id
from fyralis.execution.preparation import NativeSlotResolver
from fyralis.foundation import AccessLabel, FrozenClock
from fyralis.objects import ObjectPublicationFence
from fyralis.product.work import ProductWorkHttpApp
from fyralis.tools import ToolConnection, ToolGrant, ToolInvocation, ToolRef, canonical_json
from fyralis.tools.authority import PostgresToolAuthority
from tests.execution.test_runner import Script
from tests.execution.test_work_authority import http
from tests.retrieval.conftest import principal
from tests.support.modular_company_seed import NoSemanticCalls
from tests.support.slack_jira_simulator import company


@pytest.mark.parametrize("cut_point", ("before-evidence", "before-inbox"))
def test_restart_delivers_saved_slack_reply_after_final_poll_is_committed(
    connection_factory, tmp_path, tenant, instant, monkeypatch, cut_point
):
    actor = principal(tenant)
    account_id, recipient, channel = "reviewed-slack", "UMINAR", "DUMINAR"
    work_id, wait_key = "saved-reply-restart", "request-evidence"
    deadline = instant + timedelta(minutes=4)
    clock = FrozenClock(instant)
    opened, post, thread = (
        ToolRef(tool_id=f"slack.dm.{name}", version=1) for name in ("open", "post", "thread.read")
    )
    manager = PostgresToolAuthority(
        connection_factory,
        can_manage=lambda p, t: p == actor and t == tenant,
        publication_fence=ObjectPublicationFence(),
    )
    manager.put_connection(
        actor,
        ToolConnection(
            connection_id=account_id,
            tenant_id=tenant,
            provider="slack",
            actor_id="UACTOR",
            generation=1,
        ),
    )
    for ref in (opened, post, thread):
        manager.put_grant(
            actor,
            ToolGrant(
                grant_id=ref.tool_id,
                issuer_id=str(actor.principal_id),
                tenant_id=tenant,
                principal_id=actor.principal_id,
                tool=ref,
                connection_id=account_id,
                connection_generation=1,
                effect="read" if ref == thread else "write",
                resource_ids=frozenset({recipient}),
                valid_until=deadline,
            ),
            expected=None,
        )
    monkeypatch.setenv("FYRALIS_REPLY_GATE_SIMULATOR_TOKEN", "simulator-only")

    def lookup(t, a):
        return actor if (t, a) == (tenant, actor.principal_id) else None

    with company(tmp_path, timestamp_seconds=int(instant.timestamp())) as (provider, url):
        account = OperationalAccount.model_validate(
            {
                "provider": "slack",
                "mode": "simulator",
                "connection_id": account_id,
                "actor_id": "UACTOR",
                "generation": 1,
                "base_url": url,
                "credential": {"variable_name": "FYRALIS_REPLY_GATE_SIMULATOR_TOKEN"},
                "resource_labels": {recipient: frozenset()},
            }
        )

        def host(decisions):
            installation = CompanyWorkInstallation(
                connection_factory,
                tenant_id=tenant,
                model=Script(decisions),
                workspaces={"local": (tmp_path, AccessLabel(tenant_id=tenant))},
                authority=lambda *_: None,
                references=NativeSlotResolver(candidates=lambda _: (), current=lambda *_: False),
                reference_authorized=lambda *_: False,
                authorize_binding=lambda *_: False,
                can_manage=lambda p, t: p == actor and t == tenant,
                modules=(
                    lambda *_: operational_bindings(
                        account,
                        tenant_id=tenant,
                        read_connection=lambda key: manager.connection(tenant, key),
                    ),
                ),
                reply_poll_seconds=30,
                clock=clock,
            )
            compose_runtime(
                connection_factory,
                NoSemanticCalls(),
                clock=clock,
                company_work_installation=installation,
            )
            installation.work.authorize = lambda p, req: p == actor and req.command_id == work_id
            return installation

        def invoke(tool, command, **arguments):
            return WorkDecision(
                kind="invoke",
                invocation=ToolInvocation(
                    tool=tool,
                    command_id=command,
                    arguments_json=canonical_json(arguments),
                ),
            )

        initial = host(
            (
                invoke(opened, "open", resource_id=recipient),
                invoke(
                    post,
                    "send",
                    resource_id=recipient,
                    conversation_id=channel,
                    text="Please confirm the delivery date.",
                ),
                WorkDecision(
                    kind="wait",
                    wait=WorkWait(
                        key=wait_key,
                        reason="external_event",
                        question="Wait for the delivery date.",
                        originating_action_id=operation_id(work_id, "send"),
                        expires_at=deadline,
                    ),
                ),
            )
        )
        request = WorkRequest(
            command_id=work_id,
            outcome="Record the delivery date from the named respondent",
            tools=(opened, post, thread),
            resource_ids=frozenset({recipient}),
            checks=(
                CompletionCheck(
                    key="read",
                    description="The native thread page was read",
                    tool=thread,
                    pointer="/complete",
                    equals_json="true",
                ),
            ),
            deadline=deadline,
            max_model_calls=5,
            max_tool_calls=3,
            planning_required=False,
        )
        api = ProductWorkHttpApp(initial.work, authenticate=lambda _: actor)
        assert http(api, "POST", "/work", request.model_dump(mode="json"))[0] == 202
        worker = initial.worker(principal=lookup)
        for _ in range(3):
            worker.run_once()
        original = initial.work.read(actor, work_id)
        assert original.status == "waiting" and original.tool_calls == 2
        [request_ts] = provider["messages"]
        reply_at = instant + timedelta(seconds=2)
        clock._instant = reply_at
        event_ts = f"{int(reply_at.timestamp())}.000000"
        message = {
            "ts": event_ts,
            "channel": channel,
            "user": recipient,
            "thread_ts": request_ts,
            "text": "Delivery is on Friday.",
        }
        future_at = reply_at + timedelta(seconds=10)
        future_ts = f"{int(future_at.timestamp())}.000000"
        provider["messages"][future_ts] = {
            **message,
            "ts": future_ts,
            "text": "The earlier answer was wrong.",
        }
        provider["messages"][event_ts] = message

        class InterruptedAfterPoll(BaseException):
            pass

        def interrupt_publication(*_):
            raise InterruptedAfterPoll("lost worker after final native reply page")

        assert initial.evidence is not None
        assert isinstance(initial.reply_intake, WorkReplyIntake)
        with monkeypatch.context() as cut:
            if cut_point == "before-evidence":
                cut.setattr(initial.evidence, "register_source", interrupt_publication)
            else:
                cut.setattr(initial.reply_intake.events, "ingest", interrupt_publication)
            with pytest.raises(InterruptedAfterPoll, match="final native reply page"):
                worker.run_once()
        saved = initial.work.read(actor, work_id)
        poll = saved.results[-1]
        assert saved.status == "waiting" and saved.tool_calls == request.max_tool_calls
        assert (
            poll.tool == thread and poll.status == "completed" and message["text"] in poll.data_json
        )
        assert not saved.inputs

        # The provider no longer has the reply. Restart has only the settled native page.
        del provider["messages"][event_ts], provider["messages"][future_ts]
        contacts = tuple(provider["calls"])
        assert (
            sum(
                method == "GET" and route == "/api/conversations.replies"
                for method, route, _ in contacts
            )
            == 1
        )
        restored = host((WorkDecision(kind="complete", evidence_commands=(poll.command_id,)),))
        # A message that had not occurred at the original observation stays out of that page.
        clock._instant = future_at
        assert future_at - reply_at < restored.reply_intake.interval
        restored.worker(principal=lookup).run_once()
        reopened = ProductWorkHttpApp(restored.work, authenticate=lambda _: actor)
        status, payload = http(reopened, "GET", f"/work/{work_id}")
        assert status == 200 and payload["work"]["status"] == "completed"
        finished = restored.work.read(actor, work_id)
        assert (
            finished.request.command_id == work_id and finished.tool_calls == request.max_tool_calls
        )
        [reply] = finished.inputs
        captured = json.loads(reply.content_json)
        assert captured == {
            "connection_id": account_id,
            "message": message,
            "source_work": work_id,
            "source_command": poll.command_id,
        }
        assert finished.completion_commands == (poll.command_id,)
        restored.worker(principal=lookup).run_once()
        assert restored.work.read(actor, work_id) == finished
        with connection_factory() as conn:
            assert conn.execute(
                "SELECT native_event_id,status FROM tool_execution.provider_event_inbox "
                "WHERE tenant_id=%s AND connection_id=%s",
                (tenant, account_id),
            ).fetchall() == [(event_ts, "delivered")]
        assert tuple(provider["calls"]) == contacts
        assert [path for path, _ in provider["writes"]] == [
            "/api/conversations.open",
            "/api/chat.postMessage",
        ]
