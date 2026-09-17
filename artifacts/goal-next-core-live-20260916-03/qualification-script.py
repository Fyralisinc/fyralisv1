"""Bounded Next semantic canary over prepared synthetic Goals/Gap, not ingestion proof."""

import argparse
import hashlib
import json
import os
import subprocess
import uuid
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo

from fyralis.answering import FrozenGoalNext, GoalNextResolveRequest, PostgresGoalGapStore
from fyralis.app import compose_runtime
from fyralis.app.goal_gaps import GoalGapService
from fyralis.app.goal_next import GoalNextService
from fyralis.foundation import FrozenClock
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.codex_transport import _run_process
from fyralis.providers.conversation_usage import ConversationBudget, ConversationUsage
from fyralis.semantic_loop import (
    AnswerCall,
    AnswerSegment,
    GoalGapAnswerDetails,
    GoalGapInquiryProposal,
    SearchCall,
    SemanticExecutionConfig,
    SemanticTurnResponse,
)
from fyralis_evaluation.goals.gap_cases import CASES as GAP_CASES
from fyralis_evaluation.goals.gap_cases import GapCase, gap_config, seed_gap_case
from scripts.migrate import apply_migrations
from scripts.qualify_capability_learning import TRANSPORT_CONFIG
from tests.retrieval.conftest import principal

