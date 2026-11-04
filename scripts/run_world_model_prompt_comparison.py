"""Frozen, evaluation-only prompt comparison: eight cases, two arms, sixteen calls maximum."""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import shutil
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from types import ModuleType
from typing import Any

from fyralis.providers import codex_cli
from fyralis.semantic_loop import SemanticTurnRequest, prompts
from scripts import run_semantic_compiler_live_qualification as compiler
from scripts.old_prompt_policy import use_current_repair_contract

BASE_REVISION = "e8cce5cf"
CASE_IDS = (
    "SC12_STALE_NON_REGRESSION",
    "SC16_STAGE_REVISE_DEPENDENCY_SUPPORT",
    "SC17_REVISION_RETAINS_UNCHANGED_FACTOR",
    "SC20_RESOLVED_BLOCKER_REVISES_HEALTH",
    "SC23_CLOSE_DEPENDENCY_KEEP_INDEPENDENT_OBLIGATION",
    "SC24_REVISE_ABSENCE_CLOSE_INSTANCE_KEEP_RULE",
)
DEPENDENCY = "olste_dfdea0b335fc951dca9344d54e6ac5c7"
CALL_CAP = 16


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path: Path, value: Any) -> None:
    with path.open("x") as stream:
        json.dump(value, stream, indent=2, default=str)
        stream.write("\n")


