"""Proposal-only temporal controls using the original complete Assimilation packets."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path

from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.semantic_loop import SemanticTurnRequest, prompts
from scripts.old_prompt_policy import use_current_repair_contract
from scripts.run_changing_company_story import RecordingTransport
from scripts.run_semantic_meaning_core import TEMPORAL_GUIDANCE
from scripts.run_world_model_prompt_comparison import load_module


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--authorize-live", action="store_true")
    parser.add_argument("--cases", nargs="*")
    args = parser.parse_args()
    if not args.authorize_live:
        raise SystemExit("Explicit live authorization required")
    root = Path("artifacts/evaluation/semantic-temporal-packets-v1") / datetime.now(UTC).strftime(
        "live-%Y%m%dT%H%M%SZ"
    )
    root.mkdir(parents=True, exist_ok=False)
    old_file = root / "archived-prompts.py"
    old_file.write_bytes(
        subprocess.check_output(["git", "show", "e8cce5cf:src/fyralis/semantic_loop/prompts.py"])
    )
    old = use_current_repair_contract(load_module(old_file, "temporal_old_policy"))
    rows = [json.loads(line) for line in args.source.read_text().splitlines()]
    packets = [
        row for row in rows if row.get("event") == "started" and row.get("ordinal") in (38, 44)
    ]
    assert len(packets) == 2
    jobs = []
    for row in packets:
        for control in ("original", "explicit-history"):
            data = json.loads(json.dumps(row["request"]))
            changed = []
            if control == "explicit-history":
                for target in data["object_local_states"]:
                    for entry in target["entries"]:
                        clause = "no later review episode had been measured"
                        if clause in (entry["statement"] or ""):
                            entry["statement"] = entry["statement"].replace(
                                clause,
                                "as of the January 8 source report, "
                                "no later review episode had been measured",
                            )
                            changed.append(entry["entry"]["token"])
            request = SemanticTurnRequest.model_validate_json(json.dumps(data), strict=False)
            for arm, policy in (("old", old), ("revised", prompts)):
                instructions = policy.trusted_instructions(
                    request.mode,
                    allowed_tools=request.allowed_tools,
                    state_only=True,
                    historical_state_present=any(
                        item.historical_states for item in request.object_local_states
                    ),
                )
                submitted = request.model_copy(
                    update={
                        "instructions": instructions
                        + "\n\n"
                        + TEMPORAL_GUIDANCE
                        + "\nUse the existing protocol operations for the resulting meaning; "
                        "do not return the evaluation-only entry format."
                    }
                )
                name = f"call-{row['ordinal']}-{control}-{arm}"
                (root / f"{name}-request.json").write_text(submitted.model_dump_json(indent=2))
                jobs.append((name, submitted, changed))
    if args.cases:
        jobs = [job for job in jobs if job[0] in args.cases]
        assert len(jobs) == len(args.cases)
    freeze = {
        "source": str(args.source.resolve()),
        "source_sha256": hashlib.sha256(args.source.read_bytes()).hexdigest(),
        "guidance": TEMPORAL_GUIDANCE,
        "jobs": [name for name, _, _ in jobs],
        "boundary": "eight complete-packet proposals, no Search execution or State writes",
    }
    (root / "freeze.json").write_text(json.dumps(freeze, indent=2))
    transport = RecordingTransport(root, limit=len(jobs))
    provider = CodexCliProvider(CodexCliConfig(timeout_seconds=300), runner=transport)
    for name, request, changed in jobs:
        result = {"name": name, "historical_control_entries": changed}
        try:
            result["output"] = provider.deliberate(request).model_dump(mode="json")
            result["status"] = "completed"
        except Exception as error:
            result.update(status="failed", error=f"{type(error).__name__}: {error}")
        (root / f"{name}-result.json").write_text(json.dumps(result, indent=2))
        print(json.dumps({"case": name, "status": result["status"]}), flush=True)
    (root / "manifest.json").write_text(
        json.dumps(
            {
                str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in sorted(root.rglob("*"))
                if p.is_file()
            },
            indent=2,
        )
    )
    print(root, flush=True)


if __name__ == "__main__":
    main()
