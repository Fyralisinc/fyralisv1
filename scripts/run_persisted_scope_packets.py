"""Frozen A/B full-provider-packet comparison; proposed operations only, no DB writes."""
# ruff: noqa: E501
# Preserve the already tested candidate's exact literal bytes.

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
from scripts.persisted_scope_answer_adapter import AnswerFirstProvider
from scripts.run_changing_company_story import RecordingTransport
from scripts.run_world_model_prompt_comparison import load_module

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "benchmarks/persisted_scope_v1"
CANDIDATE = """PERSISTED ANSWER FIRST
For every affected existing question, construct the complete words that should be stored after
this update before selecting its operation. Use the actual statement, not your interpretation of
its intended scope. Compare that candidate answer with the actual stored words.

Read mixed statements clause by clause. A date attached to an event or measurement does not by
itself date a separate assertion about current knowledge, missing events, approval, visibility or
applicability. Establish each material claim's own subject, source, conditions and time scope.
Source timestamps identify records; they are not automatically observation or validity cutoffs.
Do not invent a cutoff. Preserve explicit supported historical truth and distinct later events.

A currently misleading incidental clause may be omitted while retaining the supported material
outcome. If the historical knowledge state is material, preserve it with its supported source and
cutoff. Do not silently reinterpret an unqualified claim as an as-of claim. A quotation or already
explicit historical account needs no repair merely because its wording resembles a current claim.

Now choose operations from the candidate saved answers. KEEP only when the actual original wording
is already the complete adequate answer; necessary clarification is a REVISE, not stylistic churn.
For each KEEP, read its statement alongside the new facts without your rationale or retrieval
metadata. If defending it requires adding a time/source/condition not expressed in that statement,
write the qualified replacement instead. The reason cannot stand in for the replacement words.
REVISE emits the whole supported replacement with its ordinary Evidence and support mode. Preserve
uncorrected historical values; do not turn a period-specific question into a latest-status question.
Keep ADD for material new questions, SUPPORT for genuine whole-answer corroboration, and CLOSE for
a question or assertion that actually ceased to apply. Do not omit new facts while repairing history.
A delayed old report does not overwrite subsequently established outcomes or recreate an unqualified
absence claim. Distinguish public publication from private notification and prerequisites from
actual completion. Independently inspect every retained and new answer for compatible scope.
"""

CLAUSE_SCOPE = """CLAIM-LOCAL TEMPORAL SCOPE
The identity of an episode-specific question limits which episode its measurement describes;
it does not supply an observation cutoff for other claims in the same paragraph. Source attribution
identifies who reported a claim, not when that claim stopped applying. Past-tense wording alone
also does not establish its cutoff. Treat these as separate semantic properties.
When later Evidence makes a retained absence, pending status or knowledge limit misleading,
preserve the historical measurement and REVISE the misleading clause. Give that clause its own
supported observation/validity scope in the stored words, or omit an incidental absence claim if
its cutoff is unknown. Do not derive a cutoff from the measurement's date, the dimension label,
record delivery time or source attribution. A KEEP reason cannot supply this missing meaning.
An already explicit supported historical cutoff is itself a fact: preserve it verbatim when
unchanged. Do not remove valid history merely because a later event exists. A quoted example is
not a current assertion. Preserve source attribution, corrected values, distinct new outcomes,
ownership conditions and material uncertainty. Scope each claim without changing question identity.
"""


