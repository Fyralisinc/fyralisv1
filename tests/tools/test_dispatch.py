import json
from datetime import UTC, datetime, timedelta

import pytest
from pydantic import Field

from fyralis.foundation import (
    AccessLabel,
    Contract,
    FrozenClock,
    PrincipalContext,
    PrincipalId,
    TenantId,
)
from fyralis.tools import (
    ToolBinding,
    ToolConnection,
    ToolDispatcher,
    ToolGrant,
    ToolInvocation,
    ToolRef,
    ToolRejected,
    ToolResource,
)

NOW = datetime(2026, 10, 23, tzinfo=UTC)
P = PrincipalContext(
    tenant_id=TenantId("alpen"),
    principal_id=PrincipalId("preparer"),
    compartments=frozenset({"security"}),
    policy_version=1,
)
REF = ToolRef(tool_id="test.issue.read", version=1)


class Input(Contract):
    resource_id: str
    count: int = Field(ge=1, le=10)


class Output(Contract):
    text: str


class EphemeralEffects:
    """C1-only injected effect boundary; never used in production composition."""

    def execute(self, context, binding, arguments, resources, grant):
        return binding.invoke(context, arguments)


def setup(effect="read", effects=None):
    state = {
        "connection": ToolConnection(
            connection_id="jira",
            tenant_id=P.tenant_id,
            provider="jira",
            actor_id="service",
            generation=1,
        ),
        "grant": ToolGrant(
            grant_id="g1",
            issuer_id="sponsor",
            tenant_id=P.tenant_id,
            principal_id=P.principal_id,
            tool=REF,
            connection_id="jira",
            connection_generation=1,
            effect=effect,
            resource_ids=frozenset({"F-1", "private", "public"}),
            valid_until=NOW + timedelta(hours=1),
        ),
        "calls": [],
        "resources": None,
        "error": None,
        "resolve_hook": None,
    }

    def resolve(ctx, args):
        if state["resolve_hook"] is not None:
            state["resolve_hook"]()
        if state["resources"] is not None:
            return state["resources"]
        return (
            ToolResource(
                connection_id="jira",
                resource_id=args.resource_id,
                role="input" if effect == "read" else "target",
                label=AccessLabel(tenant_id=P.tenant_id),
            ),
        )

    def invoke(ctx, args):
        state["calls"].append(ctx.command_id)
        if state["error"] is not None:
            raise state["error"]
        return Output(text=f"{args.resource_id}:{args.count}")

    binding = ToolBinding(
        REF, "Read or modify a controlled issue", effect, "jira", Input, Output, resolve, invoke
    )
    dispatcher = ToolDispatcher(
        connections=lambda _: state["connection"],
        grants=lambda p, t: state["grant"],
        effects=effects,
        clock=FrozenClock(NOW),
    )
    dispatcher.register(binding)
    return dispatcher, state, binding


def request(raw='{"resource_id":"F-1","count":1}', command="cmd1"):
    return ToolInvocation(command_id=command, tool=REF, arguments_json=raw)


def test_discovery_typed_invocation_and_successful_correction():
    d, s, _ = setup()
    schema = json.loads(d.discover(P)[0].input_schema_json)
    assert d.discover(P)[0].resource_ids == ("F-1", "private", "public")
    assert schema["additionalProperties"] is False
    invalid = d.invoke(P, request('{"resource_id":"F-1","count":0}'))
    assert invalid.status == "rejected" and invalid.feedback.code == "invalid_arguments"
    assert invalid.feedback.fields == ("count",) and s["calls"] == []
    corrected = d.invoke(P, request(command="corrected"))
    assert corrected.status == "completed"
    assert json.loads(corrected.data_json) == {"text": "F-1:1"}
    assert s["calls"] == ["corrected"]


@pytest.mark.parametrize(
    "raw",
    [
        '{"resource_id":"F-1","count":1,"count":2}',
        '{"resource_id":"F-1","count":NaN}',
        '{"resource_id":"F-1","count":1e999}',
        "[]",
        "{bad",
        '{"resource_id":"F-1","count":"1"}',
        '{"resource_id":"F-1","count":1,"credential":"secret"}',
    ],
)
def test_unissued_payload_does_not_reach_adapter(raw):
    d, s, _ = setup()
    assert d.invoke(P, request(raw)).status == "rejected"
    assert s["calls"] == []


