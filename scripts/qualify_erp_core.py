"""Serial provider-free ERP qualification. No model, provider, deployment or git mutation."""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
PYTHON = ROOT / ".venv/bin/python"
RUNNER = ROOT / "deploy/local/erp-core/run.py"
EDGE_IMAGE = "fyralis-erp-edge:local-proof"
RUNTIME_EVIDENCE = (
    ROOT / "docs/reports/artifacts/erp-ingestion-core-20261125/agent-runtime-selection.json"
)
EXPECTED_AGENTS = {
    "/root/orchestrator_master": "high",
    "/root/orchestrator_master/acquisition_core": "medium",
    "/root/orchestrator_master/canonical_proof": "medium",
}
FOCUSED = (
    "tests/connectors/test_kafka_runtime.py::test_normalization_broker_preserves_output_kind_and_confirmed_metadata",
    "tests/app/test_raw_normalizer_runtime.py::test_worker_publishes_then_commits_one_contiguous_delivery",
    "tests/app/test_raw_pending_seek_retry.py::test_pending_custody_retries_via_real_manual_consumer_seek_before_N_plus_1",
    "tests/app/test_raw_pending_seek_retry.py::test_unrelated_port_failures_propagate_without_rewind",
    "tests/connectors/test_kafka_runtime.py::test_delivery_metadata_rejection_diagnostics_are_content_free",
    "tests/connectors/test_erp_capacity_observations.py",
    "tests/connectors/test_erp_capacity_failure_evidence.py",
    "tests/connectors/test_erp_synthetic.py",
    "tests/connectors/test_erp_acquisition_postgres.py",
    "tests/connectors/test_erp_assignment.py",
    "tests/connectors/test_erp_spool.py",
    "tests/connectors/test_erp_edge.py",
    "tests/connectors/test_erp_gateway_sql_work.py",
    "tests/connectors/test_erp_completion_prior.py",
    "tests/connectors/test_erp_private_network.py",
    "tests/connectors/test_erp_synthetic_normalization.py",
    "tests/connectors/test_erp_scheduling_postgres.py",
    "tests/connectors/test_erp_operability_postgres.py",
    "tests/ingestion/test_erp_synthetic_adapter.py",
    "tests/app/test_erp_synthetic_authority_postgres.py",
    "tests/app/test_erp_synthetic_poll_role.py",
    "tests/deployment/test_erp_synthetic_role_boundaries.py",
    "tests/deployment/test_erp_qualification_mechanics.py",
)


class QualificationFailure(RuntimeError):
    pass


class StageFailure(QualificationFailure):
    def __init__(self, message: str, record: dict[str, Any]):
        super().__init__(message)
        self.record = record


def require(condition: bool, message: str) -> None:
    if not condition:
        raise QualificationFailure(message)


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def hash_inventory(paths: list[Path]) -> dict[str, str]:
    return {
        str(p.relative_to(ROOT)) if p.is_relative_to(ROOT) else str(p): sha(p)
        for p in sorted(set(paths))
        if p.is_file()
    }


def assert_pins_equal(expected: dict[str, Any], observed: dict[str, Any]) -> None:
    require(
        expected == observed, "candidate/source/model/artifact pins changed during qualification"
    )


def json_write(path: Path, value: Any) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, sort_keys=True, indent=2) + "\n")
    temporary.replace(path)


def safe_text(text: str) -> str:
    text = re.sub(r"(?i)(password\s*=\s*)(?:\x27[^\x27]*\x27|[^\s]+)", r"\1[REDACTED]", text)
    text = re.sub(r"(?i)(postgres(?:ql)?://[^:\s/]+:)[^@\s/]+(@)", r"\1[REDACTED]\2", text)
    text = re.sub(
        r"(?i)(AWS_(?:SECRET_ACCESS_KEY|ACCESS_KEY_ID|SESSION_TOKEN)\s*[:=]\s*)[^\s]+",
        r"\1[REDACTED]",
        text,
    )
    return re.sub(
        r"-----BEGIN [^-]*PRIVATE KEY-----.*?-----END [^-]*PRIVATE KEY-----",
        "[REDACTED PRIVATE KEY]",
        text,
        flags=re.DOTALL,
    )


def command(args: list[str], *, env: dict[str, str] | None = None) -> str:
    result = subprocess.run(args, cwd=ROOT, env=env, capture_output=True, text=True)
    require(result.returncode == 0, "read-only qualification input command failed: " + args[0])
    return result.stdout