def build_request(row, policy, arm):
    req = SemanticTurnRequest.model_validate_json(json.dumps(row["request"]), strict=False)
    instructions = policy.trusted_instructions(
        req.mode,
        allowed_tools=req.allowed_tools,
        state_only=True,
        historical_state_present=any(s.historical_states for s in req.object_local_states),
    )
    if arm == "B":
        assert prompts.STATE_TEMPORAL_MEANING_GUIDANCE in instructions
        instructions = instructions.replace(prompts.STATE_TEMPORAL_MEANING_GUIDANCE, CANDIDATE)
    if arm in ("D", "E"):
        instructions = instructions.replace(prompts.STATE_TEMPORAL_MEANING_GUIDANCE, CLAUSE_SCOPE)
    return req.model_copy(update={"instructions": instructions})


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--authorize-live", action="store_true")
    p.add_argument("--arms", nargs="+", default=["A", "B"], choices=["A", "B", "C", "D", "E"])
    p.add_argument("--workers", type=int, default=1)
    p.add_argument("--repeats", type=int, default=1)
    p.add_argument("--fixture", type=Path, default=FIXTURE)
    args = p.parse_args()
    root = ROOT / "artifacts/evaluation/persisted-scope-v1"
    root.mkdir(parents=True, exist_ok=True)
    run = root / datetime.now(UTC).strftime("packets-%Y%m%dT%H%M%SZ")
    run.mkdir()
    oldfile = run / "archived-prompts.py"
    oldfile.write_bytes(
        subprocess.check_output(["git", "show", "e8cce5cf:src/fyralis/semantic_loop/prompts.py"])
    )
    old = use_current_repair_contract(load_module(oldfile, "scope_old_policy"))
    jobs = []
    for path in sorted(args.fixture.glob("original-*.json")):
        row = json.loads(path.read_text())
        for label, policy in [("revised", prompts), ("old", old)]:
            for arm in args.arms:
                for repeat in range(args.repeats):
                    name = f"{path.stem}-{label}-{arm}-{repeat + 1}"
                    req = build_request(row, policy, arm)
                    (run / (name + "-request.json")).write_text(req.model_dump_json(indent=2))
                    jobs.append((name, req))
    already = len(list(root.glob("*/physical-*")))
    assert already + len(jobs) <= 64
    (run / "freeze.json").write_text(
        json.dumps(
            {
                "calls_before": already,
                "limit": 64,
                "jobs": [n for n, _ in jobs],
                "candidate": CANDIDATE,
                "candidate_sha256": hashlib.sha256(CANDIDATE.encode()).hexdigest(),
                "clause_scope": CLAUSE_SCOPE,
                "clause_scope_sha256": hashlib.sha256(CLAUSE_SCOPE.encode()).hexdigest(),
                "boundary": "Full production renderer/schema; proposed operations only, not persisted State.",
            },
            indent=2,
        )
    )
    if not args.authorize_live:
        for _, req in jobs:
            CodexCliProvider.render_prompt(req)
        print(json.dumps({"preflight": True, "jobs": len(jobs), "run": str(run)}))
        return

    def execute(job):
        ordinal, (name, req) = job
        transport = RecordingTransport(run, limit=ordinal + 1)
        transport.calls = ordinal
        provider = CodexCliProvider(
            CodexCliConfig(model="gpt-5.6-sol", reasoning_effort="medium", timeout_seconds=300),
            runner=transport,
        )
        started = time.monotonic()
        result = {"name": name}
        try:
            selected = (
                AnswerFirstProvider(provider.config, transport)
                if "-C-" in name or "-E-" in name
                else provider
            )
            out = selected.deliberate(req)
            result.update(
                status="completed",
                output=out.model_dump(mode="json"),
                output_characters=len(out.model_dump_json()),
            )
        except Exception as err:
            result.update(status="failed", error=repr(err))
        result["seconds"] = time.monotonic() - started
        (run / (name + "-result.json")).write_text(json.dumps(result, indent=2) + "\n")
        print(
            json.dumps({"name": name, "status": result["status"], "seconds": result["seconds"]}),
            flush=True,
        )

    try:
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            list(pool.map(execute, enumerate(jobs)))
    finally:
        (run / "manifest.json").write_text(
            json.dumps(
                {
                    str(f.relative_to(run)): hashlib.sha256(f.read_bytes()).hexdigest()
                    for f in run.rglob("*")
                    if f.is_file() and f.name != "manifest.json"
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
