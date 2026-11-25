from __future__ import annotations

import copy
import hashlib
import json

import pytest

from scripts.check_consolidation_preservation import (
    REQUIRED_HISTORY_GUARANTEES,
    check,
    pytest_targets,
    select_symbol,
    witness_digest,
)

QUALIFY_HOST_RECIPE = (
    "\nqualify-learning-host: consolidation-check\n"
    "\tpython3 scripts/check_learning_host_qualification.py "
    '--evidence "$(LEARNING_HOST_EVIDENCE)" --runtime-root "$(LEARNING_HOST_RUNTIME)"\n'
)


def _case(tmp_path):
    (tmp_path / "tests").mkdir()
    (tmp_path / "src").mkdir()
    (tmp_path / "src/example.py").write_text("class Service:\n    def prepare(self): pass\n")
    (tmp_path / "tests/test_example.py").write_text(
        "def test_parity():\n    actual = expected = 1\n    assert actual == expected\n"
        "    class Native(CodexCliProvider): pass\n"
        "    client()\n    SharedIdentityBatchRunner()\n    CodexCliProvider()\n"
        "    sdk.call_tool('stage_state_changes')\n"
        "    sdk.call_tool('amend_state_changes')\n"
        "    assert model.review_calls == 0\n"
        "    sdk.call_tool('read_evidence')\n"
        "    result.replayed\n"
    )
    (tmp_path / "Makefile").write_text(
        "test-current:\n\tpytest -x \\\n\t  tests/test_example.py::test_parity\n"
        + QUALIFY_HOST_RECIPE
    )
    manifest = {
        "format": "consolidation-guarantees-v2",
        "required_guarantee_ids": ["same-context"],
        "incoming_paths_sha256": hashlib.sha256(
            json.dumps(["old_test.py"], separators=(",", ":")).encode()
        ).hexdigest(),
        "guarantees": [
            {
                "id": "same-context",
                "requirement": "Retain exact current context",
                "incoming": [{"path": "old_test.py", "assertion": "actual == expected"}],
                "implementations": [{"path": "src/example.py", "symbol": "Service.prepare"}],
                "tests": [
                    {
                        "target": "tests/test_example.py::test_parity",
                        "assertions": ["actual == expected"],
                        "gate": "test-current",
                    }
                ],
            }
        ],
        "incoming_path_dispositions": [
            {
                "path": "old_test.py",
                "disposition": "replaced",
                "reason": "Current parity test replaces old operator",
                "current_paths": ["tests/test_example.py"],
                "limits": "Structural fixture only",
            }
        ],
    }
    for gid in sorted(REQUIRED_HISTORY_GUARANTEES):
        row = copy.deepcopy(manifest["guarantees"][0])
        row["id"] = gid
        manifest["guarantees"].append(row)
        manifest["required_guarantee_ids"].append(gid)
    _review_witnesses(tmp_path, manifest)
    return manifest


def _review_witnesses(root, manifest):
    for row in manifest["guarantees"]:
        for proof in row["tests"]:
            path, *parts = proof["target"].split("::")
            node = select_symbol((root / path).read_text(), parts)
            proof["body_sha256"] = witness_digest(node) if node is not None else "missing"


def test_multiline_make_recipes_preserve_direct_nodes_and_directory_roots():
    assert pytest_targets("test-current:\n\tpytest -x \\\n\t tests/a.py::test_ok tests\n") == {
        "test-current": ["tests/a.py::test_ok", "tests"]
    }


def test_make_prerequisites_contribute_their_executable_pytest_coverage():
    assert pytest_targets(
        "test-current: test-active\ntest-active:\n\tpytest tests/test_example.py::test_parity\n"
    )["test-current"] == ["tests/test_example.py::test_parity"]


def test_existing_implementation_assertion_and_gate_are_accepted(tmp_path):
    assert check(tmp_path, _case(tmp_path)) == []


def test_missing_gate_target_is_actionable_and_explicit_correction_completes(tmp_path):
    manifest = _case(tmp_path)
    test = tmp_path / "tests/test_example.py"
    original = test.read_text()
    test.unlink()
    assert any("missing path" in error for error in check(tmp_path, manifest))
    test.write_text(original)
    assert check(tmp_path, manifest) == []