def test_revocation_and_connection_rotation_are_current_not_catalog_cached():
    d, s, _ = setup()
    assert len(d.discover(P)) == 1
    s["grant"] = s["grant"].model_copy(update={"revoked": True})
    assert not d.discover(P)
    assert d.invoke(P, request()).status == "rejected"
    s["grant"] = s["grant"].model_copy(update={"revoked": False})
    s["connection"] = s["connection"].model_copy(update={"generation": 2})
    assert d.invoke(P, request()).status == "rejected"
    assert s["calls"] == []


def test_cross_tenant_resource_scope_and_expiry():
    d, s, _ = setup()
    other = P.model_copy(update={"tenant_id": TenantId("other")})
    assert not d.discover(other)
    assert d.invoke(other, request()).status == "rejected"
    assert d.invoke(P, request('{"resource_id":"F-2","count":1}')).status == "rejected"
    s["grant"] = s["grant"].model_copy(update={"valid_until": NOW})
    assert d.invoke(P, request()).status == "rejected"
    assert not s["calls"]


def test_recheck_after_resource_resolution_and_corrected_authorization():
    d, s, _b = setup()

    def revoke():
        s["grant"] = s["grant"].model_copy(update={"revoked": True})

    s["resolve_hook"] = revoke
    assert d.invoke(P, request()).feedback.code == "not_authorized"
    assert not s["calls"]
    s["resolve_hook"] = None
    s["grant"] = s["grant"].model_copy(update={"revoked": False})
    assert d.invoke(P, request(command="corrected")).status == "completed"


def test_writes_require_effect_executor_and_preserve_uncertainty():
    d, s, _ = setup("write")
    assert not d.discover(P)
    assert d.invoke(P, request()).feedback.code == "execution_unavailable"
    assert not s["calls"]
    d, s, _ = setup("write", EphemeralEffects())
    s["error"] = TimeoutError("credentials must never appear in output")
    result = d.invoke(P, request())
    assert result.status == "uncertain"
    assert "credentials" not in result.model_dump_json()
    s["error"] = ToolRejected(
        "provider_validation", "Choose a valid transition.", fields=("transition",)
    )
    assert d.invoke(P, request(command="invalid")).feedback.code == "provider_validation"
    s["error"] = None
    assert d.invoke(P, request(command="corrected")).status == "completed"


def test_information_flow_denial_and_successful_destination_correction():
    d, s, _ = setup("write", EphemeralEffects())
    private = ToolResource(
        connection_id="jira",
        resource_id="private",
        role="input",
        label=AccessLabel(tenant_id=P.tenant_id, required_compartments=frozenset({"security"})),
    )
    public = ToolResource(
        connection_id="jira",
        resource_id="public",
        role="destination",
        label=AccessLabel(tenant_id=P.tenant_id),
    )
    s["resources"] = (private, public)
    assert d.invoke(P, request()).feedback.code == "destination_denied"
    assert not s["calls"]
    s["resources"] = (private, public.model_copy(update={"label": private.label}))
    assert d.invoke(P, request(command="corrected")).status == "completed"


def test_exact_version_withdrawal_and_registration_conflict():
    d, _s, b = setup()
    with pytest.raises(ValueError, match="already registered"):
        d.register(b)
    d.withdraw(REF)
    assert not d.discover(P)
    assert d.invoke(P, request()).feedback.code == "tool_unavailable"


def test_previous_private_tool_output_cannot_flow_into_public_write():
    d, s, _ = setup("write", EphemeralEffects())
    private = AccessLabel(tenant_id=P.tenant_id, required_compartments=frozenset({"security"}))
    denied = d.invoke(P, request(), input_labels=(private,))
    assert denied.feedback.code == "destination_denied" and not s["calls"]
    s["resources"] = (
        ToolResource(connection_id="jira", resource_id="F-1", role="target", label=private),
    )
    done = d.invoke(P, request(command="secure"), input_labels=(private,))
    assert done.status == "completed" and done.access == private


def test_withdrawn_version_cannot_be_replaced_and_withdraw_during_resolve_stops_dispatch():
    d, s, b = setup()
    s["resolve_hook"] = lambda: d.withdraw(REF)
    assert d.invoke(P, request()).feedback.code == "tool_unavailable"
    assert not s["calls"]
    with pytest.raises(ValueError):
        d.register(b)