def runtime_facts(evidence: Path) -> dict[str, Any]:
    document = json.loads(evidence.read_bytes())
    require(
        document.get("schema_version") == "erp-agent-runtime-evidence-v1",
        "unknown runtime evidence schema",
    )
    facts = []
    for declared in document["sessions"]:
        agent = None
        contexts = []
        # Retain only safe metadata; neither copy nor hash growing conversation messages.
        with Path(declared["rollout_path"]).open() as stream:
            for line in stream:
                if not line.endswith("\n"):
                    break  # A concurrent JSONL append is not yet a completed record.
                item = json.loads(line)
                if item.get("type") == "session_meta":
                    payload = item["payload"]
                    source = payload.get("source")
                    nested = (
                        source.get("subagent", {}).get("thread_spawn", {}).get("agent_path")
                        if isinstance(source, dict)
                        else None
                    )
                    direct = payload.get("agent_path")
                    require(
                        not direct or not nested or direct == nested,
                        "conflicting runtime agent metadata",
                    )
                    agent = nested or direct
                elif item.get("type") == "turn_context":
                    contexts.append(
                        {name: item["payload"].get(name) for name in ("model", "effort")}
                    )
        require(
            agent in EXPECTED_AGENTS and bool(contexts),
            "runtime rollout metadata missing or unexpected",
        )
        require(agent == declared["agent_path"], "unexpected actual runtime agent")
        expected = {"model": "gpt-6.1-sol", "effort": EXPECTED_AGENTS[agent]}
        require(
            all(context == expected for context in contexts),
            "actual model/effort differs from approved selection",
        )
        require(
            all(expected[name] == declared[name] for name in expected),
            "runtime record does not match actual selected metadata",
        )
        facts.append(
            {
                "agent_path": agent,
                **expected,
                "session_id": declared["session_id"],
                "all_turn_contexts_match": True,
            }
        )
    require(
        {row["agent_path"] for row in facts} == set(EXPECTED_AGENTS),
        "three approved runtime roles are required",
    )
    return {
        "record_sha256": sha(evidence),
        "selected_metadata": sorted(facts, key=lambda row: row["agent_path"]),
    }


def excluded(path: str, output: Path) -> bool:
    if path.startswith(("docs/learnings/", "docs/reports/", "artifacts/")):
        return True
    return (ROOT / path).resolve().is_relative_to(output)


def dirty_candidate(output: Path) -> list[dict[str, Any]]:
    records = command(["git", "status", "--porcelain=v1", "-z", "--untracked-files=all"]).split(
        "\0"
    )
    values = []
    index = 0
    while index < len(records):
        item = records[index]
        index += 1
        if not item:
            continue
        status, path = item[:2], item[3:]
        original = None
        if "R" in status or "C" in status:
            original = records[index]
            index += 1
        if excluded(path, output):
            continue
        target = ROOT / path
        values.append(
            {
                "status": status,
                "path": path,
                "from": original,
                "sha256": sha(target) if target.is_file() else None,
            }
        )
    return sorted(values, key=lambda row: row["path"])


def monitored_files() -> list[Path]:
    paths = [
        *ROOT.joinpath("src").rglob("*.py"),
        *ROOT.joinpath("tests").rglob("*.py"),
        *ROOT.joinpath("migrations").rglob("*.sql"),
        *ROOT.joinpath("scripts").glob("*.py"),
        *ROOT.joinpath("scripts").glob("*.json"),
    ]
    paths += [
        p
        for p in ROOT.joinpath("tests/connectors/fixtures/erp_synthetic/v1").rglob("*")
        if p.is_file()
    ]
    paths += [
        p
        for p in ROOT.joinpath("deploy/local/erp-core").rglob("*")
        if p.is_file() and "__pycache__" not in p.parts
    ]
    names = (
        "AGENTS.md",
        "docs/engineering/git-workflow.md",
        "docs/architecture/erp-ingestion-core-system-architecture.md",
        "docs/architecture/erp-ingestion-core-implementation-plan.md",
        "pyproject.toml",
        "uv.lock",
        "Makefile",
        "deploy/release/database-access-v1.json",
        "deploy/release/migrations.sha256",
        "deploy/release/policy.json",
    )
    return [p for p in [*paths, *(ROOT / name for name in names)] if "__pycache__" not in p.parts]


def edge_facts() -> dict[str, Any]:
    identity = command(["docker", "image", "inspect", EDGE_IMAGE, "--format", "{{.Id}}"]).strip()
    probe = json.loads(command(["docker", "run", "--rm", "--network", "none", identity, "probe"]))
    require(probe["runtime"] == "3.11.16", "edge runtime differs from approved built artifact")
    require(
        probe["entrypoint_sha256"] == sha(ROOT / "deploy/local/erp-core/edge/entrypoint.py"),
        "edge artifact entrypoint differs from candidate",
    )
    require(
        probe.get("central_environment_absent") is True
        and all(probe["central_dependencies_absent"].values()),
        "edge central credential/dependency isolation not proved",
    )
    for name, digest in probe["source_hashes"].items():
        expected = (
            hashlib.sha256(b"").hexdigest()
            if name
            in {
                "fyralis/__init__.py",
                "fyralis/connectors/__init__.py",
                "fyralis/connectors/erp_synthetic/__init__.py",
            }
            else sha(ROOT / "src" / name)
        )
        require(expected == digest, "edge artifact source does not match candidate: " + name)
    return {"image_id": identity, "probe": probe}


def central_python_facts() -> dict[str, Any]:
    code = "import importlib.metadata,json,platform,sys; names=['pydantic','cryptography','psycopg','psycopg-binary','boto3','botocore','confluent-kafka']; print(json.dumps({'version':platform.python_version(),'machine':platform.machine(),'distributions':{name:importlib.metadata.version(name) for name in names}},sort_keys=True))"
    facts = json.loads(command([str(PYTHON), "-c", code]))
    require(
        facts["version"] == "3.12.13",
        "central qualification runtime differs from approved candidate",
    )
    return facts


