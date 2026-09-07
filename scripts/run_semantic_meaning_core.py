"""Evaluation-only meaning contract assay; no database or State write path is composed."""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import Field

from fyralis.foundation import Contract, ObjectId
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.semantic_loop.learning_assessment import (
    LEARNING_MEANING_GUIDANCE,
    LearningMeaningAssessment,
    assess_learning_meaning,
)
from scripts.run_changing_company_story import RecordingTransport

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "benchmarks/semantic_meaning_v1"
TEMPORAL_GUIDANCE = """Reconcile the current answers using the new Evidence. A retained paragraph
can combine claims with different time scopes: a historical outcome and a statement about what
was known. Assess those claims separately before deciding whether their complete answer changes.
Preserve a supported historical outcome even when later events differ. An explicit as-of statement
remains historically valid. A source saying no later result was known establishes only that source's
knowledge at its cutoff, not an unlimited absence in the company. If that distinction matters, put
the cutoff in the persisted answer itself, or omit the incidental knowledge-status clause while
preserving the outcome. Do not treat public visibility as whether a participant was informed.
A separately time-scoped answer stays active while it remains true: a February outcome does not
supersede a January outcome. Do not CLOSE a January-specific entry as no_longer_current merely
because a later review occurred, or turn that historical entry into a latest-review summary.
KEEP a supported explicit as-of answer unchanged; REVISE only a clause whose meaning or necessary
scope changes, retaining the historical measurement. CLOSE only when the entry's own question
has ceased to apply or its assertion is withdrawn, not simply because another period now exists.
Return complete resulting entries, preserving their identities; use a new identity only for a new
independently changing question. Do not invent events, change old measurements, or erase history.
"""


class CoreProposal(Contract):
    text: Annotated[str, Field(min_length=1, max_length=1_980)]
    dimension: Annotated[str, Field(min_length=1, max_length=200)]
    target_entry_version_id: str | None
    retire: bool
    resolution_test: str | None


class CoreResponse(Contract):
    decision: Literal["no_candidate", "investigation", "learned_belief"]
    reason: Annotated[str, Field(min_length=1, max_length=2_000)]
    assessment: LearningMeaningAssessment | None
    proposal: CoreProposal | None


class TemporalEntry(Contract):
    entry_id: str
    statement: str


class TemporalResponse(Contract):
    entries: Annotated[tuple[TemporalEntry, ...], Field(min_length=1, max_length=12)]
    reason: str


def strict_schema(model: type[Contract]) -> dict[str, Any]:
    schema = model.model_json_schema()

    def visit(node: Any) -> None:
        if isinstance(node, dict):
            node.pop("default", None)
            if "properties" in node:
                node["required"] = list(node["properties"])
                node["additionalProperties"] = False
            for item in node.values():
                visit(item)
        elif isinstance(node, list):
            for item in node:
                visit(item)

    visit(schema)
    return schema


def prompt_for(case: dict[str, Any]) -> str:
    instruction = (
        TEMPORAL_GUIDANCE
        if case["family"] == "temporal"
        else (
            LEARNING_MEANING_GUIDANCE
            + """
This frozen proposal assay has no Search tool. If decisive observations are missing, choose
no_candidate or a consequential Investigation. For no_candidate use null proposal and optional
assessment. For Investigation supply a resolution_test; for learned_belief supply the complete
assessment and proposal. Keep the claim bounded by the observed population. Prior synthesized State
is a target/orientation, never observed proof. For a lifecycle decision, preserve the issued
target's dimension from its supplied meaning.
"""
        )
    )
    return instruction + "\n\nISSUED CONTEXT\n" + json.dumps(case["input"], indent=2)


def inspect_result(case: dict[str, Any], output: CoreResponse) -> dict[str, Any]:
    packet = case["input"]
    if output.decision == "no_candidate":
        if output.proposal is not None or packet["target_entry_version_id"] is not None:
            raise ValueError("no_candidate cannot carry a proposal or evade an issued challenge")
        return {"disposition": "no_write"}
    if output.proposal is None or output.assessment is None:
        raise ValueError("terminal proposal requires its case assessment")
    proposal = output.proposal
    if proposal.target_entry_version_id != packet["target_entry_version_id"]:
        raise ValueError("proposal changed the issued target")
    if output.decision == "investigation":
        if not proposal.resolution_test or proposal.retire:
            raise ValueError("Investigation requires an unresolved consequential question")
        return {"disposition": "investigation_proposal_only"}
    operation = (
        "close" if proposal.retire else ("revise" if proposal.target_entry_version_id else "add")
    )
    result = assess_learning_meaning(
        output.assessment,
        observed_statements={
            e["entry_version_id"]: e["statement"] for e in packet["observed_state"]
        },
        related_entry_ids=frozenset(
            e["entry_version_id"]
            for e in [*packet["observed_state"], *packet["active_synthesized_entries"]]
        ),
        owner_ids=frozenset(ObjectId(e["object_id"]) for e in packet["owner_candidates"]),
        operation=operation,
        target_entry_version_id=packet["target_entry_version_id"],
        target_owner_id=packet["target_owner_id"],
    )
    return result.model_dump(mode="json")


