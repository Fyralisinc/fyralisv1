"""Run the fixed native Work acceptance scope and assemble its source-bound proof."""

import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from scripts.qualification_dependencies import require_defined_runtime_names
from scripts.work_system_gate import REQUIRED, ROOT, NativeWorkProof, config_digest, source_manifest

GROUPS = {
    "core": (
        "tests/execution/test_work_authority.py",
        "tests/execution/test_current_work_labels.py",
        "tests/tools/test_negative_reconciliation.py",
        "tests/execution/test_work_reconciliation.py",
        "tests/execution/test_work_scan_progress.py",
        "tests/execution/test_work_context_capacity.py",
        "tests/app/test_knowledge_tools.py",
        "tests/execution/test_required_decisions.py",
        "tests/execution/test_events.py",
        "tests/tools/test_artifacts.py",
        "tests/tools/test_wasm.py",
        "tests/execution/test_work_system_gate.py",
        "tests/providers/test_work_binding.py",
    ),
    "journeys": (
        "tests/execution/test_goal_completion.py",
        "tests/product/test_goal_completion_journey.py",
        "tests/execution/test_one_off_company_research.py",
        "tests/execution/test_workflow_authoring_native.py",
        "tests/execution/test_workflow_authoring_service.py",
        "tests/tools/test_local_formats.py",
        "tests/execution/test_generated_integer_work.py",
        "tests/product/test_operational_work_host.py",
        "tests/product/test_work_reply_host.py",
        "tests/execution/test_modular_maintained_work.py",
        "tests/execution/test_conditions_installation.py",
        "tests/execution/test_modular_origins.py",
        "tests/product/test_enabled_work_team.py",
        "tests/product/test_company_work_preview.py",
        "tests/product/test_company_operator_host.py",
        "tests/product/test_company_release.py",
        "tests/product/test_ask_work_correction.py",
    ),
    "reuse": (
        "tests/execution/test_workflow_authoring_reuse.py",
        "tests/execution/test_workflow_qualification.py",
        "tests/execution/test_sourced_improvement.py",
        "tests/execution/test_preparation.py",
        "tests/execution/test_goal_work.py",
        "tests/capabilities/test_request_work.py",
        "tests/execution/test_alpen_workflow.py",
    ),
}


PUBLICATION_SCREEN = (
    "tests/execution/test_workflow_components.py::"
    "test_native_component_reference_corrects_compiles_and_preserves_publication",
)


def run_native(output: Path) -> bool:
    output.mkdir(parents=True, exist_ok=False)
    before = source_manifest()
    (output / "source-before.json").write_text(json.dumps(before, indent=2))
    require_defined_runtime_names(ROOT)
    env = {**os.environ, "PYTHONPATH": ".work-dependencies:src:.", "MYPYPATH": "src:."}

    def group(entry):
        name, paths = entry
        command = [
            sys.executable,
            "-m",
            "pytest",
            "-o",
            "addopts=",
            "-q",
            "--strict-markers",
            "-p",
            "scripts.work_verification_receipts",
            "--junitxml=" + str(output / (name + ".xml")),
            "--basetemp=" + str(output / (name + "-files")),
            *paths,
        ]
        started = time.monotonic()
        with (output / (name + ".log")).open("w") as stream:
            result = subprocess.run(
                command,
                cwd=ROOT,
                stdout=stream,
                stderr=subprocess.STDOUT,
                env={**env, "FYRALIS_WORK_NATIVE_RECEIPTS": str(output / (name + "-receipts"))},
            )
        suites = ET.parse(output / (name + ".xml")).getroot()
        cases = list(suites.iter("testcase"))
        passed = (
            result.returncode == 0
            and bool(cases)
            and not any(
                list(case.iter("failure")) or list(case.iter("error")) or list(case.iter("skipped"))
                for case in cases
            )
        )
        return name, {
            "passed": passed,
            "returncode": result.returncode,
            "cases": len(cases),
            "seconds": round(time.monotonic() - started, 2),
            "command": command,
        }

    name, screen = group(("publication-screen", PUBLICATION_SCREEN))
    results = {name: screen}
    if screen["passed"]:
        with ThreadPoolExecutor(max_workers=3) as pool:
            results.update(pool.map(group, GROUPS.items()))
    after = source_manifest()
    # The frontend build is qualified independently; every native input stays pinned.
    changed = [
        key
        for key in set(before) | set(after)
        if not key.startswith("plugins/web/client/dist/") and before.get(key) != after.get(key)
    ]
    receipt = {
        "groups": results,
        "source_manifest": after,
        "source_drift": changed,
        "passed": all(r["passed"] for r in results.values()) and not changed,
        "physical_model_contacts": 0,
        "company_account_contacts": 0,
    }
    (output / "native-result.json").write_text(json.dumps(receipt, indent=2))
    print(
        json.dumps({"passed": receipt["passed"], "groups": results, "source_drift": changed}),
        flush=True,
    )
    return receipt["passed"]


def assemble(output: Path, browser: Path, retirement: Path, configs: list[Path]) -> None:
    native = json.loads((output / "native-result.json").read_text())
    current = source_manifest()
    if not native["passed"] or native["source_manifest"] != current:
        raise ValueError("Failed or stale native qualification cannot issue Work proof")
    supplemental = json.loads((output / "supplemental-result.json").read_text())
    ui = json.loads(browser.read_text())
    legacy = json.loads(retirement.read_text())
    if not supplemental["passed"] or not ui["passed"] or not legacy["passed"]:
        raise ValueError("Actual-app/build/preservation evidence is incomplete")
    if ui["source_manifest"] != current or supplemental["source_manifest"] != current:
        raise ValueError("Actual-app/build evidence is stale")
    digests = frozenset(config_digest(path) for path in configs)
    if not digests:
        raise ValueError("Bind proof to the exact reviewed configurations")
    evidence = {key: str(output / "native-result.json") for key in REQUIRED}
    evidence.update(
        browser=str(browser),
        retirement=str(retirement),
        contracts_build=str(output / "supplemental-result.json"),
    )
    proof = NativeWorkProof(
        run_id=output.name,
        source_manifest=current,
        configuration_sha256=digests,
        checks={key: True for key in REQUIRED},
        evidence=evidence,
    )
    path = output / "work-native-proof.json"
    path.write_text(proof.model_dump_json(indent=2) + "\n")
    print(json.dumps({"proof": str(path), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("run", "assemble"))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--browser", type=Path)
    parser.add_argument("--retirement", type=Path)
    parser.add_argument("--configuration", type=Path, action="append", default=[])
    args = parser.parse_args()
    if args.operation == "run":
        raise SystemExit(0 if run_native(args.output.resolve()) else 1)
    else:
        if args.browser is None or args.retirement is None:
            parser.error("Assembly requires actual-app and preservation receipts")
        assemble(
            args.output.resolve(),
            args.browser.resolve(),
            args.retirement.resolve(),
            args.configuration,
        )
