"""Discovery output restrictions are derived by native readers after validation."""

from dataclasses import replace

from fyralis.foundation import AccessLabel
from tests.tools.test_dispatch import P, request, setup


def test_dynamic_output_labels_are_preserved_and_reauthorized():
    d, _state, binding = setup()
    private = AccessLabel(tenant_id=P.tenant_id, required_compartments=frozenset({"security"}))
    d._bindings[binding.ref] = replace(binding, output_labels=lambda c, a, o: (private,))
    result = d.invoke(P, request())
    assert result.status == "completed" and result.access == private
    d.reauthorize(P, request(), result=result)
    from pytest import raises

    with raises(PermissionError):
        d.reauthorize(P.model_copy(update={"compartments": frozenset()}), request(), result=result)


def test_discovered_private_result_blocks_public_effect_and_allows_private_correction():
    from fyralis.tools import ToolResource
    from tests.tools.test_dispatch import EphemeralEffects

    d, _state, binding = setup()
    private = AccessLabel(tenant_id=P.tenant_id, required_compartments=frozenset({"security"}))
    d._bindings[binding.ref] = replace(binding, output_labels=lambda c, a, o: (private,))
    discovered = d.invoke(P, request())
    writer, target, _binding = setup("write", EphemeralEffects())
    denied = writer.invoke(P, request(command="public"), input_labels=(discovered.access,))
    assert denied.feedback.code == "destination_denied" and not target["calls"]
    target["resources"] = (
        ToolResource(connection_id="jira", resource_id="private", role="target", label=private),
    )
    allowed = writer.invoke(
        P,
        request('{"resource_id":"private","count":2}', command="private"),
        input_labels=(discovered.access,),
    )
    assert allowed.status == "completed" and allowed.access == private
    assert target["calls"] == ["private"]


def test_native_dynamic_labels_cannot_be_added_to_write_adapters():
    from pytest import raises

    d, _state, binding = setup()
    with raises(ValueError, match="only for native read"):
        d.register(
            replace(
                binding,
                ref=binding.ref.model_copy(update={"tool_id": "write"}),
                effect="write",
                output_labels=lambda c, a, o: (),
            )
        )