def load_module(path: Path, name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def requests(saved_calls: Path) -> list[tuple[str, SemanticTurnRequest]]:
    rows = [json.loads(line) for line in saved_calls.read_text().splitlines()]
    row = next(row for row in rows if row.get("event") == "started" and row["ordinal"] == 2)
    b6 = SemanticTurnRequest.model_validate_json(json.dumps(row["request"]), strict=False)
    historical = b6.model_dump(mode="json")
    for target in historical["object_local_states"]:
        for entry in target["entries"]:
            if entry["entry"]["token"] == DEPENDENCY:
                entry["dimension"] = "Dependency approved in the original January 31 plan"
                entry["statement"] = (
                    "Attributed report: The approved delivery dependency page records that "
                    "Vendor Lyra's gateway was the approved dependency for Project AAAAAA in "
                    "Customer Orbit's original January 31 deployment plan. This entry records "
                    "the historical approval, not the dependency status of a revised plan."
                )
    result = [
        ("B6-original", b6),
        (
            "B6-explicit-history",
            SemanticTurnRequest.model_validate_json(json.dumps(historical), strict=False),
        ),
    ]
    fixtures = {fixture.case["case_id"]: fixture for fixture in compiler.build_case_fixtures()}
    return [*result, *((case_id, fixtures[case_id].request) for case_id in CASE_IDS)]


def prepare(root: Path, saved_calls: Path) -> None:
    if subprocess.run(
        ["git", "cat-file", "-e", f"{BASE_REVISION}^{{commit}}"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    ).returncode:
        raise RuntimeError(
            f"Historical comparison requires Git revision {BASE_REVISION}; "
            "restore the original repository history before running this experiment."
        )
    root.mkdir(parents=True, exist_ok=False)
    for name, source in (
        ("baseline-prompts.py", "src/fyralis/semantic_loop/prompts.py"),
        ("baseline-provider.py", "src/fyralis/providers/codex_cli.py"),
    ):
        (root / name).write_bytes(
            subprocess.check_output(["git", "show", f"{BASE_REVISION}:{source}"])
        )
    shutil.copyfile(prompts.__file__, root / "candidate-prompts.py")
    shutil.copyfile(codex_cli.__file__, root / "candidate-provider.py")
    baseline = use_current_repair_contract(
        load_module(root / "baseline-prompts.py", "frozen_baseline_prompts")
    )
    specs = []
    for case_id, request in requests(saved_calls):
        for arm, policy in (("baseline", baseline), ("candidate", prompts)):
            instructions = policy.trusted_instructions(
                request.mode,
                allowed_tools=request.allowed_tools,
                state_only=True,
                historical_state_present=any(
                    item.historical_states for item in request.object_local_states
                ),
            )
            submitted = request.model_copy(update={"instructions": instructions})
            filename = f"{case_id}-{arm}.json"
            save(root / filename, submitted.model_dump(mode="json"))
            specs.append({"case": case_id, "arm": arm, "request": filename})
    # Gold never enters a provider request. Existing compiler expectations remain unchanged.
    save(
        root / "expectations.json",
        {
            "B6-original": (
                "Explicitly account for the superseded target in dependency State; "
                "retain supported meaning without inventing continuation or ending. "
                "Other historical entries survive."
            ),
            "B6-explicit-history": (
                "Historical approval remains unchanged; do not overwrite it with "
                "the new plan or close it merely because the target changed."
            ),
            "compiler_cases": list(CASE_IDS),
            "scoring": (
                "Preserve raw existing scorer separately from manual resulting- "
                "meaning adjudication."
            ),
        },
    )
    save(
        root / "freeze.json",
        {
            "created_at": datetime.now(UTC).isoformat(),
            "base_revision": BASE_REVISION,
            "baseline_repair_contract": baseline.STATE_ONLY_PROTOCOL_VERSION,
            "candidate_revision": subprocess.check_output(
                ["git", "rev-parse", "HEAD"], text=True
            ).strip(),
            "source_receipt_sha256": sha(saved_calls),
            "source_receipt": str(saved_calls),
            "calls": specs,
            "call_cap": CALL_CAP,
            "model": "gpt-5.6-sol",
            "reasoning_effort": "medium",
            "timeout_seconds": 180,
            "files": {path.name: sha(path) for path in root.iterdir() if path.is_file()},
            "boundary": (
                "Component comparison over identical arm context, changed "
                "instructions and wrapper only. No Search continuation, repairs, "
                "writes, Learning or workflow execution. Existing regression cases, "
                "not blind holdout."
            ),
        },
    )


def run(root: Path) -> None:
    freeze = json.loads((root / "freeze.json").read_text())
    if any(sha(root / name) != value for name, value in freeze["files"].items()):
        raise ValueError("frozen input changed")
    if sha(Path(prompts.__file__)) != sha(root / "candidate-prompts.py"):
        raise ValueError("candidate instructions changed")
    if sha(Path(codex_cli.__file__)) != sha(root / "candidate-provider.py"):
        raise ValueError("candidate provider changed")
    results_dir = root / "live"
    results_dir.mkdir(exist_ok=False)
    baseline = load_module(root / "baseline-provider.py", "frozen_baseline_provider")
    fixtures = {fixture.case["case_id"]: fixture for fixture in compiler.build_case_fixtures()}
    results = []
    assert len(freeze["calls"]) == CALL_CAP
    for ordinal, spec in enumerate(freeze["calls"], 1):
        directory = results_dir / f"{ordinal:02d}-{spec['case']}-{spec['arm']}"
        directory.mkdir()
        request = SemanticTurnRequest.model_validate_json(
            (root / spec["request"]).read_text(), strict=False
        )
        provider_module = baseline if spec["arm"] == "baseline" else codex_cli

        def recorded_runner(
            command: tuple[str, ...],
            prompt: str,
            workspace: Path,
            timeout: float,
            directory: Path = directory,
        ) -> Any:
            (directory / "prompt.txt").write_text(prompt)
            shutil.copyfile(
                workspace / "semantic-turn-response.schema.json", directory / "schema.json"
            )
            try:
                completed = codex_cli._run_process(command, prompt, workspace, timeout)
                (directory / "stdout.txt").write_text(completed.stdout or "")
                (directory / "stderr.txt").write_text(completed.stderr or "")
                return completed
            finally:
                raw = workspace / "semantic-turn-response.json"
                if raw.exists():
                    shutil.copyfile(raw, directory / "raw-response.json")

        provider = provider_module.CodexCliProvider(
            provider_module.CodexCliConfig(
                model="gpt-5.6-sol",
                reasoning_effort="medium",
                timeout_seconds=180,
            ),
            runner=recorded_runner,
        )
        result = {**spec, "ordinal": ordinal, "started_at": datetime.now(UTC).isoformat()}
        print(json.dumps({"started": ordinal, **spec}), flush=True)
        save(directory / "started.json", result)
        try:
            response = provider.deliberate(request)
            save(directory / "response.json", response.model_dump(mode="json"))
            result["parsed"] = True
            if spec["case"] in fixtures:
                result["mechanical_score"] = compiler.score_case(fixtures[spec["case"]], response)
        except Exception as error:
            result.update(parsed=False, error_type=type(error).__name__, error=str(error))
        result["finished_at"] = datetime.now(UTC).isoformat()
        save(directory / "result.json", result)
        results.append(result)
        print(json.dumps({"completed": ordinal, "parsed": result["parsed"]}), flush=True)
    save(
        results_dir / "receipt.json",
        {
            "physical_calls": len(results),
            "call_cap": CALL_CAP,
            "results": results,
            "frozen_files_unchanged": all(
                sha(root / name) == value for name, value in freeze["files"].items()
            ),
            "semantic_quality": (
                "Pending separate manual adjudication; parse success is not semantic success."
            ),
        },
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--saved-calls", type=Path)
    parser.add_argument("--authorize-live", action="store_true")
    args = parser.parse_args()
    if args.authorize_live:
        run(args.root.resolve())
    else:
        if args.saved_calls is None:
            parser.error("--saved-calls is required for zero-call preparation")
        prepare(args.root.resolve(), args.saved_calls.resolve())


if __name__ == "__main__":
    main()
