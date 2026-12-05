from __future__ import annotations

import json
import os
from pathlib import Path

import pytest
from test_erp_acquisition_postgres import setup as setup

from tests.support.erp_private_topology import PrivateErpTopology


def test_private_provider_requires_built_edge_and_native_custody(
    setup, postgres_database_url, tmp_path
):
    executor, resource, _, _ = setup
    if not os.environ.get("FYRALIS_ERP_DOCKER_GATEWAY_NETWORK"):
        pytest.skip("owned internal native ERP topology required; not qualification")
    specs = [
        {
            "installation": executor.installation.model_dump(mode="json"),
            "company_id": executor.company_id,
            "resource_kind": executor.resource_kind,
            "resource_id": executor.resource_kind,
        }
    ]
    with PrivateErpTopology(
        tmp_path / "topology", postgres_database_url, "semantic", specs
    ) as topology:
        name = topology.create_worker("synthetic_company_a", ["parties"], 1, 1)
        topology.start_workers([name])
        acknowledgements = topology.wait_workers([name])
        assert len(acknowledgements) == 1 and acknowledgements[0]["raw_length"] == 445
        assert executor.state.cursor(executor.installation, resource).cursor_version == 1
        assert topology.wait_provider_reads(1)["provider_reads"] == 1
        stage_events = topology.events(name)
        ordered_stages = [event["event"] for event in stage_events]
        assert (
            ordered_stages.index("authorized")
            < ordered_stages.index("provider_admitted")
            < ordered_stages.index("spooled")
        )
        assert not list((topology.workers[name]["directory"] / "spool").glob("*.spool"))
        receipt = {
            **topology.receipt(),
            "acknowledgements": acknowledgements,
            "cursor_version": 1,
            "spool_items_after_ack": 0,
        }
        path = os.environ.get("FYRALIS_ERP_PRIVATE_PROOF_RECEIPT")
        if path:
            Path(path).write_text(json.dumps(receipt, sort_keys=True, indent=2) + "\n")


