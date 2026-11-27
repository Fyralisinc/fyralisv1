"""Prevent repeated migration handoff failures before native topology creation."""

from pathlib import Path

import pytest

from scripts.qualify_sap_b1 import preflight


def test_sap_preflight_checks_current_inventory_and_hash_lock():
    assert len(preflight()["migration_set_digest"]) == 64


def test_sap_preflight_rejects_unlisted_migration_before_infrastructure(tmp_path):
    (tmp_path / "migrations").mkdir()
    (tmp_path / "migrations/manifest.json").write_text(
        '{"components":[{"name":"one","migrations":["one/001.sql"]}]}'
    )
    (tmp_path / "migrations/one").mkdir()
    (tmp_path / "migrations/one/001.sql").write_text("SELECT 1;")
    (tmp_path / "migrations/one/002.sql").write_text("SELECT 2;")
    with pytest.raises(ValueError, match="inventory mismatch"):
        preflight(Path(tmp_path))


def test_native_setup_resource_has_explicit_live_lane():
    from fyralis.connectors.runtime import AcquisitionLaneV1, AcquisitionResourceV1

    resource = AcquisitionResourceV1(
        tenant_id="sap_fixture_tenant",
        source_instance_id="sap_b1:FIXTURE_ALPHA",
        connector_installation_id="sap-fixture",
        installation_generation=1,
        resource_id="Items",
        lane=AcquisitionLaneV1.LIVE,
    )
    assert resource.lane == AcquisitionLaneV1.LIVE


@pytest.fixture(params=["v1", "v2", "v3", "v4"])
def runtime_evidence(tmp_path, request):
    import json

    from scripts.qualify_sap_b1 import EXPECTED_TEAMS

    schema = "sap-b1-agent-runtime-evidence-" + request.param
    rows = []
    for index, (agent, effort) in enumerate(EXPECTED_TEAMS[schema].items()):
        rollout = tmp_path / f"session-{index}.jsonl"
        session_id = f"session-{index}"
        events = [
            {
                "type": "session_meta",
                "payload": {
                    "id": session_id,
                    "source": {"subagent": {"thread_spawn": {"agent_path": agent}}},
                },
            },
            {"type": "turn_context", "payload": {"model": "gpt-6.1-sol", "effort": effort}},
        ]
        rollout.write_text("".join(json.dumps(event) + "\n" for event in events))
        rows.append(
            dict(
                session_id=session_id,
                agent_path=agent,
                model="gpt-6.1-sol",
                effort=effort,
                rollout_path=str(rollout),
            )
        )
    manifest = tmp_path / "evidence.json"
    manifest.write_text(json.dumps(dict(schema_version=schema, sessions=rows)))
    return manifest


def test_sap_runtime_binds_actual_session_path_model_and_effort(runtime_evidence):
    import json

    from scripts.qualify_sap_b1 import runtime_facts

    declared = json.loads(runtime_evidence.read_text())["sessions"]
    assert runtime_facts(runtime_evidence) == sorted(declared, key=lambda row: row["agent_path"])
    rollout = Path(declared[0]["rollout_path"])
    with rollout.open("a") as stream:
        stream.write('{"type":"turn_context",')
    assert runtime_facts(runtime_evidence) == sorted(declared, key=lambda row: row["agent_path"])


@pytest.mark.parametrize(
    "tamper",
    [
        "missing",
        "duplicate_agent",
        "duplicate_session",
        "duplicate_rollout",
        "declared_id",
        "declared_model",
        "declared_effort",
        "declared_agent",
        "actual_id",
        "actual_agent",
        "conflicting_agent",
        "later_model",
        "later_effort",
        "missing_context",
        "missing_metadata",
        "duplicate_metadata",
        "schema",
    ],
)
def test_sap_runtime_rejects_tampered_or_incomplete_evidence(runtime_evidence, tamper):
    import json

    from scripts.qualify_sap_b1 import runtime_facts

    manifest = json.loads(runtime_evidence.read_text())
    rows = manifest["sessions"]
    rollout = Path(rows[0]["rollout_path"])
    events = [json.loads(line) for line in rollout.read_text().splitlines()]
    if tamper == "missing":
        rows.pop()
    elif tamper == "duplicate_agent":
        rows[1]["agent_path"] = rows[0]["agent_path"]
    elif tamper == "duplicate_session":
        rows[1]["session_id"] = rows[0]["session_id"]
    elif tamper == "duplicate_rollout":
        rows[1]["rollout_path"] = rows[0]["rollout_path"]
    elif tamper.startswith("declared_"):
        field = {"id": "session_id", "agent": "agent_path"}.get(tamper[9:], tamper[9:])
        rows[0][field] = "tampered"
    elif tamper == "actual_id":
        events[0]["payload"]["id"] = "tampered"
    elif tamper == "actual_agent":
        events[0]["payload"]["source"]["subagent"]["thread_spawn"]["agent_path"] = "tampered"
    elif tamper == "conflicting_agent":
        events[0]["payload"]["agent_path"] = rows[0]["agent_path"]
        events[0]["payload"]["source"]["subagent"]["thread_spawn"]["agent_path"] = "tampered"
    elif tamper.startswith("later_"):
        later = dict(events[1]["payload"])
        later[tamper[6:]] = "tampered"
        events.append(dict(type="turn_context", payload=later))
    elif tamper == "missing_context":
        events.pop()
    elif tamper == "missing_metadata":
        events.pop(0)
    elif tamper == "duplicate_metadata":
        events.append(events[0])
    elif tamper == "schema":
        manifest["schema_version"] = "unknown"
    runtime_evidence.write_text(json.dumps(manifest))
    rollout.write_text("".join(json.dumps(event) + "\n" for event in events))
    with pytest.raises(ValueError, match="SAP agent runtime"):
        runtime_facts(runtime_evidence)


def test_sap_qualification_pins_contract_and_retained_demo_paths():
    from scripts.qualify_sap_b1 import source_pins

    pins = source_pins()
    assert {
        "docs/plans/sap-b1-erp-plugin-20261126.md",
        "docs/runbooks/sap-b1-simulator-plugin.md",
        "deploy/local/erp-core/sap_b1_demo.py",
        "tests/deployment/test_sap_b1_demo.py",
    } <= pins.keys()