def snapshot(output: Path, evidence: Path) -> dict[str, Any]:
    # Read the governing workflow before the read-only git metadata operations.
    (ROOT / "docs/engineering/git-workflow.md").read_bytes()
    return {
        "git_head": command(["git", "rev-parse", "HEAD"]).strip(),
        "git_branch": command(["git", "branch", "--show-current"]).strip(),
        "dirty_candidate": dirty_candidate(output),
        "files": hash_inventory(
            [path for path in monitored_files() if not path.resolve().is_relative_to(output)]
        ),
        "runtime_evidence": runtime_facts(evidence),
        "central_python": central_python_facts(),
        "edge": edge_facts(),
    }


@dataclass(frozen=True)
class Stage:
    name: str
    nodes: tuple[str, ...]
    profile: bool = False


STAGES = (
    Stage(
        "usable-leader-readiness",
        tuple(
            "tests/connectors/test_kafka_runtime.py::" + name
            for name in (
                "test_provisioner_creates_exact_manifest_and_rejects_fyralis_topic_drift",
                "test_provisioner_waits_for_actual_usable_offsets_despite_ready_metadata",
                "test_provisioner_permanent_leader_unavailable_stops_at_one_existing_deadline",
                "test_provisioner_authorization_and_unknown_offset_errors_do_not_retry",
                "test_provisioner_rejects_missing_partition_or_invalid_offset",
                "test_provisioner_inventory_and_creation_consume_same_admin_deadline",
                "test_provisioner_rechecks_only_partition_with_observed_leader_error",
                "test_native_tls_provisioner_all_partitions_usable_before_first_single_produce",
            )
        ),
    ),
    Stage("focused", FOCUSED),
    Stage(
        "delivery-identity-recovery",
        (
            "tests/connectors/test_erp_delivery_identity_recovery.py::test_native_delivery_identity_rejection_then_object_recovery_and_canonical_convergence",
        ),
    ),
    Stage(
        "offset-recovery",
        (
            "tests/e2e/test_erp_synthetic_backbone.py::test_cloud_complete_corpus_and_both_native_offset_restarts",
        ),
    ),
    Stage(
        "semantic-cloud",
        ("tests/e2e/test_erp_synthetic_equivalence.py::test_cloud_semantic_profile",),
        True,
    ),
    Stage(
        "semantic-edge",
        ("tests/e2e/test_erp_synthetic_equivalence.py::test_edge_semantic_profile",),
        True,
    ),
    Stage(
        "capacity-cloud",
        ("tests/e2e/test_erp_synthetic_capacity.py::test_cloud_approved_capacity_profile",),
        True,
    ),
    Stage(
        "capacity-edge",
        (
            "tests/e2e/test_erp_synthetic_capacity.py::test_edge_approved_capacity_outage_and_process_restart",
        ),
        True,
    ),
)


def read_junit(path: Path) -> list[dict[str, str]]:
    root = ET.parse(path).getroot()
    require(
        not any(int(suite.get("skipped", "0")) for suite in root.iter("testsuite")),
        "mandatory test skipped",
    )
    cases = []
    for case in root.iter("testcase"):
        require(case.find("skipped") is None, "mandatory test skipped")
        require(case.find("failure") is None and case.find("error") is None, "executed test failed")
        module = case.get("file") or case.get("classname", "").replace(".", "/") + ".py"
        cases.append(
            {"node": module + "::" + case.get("name", ""), "seconds": case.get("time", "0")}
        )
    require(bool(cases), "no executable test cases in stage receipt")
    return cases


def profile_operability(proof: dict[str, Any]) -> None:
    require(
        len(proof.get("traces", [])) == proof["raw_pages"],
        "native capture/outcome trace coverage missing",
    )
    require(
        proof.get("observed_raw_lag_before_drain") == proof["raw_pages"],
        "actual raw lag observation missing",
    )
    require(
        isinstance(proof.get("observed_normalized_pending_outputs"), int),
        "native normalized lag observation missing",
    )
    counters = proof.get("operational_counters", [])
    require(
        bool(counters)
        and all(set(row) == {"resource_kind", "lane", "event", "count"} for row in counters),
        "bounded operational counters missing",
    )
    require(
        all(
            row["resource_kind"] in {"parties", "products", "invoices", "inventory_movements"}
            and row["lane"] in {"live", "backfill"}
            and row["event"]
            in {
                "captured",
                "failure",
                "dlq",
                "redrive_resolved",
                "redrive_parked",
                "stale_rejected",
            }
            and type(row["count"]) is int
            and row["count"] > 0
            for row in counters
        ),
        "unbounded operational metric labels",
    )
    require(
        sum(row["count"] for row in counters if row["event"] == "captured") == proof["raw_pages"],
        "confirmed capture counters do not reconcile",
    )
    require(
        sum(row["count"] for row in counters if row["event"] == "dlq") == proof["dlqs"],
        "DLQ counters do not reconcile",
    )
    health = proof.get("resource_health", [])
    require(
        len(health) == (16 if proof["profile"] == "capacity" else 8),
        "native resource health coverage missing",
    )
    require(
        all(
            row["provider_attempts_for_cursor"] == 0
            and all(
                value is None or (isinstance(value, (int, float)) and value >= 0)
                for key, value in row.items()
                if key.endswith("_seconds")
            )
            for row in health
        ),
        "native resource health invalid",
    )
    reconciled = proof.get("reconciliation_observations", [])
    require(
        len(reconciled) == 2
        and all(
            row["condition"] == "healthy"
            and not any(
                row[key]
                for key in (
                    "missing_captures",
                    "unexpected_captures",
                    "changed_captures",
                    "snapshot_revision_delta",
                )
            )
            for row in reconciled
        ),
        "observed native reconciliation is not healthy",
    )
    require(
        isinstance(proof.get("reconciliation_drift"), dict)
        and not any(proof["reconciliation_drift"].values()),
        "observed reconciliation drift",
    )


