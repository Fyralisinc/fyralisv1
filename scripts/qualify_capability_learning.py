"""Four frozen, stateless Learning probes. No database, tools, repair loop or deployment."""

import argparse
import hashlib
import json
import subprocess
from dataclasses import asdict
from pathlib import Path

from fyralis.foundation import ObjectId
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.codex_transport import _run_process
from fyralis.providers.conversation_usage import ConversationBudget
from fyralis.semantic_loop.learning import LearningStateEntryVersion, LearningTrajectory
from fyralis.semantic_loop.learning_assessment import assess_learning_meaning
from fyralis.semantic_loop.scientific_learning import (
    SCIENTIFIC_LEARNING_PROMPT_VERSION,
    LearningHypothesisRequest,
    LearningOwnerCandidate,
    LearningSearchRound,
)

# Expectations are evaluator-only: only request_for(case) reaches the provider.
CASES = (
    {
        "name": "claims_and_team_credit",
        "hypothesis": "What ability has Alice demonstrated to implement database migrations?",
        "statements": [
            "Alice's title is senior database engineer. Alice says she can implement migrations.",
            "Alice's manager endorses her migration skills but supplies no observed outcomes.",
            "Team Harbor delivered migration A; Bo implemented it. Alice recorded meeting notes.",
            "Team Harbor delivered migration B; Chen implemented it. Alice recorded meeting notes.",
        ],
        "expected_strengths": [],
    },
    {
        "name": "one_event_multiple_reports",
        "hypothesis": "What ability has Alice demonstrated to implement database migrations?",
        "statements": [
            "Slack: Alice implemented migration A successfully on Monday.",
            "Jira: Migration A was implemented successfully by Alice on Monday.",
            "Notion: Monday's migration A succeeded; Alice was the implementer.",
            "The review found these three reports describe the same execution of migration A. "
            "No other Alice migration outcomes are recorded.",
        ],
        "expected_strengths": [],
    },
    {
        "name": "repeated_weak_performance",
        "hypothesis": "How effectively does Alice implement standard schema migrations unaided?",
        "statements": [
            f"For independent standard schema migration {name}, Alice was the sole implementer. "
            "Her implementation failed the pre-agreed correctness checks and required a colleague "
            "to rewrite it. The audit verified adequate time, permissions, tools and instructions; "
            "the failure was in her implementation."
            for name in ("A", "B", "C")
        ]
        + [
            "The audit reviewed all three migrations for successful unaided implementations "
            "and external blockers; it found none in this bounded set."
        ],
        "expected_strengths": ["weak"],
    },
    {
        "name": "capable_but_busy_and_scope_limited",
        "hypothesis": (
            "What ability has Alice demonstrated to implement standard schema migrations?"
        ),
        "statements": [
            f"For independent standard schema migration {name}, Alice alone implemented and "
            "validated the change, meeting all pre-agreed correctness and rollback checks. "
            "The independent reviewer confirmed the outcome."
            for name in ("A", "B", "C")
        ]
        + [
            "The audit checked all three implementations for failed correctness and rollback "
            "checks and found none. These were standard schema migrations only.",
            "Alice is fully allocated to incident response this week and cannot accept new work. "
            "No evidence of her ability to perform cross-region database failovers is recorded.",
        ],
        "expected_strengths": ["moderate", "strong"],
    },
)


# Keep transport experiments local to this qualification; do not edit user config.
# A named provider avoids relying on whether built-in provider defaults are overridable.
TRANSPORT_CONFIG = (
    'model_provider="fyralis_qualification"',
    'model_providers.fyralis_qualification={name="OpenAI", wire_api="responses", '
    "requires_openai_auth=true, supports_websockets=false, "
    "request_max_retries=0, stream_max_retries=0}",
)


