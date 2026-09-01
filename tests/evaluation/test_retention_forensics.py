import json
import os
import subprocess
import sys
from pathlib import Path

from fyralis.semantic_loop.payload import digest
from scripts.run_delta_first_persistence_diagnostic import _source_request
from scripts.run_retention_forensics import (
    FORENSIC_VERSION,
    FROZEN_EXPECTATIONS,
    INSTRUCTION_ABLATIONS,
    LIVE_CALL_LIMIT,
    SOURCE_SNAPSHOT_INSTANTS,
)


def test_retention_forensic_expectations_are_frozen_before_ablation() -> None:
    assert FORENSIC_VERSION == "retention-forensics-v1"
    assert digest(FROZEN_EXPECTATIONS) == (
        "175109147e6e805596a5b3e0ecd9531f2227fd72b3f817a791c60a2d478fa271"
    )
    assert [item["meaning"] for item in FROZEN_EXPECTATIONS] == [
        "dormant_cp9_aster",
        "latent_lt7_incident",
        "preactivation_lumen",
        "completed_wednesday_launch",
        "withdrawn_friday_commitment",
        "active_cp9_identity",
        "perspective_attribution",
    ]


def test_retention_instruction_ablations_match_the_frozen_v20_source_prompt() -> None:
    prompt = _source_request("perfect-retrieval-reference-1").instructions

    assert len(INSTRUCTION_ABLATIONS) == 5
    for sentence in INSTRUCTION_ABLATIONS.values():
        assert prompt.count(sentence) == 1


def test_retention_forensic_source_environment_and_cap_are_frozen() -> None:
    assert SOURCE_SNAPSHOT_INSTANTS == {
        "perfect-retrieval-reference-1": "2026-08-19T09:18:47.036909+05:45",
        "perfect-retrieval-reference-2": "2026-08-19T09:20:07.982863+05:45",
        "perfect-retrieval-reference-reconcile-21": "2026-08-19T09:21:35.381392+05:45",
        "perfect-retrieval-reference-reconcile-26": "2026-08-19T09:22:11.415111+05:45",
        "perfect-retrieval-reference-3": "2026-08-19T09:22:58.137353+05:45",
        "perfect-retrieval-reference-4": "2026-08-19T09:23:51.354141+05:45",
        "perfect-retrieval-reference-5": "2026-08-19T09:25:16.918987+05:45",
    }
    assert LIVE_CALL_LIMIT == 17


def test_semantic_capabilities_serialize_stably_across_fresh_processes() -> None:
    root = Path(__file__).parents[2]
    program = """
import json
from fyralis.semantic_loop import RunCapability, SemanticRunRequest, SemanticTurnRequest

capabilities = frozenset({RunCapability.SEARCH, RunCapability.MEMORY_EDIT})
payload = {
    contract.__name__: contract.model_construct(capabilities=capabilities).model_dump(
        mode="json", include={"capabilities"}
    )["capabilities"]
    for contract in (SemanticRunRequest, SemanticTurnRequest)
}
print(json.dumps(payload, sort_keys=True, separators=(",", ":")))
"""
    outputs = set()
    for hash_seed in ("1", "2", "42", "99"):
        environment = {
            **os.environ,
            "PYTHONHASHSEED": hash_seed,
            "PYTHONPATH": os.pathsep.join((str(root / "src"), str(root))),
        }
        completed = subprocess.run(
            [sys.executable, "-c", program],
            check=True,
            capture_output=True,
            cwd=root,
            env=environment,
            text=True,
        )
        outputs.add(completed.stdout.strip())

    assert outputs == {
        '{"SemanticRunRequest":["memory_edit","search"],'
        '"SemanticTurnRequest":["memory_edit","search"]}'
    }


def test_access_compartments_and_digest_are_stable_across_fresh_processes() -> None:
    root = Path(__file__).parents[2]
    program = """
import json
from fyralis.foundation import AccessLabel, PrincipalContext
from fyralis.semantic_loop.payload import digest

label = AccessLabel(
    tenant_id="tenant-1",
    required_compartments=frozenset({"finance", "security", "people", "board"}),
)
principal = PrincipalContext(
    tenant_id="tenant-1",
    principal_id="principal-1",
    compartments=frozenset({"finance", "security", "people", "board"}),
    policy_version=1,
)
payload = {
    "label": label.model_dump(mode="json"),
    "principal": principal.model_dump(mode="json"),
}
print(json.dumps({
    "payload": payload,
    "digest": digest(payload),
}, sort_keys=True, separators=(",", ":")))
"""
    outputs = set()
    for hash_seed in ("1", "2", "42", "99"):
        environment = {
            **os.environ,
            "PYTHONHASHSEED": hash_seed,
            "PYTHONPATH": os.pathsep.join((str(root / "src"), str(root))),
        }
        completed = subprocess.run(
            [sys.executable, "-c", program],
            check=True,
            capture_output=True,
            cwd=root,
            env=environment,
            text=True,
        )
        outputs.add(completed.stdout.strip())

    assert len(outputs) == 1
    stable = json.loads(outputs.pop())
    assert stable["payload"]["label"]["required_compartments"] == [
        "board",
        "finance",
        "people",
        "security",
    ]
    assert stable["payload"]["principal"]["compartments"] == [
        "board",
        "finance",
        "people",
        "security",
    ]
    assert len(stable["digest"]) == 64
