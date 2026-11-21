"""Finite fresh-process reuse/readback for the owned qualification database only."""

import argparse
import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import psycopg

from fyralis.execution import WorkFrame
from fyralis.providers.codex_cli import CodexCliProvider
from fyralis.providers.codex_transport import CodexCliConfig
from fyralis.providers.work import CodexWorkModel
from fyralis.providers.workflow_authoring import CodexWorkflowAuthoringModel
from scripts.qualify_unfamiliar_company_work import require_live_gate, source_manifest
from scripts.unfamiliar_work_oracle import check
from scripts.unfamiliar_work_transport import ModelAllowance, validate_carried
from tests.support.modular_company_seed import NoSemanticCalls
from tests.support.unfamiliar_company_scenario import install
from tests.support.unfamiliar_work_control import CompiledWorkControl
from tests.support.unfamiliar_work_journey import AskControl, EarlyReviewControl, reuse


class WorkLanes:
    def __init__(self, config, transport):
        self.models = {
            letter: CodexWorkModel(config, runner=transport.runner("work_" + letter))
            for letter in "ABC"
        }

    def next(self, context):
        resources = context.frame.request.resource_ids
        assert len(resources) == 1 and next(iter(resources)) in {"case-A", "case-B", "case-C"}
        return self.models[next(iter(resources))[-1]].next(context)


def models(spec):
    if spec["zero_call"]:
        return CompiledWorkControl(), EarlyReviewControl(), AskControl(), lambda: None

    def validate():
        proof = require_live_gate(Path(spec["gate"]), spec["run_id"], source_manifest())
        validate_carried(proof)
        if time.monotonic() >= spec["real_deadline"]:
            raise RuntimeError("Original real elapsed allowance exhausted before native effect")
        ledger = Path(spec["output"]) / "model-contacts.jsonl"
        for _ in range(40):
            events = [json.loads(line) for line in ledger.read_text().splitlines()]
            if any(e.get("unknown_usage") or e.get("event") == "transport_denied" for e in events):
                raise RuntimeError("Unsettled usage or denied egress stops native effects")
            reserved = sum(e["event"] == "reserved" for e in events)
            finished = sum(e["event"] == "finished" for e in events)
            if reserved == finished:
                break
            time.sleep(0.05)
        else:
            raise RuntimeError("Unsettled provider contact stops native effects")
        setup = Path(spec["output"]) / "setup.json"
        if hashlib.sha256(setup.read_bytes()).hexdigest() != spec["setup_sha256"]:
            raise RuntimeError("Frozen live setup changed before native execution")

    transport = SimpleNamespace(
        validate=validate,
        private=Path(spec["private"]),
        directory=Path(spec["output"]),
        gateway=SimpleNamespace(url=spec["gateway"]),
        real_deadline=spec["real_deadline"],
    )
    transport.runner = lambda lane: ModelAllowance.runner(transport, lane)
    config = CodexCliConfig(**spec["model_config"])
    ask = CodexCliProvider(
        config, runner=transport.runner("ask"), tool_runner=transport.runner("ask")
    )
    return (
        WorkLanes(config, transport),
        CodexWorkflowAuthoringModel(config, runner=transport.runner("authoring_selection")),
        ask,
        transport.validate,
    )


def counters(connect):
    with connect() as conn:
        return {
            table: conn.execute("SELECT count(*) FROM tool_execution." + table).fetchone()[0]
            for table in ("work", "work_events", "work_commands", "actions", "action_events")
        }


def child(spec_path, stage):
    subprocess.run(
        [
            sys.executable,
            "-m",
            "scripts.unfamiliar_work_cases",
            "--spec",
            str(spec_path),
            "--stage",
            stage,
        ],
        check=True,
        timeout=1800,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spec", required=True, type=Path)
    parser.add_argument("--stage", required=True, choices=("reuse", "readback"))
    args = parser.parse_args()
    spec = json.loads(args.spec.read_text())
    assert spec["database"].startswith("fyralis_unfamiliar_")

    def connect():
        return psycopg.connect(spec["dsn"])

    out = Path(spec["output"])
    if args.stage == "reuse":
        work, author, ask, guard = models(spec)
    else:
        work = author = ask = NoSemanticCalls()

        def guard():
            return None

    scenario = install(
        connect,
        spec["workspace"],
        work,
        author,
        checkpoint=spec["checkpoint"],
        ask_model=ask,
        source_guard=guard,
    )
    before = counters(connect)
    if args.stage == "reuse":
        activated = json.loads((out / "activated.json").read_text())
        from fyralis.semantic_loop import CapabilityReference

        ref = activated["method"]
        binding = scenario.host.execution.read(
            scenario.principal,
            CapabilityReference(
                capability_id=ref["capability_id"], version=ref["capability_version"]
            ),
            ref["binding_version"],
        )
        assert binding.components
        completed = reuse(scenario, out)
        assert completed.request.capability_id == ref["capability_id"]
        assert completed.request.capability_version == ref["capability_version"]
    else:
        for letter in "ABC":
            saved = WorkFrame.model_validate_json((out / (letter + "-work.json")).read_text())
            actual = scenario.host.work.read_saved(scenario.principal, saved.request.command_id)
            assert saved == actual
            proof = check(scenario, actual, scenario.cases[letter])
            assert proof == json.loads((out / (letter + "-oracle.json")).read_text())
        assert counters(connect) == before
    (out / (args.stage + "-process.json")).write_text(
        json.dumps(
            {
                "passed": True,
                "pid": __import__("os").getpid(),
                "before": before,
                "after": counters(connect),
                "zero_call": spec["zero_call"],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