def test_removed_node_implementation_or_assertion_cannot_keep_a_green_inventory(tmp_path):
    manifest = _case(tmp_path)
    test = tmp_path / "tests/test_example.py"
    original = test.read_text()
    test.write_text(original.replace("test_parity", "test_renamed"))
    assert any("missing pytest node" in error for error in check(tmp_path, manifest))
    test.write_text(original.replace("assert actual == expected", "assert True"))
    assert any("required assertion absent" in error for error in check(tmp_path, manifest))
    test.write_text(original)
    (tmp_path / "src/example.py").write_text("class Service: pass\n")
    assert any("missing implementation" in error for error in check(tmp_path, manifest))


def test_retained_file_without_gate_selection_is_not_executable_coverage(tmp_path):
    manifest = _case(tmp_path)
    (tmp_path / "Makefile").write_text(
        "test-current:\n\tpytest tests/another.py\n" + QUALIFY_HOST_RECIPE
    )
    assert any("not selected" in error for error in check(tmp_path, manifest))


def test_renamed_proof_needs_explicit_assertion_and_gate_mapping(tmp_path):
    manifest = _case(tmp_path)
    original = copy.deepcopy(manifest)
    test = tmp_path / "tests/test_example.py"
    test.write_text(test.read_text().replace("test_parity", "test_renamed"))
    (tmp_path / "Makefile").write_text(
        "test-current:\n\tpytest tests/test_example.py\n" + QUALIFY_HOST_RECIPE
    )
    assert any("missing pytest node" in error for error in check(tmp_path, original))
    for row in manifest["guarantees"]:
        row["tests"][0]["target"] = "tests/test_example.py::test_renamed"
    _review_witnesses(tmp_path, manifest)
    assert check(tmp_path, manifest) == []


def test_directory_gate_is_valid_but_empty_assertion_mapping_is_not(tmp_path):
    manifest = _case(tmp_path)
    (tmp_path / "Makefile").write_text("test-current:\n\tpytest tests\n" + QUALIFY_HOST_RECIPE)
    assert check(tmp_path, manifest) == []
    manifest["guarantees"][0]["tests"][0]["assertions"] = []
    assert any("no substantive assertion" in error for error in check(tmp_path, manifest))


def test_parameterized_and_class_nodes_resolve_without_importing_tests(tmp_path):
    manifest = _case(tmp_path)
    (tmp_path / "tests/test_example.py").write_text(
        "raise AssertionError('must not import')\n"
        "class TestParity:\n    def test_parity(self):\n        assert 1 == 1\n"
        "        class Native(CodexCliProvider): pass\n"
        "        client()\n        SharedIdentityBatchRunner()\n        CodexCliProvider()\n"
        "        sdk.call_tool('stage_state_changes')\n"
        "        sdk.call_tool('amend_state_changes')\n"
        "        assert model.review_calls == 0\n"
        "        sdk.call_tool('read_evidence')\n"
        "        result.replayed\n"
    )
    for row in manifest["guarantees"]:
        row["tests"][0].update(
            target="tests/test_example.py::TestParity::test_parity[case-a]", assertions=["1 == 1"]
        )
    _review_witnesses(tmp_path, manifest)
    (tmp_path / "Makefile").write_text(
        "test-current:\n\tpytest tests/test_example.py\n" + QUALIFY_HOST_RECIPE
    )
    assert check(tmp_path, manifest) == []


def test_deleted_inventory_rows_cannot_silently_remove_the_preservation_obligation(tmp_path):
    manifest = _case(tmp_path)
    original = copy.deepcopy(manifest)
    manifest["guarantees"] = []
    assert any("incoming behavior mapping" in error for error in check(tmp_path, manifest))
    manifest = original
    manifest["incoming_path_dispositions"] = []
    assert any("disposition inventory changed" in error for error in check(tmp_path, manifest))


def test_whole_file_assertions_cannot_stand_in_for_a_named_behavior_test(tmp_path):
    manifest = _case(tmp_path)
    manifest["guarantees"][0]["tests"][0]["target"] = "tests/test_example.py"
    assert any("concrete pytest function" in error for error in check(tmp_path, manifest))


