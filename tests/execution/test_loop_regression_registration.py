"""The standard admission runner must execute the learned contract regressions."""

from scripts.qualify_goal_work_loop import FAST_NODE_IDS, NODES, ROOT


def test_standard_loop_gate_registers_the_current_contract_regressions():
    required = {
        "tests/execution/test_work_contract_audit.py",
        "tests/providers/test_usage_delivery.py",
        "tests/providers/test_pursuit_contact_window.py",
        "tests/execution/test_trial_progress_controls.py",
        "tests/execution/test_goal_retained_usage.py",
        "tests/execution/test_goal_original_projection.py",
    }
    assert required <= set(NODES)
    assert all((ROOT / node.split("::")[0]).is_file() for node in NODES)
    assert all(node.split("::")[0] in NODES or node in NODES for node in FAST_NODE_IDS)
    assert {
        "tests/execution/test_work_contract_audit.py",
        "tests/providers/test_usage_delivery.py",
        "tests/providers/test_pursuit_contact_window.py",
    } <= {node.split("::")[0] for node in FAST_NODE_IDS}
