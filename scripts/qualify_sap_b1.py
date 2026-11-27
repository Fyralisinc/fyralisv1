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
RUNTIME_EVIDENCE = (
    ROOT / "docs/reports/artifacts/sap-b1-plugin-20261126/agent-runtime-selection.json"
)
EXPECTED_TEAMS = {
    "sap-b1-agent-runtime-evidence-v4": {
        "/root/sap_b1_sync_master": "high",
        "/root/sap_b1_sync_master/sap_sync_runtime": "medium",
        "/root/sap_b1_sync_master/sap_sync_proof": "medium",
    },
    "sap-b1-agent-runtime-evidence-v3": {
        "/root/sap_b1_grounding_master": "high",
        "/root/sap_b1_grounding_master/sap_grounding_owner": "medium",
        "/root/sap_b1_grounding_master/sap_app_flow": "medium",
    },
    "sap-b1-agent-runtime-evidence-v1": {
        "/root/sap_b1_orchestrator": "high",
        "/root/sap_b1_orchestrator/sap_protocol": "medium",
        "/root/sap_b1_orchestrator/sap_simulator": "medium",
    },
    "sap-b1-agent-runtime-evidence-v2": {
        "/root/sap_b1_qualification_master": "high",
        "/root/sap_b1_qualification_master/sap_retained_demo": "medium",
        "/root/sap_b1_qualification_master/sap_qualification_provenance": "medium",
    },
}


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


def runtime_facts(evidence: Path = RUNTIME_EVIDENCE) -> list[dict[str, str]]:
    manifest = json.loads(evidence.read_bytes())
    expected = EXPECTED_TEAMS.get(manifest.get("schema_version"))
    declared = manifest["sessions"]
    if expected is None or len(declared) != len(expected):
        raise ValueError("required SAP agent runtime missing or duplicated")
    facts = []
    seen_sessions: set[str] = set()
    seen_agents: set[str] = set()
    seen_rollouts: set[Path] = set()
    for row in declared:
        rollout = Path(row["rollout_path"]).resolve()
        agent = row["agent_path"]
        if (
            agent not in expected
            or agent in seen_agents
            or row["session_id"] in seen_sessions
            or rollout in seen_rollouts
            or row["model"] != "gpt-6.1-sol"
            or row["effort"] != expected[agent]
        ):
            raise ValueError("actual SAP agent runtime differs from approved model/effort")
        seen_agents.add(agent)
        seen_sessions.add(row["session_id"])
        seen_rollouts.add(rollout)
        actual_agent = None
        actual_session = None
        metadata_count = 0
        contexts = []
        # Active agents append to their rollouts; inspect every complete JSONL record.
        for line in rollout.read_text().splitlines(keepends=True):
            if not line.endswith("\n"):
                continue
            item = json.loads(line)
            if item.get("type") == "session_meta":
                metadata_count += 1
                payload = item["payload"]
                actual_session = payload.get("id")
                source = payload.get("source")
                nested = (
                    source.get("subagent", {}).get("thread_spawn", {}).get("agent_path")
                    if isinstance(source, dict)
                    else None
                )
                if payload.get("agent_path") and nested and payload["agent_path"] != nested:
                    raise ValueError("actual SAP agent runtime has conflicting agent paths")
                actual_agent = payload.get("agent_path") or nested
            elif item.get("type") == "turn_context":
                contexts.append({k: item["payload"].get(k) for k in ("model", "effort")})
        if (
            metadata_count != 1
            or actual_session != row["session_id"]
            or actual_agent != agent
            or not contexts
            or any(c != {"model": "gpt-6.1-sol", "effort": expected[agent]} for c in contexts)
        ):
            raise ValueError("actual SAP agent runtime differs from approved model/effort")
        facts.append(
            {k: row[k] for k in ("session_id", "agent_path", "model", "effort", "rollout_path")}
        )
    if {r["agent_path"] for r in facts} != set(expected):
        raise ValueError("required SAP agent runtime missing")
    return sorted(facts, key=lambda r: r["agent_path"])


def source_pins() -> dict[str, str]:
    extra = [p for p in (ROOT / "tests/connectors/fixtures/sap_b1/v1").rglob("*") if p.is_file()]
    extra += [ROOT / "migrations/manifest.json", ROOT / "deploy/local/ingestion/topics.txt"]
    extra += [
        ROOT / "docs/plans/sap-b1-erp-plugin-20261126.md",
        ROOT / "docs/runbooks/sap-b1-simulator-plugin.md",
    ]
    return hash_inventory(monitored_files() + extra)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--preflight-only", action="store_true")
    parser.add_argument("--runtime-evidence", type=Path, default=RUNTIME_EVIDENCE)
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
        runtime = runtime_facts(options.runtime_evidence)
        result["runtime"] = runtime
        runtime_evidence_digest = hashlib.sha256(options.runtime_evidence.read_bytes()).hexdigest()
        result["runtime_evidence_sha256"] = runtime_evidence_digest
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
                    "tests/deployment/test_sap_b1_demo.py",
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
            if (
                hashlib.sha256(options.runtime_evidence.read_bytes()).hexdigest()
                != runtime_evidence_digest
                or runtime_facts(options.runtime_evidence) != runtime
            ):
                raise ValueError("SAP runtime evidence changed during qualification")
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
        if (
            hashlib.sha256(options.runtime_evidence.read_bytes()).hexdigest()
            != runtime_evidence_digest
            or runtime_facts(options.runtime_evidence) != runtime
        ):
            raise ValueError("SAP runtime evidence changed during qualification")
        result["status"] = "passed-local-simulator-native-only"
        return 0
    finally:
        result["complete_wall_seconds"] = time.monotonic() - start
        (options.output_dir / "qualification.json").write_text(
            json.dumps(result, sort_keys=True, indent=2) + "\n"
        )


if __name__ == "__main__":
    raise SystemExit(main())
