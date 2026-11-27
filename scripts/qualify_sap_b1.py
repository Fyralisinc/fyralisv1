"""Serial strict local SAP simulator qualification through existing native harness."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from fyralis.app.migrations import load_migration_bundle
from scripts.check_release import check_migration_hash_lock
from scripts.qualify_erp_core import hash_inventory, monitored_files, read_junit, safe_text

ROOT = Path(__file__).resolve().parents[1]


def preflight(root: Path = ROOT) -> dict[str, str]:
    """Existing inventory+hash checker runs before any owned infrastructure is created."""
    bundle = load_migration_bundle(root / "migrations")
    errors = check_migration_hash_lock(
        root / "migrations", root / "deploy/release/migrations.sha256"
    )
    if errors:
        raise ValueError("SAP qualification migration preflight failed: " + "; ".join(errors))
    return {
        "migration_set_digest": bundle.migration_set_digest,
        "role_policy_sha256": hashlib.sha256(
            (root / "deploy/release/database-access-v1.json").read_bytes()
        ).hexdigest(),
    }


def runtime_facts() -> list[dict[str, str]]:
    evidence = ROOT / "docs/reports/artifacts/sap-b1-plugin-20261126/agent-runtime-selection.json"
    declared = json.loads(evidence.read_bytes())["sessions"]
    expected = {
        "/root/sap_b1_orchestrator": "high",
        "/root/sap_b1_orchestrator/sap_protocol": "medium",
        "/root/sap_b1_orchestrator/sap_simulator": "medium",
    }
    facts = []
    for row in declared:
        actual_agent = None
        contexts = []
        for line in Path(row["rollout_path"]).read_text().splitlines():
            try:
                item = json.loads(line)
            except json.JSONDecodeError:
                continue
            if item.get("type") == "session_meta":
                payload = item["payload"]
                source = payload.get("source")
                nested = (
                    source.get("subagent", {}).get("thread_spawn", {}).get("agent_path")
                    if isinstance(source, dict)
                    else None
                )
                actual_agent = payload.get("agent_path") or nested
            elif item.get("type") == "turn_context":
                contexts.append({k: item["payload"].get(k) for k in ("model", "effort")})
        if (
            actual_agent != row["agent_path"]
            or actual_agent not in expected
            or not contexts
            or any(
                c != {"model": "gpt-6.1-sol", "effort": expected[actual_agent]} for c in contexts
            )
        ):
            raise ValueError("actual SAP agent runtime differs from approved model/effort")
        facts.append({k: row[k] for k in ("session_id", "agent_path", "model", "effort")})
    if {r["agent_path"] for r in facts} != set(expected):
        raise ValueError("required SAP agent runtime missing")
    return sorted(facts, key=lambda r: r["agent_path"])


def source_pins() -> dict[str, str]:
    extra = [p for p in (ROOT / "tests/connectors/fixtures/sap_b1/v1").rglob("*") if p.is_file()]
    extra += [ROOT / "migrations/manifest.json", ROOT / "deploy/local/ingestion/topics.txt"]
    return hash_inventory(monitored_files() + extra)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--preflight-only", action="store_true")
    options = parser.parse_args()
    options.output_dir.mkdir(parents=True, exist_ok=False)
    result: dict[str, Any] = {
        "schema_version": "sap-b1-simulator-qualification-v1",
        "status": "failed",
        "stages": [],
    }
    start = time.monotonic()
    try:
        result["preflight"] = preflight()
        result["runtime"] = runtime_facts()
        pins = source_pins()
        result["source_pins"] = pins
        if options.preflight_only:
            result["status"] = "preflight-passed"
            return 0
        stages = [
            (
                "components",
                [
                    sys.executable,
                    "-m",
                    "pytest",
                    "-q",
                    "tests/connectors/test_sap_b1_service_layer.py",
                    "tests/connectors/test_sap_b1_simulator.py",
                    "tests/connectors/test_sap_b1_normalization.py",
                    "tests/deployment/test_sap_b1_qualification.py",
                    "tests/deployment/test_sap_b1_runtime.py",
                    "--tb=short",
                    "-x",
                ],
            ),
            (
                "native",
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
                    "tests/app/test_sap_b1_authority_postgres.py",
                    "tests/connectors/test_sap_b1_acquisition_postgres.py",
                    "tests/connectors/test_sap_b1_migration_postgres.py",
                    "--tb=short",
                    "-x",
                ],
            ),
        ]
        # Each complete workload receives its own isolated broker/object/PG topology.
        # Topic history from another source instance must not substitute for this run.
        for name, node in (
            (
                "collections-v1",
                "tests/e2e/test_sap_b1_backbone.py::test_complete_sap_collections_native_canonical_and_cold_replay[v1]",
            ),
            (
                "collections-v2",
                "tests/e2e/test_sap_b1_backbone.py::test_complete_sap_collections_native_canonical_and_cold_replay[v2]",
            ),
            (
                "configured-refresh",
                "tests/e2e/test_sap_b1_backbone.py::test_configured_cli_two_live_cycles_update_without_reset_and_no_implicit_reads",
            ),
            (
                "cleanup-recovery",
                "tests/e2e/test_sap_b1_backbone.py::test_logout_fault_retains_page_pauses_and_explicit_resume_replays_to_canonical",
            ),
            (
                "source-isolation",
                "tests/e2e/test_sap_b1_source_isolation.py::test_same_company_and_item_keys_at_two_opaque_sources_are_isolated_natively",
            ),
        ):
            stages.append(
                (
                    name,
                    [
                        sys.executable,
                        str(ROOT / "deploy/local/erp-core/run.py"),
                        "--receipt",
                        str(options.output_dir / (name + "-infrastructure.json")),
                        "--",
                        sys.executable,
                        "-m",
                        "pytest",
                        "-q",
                        node,
                        "--tb=short",
                        "-x",
                    ],
                )
            )
        for name, args in stages:
            # The full bundle and lock must remain valid at each native creation boundary.
            if name != "components":
                preflight()
            if source_pins() != pins:
                raise ValueError("SAP source changed during qualification")
            junit = options.output_dir / (name + ".xml")
            args += ["--junitxml", str(junit)]
            begun = time.monotonic()
            env = os.environ.copy()
            env["PYTHONPATH"] = "src:."
            env["FYRALIS_SAP_PAGE_RECEIPT"] = str(options.output_dir / "native-page.json")
            env["FYRALIS_SAP_NATIVE_RECEIPT"] = str(options.output_dir / "native-complete.json")
            env["FYRALIS_ERP_PROFILE_PROOF_RECEIPT"] = str(
                options.output_dir / (name + "-canonical.json")
            )
            env["FYRALIS_SAP_TRACE_DIRECTORY"] = str(options.output_dir / (name + "-traces"))
            completed = subprocess.run(args, cwd=ROOT, env=env, capture_output=True, text=True)
            (options.output_dir / (name + ".log")).write_text(
                safe_text(completed.stdout + completed.stderr)
            )
            result["stages"].append(
                {
                    "name": name,
                    "exit_code": completed.returncode,
                    "wall_seconds": time.monotonic() - begun,
                }
            )
            if completed.returncode:
                return completed.returncode
            result["stages"][-1]["executed_cases"] = read_junit(junit)
            trace_files = sorted((options.output_dir / (name + "-traces")).glob("*.json"))
            traces = [json.loads(path.read_bytes()) for path in trace_files]
            expected_trace_counts = {
                "collections-v1": [(32, 256, 256, 256)],
                "collections-v2": [(32, 256, 256, 256)],
                "configured-refresh": [(8, 64, 64, 64)],
                "cleanup-recovery": [(1, 8, 8, 8), (2, 16, 16, 16)],
                "source-isolation": [(2, 16, 16, 16)],
            }
            if name in expected_trace_counts:
                actual_counts = sorted(
                    tuple(
                        trace["counts"][key]
                        for key in (
                            "raw_deliveries",
                            "normalized_publications",
                            "canonical_deliveries",
                            "durable_commits",
                        )
                    )
                    for trace in traces
                )
                if actual_counts != sorted(expected_trace_counts[name]) or any(
                    trace["status"] != "complete" or trace["observation_errors"] for trace in traces
                ):
                    raise ValueError("SAP retained native trace coverage differs from workload")
                result["stages"][-1]["native_trace_files"] = [str(path) for path in trace_files]
                result["stages"][-1]["native_trace_counts"] = actual_counts
        if source_pins() != pins:
            raise ValueError("SAP source changed during qualification")
        result["runtime"] = runtime_facts()
        result["status"] = "passed-local-simulator-native-only"
        return 0
    finally:
        result["complete_wall_seconds"] = time.monotonic() - start
        (options.output_dir / "qualification.json").write_text(
            json.dumps(result, sort_keys=True, indent=2) + "\n"
        )


if __name__ == "__main__":
    raise SystemExit(main())
