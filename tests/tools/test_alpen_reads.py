import json
from copy import deepcopy
from datetime import timedelta
from urllib.parse import parse_qs

import pytest
from pydantic import SecretStr

from fyralis.connectors.operations.alpen_reads import (
    OPERATIONS,
    InstalledResource,
    alarm_reader,
    alpen_read_binding,
    http_reader,
)
from fyralis.connectors.operations.mcp import mcp_resource_id
from fyralis.foundation import AccessLabel, FrozenClock
from fyralis.tools import ToolConnection, ToolDispatcher, ToolGrant, ToolInvocation, canonical_json
from tests.support.alpen_tool_simulator import RECORDS, CloudWatch, serve
from tests.tools.test_dispatch import NOW, P

T = P.tenant_id


def installed(name, url, cloud, *, tenant=T):
    op = OPERATIONS[name]
    case = RECORDS[name]
    connection = ToolConnection(
        connection_id=op.provider + "-alpen",
        tenant_id=tenant,
        provider=op.provider,
        actor_id="alpen-sim",
        generation=1,
    )
    reader = (
        alarm_reader(cloud)
        if not op.path
        else http_reader(
            op,
            base_url=url,
            credential=SecretStr("123:sim-only" if op.provider == "telegram" else "sim-only"),
        )
    )
    binding = alpen_read_binding(
        op,
        connection,
        (
            InstalledResource(
                native_id=case.native,
                parent=case.parent,
                selection=case.selection,
                access=AccessLabel(tenant_id=tenant),
            ),
        ),
        reader,
    )
    return connection, binding, mcp_resource_id(connection.connection_id, case.native)


def test_alpen_reader_distinguishes_retryable_and_inaccessible_responses():
    name = "ramp.transaction.read"
    state = {name: 429}
    with serve(state) as (url, _):
        connection, binding, resource = installed(name, url, None)
        grant = ToolGrant(
            grant_id=binding.ref.tool_id,
            issuer_id=str(P.principal_id),
            tenant_id=T,
            principal_id=P.principal_id,
            tool=binding.ref,
            connection_id=connection.connection_id,
            connection_generation=connection.generation,
            effect="read",
            resource_ids=frozenset({resource}),
            valid_until=NOW + timedelta(minutes=10),
        )
        dispatcher = ToolDispatcher(
            connections=lambda _: connection, grants=lambda *_: grant, clock=FrozenClock(NOW)
        )
        dispatcher.register(binding)
        cases = (
            (429, "rate_limited", None),
            ((429, {"Retry-After": "17"}), "rate_limited", 17),
            ((429, {"Retry-After": "9999"}), "rate_limited", None),
            (503, "provider_unavailable", 1),
            ((503, {"Retry-After": "11"}), "provider_unavailable", 11),
            (401, "connection_authentication_required", None),
            (403, "record_access_or_existence_unknown", None),
            (404, "record_access_or_existence_unknown", None),
        )
        receipts = []
        for index, (response, code, delay) in enumerate(cases):
            state[name] = response
            result = dispatcher.invoke(
                P,
                ToolInvocation(
                    command_id=f"read-failure-{index}",
                    tool=binding.ref,
                    arguments_json=canonical_json({"resource_id": resource}),
                ),
            )
            assert result.status == "rejected" and result.feedback.code == code
            assert result.feedback.retry_not_before == (
                NOW + timedelta(seconds=delay) if delay is not None else None
            )
            receipts.append(result.feedback)
        assert receipts[-2] == receipts[-1]


@pytest.mark.parametrize("name", sorted(RECORDS))
def test_authorized_native_alpen_read_and_denial(name):
    assert len(OPERATIONS) == 20 and OPERATIONS.keys() == RECORDS.keys()
    state = {key: deepcopy(case.payload) for key, case in RECORDS.items()}
    state["cloudwatch.alarm.read"]["StateUpdatedTimestamp"] = NOW
    cloud = CloudWatch(state)
    with serve(state) as (url, calls):
        connection, binding, resource = installed(name, url, cloud)
        grant = ToolGrant(
            grant_id=binding.ref.tool_id,
            issuer_id=str(P.principal_id),
            tenant_id=T,
            principal_id=P.principal_id,
            tool=binding.ref,
            connection_id=connection.connection_id,
            connection_generation=1,
            effect="read",
            resource_ids=frozenset({resource}),
            valid_until=NOW + timedelta(minutes=10),
        )
        active = connection
        dispatcher = ToolDispatcher(
            connections=lambda _: active, grants=lambda *_: grant, clock=FrozenClock(NOW)
        )
        dispatcher.register(binding)

        def invoke(command, target):
            return dispatcher.invoke(
                P,
                ToolInvocation(
                    command_id=command,
                    tool=binding.ref,
                    arguments_json=canonical_json({"resource_id": target}),
                ),
            )

        assert dispatcher.discover(P)[0].resource_ids == (resource,)
        assert (
            invoke("foreign", mcp_resource_id("other-account", RECORDS[name].native)).status
            == "rejected"
        )
        assert not calls and not cloud.calls
        result = invoke("read", resource)
        assert result.status == "completed", result
        response = json.loads(result.data_json)
        key, value = RECORDS[name].expected
        assert response["record"][key] == value
        assert response["native_id"] == RECORDS[name].native
        assert "private-fixture" not in result.data_json
        if calls:
            observed, method, raw_query, body, headers = calls[0]
            assert observed == name and len(calls) == 1
            if name == "fireflies.transcript.read":
                assert method == "POST" and body["variables"] == {
                    "transcriptId": RECORDS[name].native
                }
                assert body["query"].lstrip().startswith("query Transcript")
            if name == "telegram.chat.read":
                assert parse_qs(raw_query) == {"chat_id": [RECORDS[name].native]}
            if name == "notion.page.read":
                assert headers["notion-version"] == "2025-09-03"
            if name == "discord.channel.read":
                assert headers["authorization"] == "Bot sim-only"
        else:
            assert cloud.calls == [[RECORDS[name].native]]
            assert response["record"]["StateUpdatedTimestamp"] == NOW.isoformat()
        if name == "fireflies.transcript.read":
            state[name]["data"]["transcript"]["summary"] = None
            waiting = invoke("summary-still-pending", resource)
            assert (
                waiting.status == "completed" and json.loads(waiting.data_json)["complete"] is False
            )
        operation = OPERATIONS[name]
        malformed = state[name]
        for wrapper in operation.unwrap:
            malformed = malformed[wrapper]
        if operation.identity:
            malformed[operation.identity] = "another-record"
        else:
            malformed.clear()
        assert invoke("wrong-response", resource).status == "rejected"
        consumed = len(calls) + len(cloud.calls)
        active = connection.model_copy(update={"generation": 2})
        assert invoke("rotated", resource).status == "rejected"
        assert len(calls) + len(cloud.calls) == consumed