def test_expected_rejection_context_is_preserved_alongside_success_assertions(tmp_path):
    manifest = _case(tmp_path)
    proof = manifest["guarantees"][0]["tests"][0]
    proof["raises"] = ["pytest.raises(ValueError, match='changed scope')"]
    assert any("required rejection absent" in error for error in check(tmp_path, manifest))
    test = tmp_path / "tests/test_example.py"
    test.write_text(
        test.read_text()
        + "    with pytest.raises(ValueError, match='changed scope'):\n        reject()\n"
    )
    _review_witnesses(tmp_path, manifest)
    assert check(tmp_path, manifest) == []


def test_selecting_a_sibling_node_is_not_proof_of_the_required_behavior(tmp_path):
    manifest = _case(tmp_path)
    test = tmp_path / "tests/test_example.py"
    test.write_text(test.read_text() + "\ndef test_sibling():\n    assert True\n")
    (tmp_path / "Makefile").write_text(
        "test-current:\n\tpytest tests/test_example.py::test_sibling\n" + QUALIFY_HOST_RECIPE
    )
    assert any("not selected" in error for error in check(tmp_path, manifest))


@pytest.mark.parametrize("fault", ["removed", "renamed", "other_checker", "ignored", "masked"])
def test_complete_learning_host_target_cannot_be_removed_or_bypass_failure(tmp_path, fault):
    manifest = _case(tmp_path)
    makefile = tmp_path / "Makefile"
    original = makefile.read_text()
    assert check(tmp_path, manifest) == []
    if fault == "removed":
        changed = original.replace(QUALIFY_HOST_RECIPE, "")
    elif fault == "renamed":
        changed = original.replace("qualify-learning-host:", "retired-learning-host:")
    elif fault == "other_checker":
        changed = original.replace("check_learning_host_qualification.py", "check_architecture.py")
    elif fault == "ignored":
        changed = original.replace("\tpython3 scripts/", "\t-python3 scripts/")
    else:
        changed = original.replace(
            '"$(LEARNING_HOST_RUNTIME)"\n', '"$(LEARNING_HOST_RUNTIME)" || true\n'
        )
    makefile.write_text(changed)
    assert any(
        "qualification target" in e or "failure-enforcing" in e for e in check(tmp_path, manifest)
    )
    makefile.write_text(original)
    assert check(tmp_path, manifest) == []


def test_same_assertions_with_weakened_input_cannot_preserve_green_gate(tmp_path):
    manifest = _case(tmp_path)
    path = tmp_path / "tests/test_example.py"
    path.write_text(path.read_text().replace("actual = expected = 1", "actual = expected = 2"))
    errors = check(tmp_path, manifest)
    assert any("witness setup/body changed" in error for error in errors)
    _review_witnesses(tmp_path, manifest)
    assert check(tmp_path, manifest) == []


def test_historical_requirements_cannot_be_deleted_from_both_inventory_lists(tmp_path):
    manifest = _case(tmp_path)
    manifest["guarantees"] = [manifest["guarantees"][0]]
    manifest["required_guarantee_ids"] = ["same-context"]
    assert any("historically lost requirements" in error for error in check(tmp_path, manifest))


@pytest.mark.parametrize(
    "guarantee_id",
    [
        "model-host-bookkeeping-ownership",
        "learning-operation-owned-correction",
        "learning-publication-prerequisites",
        "generic-state-wire-roundtrip",
        "acknowledged-learning-publication",
        "operation-lifecycle-aggregate",
        "current-reference-binding",
        "explicit-state-lookup-handoff",
        "native-review-short-goal-references",
        "author-only-core-assimilation",
    ],
)
def test_lifecycle_requirement_cannot_be_deleted_from_both_inventory_lists(tmp_path, guarantee_id):
    manifest = _case(tmp_path)
    manifest["guarantees"] = [row for row in manifest["guarantees"] if row["id"] != guarantee_id]
    manifest["required_guarantee_ids"].remove(guarantee_id)
    assert "historically lost requirements cannot be removed from the gate" in check(
        tmp_path, manifest
    )