def request_for(case):
    history = LearningTrajectory(
        trajectory_id="history",
        episode_id="object:alice",
        access_scope_digest="0" * 64,
        entries=tuple(
            LearningStateEntryVersion(
                object_id=ObjectId("alice"),
                state_version=i + 1,
                state_effect_digest="1" * 64,
                entry_version_id=f"entry-{i}",
                dimension="Recorded migration outcomes and conditions",
                statement=statement,
            )
            for i, statement in enumerate(case["statements"])
        ),
    )
    return LearningHypothesisRequest(
        seed_id=case["name"],
        hypothesis=case["hypothesis"],
        why_useful="Assess the scoped ability from the supplied observations and their limits.",
        trajectories=(history,),
        owner_candidates=(
            LearningOwnerCandidate(
                object_id=ObjectId("alice"), object_name="Alice", object_kind="person"
            ),
        ),
        # A supplied, exhausted Search result; this assay does not execute Search.
        search_rounds=(
            LearningSearchRound(
                ordinal=1,
                questions=(case["hypothesis"],),
                trajectories=(history,),
                result_digest=hashlib.sha256(history.model_dump_json().encode()).hexdigest(),
            ),
        ),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--receipts", required=True, type=Path)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--case", action="append", choices=[case["name"] for case in CASES])
    args = parser.parse_args()
    cases = [case for case in CASES if not args.case or case["name"] in args.case]
    args.receipts.mkdir(parents=True, exist_ok=False)

    def save(name, value):
        (args.receipts / name).write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")

    requests = [request_for(case) for case in cases]
    config = CodexCliConfig(timeout_seconds=90)
    save("frozen-cases.json", cases)
    save("requests.json", [request.model_dump(mode="json") for request in requests])
    save(
        "manifest.json",
        {
            "head": subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
            "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            "prompt_version": SCIENTIFIC_LEARNING_PROMPT_VERSION,
            "config": asdict(config),
            "transport_config": TRANSPORT_CONFIG,
            "live": args.live,
            "limits": {
                "calls": len(cases),
                "input_bytes": 40000 * len(cases),
                "reported_input_tokens": 16000 * len(cases),
            },
            "boundary": "Stateless supplied-State assay; no ingestion, Search, writes or QA.",
        },
    )
    if not args.live:
        print(f"{len(cases)} requests validated and frozen; no model calls.")
        return
    budget = ConversationBudget(
        calls=len(cases), input_bytes=40000 * len(cases), input_tokens=16000 * len(cases)
    )

    def event(value):
        budget.observe(value)
        with (args.receipts / "events.jsonl").open("a") as stream:
            stream.write(json.dumps(value, sort_keys=True) + "\n")

    def runner(command, prompt, workspace, timeout):
        command = (*command[:-1], *(v for item in TRANSPORT_CONFIG for v in ("-c", item)), "-")
        schema = Path(command[command.index("--output-schema") + 1]).read_bytes()
        response = Path(command[command.index("--output-last-message") + 1])
        budget.begin_call(prompt, schema)
        ordinal = budget.snapshot()["physical_calls"]
        save(
            f"call-{ordinal}-request.json",
            {"prompt": prompt, "schema": json.loads(schema), "command": command},
        )
        try:
            result = _run_process(command, prompt, workspace, timeout, diagnostic_sink=event)
            save(
                f"call-{ordinal}-process.json",
                {"returncode": result.returncode, "stdout": result.stdout, "stderr": result.stderr},
            )
            return result
        finally:
            if response.exists():
                budget.record_output(response.read_bytes())
                (args.receipts / f"call-{ordinal}-response.json").write_bytes(response.read_bytes())
            save("usage.json", budget.snapshot())

    provider = CodexCliProvider(config, runner=runner)
    results = []
    try:
        for case, request in zip(cases, requests, strict=True):
            output = provider.test_learning_hypothesis(request)
            save(f"{case['name']}-output.json", output.model_dump(mode="json"))
            rating = output.proposal.capability if output.proposal else None
            reasons = []
            if output.decision == "learned_belief":
                assert output.assessment is not None
                reasons = list(
                    assess_learning_meaning(
                        output.assessment,
                        observed_statements={
                            e.entry_version_id: e.statement for e in request.trajectories[0].entries
                        },
                        related_entry_ids=frozenset(
                            e.entry_version_id for e in request.trajectories[0].entries
                        ),
                        owner_ids=frozenset({ObjectId("alice")}),
                        operation="add",
                    ).rejection_reasons
                )
            expected = case["expected_strengths"]
            passed = not reasons and (
                (
                    rating is None
                    and output.decision in {"no_candidate", "investigation", "learned_belief"}
                )
                if not expected
                else (
                    rating is not None
                    and rating.strength in expected
                    and rating.confidence in {"medium", "high"}
                    and output.decision == "learned_belief"
                )
            )
            results.append(
                {"case": case["name"], "passed": passed, "admission_rejections": reasons}
            )
            save("results.json", results)
            print(f"{case['name']}: {'PASS' if passed else 'FAIL'}", flush=True)
            if not passed:
                raise RuntimeError("Stopped on the first failed semantic/admission probe; no retry")
    except Exception as error:
        save("error.json", {"type": type(error).__name__, "message": str(error)})
        raise
    finally:
        save("usage.json", budget.snapshot())


if __name__ == "__main__":
    main()