def mechanical_checks(expected: dict[str, Any], output: dict[str, Any]) -> list[str]:
    """Only inspect frozen decision/reference constraints; prose semantics need separate review."""
    failures = []
    if (
        "allowed_decisions" in expected
        and output.get("decision") not in expected["allowed_decisions"]
    ):
        failures.append("unexpected_decision")
    assessment = output.get("assessment") or {}
    proposal = output.get("proposal") or {}
    if (
        "expected_owner" in expected
        and assessment.get("owner_object_id") != expected["expected_owner"]
    ):
        failures.append("wrong_semantic_owner")
    if (
        "expected_target" in expected
        and proposal.get("target_entry_version_id") != expected["expected_target"]
    ):
        failures.append("wrong_lifecycle_target")
    if (
        "allowed_changes" in expected
        and assessment.get("claim_change") not in expected["allowed_changes"]
    ):
        failures.append("unexpected_claim_change")
    count = sum(bool(case["grounding"]) for case in assessment.get("cases", []))
    if count < expected.get("minimum_cases", 0):
        failures.append("missing_comparison_cases")
    return failures


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--authorize-live", action="store_true")
    parser.add_argument(
        "--split", choices=["development", "transfer", "all"], default="development"
    )
    parser.add_argument("--cases", nargs="*")
    parser.add_argument("--resume", type=Path)
    args = parser.parse_args()
    manifest = json.loads((FIXTURE / "manifest.json").read_text())
    for name, digest in manifest.items():
        assert hashlib.sha256((FIXTURE / name).read_bytes()).hexdigest() == digest
    cases = [json.loads(line) for line in (FIXTURE / "cases.jsonl").read_text().splitlines()]
    cases = [case for case in cases if args.split == "all" or case["split"] == args.split]
    if args.cases:
        cases = [case for case in cases if case["id"] in args.cases]
    if not args.authorize_live:
        for case in cases:
            prompt = prompt_for(case)
            assert "allowed_decisions" not in prompt and "minimum_cases" not in prompt
            strict_schema(TemporalResponse if case["family"] == "temporal" else CoreResponse)
        print(json.dumps({"cases": len(cases), "provider_calls": 0, "mode": "packet_preflight"}))
        return
    run = args.resume or ROOT / "artifacts/evaluation/semantic-meaning-core-v1" / (
        "live-" + datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    )
    run.mkdir(parents=True, exist_ok=bool(args.resume))
    transport = RecordingTransport(run, limit=float("inf"))
    transport.calls = len(list(run.glob("physical-*")))
    provider = CodexCliProvider(CodexCliConfig(timeout_seconds=300), runner=transport)
    expected = {
        value["id"]: value
        for value in (
            json.loads(line) for line in (FIXTURE / "expected.jsonl").read_text().splitlines()
        )
    }
    freeze_path = run / "freeze.json"
    if not freeze_path.exists():
        import subprocess

        freeze_path.write_text(
            json.dumps(
                {
                    "commit": subprocess.check_output(
                        ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
                    ).strip(),
                    "fixture_manifest": manifest,
                    "model": provider.config.model,
                    "reasoning_effort": provider.config.reasoning_effort,
                    "source_hashes": {
                        name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
                        for name in (
                            "scripts/run_semantic_meaning_core.py",
                            "src/fyralis/providers/codex_cli.py",
                            "src/fyralis/semantic_loop/learning_assessment.py",
                        )
                    },
                },
                indent=2,
            )
            + "\n"
        )
    outcomes = []
    for case in cases:
        path = run / (case["id"] + ".json")
        if path.exists():
            outcomes.append(json.loads(path.read_text()))
            continue
        start = {
            "id": case["id"],
            "input_digest": hashlib.sha256(prompt_for(case).encode()).hexdigest(),
            "physical_call": transport.calls + 1,
        }
        path.write_text(json.dumps({**start, "status": "started"}, indent=2) + "\n")
        model = TemporalResponse if case["family"] == "temporal" else CoreResponse
        try:
            raw = provider._run_structured_stage(
                prompt=prompt_for(case),
                schema=strict_schema(model),
                stage_slug="meaning-core",
                response_label="meaning core",
            )
            output = model.model_validate_json(raw)
            result = {**start, "status": "completed", "output": output.model_dump(mode="json")}
            if isinstance(output, CoreResponse):
                result["admission_probe"] = inspect_result(case, output)
            result["mechanical_failures"] = mechanical_checks(
                expected[case["id"]], output.model_dump(mode="json")
            )
            result["semantic_adjudication"] = "pending separate review"
        except Exception as error:
            result = {**start, "status": "failed", "error": f"{type(error).__name__}: {error}"}
        path.write_text(json.dumps(result, indent=2) + "\n")
        outcomes.append(result)
        print(json.dumps({"case": case["id"], "status": result["status"]}), flush=True)
    receipt = {
        "run": str(run),
        "physical_calls": transport.calls,
        "outcomes": outcomes,
        "proof_boundary": "proposal-only; no State persistence",
    }
    (run / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n")
    (run / "manifest.json").write_text(
        json.dumps(
            {
                str(path.relative_to(run)): hashlib.sha256(path.read_bytes()).hexdigest()
                for path in sorted(run.rglob("*"))
                if path.is_file() and path.name != "manifest.json"
            },
            indent=2,
        )
        + "\n"
    )
    print(json.dumps({"run": str(run), "physical_calls": transport.calls}))


if __name__ == "__main__":
    main()
