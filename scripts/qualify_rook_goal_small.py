#!/usr/bin/env python3
"""Small live Goal -> Gap -> Next qualification over a completed Rook clone."""

import argparse
import hashlib
import json
import subprocess
import time
import traceback
from datetime import UTC, datetime
from pathlib import Path

import psycopg

from fyralis.answering import GoalNextResolveRequest
from fyralis.app import GoalDeclarationGrant, GoalDeclarationService, compose_runtime
from fyralis.app.goal_declarations import CreateGoalRequest, GoalDeclarationDenied
from fyralis.evidence import (
    EvidenceCandidate,
    EvidenceKind,
    EvidenceLedger,
    RevisionCapability,
    SourceDescriptor,
)
from fyralis.foundation import (
    AccessLabel,
    FrozenClock,
    ObjectId,
    PrincipalContext,
    PrincipalId,
    SourceInstanceId,
    TenantId,
)
from fyralis.objects import BindEvidenceRequest, Mention, ObjectRegistry
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.codex_transport import _run_process
from fyralis.providers.conversation_usage import ConversationBudget
from fyralis_evaluation.goals.gap_cases import gap_config
from scripts.qualify_capability_learning import TRANSPORT_CONFIG

DATABASE = "fyralis_rook_goal_small_20260919"
TENANT = TenantId("rook-shared48")
OWNER = ObjectId("obj_d5ad5e4e04c09d564b497e5e75525502")
HARBOR = ObjectId("obj_2fa44698610364021e5f6300f4c7a891")
JUNIPER = ObjectId("obj_6930055baed617dc4cac1b53a0b49572")
ACTOR = ObjectId("obj_313ba3a10359f3098458f547024c0df8")  # Grace Liu
DESIRED_STATE = (
    "By September 15, 2026, Rook Systems has a written, customer-acknowledged answer for "
    "Juniper Fleet covering deletion of retained copies and backup purge timing for Harbor, "
    "while preserving the already accepted shadow-pilot scope and its recorded limitations."
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--receipts", type=Path, required=True)
    parser.add_argument("--database", default=DATABASE)
    parser.add_argument("--desired-state", default=DESIRED_STATE)
    parser.add_argument("--grounded-object-id", action="append", default=[])
    parser.add_argument("--expected-next-type", choices=("question", "action", "goal"))
    parser.add_argument("--command-prefix", default="rook-small")
    parser.add_argument(
        "--assessment-time",
        help="Optional ISO-8601 instant used to assess historical fixtures at their own time.",
    )
    parser.add_argument(
        "--context-evidence",
        help="Optional current synthetic source record staged before the measured Goal flow.",
    )
    args = parser.parse_args()
    root = args.receipts.resolve()
    root.mkdir(parents=True, exist_ok=False)

    def save(name: str, value: object) -> None:
        if hasattr(value, "model_dump"):
            value = value.model_dump(mode="json")
        (root / name).write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")

    budget = ConversationBudget(calls=4, input_bytes=750_000, input_tokens=200_000)

    def event(value: dict[str, object]) -> None:
        budget.observe(value)
        with (root / "events.jsonl").open("a") as stream:
            stream.write(json.dumps(value, sort_keys=True) + "\n")

    def runner(command, prompt, workspace, timeout, environment=None, abort=None):
        command = (*command[:-1], *(v for item in TRANSPORT_CONFIG for v in ("-c", item)), "-")
        schema_path = Path(command[command.index("--output-schema") + 1])
        response_path = Path(command[command.index("--output-last-message") + 1])
        budget.begin_call(prompt, schema_path.read_bytes())
        ordinal = budget.snapshot()["physical_calls"]
        save(
            f"call-{ordinal:02d}-request.json",
            {
                "command": command,
                "prompt": prompt,
                "schema": json.loads(schema_path.read_text()),
                "timeout_seconds": timeout,
            },
        )
        started = time.monotonic()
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
                f"call-{ordinal:02d}-process.json",
                {
                    "returncode": result.returncode,
                    "stdout": result.stdout,
                    "stderr": result.stderr,
                    "elapsed_seconds": time.monotonic() - started,
                },
            )
            return result
        finally:
            if response_path.exists():
                response = response_path.read_bytes()
                (root / f"call-{ordinal:02d}-response.json").write_bytes(response)
                budget.record_output(response)
            save("usage.json", budget.snapshot())

    dsn = f"postgresql:///{args.database}"

    def connect():
        return psycopg.connect(dsn)

    def counts() -> dict[str, int]:
        with connect() as connection:
            result = {}
            for name, table in {
                "evidence": "evidence.items",
                "objects": "objects.objects",
                "state_versions": "semantic_runs.object_local_state_entry_versions",
                "goals": "semantic_runs.goal_versions",
                "gap_assessments": "semantic_runs.goal_gap_assessments",
                "next_runs": "semantic_runs.goal_next_runs",
            }.items():
                result[name] = connection.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
            return result

    model = CodexCliProvider(
        CodexCliConfig(model="gpt-5.6-sol", reasoning_effort="medium", timeout_seconds=240),
        runner=runner,
        tool_runner=runner,
        mcp_event_sink=event,
        mcp_tool_result_sink=event,
    )
    config = gap_config()
    clock = (
        FrozenClock(datetime.fromisoformat(args.assessment_time)) if args.assessment_time else None
    )
    app = compose_runtime(
        connect,
        model,
        clock=clock,
        assimilation_batch_size=20,
        goal_gap_config=config,
        goal_declaration_authorizer=lambda principal, owner: (
            GoalDeclarationGrant(actor_object_id=ACTOR) if owner == OWNER else None
        ),
        goal_gap_authorizer=lambda principal, goal: True,
        goal_gap_reader_authorizer=lambda principal, goal: True,
        goal_next_authorizer=lambda principal, goal: True,
        goal_next_inquiry_authorizer=lambda principal, goal: True,
    )
    principal = PrincipalContext(
        tenant_id=TENANT,
        principal_id=PrincipalId("rook-goal-small-operator"),
        policy_version=1,
    )
    grounded_object_ids = (
        tuple(ObjectId(value) for value in args.grounded_object_id)
        if args.grounded_object_id
        else (HARBOR, JUNIPER)
    )
    staged_context_evidence_id = None
    if args.context_evidence:
        source_id = SourceInstanceId(args.command_prefix + "-context")
        ledger = EvidenceLedger(connect, clock=clock)
        ledger.register_source(
            SourceDescriptor(
                tenant_id=TENANT,
                source_instance_id=source_id,
                descriptor_version=1,
                source_type="synthetic",
                semantic_role="Current qualification fixture record",
                authority_notes="Synthetic record; authoritative only for the stated test facts.",
                freshness_notes="Created immediately before this bounded qualification.",
                revision_capability=RevisionCapability.IMMUTABLE_EVENT,
            )
        )
        instant = clock.now() if clock is not None else datetime.now(UTC)
        staged = ledger.append(
            EvidenceCandidate(
                tenant_id=TENANT,
                source_instance_id=source_id,
                source_item_key="current-context",
                revision_key="1",
                kind=EvidenceKind.MESSAGE,
                content=args.context_evidence,
                source_created_at=instant,
                source_updated_at=instant,
                source_locator=f"synthetic://{source_id}/current-context",
                access=AccessLabel(tenant_id=TENANT),
            ),
            args.command_prefix + "-context-evidence",
        ).evidence
        registry = ObjectRegistry(connect, ledger, clock=clock)
        for index, object_id in enumerate((OWNER, *grounded_object_ids)):
            object_record = registry.get(TENANT, object_id, principal)
            assert object_record is not None
            start = args.context_evidence.index(object_record.canonical_name)
            registry.bind(
                BindEvidenceRequest(
                    tenant_id=TENANT,
                    evidence_id=staged.evidence_id,
                    mention=Mention(
                        text=object_record.canonical_name,
                        start=start,
                        end=start + len(object_record.canonical_name),
                    ),
                    resolver_version="exact-v1",
                    principal=principal,
                ),
                f"{args.command_prefix}-context-bind-{index}",
            )
        staged_context_evidence_id = str(staged.evidence_id)
        save("context-evidence.json", staged)
    before = counts()
    save("counts-before.json", before)
    save(
        "manifest.json",
        {
            "source_database": "fyralis_rook238_d6f74275d6",
            "database": args.database,
            "database_preserved": True,
            "tenant": TENANT,
            "candidate_head": subprocess.check_output(
                ["git", "rev-parse", "HEAD"], text=True
            ).strip(),
            "model": "gpt-5.6-sol",
            "reasoning_effort": "medium",
            "hard_physical_call_limit": 4,
            "reported_input_token_threshold": 200_000,
            "assimilation_batch_size": 20,
            "ingestion_executed": False,
            "boundary": (
                "Current Goal, Gap, Search, citation and Next behavior over a clone of the "
                "completed 238-record Rook database. Existing identity and State are inherited."
            ),
            "desired_state": args.desired_state,
            "assessment_time": args.assessment_time,
            "staged_context_evidence_id": staged_context_evidence_id,
            "staged_context_evidence": args.context_evidence,
            "expected_next_type": args.expected_next_type,
            "transport": TRANSPORT_CONFIG,
            "source_sha256": {
                name: hashlib.sha256(Path(name).read_bytes()).hexdigest()
                for name in (
                    "scripts/qualify_rook_goal_small.py",
                    "src/fyralis/semantic_loop/runtime.py",
                )
            },
        },
    )
    (root / "qualification-script.py").write_bytes(Path(__file__).read_bytes())
    runtime_source = root / "runtime-source" / "src/fyralis/semantic_loop/runtime.py"
    runtime_source.parent.mkdir(parents=True)
    runtime_source.write_bytes(Path("src/fyralis/semantic_loop/runtime.py").read_bytes())
    (root / "source.patch").write_text(
        subprocess.check_output(
            [
                "git",
                "diff",
                "--",
                "src/fyralis/semantic_loop/runtime.py",
                "scripts/qualify_rook_goal_small.py",
            ],
            text=True,
        )
    )

    stage = "declaration"
    try:
        request = CreateGoalRequest(
            command_id=args.command_prefix + "-goal-v1",
            owner_object_id=OWNER,
            desired_state=args.desired_state,
            grounded_object_ids=grounded_object_ids,
        )
        declared = app.goal_declarations.create(principal, request)
        save("goal.json", declared)
        calls = budget.snapshot()["physical_calls"]
        replay = app.goal_declarations.create(principal, request)
        assert replay.replayed and replay.goal == declared.goal
        assert budget.snapshot()["physical_calls"] == calls
        save("goal-replay.json", replay)

        denied = GoalDeclarationService(connect)
        try:
            denied.create(
                principal,
                request.model_copy(update={"command_id": args.command_prefix + "-goal-denied"}),
            )
        except GoalDeclarationDenied as error:
            save("permission-denial.json", {"passed": True, "error": str(error)})
        else:
            raise AssertionError("unauthorized declaration was accepted")

        stage = "gap"
        gap_status = app.goal_gaps.refresh(
            principal, declared.goal.goal_id, args.command_prefix + "-gap-v1"
        )
        assert gap_status.status == "completed" and gap_status.assessment_id
        gap = app.goal_gaps.get(principal, declared.goal.goal_id)
        assert gap.current_gap.freshness == "current" and gap.current_gap.answer is not None
        assert gap.current_gap.conditions, "Gap structured conditions were rejected or empty"
        save("gap-status.json", gap_status)
        save("gap.json", gap)
        declaration_id = str(declared.evidence_id)
        gap_citations = {
            str(citation.evidence_id)
            for segment in gap.current_gap.answer.segments
            for citation in segment.citations
        }
        assert gap_citations - {declaration_id}, "Gap cited no original Rook Evidence"

        stage = "next"
        command = GoalNextResolveRequest(
            command_id=args.command_prefix + "-next-v1",
            expected_goal_version_id=declared.goal.version_id,
            expected_gap_assessment_id=gap_status.assessment_id,
        )
        next_result = app.goal_next.resolve(principal, declared.goal.goal_id, command)
        assert next_result.status == "completed" and next_result.answer is not None
        assert next_result.answer.goal_next is not None
        recommendation = next_result.answer.goal_next.recommendation
        assert recommendation is not None
        if args.expected_next_type is not None:
            assert recommendation.type == args.expected_next_type
        condition_ids = {item.condition_id for item in gap.current_gap.conditions}
        target_condition_ids = tuple(getattr(recommendation, "target_condition_ids", ()))
        if recommendation.type in {"action", "goal"}:
            assert target_condition_ids
            assert set(target_condition_ids) <= condition_ids
        save("next.json", next_result)
        calls = budget.snapshot()["physical_calls"]
        next_replay = app.goal_next.resolve(principal, declared.goal.goal_id, command)
        assert next_replay.replayed and next_replay.answer == next_result.answer
        assert budget.snapshot()["physical_calls"] == calls
        save("next-replay.json", next_replay)

        after = counts()
        save("counts-after.json", after)
        assert after["objects"] == before["objects"]
        assert after["state_versions"] == before["state_versions"]
        assert after["evidence"] == before["evidence"] + 1
        assert after["goals"] == before["goals"] + 1
        assert after["gap_assessments"] == before["gap_assessments"] + 1
        assert after["next_runs"] == before["next_runs"] + 1
        save(
            "checks.json",
            {
                "goal_external_creation": True,
                "goal_exact_replay_zero_calls": True,
                "permission_denial": True,
                "gap_current": True,
                "gap_original_evidence_citations": sorted(gap_citations - {declaration_id}),
                "next_completed": True,
                "next_type": next_result.answer.goal_next.recommendation.type
                if next_result.answer.goal_next.recommendation
                else None,
                "gap_condition_ids": sorted(condition_ids),
                "next_target_condition_ids": list(target_condition_ids),
                "next_targets_current_gap_conditions": (
                    bool(target_condition_ids) and set(target_condition_ids) <= condition_ids
                ),
                "next_exact_replay_zero_calls": True,
                "objects_unchanged": True,
                "state_history_unchanged": True,
            },
        )
    except Exception as error:
        save(
            "failure.json",
            {
                "stage": stage,
                "type": type(error).__name__,
                "message": str(error),
                "traceback": traceback.format_exc(),
            },
        )
        raise
    finally:
        save("usage.json", budget.snapshot())


if __name__ == "__main__":
    main()
