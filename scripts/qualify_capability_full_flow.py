"""One isolated source-to-capability-to-advisory lifecycle; stop on first failed gate."""

import argparse
import json
import os
import subprocess
import uuid
from datetime import UTC, datetime
from pathlib import Path

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo

from fyralis.answering import QuestionRequest
from fyralis.app import compose_runtime
from fyralis.app.goal_declarations import CreateGoalRequest, GoalDeclarationGrant
from fyralis.app.source_trial import (
    TrialImportLimitsV1,
    TrialLiveThinkControllerV1,
    TrialSourceImporterV1,
    TrialThinkControlsV1,
    TrialThinkPlannerV1,
)
from fyralis.foundation import FrozenClock, ObjectId, PrincipalContext, PrincipalId, RunId
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.codex_transport import _run_process
from fyralis.providers.conversation_usage import ConversationBudget
from scripts.migrate import apply_migrations
from scripts.qualify_capability_learning import TRANSPORT_CONFIG
from tests.app.test_capability_advisory import CapabilityModel
from tests.app.test_company_sources import sha
from tests.support.app_source_trial_postgres import _slack_observation, _spool


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--receipts", type=Path, required=True)
    args = parser.parse_args()
    root = args.receipts.resolve()
    root.mkdir(parents=True, exist_ok=False)

    def save(name, value):
        if hasattr(value, "model_dump"):
            value = value.model_dump(mode="json")
        (root / name).write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")

    budget = ConversationBudget(calls=24, input_bytes=2_000_000, input_tokens=200_000)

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
                raw = response.read_bytes()
                budget.record_output(raw)
                (root / f"call-{n:02d}-response.json").write_bytes(raw)
            save("usage.json", budget.snapshot())

    model = (
        CodexCliProvider(
            CodexCliConfig(timeout_seconds=90),
            runner=runner,
            tool_runner=runner,
            mcp_event_sink=event,
            mcp_tool_result_sink=event,
        )
        if args.live
        else CapabilityModel()
    )
    dbname = "fyralis_capability_" + uuid.uuid4().hex[:12]
    admin_dsn = os.environ.get("FYRALIS_TEST_ADMIN_DSN", "postgresql:///postgres")
    save(
        "manifest.json",
        {
            "database": dbname,
            "preserved": True,
            "live": args.live,
            "head": subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
            "script_sha256": sha(Path(__file__)),
            "max_invocations": 24,
            "reported_input_token_threshold": 200000,
            "timeout_seconds": 90,
            "transport_config": TRANSPORT_CONFIG,
            "boundary": (
                "Two synthetic captures; correction is imported only after initial advisory replay."
            ),
        },
    )
    with psycopg.connect(admin_dsn, autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(dbname)))
    dsn = make_conninfo(admin_dsn, dbname=dbname)

    def connect():
        return psycopg.connect(dsn)

    with connect() as conn:
        apply_migrations(conn)
    clock = FrozenClock(datetime(2026, 9, 16, 12, tzinfo=UTC))
    observations = []
    for i in range(20):
        observation = _slack_observation(i)
        text = (
            f"Delivery audit {i}: the prior deployment channel C1 delivered release "
            f"{i - 10} notice claim is corrected. That timestamp measured queue acceptance, "
            "not arrival. Actual delivery was delayed by twenty minutes despite normal access. "
            "This is a correction of the earlier claimed outcome, not an access-repair incident."
            if i >= 10
            else "Deployment channel C1 is currently unavailable while access is repaired."
            if i == 9
            else (
                f"Deployment channel C1 delivered release {i} notice "
                "to responders within one minute. "
                "The release has its own independently measured delivery outcome."
            )
        )
        text = (
            "In this report, deployment channel C1 means the Slack channel launches "
            "with Slack channel ID C1. " + text
        )
        observations.append(
            observation.model_copy(
                update={"payload": observation.payload.model_copy(update={"text": text})}
            )
        )
    save("sources.json", [o.model_dump(mode="json") for o in observations])

    def import_phase(name, records):
        spool = _spool(root / name, tuple(records))
        imported_path, plan_path = root / f"{name}-import.json", root / f"{name}-plan.json"
        imported = TrialSourceImporterV1(connect, clock=clock).run(
            (spool,), imported_path, limits=TrialImportLimitsV1(assimilation_batch_size=2)
        )
        plan = TrialThinkPlannerV1(connect).freeze(
            imported_path,
            sha(imported_path),
            TrialThinkControlsV1(
                assimilation_batch_size=2, rendered_prompt_character_limit=100_000
            ),
            plan_path,
        )
        assert imported.evidence_count == plan.evidence_count == 10
        assert len(plan.batches) == 5
        return imported, plan_path, plan

    imported, plan_path, plan = import_phase("initial", observations[:10])
    with connect() as conn:
        contents = conn.execute(
            "SELECT content FROM evidence.items WHERE tenant_id=%s", (str(imported.tenant_id),)
        ).fetchall()
    assert len(contents) == 10 and not any("Delivery audit " in row[0] for row in contents)
    save(
        "phase-isolation-initial.json",
        {
            "evidence_count": len(contents),
            "correction_evidence_present": False,
            "planned_batches": len(plan.batches),
        },
    )
    controller = TrialLiveThinkControllerV1(connect, clock=clock, model=model)
    stage = "initial_ingestion"
    try:
        result = controller.run(
            plan_path,
            sha(plan_path),
            root / "think.json",
            data_egress_acknowledged=True,
            acknowledged_physical_call_ceiling=plan.physical_call_ceiling,
            batch_limit=5,
        )
        assert result.completed_batches == 5, result
        with connect() as conn:
            row = conn.execute(
                "SELECT object_id FROM objects.objects WHERE tenant_id=%s "
                "AND object_kind='person' LIMIT 1",
                (str(imported.tenant_id),),
            ).fetchone()
            assert row is not None, "Source identity did not bind a person"
            actor = ObjectId(row[0])
        app = compose_runtime(
            connect,
            model,
            scientific_learning_model=model,
            clock=clock,
            goal_declaration_authorizer=lambda principal, owner: (
                GoalDeclarationGrant(
                    actor_object_id=actor, required_compartments=principal.compartments
                )
                if owner == actor
                else None
            ),
        )
        principal = PrincipalContext(
            tenant_id=imported.tenant_id,
            principal_id=PrincipalId("source-trial-live-think"),
            policy_version=1,
        )
        stage = "initial_learning"
        learning = app.learning_worker.run_once(principal)
        save("learning-initial.json", learning)
        assert learning["status"] == "completed", learning
        with connect() as conn:
            initial = conn.execute(
                "SELECT entry_version_id,entry_id,statement,capability "
                "FROM semantic_runs.object_local_state_entry_versions WHERE capability IS NOT NULL"
            ).fetchall()
        save("capability-initial.json", initial)
        assert initial, "Learning did not publish a capability; stop without forcing one"
        stage = "explicit_goal_and_advisory"
        goal = app.goal_declarations.create(
            principal,
            CreateGoalRequest(
                command_id="release-notices-goal",
                owner_object_id=actor,
                desired_state="Ensure release notices reach responders promptly.",
            ),
        )
        save("goal.json", goal)
        question = QuestionRequest(
            tenant_id=imported.tenant_id,
            principal=principal,
            question_run_id=RunId("capability-advisory"),
            goal_id=goal.goal.goal_id,
            question=(
                "Which deployment channel can route release notices and is it currently usable?"
            ),
        )
        answer = app.answering.ask_with_receipt(question)
        save("answer-initial.json", answer)
        assert answer.answer.searches > 0, "No actual Evidence Search occurred"
        assert answer.receipt.state_entry_ids
        app.answering.reauthorize(principal, answer)
        before = budget.snapshot()["physical_calls"]
        assert app.answering.ask(question).replayed
        assert budget.snapshot()["physical_calls"] == before
        stage = "contrary_ingestion"
        later_import, plan_path, plan = import_phase("correction", observations[10:])
        assert later_import.tenant_id == imported.tenant_id
        with connect() as conn:
            contents = conn.execute(
                "SELECT content FROM evidence.items WHERE tenant_id=%s", (str(imported.tenant_id),)
            ).fetchall()
        corrections = sum("Delivery audit " in row[0] for row in contents)
        assert corrections == 10
        save(
            "phase-isolation-correction.json",
            {
                "correction_evidence_count": corrections,
                "initial_advisory_replayed_before_import": True,
                "planned_batches": len(plan.batches),
            },
        )
        controller.run(
            plan_path,
            sha(plan_path),
            root / "think-later.json",
            data_egress_acknowledged=True,
            acknowledged_physical_call_ceiling=plan.physical_call_ceiling,
        )
        stage = "reassessment"
        maintenance = app.learning_worker.run_once(principal)
        save("learning-later.json", maintenance)
        assert maintenance["status"] == "completed", maintenance
        with connect() as conn:
            history = conn.execute(
                "SELECT entry_version_id,entry_id,statement,capability, "
                "predecessor_version_id FROM semantic_runs.object_local_state_entry_versions "
                "WHERE entry_id=ANY(%s) ORDER BY entry_version",
                ([r[1] for r in initial],),
            ).fetchall()
        save("capability-history.json", history)
        assert any(r[4] in {x[0] for x in initial} for r in history), (
            "No capability revision or closure"
        )
        stage = "updated_advisory_and_replay"
        current = question.model_copy(
            update={"question_run_id": RunId("capability-advisory-current")}
        )
        latest = app.answering.ask_with_receipt(current)
        save("answer-current.json", latest)
        app.answering.reauthorize(principal, latest)
        before = budget.snapshot()["physical_calls"]
        assert app.answering.ask(current).replayed
        assert budget.snapshot()["physical_calls"] == before
        save(
            "result.json",
            {"status": "mechanical_gates_passed", "manual_review_required": args.live},
        )
    except Exception as error:
        save("failure.json", {"stage": stage, "type": type(error).__name__, "message": str(error)})
        raise
    finally:
        save("usage.json", budget.snapshot())


if __name__ == "__main__":
    main()
