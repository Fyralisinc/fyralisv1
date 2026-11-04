"""Frozen development packets for scoped claims; classify Search as unfinished workflow."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.semantic_loop import SemanticTurnRequest, prompts
from scripts.old_prompt_policy import use_current_repair_contract
from scripts.run_changing_company_story import RecordingTransport
from scripts.run_world_model_prompt_comparison import load_module
from scripts.scoped_claim_prototype import NORMALIZATION, ScopedClaimProvider

ROOT = Path(__file__).resolve().parents[1]


def request_for(row, policy, arm):
    req = SemanticTurnRequest.model_validate_json(json.dumps(row["request"]), strict=False)
    instruction = policy.trusted_instructions(
        req.mode,
        allowed_tools=req.allowed_tools,
        state_only=True,
        historical_state_present=any(s.historical_states for s in req.object_local_states),
    )
    if arm != "baseline":
        assert prompts.STATE_TEMPORAL_MEANING_GUIDANCE in instruction
        instruction = instruction.replace(prompts.STATE_TEMPORAL_MEANING_GUIDANCE, NORMALIZATION)
    return req.model_copy(update={"instructions": instruction})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--authorize-live", action="store_true")
    parser.add_argument(
        "--arms",
        nargs="+",
        choices=["baseline", "normalize", "scoped"],
        default=["baseline", "normalize", "scoped"],
    )
    parser.add_argument("--packets", nargs="+", default=["01", "08", "18", "24"])
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    root = ROOT / "artifacts/evaluation/scoped-claims-v1"
    root.mkdir(parents=True, exist_ok=True)
    run = root / datetime.now(UTC).strftime("development-%Y%m%dT%H%M%SZ")
    run.mkdir()
    oldfile = run / "archived-prompts.py"
    oldfile.write_bytes(
        subprocess.check_output(["git", "show", "e8cce5cf:src/fyralis/semantic_loop/prompts.py"])
    )
    old = use_current_repair_contract(load_module(oldfile, "scoped_old_policy"))
    jobs = []
    for number in args.packets:
        row = json.loads((ROOT / f"benchmarks/scoped_claims_v1/original-{number}.json").read_text())
        for label, policy in [("old", old), ("revised", prompts)]:
            for arm in args.arms:
                name = f"packet-{number}-{label}-{arm}"
                req = request_for(row, policy, arm)
                (run / f"{name}-request.json").write_text(req.model_dump_json(indent=2))
                jobs.append((name, arm, req))
    prior = len(list(root.glob("*/physical-*")))
    assert prior + len(jobs) <= 96
    source_paths = [
        Path(__file__),
        ROOT / "scripts/scoped_claim_prototype.py",
        ROOT / "src/fyralis/providers/codex_cli.py",
        ROOT / "src/fyralis/semantic_loop/prompts.py",
        ROOT / "benchmarks/scoped_claims_v1/expectations.md",
    ]
    for path in source_paths:
        (run / ("frozen-" + path.name)).write_bytes(path.read_bytes())
    (run / "freeze.json").write_text(
        json.dumps(
            {
                "jobs": [j[0] for j in jobs],
                "calls_before": prior,
                "development_limit": 96,
                "source_hashes": {
                    str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in source_paths
                },
                "boundary": (
                    "Proposals only. Search requires continuation; "
                    "parsing is not admission or persistence."
                ),
            },
            indent=2,
        )
    )
    if not args.authorize_live:
        print(json.dumps({"preflight": True, "jobs": len(jobs), "run": str(run)}))
        return

    def execute(job):
        ordinal, (name, arm, req) = job
        transport = RecordingTransport(run, limit=ordinal + 1)
        transport.calls = ordinal
        config = CodexCliConfig(model="gpt-5.6-sol", reasoning_effort="medium", timeout_seconds=300)
        provider = (
            ScopedClaimProvider(config, transport)
            if arm == "scoped"
            else CodexCliProvider(config, runner=transport)
        )
        started = time.monotonic()
        result = {"name": name, "physical_ordinal": ordinal + 1}
        try:
            output = provider.deliberate(req)
            names = [str(c.tool) for c in output.calls]
            status = (
                "search_requested"
                if "search_memory" in names
                else "abstained"
                if "abstain" in names
                else "proposed"
            )
            result.update(
                status=status,
                output=output.model_dump(mode="json"),
                output_characters=len(output.model_dump_json()),
            )
        except Exception as err:
            result.update(status="protocol_or_transport_failure", error=repr(err))
        result["seconds"] = time.monotonic() - started
        (run / f"{name}-result.json").write_text(json.dumps(result, indent=2) + "\n")
        print(json.dumps({k: result[k] for k in ["name", "status", "seconds"]}), flush=True)

    try:
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            list(pool.map(execute, enumerate(jobs)))
    finally:
        (run / "manifest.json").write_text(
            json.dumps(
                {
                    str(p.relative_to(run)): hashlib.sha256(p.read_bytes()).hexdigest()
                    for p in run.rglob("*")
                    if p.is_file() and p.name != "manifest.json"
                },
                indent=2,
            )
        )
        print(
            json.dumps({"run": str(run), "physical_calls": len(list(run.glob("physical-*")))}),
            flush=True,
        )


if __name__ == "__main__":
    main()
