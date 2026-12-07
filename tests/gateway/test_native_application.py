"""Core hands real requests to the existing PostgreSQL application owner."""

from fyralis.gateway.contracts.channel import ChannelInput
from fyralis.gateway.contracts.shared import InstallationIdentity
from fyralis.gateway.core import GatewayCore
from fyralis.gateway.registry import TrustedRegistry
from fyralis.product.gateway_application import ProductGatewayApplication
from tests.product.test_ask_application import turn
from tests.product.test_pilot_journey_boundaries import scene as scene


class NativeAdapter:
    plugin_id, contract_version = "fixture", "gateway-v1"

    def normalize(self, inbound, installation):
        operation, payload = inbound
        return ChannelInput(
            installation, "native", "configured", "shared-native-chat", payload, operation
        )


def test_core_native_admission_cold_recovery_and_authorized_read(scene):
    application = scene.app._app._ask
    registry = TrustedRegistry()
    binding = registry.channel(
        InstallationIdentity(str(scene.viewer.tenant_id), "native-contract", 1),
        NativeAdapter(),
        ProductGatewayApplication(application),
        lambda _: scene.viewer,
    )
    core = GatewayCore(registry)
    issued = turn("gateway-native-core")
    accepted = core.invoke(binding, ("accept", issued)).native_result
    assert accepted.status == 202 and not scene.author.turns
    assert core.invoke(binding, ("accept", issued)).native_result == accepted
    request_id = accepted.payload["conversation_id"]
    completed = GatewayCore(registry).invoke(binding, ("run", request_id)).native_result
    assert completed.status == 200 and completed.payload["status"] == "completed"
    assert "scope confirmation" in completed.payload["answer"]
    calls = len(scene.author.turns)
    assert core.invoke(binding, ("read", request_id)).native_result == completed
    assert core.invoke(binding, ("run", request_id)).native_result == completed
    assert len(scene.author.turns) == calls


def test_core_explicit_native_review_confirmation_and_cold_single_effect(
    connection_factory, tmp_path
):
    import pytest

    from fyralis.product.gateway_application import WorkspaceCommand
    from tests.product.test_record_followups_http import _host
    from tests.product.test_staff_workflow_presets import _CASES
    from tests.product.test_workspace_actions import configured
    from tests.support.staff_workflow_qualification_journey import records

    host = _host(connection_factory, tmp_path, {"collections": _CASES["collections"]})
    for name, table in _CASES["collections"]["fresh"].items():
        host.source("company-records", name, records(table))
    principal = host.principals[host.owner]
    api = configured(host)

    def configured_core(actor):
        registry = TrustedRegistry()
        binding = registry.channel(
            InstallationIdentity(str(actor.tenant_id), "native-reviewed-contract", 1),
            NativeAdapter(),
            ProductGatewayApplication(api.ask_application, workspace_actions=api.workspace_actions),
            lambda _: actor,
        )
        return GatewayCore(registry), binding

    core, binding = configured_core(principal)
    preview = core.invoke(
        binding,
        (
            "workspace",
            WorkspaceCommand("preset.preview", {"preset": "collections"}, "gateway-review"),
        ),
    ).native_result
    token = preview["result"]["token"]
    assert api.workspace_actions.presets.cases.subscriptions(principal) == ()
    denied_core, denied_binding = configured_core(host.principals["finance"])
    with pytest.raises((PermissionError, LookupError)):
        denied_core.invoke(
            denied_binding,
            ("workspace", WorkspaceCommand("preset.confirm", {"token": token}, "denied")),
        )
    assert api.workspace_actions.presets.cases.subscriptions(principal) == ()
    cold, cold_binding = configured_core(principal)
    confirmation = (
        "workspace",
        WorkspaceCommand("preset.confirm", {"token": token}, "gateway-confirm"),
    )
    accepted = cold.invoke(cold_binding, confirmation).native_result
    assert cold.invoke(cold_binding, confirmation).native_result == accepted
    assert api.workspace_actions.presets.cases.subscriptions(principal) == (token,)