def compare_profiles(cloud: dict[str, Any], edge: dict[str, Any], *, kind: str) -> None:
    expected_pages, expected_snapshots = (28, 18) if kind == "semantic" else (64, 512)
    for proof in (cloud, edge):
        require(
            proof["profile"] == kind
            and proof["raw_pages"] == proof["raw_objects"] == expected_pages,
            "profile raw counts differ",
        )
        require(
            proof["snapshot_revisions"] == expected_snapshots and proof["models_called"] == 0,
            "profile canonical/model boundary differs",
        )
        require(
            "canonical_material_rows" not in proof,
            "business rows cannot enter qualification receipts",
        )
        profile_operability(proof)
        affinity = proof["transport_affinity"]
        require(
            len(affinity["observed_raw_partitions"]) > 1
            and set(affinity["observed_raw_partitions"]) <= {0, 1, 2}
            and len(affinity["resource_lane_groups"]) == (8 if kind == "semantic" else 16)
            and sum(group["pages"] for group in affinity["resource_lane_groups"]) == expected_pages,
            "actual multi-partition resource/lane affinity missing",
        )
        require(
            all(
                publication["partition"] == trace["normalization"]["raw_partition"]
                for trace in proof["traces"]
                for publication in trace["normalization"]["publish_receipts"]
            ),
            "normalized/control/DLQ partition affinity differs from raw custody",
        )
    for key in (
        "manifest_sha256",
        "raw_input_digest",
        "canonical_material_digest",
        "snapshot_revisions",
        "normalized_outputs",
        "controls",
        "dlqs",
    ):
        require(cloud[key] == edge[key], "matched profile differs: " + key)
    if kind == "semantic":
        require(
            cloud["normalized_outputs"] == 24 and cloud["controls"] == cloud["dlqs"] == 2,
            "semantic expected outcomes missing",
        )
        for key in ("raw_coordinates", "full_lineage_wire"):
            require(
                cloud.get(key) == edge.get(key) and len(cloud.get(key, [])) == 28,
                "full retained coordinates/wire differ: " + key,
            )
        require(
            cloud["pins"]["publication_schedule"] == edge["pins"]["publication_schedule"],
            "semantic publication schedule differs",
        )
    else:
        for proof in (cloud, edge):
            health = proof["provider_health"]
            require(
                health["provider_reads"] == 64
                and health["max_active_global"] == 4
                and set(health["max_active_per_company"])
                == {"synthetic_company_a", "synthetic_company_b"}
                and set(health["max_active_per_company"].values()) == {2},
                "actual provider concurrency/read bounds not proved",
            )
            require(health["initial_concurrency_barrier"] == 4, "retained capacity barrier differs")
            require(
                proof["maximum_live_scheduling_seconds"] <= 2,
                "healthy live scheduling bound failed",
            )
            require(
                proof["maximum_active_pages"] == 4
                and proof["maximum_active_per_installation"] == 2,
                "actual execution caps not exercised",
            )
            require(len(proof["admission_events"]) == 64, "actual admission coverage missing")
            require(
                all(trace.get("lease_fencing_token", 0) >= 1 for trace in proof["traces"]),
                "native capture lease/fence joins missing",
            )
        require(
            cloud["maximum_active_pages"] == 4 and cloud["maximum_active_per_installation"] == 2,
            "cloud execution caps not exercised",
        )
        require(
            30 <= edge["actual_outage_seconds"] < 35
            and edge["post_outage_spool_drain_seconds"] <= 60
            and edge["edge_process_killed_and_restarted"] is True,
            "actual edge outage/restart/drain gate failed",
        )
        require(edge["accepted_before_outage"] == 4, "actual accepted spool batch missing")
        peaks = edge["aggregate_spool_peak_upper_bound"]
        require(
            peaks["items"] <= 16 and peaks["bytes"] <= 1048576,
            "whole-operation edge spool bound exceeded",
        )
        events = edge["edge_events"]
        require(
            bool(events)
            and all(
                event["spool"]["items"] <= 16 and event["spool"]["bytes"] <= 1048576
                for event in events
            ),
            "edge spool capacity exceeded",
        )
        require(
            max(event["spool"].get("oldest_item_age_seconds", 0) for event in events) >= 25,
            "edge spool age was not observed across outage",
        )