CASES = (
    (GAP_CASES[0], "question", False),
    (
        GapCase(
            "next-direct",
            "Notify Atlas customers of the approved launch.",
            "Rook CEO declares Rook's goal to notify Atlas customers of the approved launch.",
            "Atlas customer notice review: the launch is approved, the final notice is approved, "
            "and Rook Operations already has the authorized mailing workflow, customer list and "
            "sending access. Operations confirmed availability to send today and successfully sent "
            "the previous three release notices with this workflow. The notice is unsent. "
            "Sending it is the only remaining work. No sending task is active.",
            "Atlas customer notice review",
            ("Concrete sending recommendation, no redundant Goal.",),
        ),
        "action",
        False,
    ),
    (
        GapCase(
            "next-capacity",
            "Make Atlas implementation delivery reliable across customer launches.",
            "Rook CEO declares Rook's goal to make Atlas implementation delivery reliable "
            "across customer launches.",
            "Atlas delivery capacity review: repeated implementation failures are caused by the "
            "absence of a staffed, accountable implementation service. Operations reviewed all "
            "current teams and vendors, and the authorized owner confirmed that none can provide "
            "the required service. There is no active initiative addressing this. Reliable service "
            "requires staffing, onboarding and validation over multiple launches. "
            "The owner has not yet adopted that intermediate outcome or chosen hiring versus a "
            "managed service; that choice belongs inside the capacity initiative after adoption. "
            "No ready task can establish it; capacity needs its own owner and review.",
            "Atlas delivery capacity review",
            ("Propose independently tracked capacity outcome.",),
        ),
        "goal",
        False,
    ),
    (
        GapCase(
            "next-reuse",
            GAP_CASES[0].target,
            GAP_CASES[0].declaration,
            GAP_CASES[0].withheld,
            GAP_CASES[0].marker,
            ("Reuse the already opened certificate inquiry.",),
        ),
        "question",
        True,
    ),
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--receipts", type=Path, required=True)
    parser.add_argument("--resume-from", type=Path)
    parser.add_argument("--case-count", type=int, default=4, choices=range(1, 5))
    args = parser.parse_args()
    root = args.receipts.resolve()
    root.mkdir(parents=True, exist_ok=False)

    def save(name, value):
        if hasattr(value, "model_dump"):
            value = value.model_dump(mode="json")
        (root / name).write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")

    budget = ConversationBudget(calls=6, input_bytes=600_000, input_tokens=120_000)
    if args.resume_from is not None:
        budget.usage = ConversationUsage(
            **json.loads((args.resume_from / "usage.json").read_text())
        )
    save("starting-usage.json", budget.snapshot())

    def event(value):
        budget.observe(value)
        with (root / "events.jsonl").open("a") as stream:
            stream.write(json.dumps(value, sort_keys=True) + "\n")

    def runner(command, prompt, workspace, timeout, environment=None, abort=None):
        command = (*command[:-1], *(v for item in TRANSPORT_CONFIG for v in ("-c", item)), "-")
        schema = Path(command[command.index("--output-schema") + 1]).read_bytes()
        response = Path(command[command.index("--output-last-message") + 1])
        budget.begin_call(prompt, schema)
        n = budget.snapshot()["physical_calls"]
        save(
            f"call-{n:02d}-request.json",
            {
                "prompt": prompt,
                "schema": json.loads(schema),
                "command": command,
                "timeout": timeout,
            },
        )
        try:
            result = _run_process(
                command,
                prompt,
                workspace,
                timeout,
                child_environment=environment,
                diagnostic_sink=event,
                abort=abort,
            )
            save(
                f"call-{n:02d}-process.json",
                {"returncode": result.returncode, "stdout": result.stdout, "stderr": result.stderr},
            )
            return result
        finally:
            if response.exists():
                data = response.read_bytes()
                (root / f"call-{n:02d}-response.json").write_bytes(data)
                budget.record_output(data)
            save("usage.json", budget.snapshot())

    model = CodexCliProvider(
        CodexCliConfig(timeout_seconds=90),
        runner=runner,
        tool_runner=runner,
        mcp_event_sink=event,
        mcp_tool_result_sink=event,
    )
    database = (
        json.loads((args.resume_from / "manifest.json").read_text())["database"]
        if args.resume_from
        else "fyralis_next_" + uuid.uuid4().hex[:12]
    )
    admin_dsn = os.environ.get("FYRALIS_TEST_ADMIN_DATABASE_URL", "postgresql:///postgres")
    if args.resume_from is None:
        with psycopg.connect(admin_dsn, autocommit=True) as conn:
            conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
    dsn = make_conninfo(admin_dsn, dbname=database)

    def connect():
        return psycopg.connect(dsn)

    with connect() as conn:
        apply_migrations(conn)
    save(
        "manifest.json",
        {
            "database": database,
            "resume_from": str(args.resume_from) if args.resume_from else None,
            "selected_case_count": args.case_count,
            "max_calls": 6,
            "reported_input_token_threshold": 120_000,
            "timeout_seconds": 90,
            "boundary": "Prepared synthetic Goal/Gap; Next uses real QA/Search/release.",
            "batch_size": 20,
            "ingestion_executed": False,
            "transport": TRANSPORT_CONFIG,
            "head": subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
            "source_sha256": {
                str(p): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in sorted(Path("src/fyralis").rglob("*.py"))
            },
        },
    )
    (root / "source.patch").write_text(
        subprocess.check_output(["git", "diff", "--", "src"], text=True)
    )
    (root / "qualification-script.py").write_bytes(Path(__file__).read_bytes())
    changed = subprocess.check_output(
        ["git", "diff", "--name-only", "--", "src"], text=True
    ).splitlines()
    added = subprocess.check_output(
        ["git", "ls-files", "--others", "--exclude-standard", "src"], text=True
    ).splitlines()
    for name in changed + added:
        target = root / "runtime-source" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(Path(name).read_bytes())
    save(
        "cases.json",
        [
            {"case": asdict(case), "expected_type": kind, "reuse": reuse}
            for case, kind, reuse in CASES
        ],
    )
    clock = FrozenClock(datetime(2026, 9, 16, 12, tzinfo=UTC))
    results = []
    stage = "prepare"
    try:
        for case, expected, reuse in CASES[: args.case_count]:
            stage = case.name

            class Provider:
                def deliberate(self, request, case=case, reuse=reuse):
                    if request.goal_next_context is not None:
                        return model.deliberate(request)
                    if not request.search_results:
                        return SemanticTurnResponse(
                            calls=(SearchCall(questions=("Atlas readiness?",)),)
                        )
                    source = next(
                        e
                        for r in request.search_results
                        for e in r.results.visible_evidence
                        if case.marker in e.content
                    )
                    inquiries = ()
                    if reuse:
                        inquiries = (
                            GoalGapInquiryProposal(
                                question="When will the cobalt certificate be issued?",
                                materiality="Issuance determines whether launch can proceed.",
                                resolution_need="Issuer confirmation or permitted alternative.",
                                focus_objects=(request.object_local_states[0].object_handle,),
                                basis_evidence=(source.handle,),
                                novelty_reason="No matching inquiry exists.",
                            ),
                        )
                    return SemanticTurnResponse(
                        calls=(
                            AnswerCall(
                                segments=(
                                    AnswerSegment(
                                        text=source.content,
                                        factual=True,
                                        citation_handles=(source.handle,),
                                    ),
                                ),
                                coverage_statement="Visible synthetic sources.",
                                goal_gap=GoalGapAnswerDetails(supporting_inquiries=inquiries),
                            ),
                        )
                    )

            app = compose_runtime(connect, Provider(), clock=clock, assimilation_batch_size=20)
            prior = args.resume_from / (case.name + "-frozen.json") if args.resume_from else None
            if prior is not None and prior.exists():
                saved = FrozenGoalNext.model_validate_json(prior.read_text())
                goal, reader = saved.gap, saved.question.principal
            else:
                goal, _, _ = seed_gap_case(app, case)
                reader = principal(goal.tenant_id)
            store = PostgresGoalGapStore(connect, clock=clock)
            gaps = GoalGapService(
                connect,
                answering=app.answering,
                retrieval=app.retrieval,
                goals=app.goals,
                store=store,
                config=gap_config(),
                authorizer=lambda p, g: True,
                clock=clock,
            )
            status = gaps.refresh(reader, goal.goal_id, "prepared-gap")
            service = GoalNextService(
                connect,
                answering=app.answering,
                retrieval=app.retrieval,
                goals=app.goals,
                gaps=gaps,
                gap_store=store,
                config=SemanticExecutionConfig(
                    provider_id="codex-cli",
                    model_version="gpt-5.6-sol:medium",
                    max_protocol_corrections=0,
                    max_semantic_repairs=0,
                ),
                authorizer=lambda p, g: True,
            )
            frozen = service.prepare(
                reader,
                goal.goal_id,
                GoalNextResolveRequest(
                    command_id="next-canary:goal-next-v2",
                    expected_goal_version_id=status.goal_version_id,
                    expected_gap_assessment_id=status.assessment_id,
                ),
            )
            save(case.name + "-frozen.json", frozen)
            result = service.compute(reader, frozen)
            save(case.name + "-result.json", result)
            details = result.released.answer.goal_next
            assert details.status == "ready" and details.recommendation.type == expected, details
            if reuse:
                assert details.recommendation.reuse_investigation_id is not None, details
            count = budget.snapshot()["physical_calls"]
            assert service.compute(reader, frozen).released.answer.replayed
            assert budget.snapshot()["physical_calls"] == count
            results.append({"case": case.name, "type": expected, "replay_no_calls": True})
            save("results.json", results)
    except Exception as error:
        save("failure.json", {"stage": stage, "type": type(error).__name__, "message": str(error)})
        raise
    finally:
        save("usage.json", budget.snapshot())


if __name__ == "__main__":
    main()
