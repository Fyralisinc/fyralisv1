"""Source-bound admission for one synthetic onboarding scenario, not full regression proof."""

import argparse
import hashlib
import json
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from xml.etree import ElementTree as ET

from scripts.qualify_goal_work_loop import FAST_NODE_IDS, ROOT, runtime_versions, source_manifest

SCENARIO = "synthetic-onboarding-unsuccessful-v1"
VERSION = "goal-work-scoped-trial-v1"
TEST_FILE = "tests/execution/test_goal_work_trial_admission.py"
HOST_TEST_FILE = "tests/execution/test_goal_work_trial_host.py"
CONTROL_FILES = (TEST_FILE, HOST_TEST_FILE)
ADMISSION_ADDITIONS = (
    "scripts/goal_work_trial_admission.py",
    TEST_FILE,
    "scripts/goal_work_trial_host.py",
    HOST_TEST_FILE,
)
REQUIRED_NATIVE_CASES = (
    "tests/product/test_goal_work_loop_journey.py::test_abstract_goal_two_interventions_outcome_feedback_and_canonical_closure",
    "tests/product/test_goal_work_feasibility.py::test_unsupported_to_factual_reassessment_and_both_native_completion_branches[False]",
    "tests/product/test_goal_work_feasibility.py::test_unsupported_to_factual_reassessment_and_both_native_completion_branches[True]",
    "tests/goals/test_goal_original_packet.py::test_large_required_packet_corrects_legacy_next_and_outcome_without_more_allowance[30-1]",
    "tests/goals/test_goal_original_packet.py::test_large_required_packet_corrects_legacy_next_and_outcome_without_more_allowance[0-0]",
    "tests/execution/test_goal_pursuit_capacity.py::test_multi_contact_phase_retains_owned_claim_without_extending_allowance[True]",
    "tests/execution/test_goal_pursuit_capacity.py::test_stopped_owned_claim_does_not_renew_or_dispatch[unsettled]",
)
REQUIRED_CONTROL_NODES = tuple(
    TEST_FILE + "::" + name
    for name in (
        "test_scoped_proof_reuses_native_success_and_remains_distinct",
        "test_scoped_proof_blocks_before_runner",
        "test_invalid_native_evidence_cannot_issue",
        "test_scope_and_authority_are_checked_at_each_phase",
    )
) + tuple(
    HOST_TEST_FILE + "::" + name
    for name in (
        "test_owned_host_survives_unrelated_expiry_and_threaded_continuation",
        "test_owned_host_denial_is_durable_and_not_masked_by_other_assertions",
        "test_failed_host_start_is_recorded_before_execution",
        "test_closed_trial_host_is_not_reused",
        "test_unrelated_helper_cannot_admit_a_trial_without_its_own_assertion",
        "test_failed_assertion_probe_is_an_identified_dispatch_denial",
        "test_owned_host_allows_battery_start_and_power_changes",
    )
)


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read(path):
    return json.loads(Path(path).read_bytes())


def need(condition, message):
    if not condition:
        raise PermissionError(message)


def matches(node, target):
    return node == target or node.startswith(target + "[")


def successful_nodes(path):
    root = ET.parse(path).getroot()
    need(
        not any(list(root.iter(tag)) for tag in ("failure", "error", "skipped")),
        "Failed or skipped native receipt",
    )
    need(
        all(
            int(s.get(k, "0")) == 0
            for s in root.iter("testsuite")
            for k in ("failures", "errors", "skipped")
        ),
        "Incomplete native receipt",
    )
    nodes = [
        c.attrib["classname"].replace(".", "/") + ".py::" + c.attrib["name"]
        for c in root.iter("testcase")
    ]
    need(bool(nodes) and len(nodes) == len(set(nodes)), "Empty or duplicate native cases")
    return nodes


def validate_basis(path, current):
    path = Path(path).resolve()
    need(path.is_relative_to(ROOT), "Foreign native evidence location")
    value = read(path)
    need(
        value["version"] == "goal-work-limits-focused-v1"
        and value["native_affected_lifecycle_passed"] is True
        and value["model_contacts"] == value["company_contacts"] == 0,
        "Missing successful provider-free lifecycle evidence",
    )
    old = value["source_manifest"]
    need(old and all(current.get(k) == v for k, v in old.items()), "Native evidence source changed")
    need(set(current) - set(old) <= set(ADMISSION_ADDITIONS), "Unqualified source addition")
    need(value["runtime_versions"] == runtime_versions(), "Native evidence runtime changed")
    native = []
    for name, sha in value["receipts_sha256"].items():
        receipt = (path.parent.parent / name).resolve()
        need(
            receipt.is_relative_to(path.parent.parent) and digest(receipt) == sha,
            "Native receipt changed",
        )
        nodes = successful_nodes(receipt)
        if name.startswith("core/"):
            native.extend(nodes)
    need(
        len(native) == len(set(native)) and set(native) == set(value["critical_cases"]),
        "Incomplete native lifecycle cases",
    )
    need(set(REQUIRED_NATIVE_CASES) <= set(native), "Required scenario branch missing")
    need(
        all(any(matches(n, target) for n in native) for target in FAST_NODE_IDS),
        "Required native handoff missing",
    )
    return value