def route_inventory() -> dict[str, Any]:
    cloud = ROOT / "src/fyralis/connectors/erp_synthetic/acquisition.py"
    gateway = ROOT / "src/fyralis/connectors/erp_synthetic/gateway.py"
    completion = ROOT / "src/fyralis/connectors/erp/capture.py"
    sap_cloud = ROOT / "src/fyralis/connectors/sap_b1/acquisition.py"
    poll_role = ROOT / "src/fyralis/app/erp_synthetic_poll_role.py"

    def calls(path: Path) -> set[str]:
        return {
            node.func.id if isinstance(node.func, ast.Name) else node.func.attr
            for node in ast.walk(ast.parse(path.read_text()))
            if isinstance(node, ast.Call) and isinstance(node.func, (ast.Name, ast.Attribute))
        }

    require(
        "complete_erp_capture_v1" in calls(cloud)
        and "complete_erp_capture_v1" in calls(sap_cloud)
        and {"prepare_capture", "capture_raw_page_v3", "record_custody", "advance_cursor"}
        <= calls(completion),
        "cloud route no longer joins native custody",
    )
    require(
        "complete" in calls(gateway) and "capture_raw_page_v3" not in calls(gateway),
        "edge has a second custody completion route",
    )
    require(
        "compose_ingestion_role_process" in calls(poll_role)
        and "POLL_BACKFILL" in poll_role.read_text(),
        "qualification no longer dispatches through poll/backfill role",
    )
    forbidden = (
        "psycopg",
        "boto3",
        "confluent_kafka",
        "fyralis.connectors.runtime",
        "fyralis.evidence",
        "fyralis.ingestion",
        "fyralis.providers",
    )
    for name in ("edge", "spool", "assignment", "synthetic", "types"):
        path = cloud.parent / (name + ".py")
        tree = ast.parse(path.read_text())
        imports = [
            alias.name
            for node in ast.walk(tree)
            if isinstance(node, ast.Import)
            for alias in node.names
        ] + [node.module or "" for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)]
        require(
            not any(
                module == prefix or module.startswith(prefix + ".")
                for module in imports
                for prefix in forbidden
            ),
            "edge selected module imports central client/writer",
        )
    result = subprocess.run(
        [
            "rg",
            "-l",
            "erp_synthetic|ErpCloudExecutorV1|ErpGatewayMount|ErpEdgeAgent|ErpAssignmentV1",
            "src",
            "scripts",
            "deploy",
            "tests",
            "docs/architecture",
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    require(result.returncode in (0, 1), "global route inventory failed")
    return {
        "single_completion_owner": "ErpCloudExecutorV1 and SapB1CloudExecutorV1 -> complete_erp_capture_v1 -> same native ledger -> capture_raw_page_v3",
        "canonical_owner": "existing EvidenceCoordinatorWorker/ingestion coordinator",
        "reference_paths": sorted(result.stdout.splitlines()),
        "temporary_bridges": [],
        "poll_role": "existing RuntimeRole.POLL_BACKFILL/PollingRoleRuntime qualification composition",
        "production_environment_registration": "unchanged; deployment qualification remains open",
        "historical_migrations_and_receipts": "preserved",
        "forbidden_edge_import_gate": True,
    }


def run_logged(args: list[str], logfile: Path, env: dict[str, str]) -> int:
    result = subprocess.run(args, cwd=ROOT, env=env, capture_output=True, text=True)
    logfile.write_text(safe_text(result.stdout + "\n" + result.stderr))
    return result.returncode


def run_stage(stage: Stage, output: Path, env: dict[str, str]) -> dict[str, Any]:
    directory = output / stage.name
    directory.mkdir()
    child_env = env.copy()
    receipts = {
        "FYRALIS_ERP_PROFILE_PROOF_RECEIPT": "profile.json",
        "FYRALIS_ERP_NATIVE_OBSERVATION_RECEIPT": "native-offset-observation.json",
        "FYRALIS_ERP_DELIVERY_IDENTITY_PROOF_RECEIPT": "delivery-identity-recovery.json",
        "FYRALIS_ERP_KAFKA_LEADER_PROOF_RECEIPT": "usable-leaders.json",
        "FYRALIS_ERP_PROOF_RECEIPT": "raw-application.json",
        "FYRALIS_ERP_PHASE2_PROOF_RECEIPT": "offset-application.json",
        "FYRALIS_ERP_EDGE_PROOF_RECEIPT": "edge-application.json",
        "FYRALIS_ERP_PRIVATE_PROOF_RECEIPT": "private-application.json",
        "FYRALIS_ERP_PARTIAL_ATTRIBUTION_PROOF_RECEIPT": "partial-attribution.json",
        "FYRALIS_ERP_POSITION_BASELINE_RECEIPT": "position-baseline.json",
        "FYRALIS_ERP_POSITION_COMBINED_RECEIPT": "position-combined.json",
    }
    child_env.update({key: str(directory / value) for key, value in receipts.items()})
    junit = directory / "tests.xml"
    infra = directory / "infrastructure.json"
    args = [
        str(PYTHON),
        str(RUNNER),
        "--receipt",
        str(infra),
        "--",
        str(PYTHON),
        "-m",
        "pytest",
        "-q",
        "-o",
        "addopts=",
        "--tb=short",
        "--show-capture=no",
        "--junitxml=" + str(junit),
        *stage.nodes,
    ]
    started = time.monotonic()
    status = run_logged(args, directory / "execution.log", child_env)
    if junit.exists():
        junit.write_text(safe_text(junit.read_text()))
    if status != 0:
        record = {
            "stage": stage.name,
            "status": "failed",
            "seconds": time.monotonic() - started,
            "selected_nodes": list(stage.nodes),
            "executed_cases": [],
            "junit": str(junit.relative_to(output)),
            "infrastructure": str(infra.relative_to(output)),
            "application_receipts": [
                str(path.relative_to(output)) for path in sorted(directory.glob("*.json"))
            ],
        }
        json_write(directory / "stage.json", record)
        raise StageFailure("stage failed: " + stage.name, record)
    try:
        cases = read_junit(junit)
    except QualificationFailure as error:
        record = {
            "stage": stage.name,
            "status": "failed",
            "seconds": time.monotonic() - started,
            "selected_nodes": list(stage.nodes),
            "executed_cases": [],
            "junit": str(junit.relative_to(output)),
            "reason": str(error),
        }
        json_write(directory / "stage.json", record)
        raise StageFailure(str(error), record) from None
    infrastructure = json.loads(infra.read_bytes())
    require(
        infrastructure.get("child_exit_code") == 0
        and infrastructure.get("owned_resources_retired") is True,
        "owned stage resources were not retired",
    )
    require(
        infrastructure.get("edge_client_certificates_rejected_by_kafka") == ["a", "b"],
        "edge identities authenticate to broker or denial proof missing",
    )
    require(
        infrastructure.get("postgres_transport") == "native-TLS-verify-full"
        and infrastructure.get("s3_encryption") == "aws:kms",
        "native encrypted backend proof missing",
    )
    if stage.name == "focused":
        baseline = json.loads((directory / "position-baseline.json").read_bytes())
        combined = json.loads((directory / "position-combined.json").read_bytes())
        attribution = json.loads((directory / "partial-attribution.json").read_bytes())
        require(
            baseline["status"] == combined["status"] == attribution["status"] == "passed"
            and baseline["old_pair"] == {"connections": 2, "selects": 4}
            and baseline["existing_assert_lease"] == {"connections": 1, "selects": 2}
            and {position["lane"] for position in combined["positions"]} == {"live", "backfill"}
            and all(
                position["old_pair"] == {"connections": 2, "selects": 4}
                and position["combined"] == {"connections": 1, "selects": 2}
                for position in combined["positions"]
            )
            and attribution["native_complete_captures"] == 16,
            "native position/transport work-count receipts missing or invalid",
        )
    if stage.profile:
        require((directory / "profile.json").is_file(), "profile application receipt missing")
    return {
        "stage": stage.name,
        "status": "pass",
        "seconds": time.monotonic() - started,
        "executed_cases": cases,
        "junit": str(junit.relative_to(output)),
        "infrastructure": str(infra.relative_to(output)),
        "application_receipts": [
            str(path.relative_to(output))
            for path in sorted(directory.glob("*.json"))
            if path != infra
        ],
    }


def criteria(
    stage_results: list[dict[str, Any]], comparisons: bool, routes: bool
) -> dict[str, Any]:
    witnesses = {
        row["stage"]: [case["node"] for case in row["executed_cases"]]
        for row in stage_results
        if row["status"] == "pass"
    }
    declarations = {
        "C01": (
            "focused",
            ("test_installation_isolation", "test_company_b_certificate_cannot_read_company_a"),
        ),
        "C02": (
            "focused",
            (
                "test_generation_fence_before_io_and_custody",
                "test_gateway_process_kill_releases_permit_and_restart_fences_old_assignment",
            ),
        ),
        "C03": (
            "focused",
            ("test_bounds_and_typed_failures", "test_completion_revalidates_exact_untrusted_bytes"),
        ),
        "C04": ("focused", ("test_real_v3_exact_custody",)),
        "C05": ("focused", ("test_acquisition_crash_recovery", "test_real_v3_exact_custody")),
        "C06": (
            "focused",
            (
                "test_mtls_edge_native_encrypted_custody",
                "test_concurrent_duplicate_uploads_share_one_durable_receipt",
            ),
        ),
        "C07": (
            "focused",
            (
                "test_complete_semantic_corpus_is_strict_deterministic_and_credential_free",
                "test_fresh_process_replay_without_provider_credentials_is_byte_identical",
            ),
        ),
        "C08": ("semantic-cloud", ("test_cloud_semantic_profile",)),
        "C09": (
            "focused",
            ("test_erp_native_roles_complete_without_acquisition_canonical_write_authority",),
        ),
        "C10": ("offset-recovery", ("test_cloud_complete_corpus_and_both_native_offset_restarts",)),
        "C11": ("semantic-cloud", ("test_cloud_semantic_profile",)),
        "C12": ("semantic-edge", ("test_edge_semantic_profile",)),
        "C13": ("capacity-edge", ("test_edge_approved_capacity_outage_and_process_restart",)),
        "C14": ("capacity-cloud", ("test_cloud_approved_capacity_profile",)),
        "C15": (
            "focused",
            (
                "test_transient_budget_survives_restart_exhausts_and_explicit_correction_completes",
                "test_remote_failure_feedback_explicit_correction_native_completion",
            ),
        ),
        "C16": (
            "focused",
            (
                "test_actual_release_reloads_authority_after_canonical_custody",
                "test_resource_withdrawal_fences_only_affected_read_and_atomic_batch_ack",
            ),
        ),
        "C17": (
            "focused",
            (
                "test_built_edge_clears_poisoned_central_environment_and_dependencies",
                "test_malformed_error_traceback_is_content_free",
            ),
        ),
        "C18": (
            "focused",
            (
                "test_native_health_fault_stale_correction_and_reconciliation",
                "test_confirmed_trace_dlq_redrive_and_privacy",
            ),
        ),
        "C19": ("capacity-edge", ("test_edge_approved_capacity_outage_and_process_restart",)),
    }
    results = {}
    for key, (stage, names) in declarations.items():
        actual = [
            node
            for node in witnesses.get(stage, [])
            if any(node.split("::")[-1].split("[")[0] == name for name in names)
        ]
        present = all(
            any(node.split("::")[-1].split("[")[0] == name for node in actual) for name in names
        )
        if key in {"C08", "C11", "C12", "C13", "C14", "C18", "C19"}:
            present = present and comparisons
        results["ERP-" + key] = {
            "status": "pass" if present else "open",
            "stage": stage,
            "executed_witnesses": actual,
            "additional_gate": "matched full native profile/operability comparison"
            if key in {"C08", "C11", "C12", "C13", "C14", "C18", "C19"}
            else None,
        }
    poll_witnesses = [
        node
        for node in witnesses.get("focused", [])
        if node.split("::")[-1]
        == "test_retained_workload_dispatches_once_through_existing_poll_backfill_role"
    ]
    leader_witnesses = witnesses.get("usable-leader-readiness", [])
    leader_ready = any(
        node.split("::")[-1]
        == "test_native_tls_provisioner_all_partitions_usable_before_first_single_produce"
        for node in leader_witnesses
    )
    results["ERP-C14"]["status"] = (
        "pass" if leader_ready and results["ERP-C14"]["status"] == "pass" else "open"
    )
    results["ERP-C14"]["native_usable_leader_witnesses"] = leader_witnesses
    position_names = {
        "test_native_lease_position_old_api_work_baseline",
        "test_native_combined_lease_position_exact_results_and_select_bound",
        "test_combined_position_rejects_fresh_authority_change_and_explicit_correction",
        "test_gateway_issue_and_public_complete_use_single_position_owner",
    }
    position_witnesses = [
        node
        for node in witnesses.get("focused", [])
        if node.split("::")[-1].split("[")[0] in position_names
    ]
    position_ready = position_names <= {
        node.split("::")[-1].split("[")[0] for node in position_witnesses
    }
    if not position_ready:
        results["ERP-C14"]["status"] = "open"
    results["ERP-C14"]["native_fenced_position_witnesses"] = position_witnesses
    incident_witnesses = witnesses.get("delivery-identity-recovery", [])
    identity_recovery = any(
        node.split("::")[-1]
        == "test_native_delivery_identity_rejection_then_object_recovery_and_canonical_convergence"
        for node in incident_witnesses
    )
    results["ERP-C06"]["status"] = (
        "pass" if identity_recovery and results["ERP-C06"]["status"] == "pass" else "open"
    )
    results["ERP-C06"]["identity_incident_witnesses"] = incident_witnesses
    results["ERP-C06"]["original_intermittent_metadata_mismatch_root_cause"] = (
        "unisolated; containment/correction proven, no reduced-incidence claim"
    )
    results["ERP-C20"] = {
        "status": "pass" if routes and comparisons and poll_witnesses else "open",
        "executed_witnesses": [
            *poll_witnesses,
            "route-inventory.json",
            "static/contracts.log",
            "static/consolidation.log",
        ],
        "scope": "current qualification poll/backfill/native canonical route; production environment registrations unchanged and deployment remains open",
    }

    return results


def static_checks(output: Path, env: dict[str, str], frozen: dict[str, Any]) -> None:
    directory = output / "static"
    directory.mkdir()
    paths = {
        row["path"]
        for row in frozen["dirty_candidate"]
        if row["path"].endswith(".py")
        and row["path"].startswith(("src/", "tests/", "scripts/", "deploy/local/erp-core/"))
    }
    paths.update(
        str(path.relative_to(ROOT))
        for path in (ROOT / "src/fyralis/connectors/erp_synthetic").glob("*.py")
    )
    paths.update(node.split("::")[0] for node in FOCUSED)
    paths.add("scripts/qualify_erp_core.py")
    ordered = sorted(paths)
    checks = [
        ("ruff", [str(PYTHON), "-m", "ruff", "check", *ordered]),
        ("format", [str(PYTHON), "-m", "ruff", "format", "--check", *ordered]),
        (
            "mypy",
            [
                str(PYTHON),
                "-m",
                "mypy",
                *[name for name in ordered if name.startswith("src/")],
                "--follow-imports=silent",
            ],
        ),
        ("contracts", [str(PYTHON), "scripts/check_contract_snapshot.py"]),
        ("consolidation", ["make", "consolidation-check"]),
    ]
    json_write(
        directory / "scope.json",
        {
            "python_files": ordered,
            "consolidation_applicability": "shared canonical/native owners changed; existing static preservation gate required; no branch consolidation or live/scale claim",
        },
    )
    for name, args in checks:
        require(
            run_logged(args, directory / (name + ".log"), env) == 0, "static gate failed: " + name
        )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output-dir", type=Path, help="new directory; existing directories are refused"
    )
    parser.add_argument(
        "--runtime-evidence",
        type=Path,
        default=RUNTIME_EVIDENCE,
        help="approved normalized metadata record referencing the three actual rollout files",
    )
    parser.add_argument(
        "--collect-only",
        action="store_true",
        help="validate all declared test targets without fixtures, native services or qualification",
    )
    args = parser.parse_args()
    nodes = [node for stage in STAGES for node in stage.nodes]
    if args.collect_only:
        return subprocess.run(
            [str(PYTHON), "-m", "pytest", "--collect-only", "-q", "-o", "addopts=", *nodes],
            cwd=ROOT,
            env={**os.environ, "PYTHONPATH": "src:."},
        ).returncode
    if args.output_dir is None:
        parser.error("--output-dir is required")
    output = args.output_dir.resolve()
    require(not output.exists(), "refusing to overwrite an existing qualification directory")
    output.mkdir(parents=True)
    result = {
        "schema_version": "erp-core-qualification-v1",
        "claim": "open",
        "started_at": datetime.now(UTC).isoformat(),
        "stages": [],
        "models_called": 0,
        "deployment_qualified": False,
        "live_provider_qualified": False,
        "production_qualified": False,
    }
    json_write(output / "qualification.json", result)
    env = {**os.environ, "PYTHONPATH": "src:."}
    frozen = None
    try:
        frozen = snapshot(output, args.runtime_evidence)
        json_write(output / "candidate-pins.json", frozen)
        for node in nodes:
            require((ROOT / node.split("::")[0]).is_file(), "declared test target absent: " + node)
        static_checks(output, env, frozen)
        assert_pins_equal(frozen, snapshot(output, args.runtime_evidence))
        for stage in STAGES:
            print(json.dumps({"stage": stage.name, "state": "started"}), flush=True)
            assert_pins_equal(frozen, snapshot(output, args.runtime_evidence))
            result["stages"].append(run_stage(stage, output, env))
            assert_pins_equal(frozen, snapshot(output, args.runtime_evidence))
            json_write(output / "qualification.json", result)
            print(json.dumps({"stage": stage.name, "state": "passed"}), flush=True)
        semantic_cloud = json.loads((output / "semantic-cloud/profile.json").read_bytes())
        semantic_edge = json.loads((output / "semantic-edge/profile.json").read_bytes())
        capacity_cloud = json.loads((output / "capacity-cloud/profile.json").read_bytes())
        capacity_edge = json.loads((output / "capacity-edge/profile.json").read_bytes())
        compare_profiles(semantic_cloud, semantic_edge, kind="semantic")
        compare_profiles(capacity_cloud, capacity_edge, kind="capacity")
        for proof in (semantic_edge["private_topology"], capacity_edge["topology"]):
            require(
                proof["edge_image"] == frozen["edge"]["image_id"],
                "executed edge image differs from frozen artifact",
            )
        json_write(output / "route-inventory.json", route_inventory())
        assert_pins_equal(frozen, snapshot(output, args.runtime_evidence))
        result["criteria"] = criteria(result["stages"], True, True)
        require(
            all(row["status"] == "pass" for row in result["criteria"].values()),
            "one or more mandatory criteria remain open",
        )
        result["claim"] = "provider-free ERP-core qualified"
        result["matched_profiles"] = {
            "semantic_full_raw_coordinates_and_normalized_wire": "equal",
            "semantic_canonical_material": "equal",
            "capacity_raw_and_canonical_material": "equal",
            "capacity_profile": "erp-core-capacity-v1",
        }
        result["finished_at"] = datetime.now(UTC).isoformat()
        json_write(output / "qualification.json", result)
        print(
            json.dumps({"claim": result["claim"], "receipt": str(output / "qualification.json")}),
            flush=True,
        )
        return 0
    except (QualificationFailure, OSError, ValueError, KeyError, ET.ParseError) as error:
        if isinstance(error, StageFailure):
            result["stages"].append(error.record)
        result["criteria"] = criteria(result["stages"], False, False)
        result["failure"] = safe_text(str(error))
        result["finished_at"] = datetime.now(UTC).isoformat()
        json_write(output / "qualification.json", result)
        print(
            json.dumps(
                {
                    "claim": "open",
                    "reason": safe_text(str(error)),
                    "receipt": str(output / "qualification.json"),
                }
            ),
            file=sys.stderr,
            flush=True,
        )
        return 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except QualificationFailure as error:
        print(str(error), file=sys.stderr)
        raise SystemExit(2) from None