def test_native_partial_edge_outage_attributes_completion_commit_and_ack(
    connection_factory, postgres_database_url, tmp_path
):
    """Sixteen pages isolate recovery ownership; this is not the live2s acceptance gate."""
    import hashlib
    import time
    from datetime import UTC, datetime

    from fyralis.connectors.erp_synthetic import SyntheticCorpus
    from tests.support.erp_synthetic import ROOT, register

    if not os.environ.get("FYRALIS_ERP_DOCKER_GATEWAY_NETWORK"):
        pytest.skip("owned internal native ERP topology required; not qualification")
    installations = register(connection_factory, profile="capacity", now=datetime.now(UTC))
    resources = [
        f"{kind}:{lane}"
        for kind in ("parties", "products", "invoices", "inventory_movements")
        for lane in ("live", "backfill")
    ]
    specs = [
        {
            "installation": current.model_dump(mode="json"),
            "company_id": str(current.tenant_id),
            "resource_kind": resource.split(":")[0],
            "resource_id": resource,
        }
        for current in installations
        for resource in resources
    ]
    topology = PrivateErpTopology(
        tmp_path / "partial-attribution",
        postgres_database_url,
        "capacity",
        specs,
        initial_concurrency=4,
        hold_completions=True,
        observe_completions=True,
    )
    proof = {
        "schema_version": "erp-native-partial-edge-recovery-attribution-v1",
        "status": "open",
        "claim": "attribution-only-live2s-remains-open",
        "source_pins": {
            name: hashlib.sha256(Path(name).read_bytes()).hexdigest()
            for name in (
                "tests/support/erp_private_gateway_process.py",
                "tests/support/erp_private_topology.py",
                "tests/connectors/test_erp_private_network.py",
                "src/fyralis/connectors/erp_synthetic/edge.py",
                "src/fyralis/connectors/erp_synthetic/gateway.py",
                "src/fyralis/connectors/erp_synthetic/acquisition.py",
                "deploy/local/erp-core/edge/entrypoint.py",
            )
        },
    }
    names = []
    try:
        with topology:
            names = [
                topology.create_worker(str(current.tenant_id), resources, 2, 8)
                for current in installations
            ]
            topology.start_workers(names)
            deadline = time.monotonic() + 15
            while time.monotonic() < deadline:
                if all(
                    sum(event["event"] == "spooled" for event in topology.events(name)) >= 2
                    for name in names
                ):
                    break
                time.sleep(0.05)
            else:
                raise AssertionError("four initial accepted pages did not reach encrypted spool")
            assert topology.wait_provider_reads(4)["provider_reads"] == 4
            corpus = SyntheticCorpus(ROOT / "capacity.manifest.json")
            initial_bindings = {}
            for index, name in enumerate(names):
                company = topology.workers[name]["company_id"]
                for resource in {
                    event["resource_id"]
                    for event in topology.events(name)
                    if event["event"] == "spooled"
                }:
                    kind, lane = resource.split(":")
                    entry = corpus.entry(
                        company, kind, lane, corpus.initial_cursor(company, kind, lane)
                    )
                    initial_bindings[entry["capture_id"]] = {
                        "company": company,
                        "resource_id": resource,
                        "maximum_completion_entries": 2 if index == 0 else 1,
                    }
            assert len(initial_bindings) == 4
            proof["initial_capture_bindings"] = initial_bindings
            topology.kill_worker(names[0])
            topology.restart_worker(names[0])
            proof["outage_control_started_monotonic"] = time.monotonic()
            proof["actual_outage_seconds"] = topology.pause_gateway(30)
            proof["gateway_restored_monotonic"] = time.monotonic()
            topology.release_completions()
            acknowledgements = topology.wait_workers(names, timeout=60)
            proof["drain_completed_monotonic"] = time.monotonic()
            health = topology.wait_provider_reads(16)
            assert len(acknowledgements) == health["provider_reads"] == 16
            assert health["max_active_global"] == 4
            assert set(health["max_active_per_company"].values()) == {2}
            with connection_factory() as connection:
                complete_count = connection.execute(
                    "SELECT count(*) FROM connector_runtime.raw_capture_attempts WHERE status='complete'"
                ).fetchone()[0]
            assert complete_count == 16
            observations = [
                json.loads(line)
                for line in (topology.central_dir / "completion-events.jsonl")
                .read_text()
                .splitlines()
            ]
            assert 0 < len(observations) <= 2048
            assert all(
                set(event)
                <= {
                    "event",
                    "monotonic",
                    "thread_id",
                    "capture_id",
                    "resource_id",
                    "installation_scope_digest",
                }
                for event in observations
            )
            stages = {event["event"] for event in observations}
            assert {
                "completion_entry",
                "prepared",
                "custody_confirmed",
                "receipt_persisted",
                "advance_cursor_return_after_commit",
                "release_lease_return",
                "completion_return",
            } <= stages
            captures = {acknowledgement["capture_id"] for acknowledgement in acknowledgements}
            commits = [
                event
                for event in observations
                if event["event"] == "advance_cursor_return_after_commit"
            ]
            assert {event["capture_id"] for event in commits} == captures
            assert len(commits) == len(captures) == 16
            initial_transport = []
            for capture_id, binding in initial_bindings.items():
                completion_events = [
                    event for event in observations if event.get("capture_id") == capture_id
                ]
                entries = sum(event["event"] == "completion_entry" for event in completion_events)
                returned = min(
                    event["monotonic"]
                    for event in completion_events
                    if event["event"] == "completion_return"
                )
                name = next(
                    name
                    for name in names
                    if topology.workers[name]["company_id"] == binding["company"]
                )
                acknowledged = min(
                    event["monotonic"]
                    for event in topology.events(name)
                    if event["event"] == "acknowledged"
                    and event["resource_id"] == binding["resource_id"]
                )
                initial_transport.append(
                    {
                        "capture_id": capture_id,
                        **binding,
                        "completion_entries": entries,
                        "central_completion_return_monotonic": returned,
                        "edge_ack_monotonic": acknowledged,
                        "native_return_to_edge_ack_seconds": acknowledged - returned,
                    }
                )
            proof["initial_completion_transport"] = initial_transport
            assert all(
                1 <= row["completion_entries"] <= row["maximum_completion_entries"]
                for row in initial_transport
            )
            assert all(row["native_return_to_edge_ack_seconds"] >= 0 for row in initial_transport)
            assert all(
                not list((topology.workers[name]["directory"] / "spool").glob("*.spool"))
                for name in names
            )
            image = {topology.workers[name]["image"] for name in names}
            assert image == {topology.selected_image_id}
            proof.update(
                status="passed",
                topology=topology.receipt(),
                provider_health=health,
                acknowledgements=acknowledgements,
                native_complete_captures=complete_count,
                edge_process_killed_and_restarted=True,
                selected_image_id=topology.selected_image_id,
            )
    finally:
        proof["edge_events"] = {
            topology.workers[name]["company_id"]: topology.events(name)
            for name in names
            if name in topology.workers
        }
        observation_path = getattr(topology, "central_dir", tmp_path) / "completion-events.jsonl"
        if observation_path.exists():
            proof["central_events"] = [
                json.loads(line) for line in observation_path.read_text().splitlines() if line
            ]
        path = os.environ.get("FYRALIS_ERP_PARTIAL_ATTRIBUTION_PROOF_RECEIPT")
        if path:
            Path(path).write_text(json.dumps(proof, sort_keys=True, indent=2) + "\n")