def test_changed_helper_cannot_retain_unchanged_witness_fingerprint(tmp_path):
    manifest = _case(tmp_path)
    helper = tmp_path / "tests/helpers.py"
    helper.write_text("def inputs():\n    return 1\n")
    setup = {"path": "tests/helpers.py", "symbol": "inputs"}
    setup["body_sha256"] = witness_digest(select_symbol(helper.read_text(), ["inputs"]))
    manifest["guarantees"][0]["tests"][0]["setup"] = [setup]
    assert check(tmp_path, manifest) == []
    helper.write_text("def inputs():\n    return 2\n")
    assert any("witness fixture/setup changed" in e for e in check(tmp_path, manifest))
    helper.write_text("def inputs():\n    return 1\n")
    assert check(tmp_path, manifest) == []


def test_output_parity_cannot_replace_the_reviewed_work_bound(tmp_path):
    manifest = _case(tmp_path)
    path = tmp_path / "tests/test_example.py"
    original = (
        "def test_parity():\n    actual = expected = 1\n"
        "    preparations = [1]\n    assert actual == expected\n"
        "    assert len(preparations) == 1\n"
    )
    original += path.read_text().split("    assert actual == expected\n", 1)[1]
    path.write_text(original)
    for row in manifest["guarantees"]:
        row["tests"][0]["assertions"].append("len(preparations) == 1")
    _review_witnesses(tmp_path, manifest)
    assert check(tmp_path, manifest) == []
    path.write_text(original.replace("assert len(preparations) == 1", "assert actual == expected"))
    assert any("required assertion absent" in error for error in check(tmp_path, manifest))
    path.write_text(original)
    assert check(tmp_path, manifest) == []


def test_isolated_validator_cannot_replace_composed_native_flow_after_fingerprint_refresh(tmp_path):
    manifest = _case(tmp_path)
    test = tmp_path / "tests/test_example.py"
    original = test.read_text()
    test.write_text(
        "def test_parity():\n    actual = expected = 1\n"
        "    validate_atomic_joint({})\n    assert actual == expected\n"
    )
    _review_witnesses(tmp_path, manifest)
    errors = check(tmp_path, manifest)
    assert any("composed native proof must use" in error for error in errors)
    assert any("stage, scoped amendment and author-only publication" in error for error in errors)
    test.write_text(original)
    _review_witnesses(tmp_path, manifest)
    assert check(tmp_path, manifest) == []


def test_source_shaped_fixture_cannot_change_under_an_unchanged_witness(tmp_path):
    manifest = _case(tmp_path)
    fixture = tmp_path / "tests/role-source.json"
    fixture.write_text('{"reviewer":"Maya","reporter":"Owen"}')
    manifest["guarantees"][0]["tests"][0]["fixture_files"] = [
        {
            "path": "tests/role-source.json",
            "sha256": hashlib.sha256(fixture.read_bytes()).hexdigest(),
        }
    ]
    assert check(tmp_path, manifest) == []
    fixture.write_text('{"reviewer":"Owen","reporter":"Maya"}')
    assert any("witness input file changed" in error for error in check(tmp_path, manifest))
    fixture.write_text('{"reviewer":"Maya","reporter":"Owen"}')
    assert check(tmp_path, manifest) == []


def test_goal_citation_flow_cannot_drop_original_read_after_fingerprint_refresh(tmp_path):
    manifest = _case(tmp_path)
    test = tmp_path / "tests/test_example.py"
    original = test.read_text()
    test.write_text(original.replace("    sdk.call_tool('read_evidence')\n", ""))
    _review_witnesses(tmp_path, manifest)
    assert any("must read the issued original" in error for error in check(tmp_path, manifest))
    test.write_text(original)
    _review_witnesses(tmp_path, manifest)
    assert check(tmp_path, manifest) == []


def test_retired_core_review_cannot_return_after_witness_fingerprint_refresh(tmp_path):
    manifest = _case(tmp_path)
    test = tmp_path / "tests/test_example.py"
    original = test.read_text()
    test.write_text(
        original.replace(
            "    assert model.review_calls == 0\n",
            "    sdk.call_tool('submit_core_goal_participation')\n",
        )
    )
    _review_witnesses(tmp_path, manifest)
    errors = check(tmp_path, manifest)
    assert any("retired core Goal reviewer" in error for error in errors)
    assert any("assert zero core reviewer calls" in error for error in errors)
    test.write_text(original)
    _review_witnesses(tmp_path, manifest)
    assert check(tmp_path, manifest) == []
