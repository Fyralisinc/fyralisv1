"""Source-pinned deterministic SAP grounding/app qualification; no Think execution."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from scripts.qualify_erp_core import read_junit, safe_text
from scripts.qualify_sap_b1 import ROOT, preflight, runtime_facts, source_pins

RUNTIME = ROOT / "docs/reports/artifacts/sap-b1-plugin-20261126/agent-runtime-selection-v3.json"
COMPONENTS = (
    "tests/app/test_sap_b1_grounding.py",
    "tests/deployment/test_sap_b1_demo.py",
    "tests/deployment/test_sap_b1_runtime.py",
    "tests/deployment/test_sap_b1_qualification.py",
)
NATIVE = (
    "tests/app/test_sap_b1_grounding_postgres.py",
    "tests/deployment/test_sap_b1_app_flow_postgres.py",
    "tests/e2e/test_sap_b1_app_flow.py",
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--runtime-evidence", type=Path, default=RUNTIME)
    options = parser.parse_args()
    options.output_dir.mkdir(parents=True, exist_ok=False)
    begun = time.monotonic()
    result = {
        "schema_version": "sap-b1-grounding-app-qualification-v1",
        "status": "failed",
        "scope": "local-simulator-native-grounding-authorization-app-read-no-Think",
        "think_execution": False,
        "core_capacity_gate": "deferred-unchanged-2s-latest-failure-3.507275s",
        "stages": [],
    }
    try:
        result["preflight"] = preflight()
        runtime = runtime_facts(options.runtime_evidence)
        runtime_digest = hashlib.sha256(options.runtime_evidence.read_bytes()).hexdigest()
        pins = source_pins()
        result.update(runtime=runtime, runtime_evidence_sha256=runtime_digest, source_pins=pins)
        stages = (
            ("components", [sys.executable, "-m", "pytest", "-q", *COMPONENTS]),
            (
                "native-grounding-app",
                [
                    sys.executable,
                    str(ROOT / "deploy/local/erp-core/run.py"),
                    "--receipt",
                    str(options.output_dir / "infrastructure.json"),
                    "--",
                    sys.executable,
                    "-m",
                    "pytest",
                    "-q",
                    *NATIVE,
                ],
            ),
        )
        for name, command in stages:
            if source_pins() != pins:
                raise ValueError("SAP grounding source changed during qualification")
            if (
                runtime_facts(options.runtime_evidence) != runtime
                or hashlib.sha256(options.runtime_evidence.read_bytes()).hexdigest()
                != runtime_digest
            ):
                raise ValueError("SAP grounding runtime evidence changed during qualification")
            preflight()
            junit = options.output_dir / (name + ".xml")
            command += ["--tb=short", "-x", "--junitxml", str(junit)]
            environment = os.environ.copy()
            environment.update(
                PYTHONPATH="src:.",
                FYRALIS_THINK_ENABLED="false",
                FYRALIS_ROUTE_RELEASE_ENABLED="false",
            )
            started = time.monotonic()
            completed = subprocess.run(
                command, cwd=ROOT, env=environment, capture_output=True, text=True
            )
            (options.output_dir / (name + ".log")).write_text(
                safe_text(completed.stdout + completed.stderr)
            )
            if junit.exists():
                junit.write_text(safe_text(junit.read_text()))
            stage = {
                "name": name,
                "exit_code": completed.returncode,
                "wall_seconds": time.monotonic() - started,
            }
            result["stages"].append(stage)
            if completed.returncode:
                return completed.returncode
            stage["executed_cases"] = read_junit(junit)
        if source_pins() != pins or runtime_facts(options.runtime_evidence) != runtime:
            raise ValueError("SAP grounding source/runtime changed during qualification")
        if hashlib.sha256(options.runtime_evidence.read_bytes()).hexdigest() != runtime_digest:
            raise ValueError("SAP grounding runtime evidence changed during qualification")
        result["status"] = "passed-local-native-grounding-app-no-Think"
        return 0
    finally:
        result["complete_wall_seconds"] = time.monotonic() - begun
        (options.output_dir / "qualification.json").write_text(
            json.dumps(result, indent=2, sort_keys=True) + "\n"
        )


if __name__ == "__main__":
    raise SystemExit(main())