def validate_controls(path, current):
    path = Path(path).resolve()
    need(path.is_relative_to(ROOT), "Foreign control receipt")
    value = read(path)
    need(
        value["checkout"] == str(ROOT.resolve())
        and value["manifest"] == current
        and value["runtime"] == runtime_versions()
        and value["pytest_exit"] == 0,
        "Failed, foreign or stale admission controls",
    )
    for name, key in (("junit.xml", "junit_sha256"), ("pytest.log", "log_sha256")):
        need(digest(path.parent / name) == value[key], "Admission control receipt changed")
    nodes = successful_nodes(path.parent / "junit.xml")
    need(
        len(nodes) == len(value["nodes"])
        and set(nodes) == set(value["nodes"])
        and all(any(matches(n, target) for n in nodes) for target in REQUIRED_CONTROL_NODES),
        "Incomplete admission controls",
    )


def require_trial_proof(path):
    try:
        value = read(path)
        current = source_manifest()
        need(
            value["version"] == VERSION
            and value["scenario"] == SCENARIO
            and value["checkout"] == str(ROOT.resolve())
            and value["passed"] is True
            and value["manifest"] == current,
            "Failed, stale, foreign or wrong-scope trial proof",
        )
        for name in ("basis", "controls"):
            need(digest(value[name]) == value[name + "_sha256"], "Trial evidence changed")
        validate_basis(value["basis"], current)
        validate_controls(value["controls"], current)
        return value
    except PermissionError:
        raise
    except (OSError, ValueError, KeyError, TypeError, ET.ParseError) as error:
        raise PermissionError("Missing or malformed scoped trial proof") from error


def issue_proof(basis, controls, destination):
    try:
        current = source_manifest()
        validate_basis(basis, current)
        validate_controls(controls, current)
        destination = Path(destination)
        need(not destination.exists(), "Do not overwrite an issued proof")
        value = dict(
            version=VERSION,
            scenario=SCENARIO,
            checkout=str(ROOT.resolve()),
            passed=True,
            manifest=current,
            issued_at=datetime.now(UTC).isoformat(),
            basis=str(Path(basis).resolve()),
            basis_sha256=digest(basis),
            controls=str(Path(controls).resolve()),
            controls_sha256=digest(controls),
            full_regression_qualified=False,
            spending_authority=False,
            physical_model_contacts=0,
            company_account_contacts=0,
        )
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(json.dumps(value, indent=2) + "\n")
        return require_trial_proof(destination)
    except PermissionError:
        raise
    except (OSError, ValueError, KeyError, TypeError, ET.ParseError) as error:
        raise PermissionError("Invalid scoped trial evidence") from error


def run_synthetic_trial(env, root, *, proof, authorize_contact, **kwargs):
    """Use the unchanged native driver with explicit scoped proof and separate authority."""
    from scripts.goal_work_trial import run_trial

    def admitted():
        require_trial_proof(proof)
        authorize_contact()

    try:
        admitted()
        return run_trial(env, root, before_tick=admitted, **kwargs)
    except BaseException:
        kwargs.get("close_egress", lambda: None)()
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--basis", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    before = source_manifest()
    validate_basis(args.basis, before)  # Fail before running even the small controls.
    controls = args.output.parent / "controls"
    controls.mkdir(parents=True, exist_ok=False)
    collected = subprocess.run(
        [sys.executable, "-m", "pytest", "--collect-only", "-q", "-o", "addopts=", *CONTROL_FILES],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    nodes = [
        n
        for n in collected.stdout.splitlines()
        if any(n.startswith(file + "::") for file in CONTROL_FILES)
    ]
    need(collected.returncode == 0 and bool(nodes), "Admission control collection failed")
    with (controls / "pytest.log").open("w") as log:
        done = subprocess.run(
            [
                sys.executable,
                "-m",
                "pytest",
                "-q",
                "-x",
                "--junitxml=" + str((controls / "junit.xml").resolve()),
                *CONTROL_FILES,
            ],
            cwd=ROOT,
            stdout=log,
            stderr=subprocess.STDOUT,
        )
    receipt = dict(
        checkout=str(ROOT.resolve()),
        manifest=before,
        runtime=runtime_versions(),
        nodes=nodes,
        pytest_exit=done.returncode,
        junit_sha256=digest(controls / "junit.xml"),
        log_sha256=digest(controls / "pytest.log"),
    )
    (controls / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n")
    issue_proof(args.basis, controls / "receipt.json", args.output)
    print("PASS: scoped synthetic trial admission; no spending authority or full-regression claim")


if __name__ == "__main__":
    main()
