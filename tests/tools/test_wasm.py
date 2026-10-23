from dataclasses import replace

import pytest

from fyralis.tools import ToolInvocation, ToolRef
from fyralis.tools.wasm import WasmCandidate, WasmFixture, qualify_wasm, wasm_binding
from tests.tools.test_dispatch import P, setup

SOURCE = (
    '(module (func (export "run") (param i64 i64) (result i64) '
    "local.get 0 local.get 1 i64.eq i64.extend_i32_u))"
)
CASES = (WasmFixture((3, 3), 1), WasmFixture((3, 4), 0), WasmFixture((-7, -7), 1))


def candidate(source=SOURCE):
    return WasmCandidate(
        tool=ToolRef(tool_id="generated.same_revision", version=1),
        description="Compare exact revision tokens",
        source_wat=source,
        arity=2,
    )


def test_failed_candidate_corrected_qualified_invoked_and_withdrawn():
    with pytest.raises(ValueError, match="fixture"):
        qualify_wasm(
            candidate('(module (func (export "run") (param i64 i64) (result i64) i64.const 1))'),
            CASES,
        )
    qualified = qualify_wasm(candidate(), CASES)
    d, state, _ = setup()
    from fyralis.foundation import AccessLabel

    binding = wasm_binding(qualified, "jira", {"F-1": AccessLabel(tenant_id=P.tenant_id)})
    state["grant"] = state["grant"].model_copy(update={"tool": binding.ref})
    d.register(binding)
    req = ToolInvocation(
        command_id="generated",
        tool=binding.ref,
        arguments_json='{"resource_id":"F-1","values":[9,9]}',
    )
    assert d.invoke(P, req).data_json == '{"value":1}'
    assert (
        d.invoke(
            P, req.model_copy(update={"arguments_json": '{"resource_id":"F-1","values":[9]}'})
        ).feedback.code
        == "generated_input_invalid"
    )
    with pytest.raises(ValueError, match="changed"):
        wasm_binding(
            replace(qualified, candidate=candidate(SOURCE.replace("i64.eq", "i64.ne"))), "jira", {}
        )
    d.withdraw(binding.ref)
    assert d.invoke(P, req).feedback.code == "tool_unavailable"


@pytest.mark.parametrize(
    "source",
    [
        '(module (import "wasi_snapshot_preview1" "fd_write" (func)) '
        '(func (export "run") (param i64 i64) (result i64) i64.const 1))',
        '(module (memory 1) (func (export "run") (param i64 i64) (result i64) i64.const 1))',
        '(module (func (export "run") (param i64 i64) (result i64) '
        "(loop $forever br $forever) i64.const 1))",
        "(module (func $start (loop $forever br $forever)) (start $start) "
        '(func (export "run") (param i64 i64) (result i64) i64.const 1))',
        '(module (func (export "run") (param f64 f64) (result f64) f64.const 1))',
    ],
)
def test_import_memory_cpu_start_and_signature_boundaries(source):
    with pytest.raises(ValueError):
        qualify_wasm(candidate(source), CASES)


def test_unseen_guest_trap_then_corrected_native_input_and_fresh_instance_state():
    source = """(module
      (global $counter (mut i64) (i64.const 0))
      (func (export "run") (param i64 i64) (result i64)
        local.get 0 i64.const 999 i64.eq
        if (loop $forever br $forever) end
        global.get $counter i64.const 1 i64.add global.set $counter
        local.get 0 global.get $counter i64.add))"""
    qualified = qualify_wasm(
        candidate(source), (WasmFixture((1, 0), 2), WasmFixture((2, 0), 3), WasmFixture((3, 0), 4))
    )
    from fyralis.foundation import AccessLabel

    d, state, _ = setup()
    binding = wasm_binding(qualified, "jira", {"F-1": AccessLabel(tenant_id=P.tenant_id)})
    state["grant"] = state["grant"].model_copy(update={"tool": binding.ref})
    d.register(binding)
    req = ToolInvocation(
        command_id="trap", tool=binding.ref, arguments_json='{"resource_id":"F-1","values":[999,0]}'
    )
    assert d.invoke(P, req).feedback.code == "generated_tool_trapped"
    corrected = req.model_copy(
        update={"command_id": "corrected", "arguments_json": '{"resource_id":"F-1","values":[4,0]}'}
    )
    assert d.invoke(P, corrected).data_json == '{"value":5}'
    assert (
        d.invoke(P, corrected.model_copy(update={"command_id": "again"})).data_json == '{"value":5}'
    )
