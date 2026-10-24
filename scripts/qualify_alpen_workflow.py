"""Opt-in fresh live model over the complete controlled Alpen workflow.

Only localhost Slack and empty owned native records are used. Simulated provider participants
are explicitly controlled fixtures, not actual Alpen employees or reviewers. Preserve model,
source, tool, failure and database retirement receipts; never touch a historical company run.
"""

import argparse
import json
import os
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo

from fyralis.providers import CodexWorkModel
from fyralis.providers.codex_transport import CodexCliConfig
from scripts.migrate import apply_migrations
from tests.support.alpen_work import CASE, AlpenWorkflow, P
from tests.tools.test_slack_work import slack


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--allow-live", required=True, action="store_true")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--max-model-calls", type=int, default=48, choices=range(1, 49))
    parser.add_argument("--model", default="gpt-6-sol")
    args = parser.parse_args()
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)

    def receipt(event, **details):
        payload = {"at": datetime.now(UTC).isoformat(), "event": event, **details}
        with (root / "events.jsonl").open("a") as stream:
            stream.write(json.dumps(payload, sort_keys=True) + "\n")
            stream.flush()
            os.fsync(stream.fileno())
        print(event, details.get("status", ""), flush=True)

    live = CodexWorkModel(
        CodexCliConfig(model=args.model, reasoning_effort="medium", timeout_seconds=120),
        diagnostic_sink=lambda value: receipt("model_transport", payload=value),
    )

    class ObservedModel:
        def next(self, context):
            number = context.frame.model_calls
            (root / f"context-{number:03d}.json").write_text(context.model_dump_json(indent=2))
            receipt("model_contact", number=number)
            try:
                decision = live.next(context)
            except Exception as error:
                receipt("model_failure", error_type=type(error).__name__, message=str(error)[:2000])
                raise
            receipt(
                "model_decision",
                number=number,
                decision=decision.model_dump(mode="json"),
                usage=live.provider.consume_reported_usage(),
            )
            return decision

    admin_dsn = os.environ.get("FYRALIS_TEST_ADMIN_DSN", "postgresql:///postgres")
    name = "fyralis_alpen_workflow_" + uuid4().hex[:12]
    with psycopg.connect(admin_dsn, autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
        oid = admin.execute("SELECT oid FROM pg_database WHERE datname=%s", (name,)).fetchone()[0]
    dsn = make_conninfo(admin_dsn, dbname=name)
    receipt("database_created", database=name, oid=oid, source="empty, no company copy")
    remote_context = slack.__wrapped__()
    workflow = None
    remote = None
    success = False
    export_complete = False
    try:
        with psycopg.connect(dsn) as conn:
            apply_migrations(conn)
        remote, url = next(remote_context)
        workflow = AlpenWorkflow(
            lambda: psycopg.connect(dsn),
            root / "packet",
            remote,
            url,
            ObservedModel(),
            model_limit=args.max_model_calls,
        )
        frame = workflow.start("live-alpen-" + uuid4().hex[:10])
        receipt("admitted", request=frame.request.model_dump(mode="json"))
        report_replies = 0
        reviewer_replies = 0
        revision_changed = False
        for _ in range(args.max_model_calls + 8):
            frame = workflow.tick()
            (root / "latest-work.json").write_text(frame.model_dump_json(indent=2))
            receipt(
                "work_step",
                status=frame.status,
                model_calls=frame.model_calls,
                tool_calls=frame.tool_calls,
                messages=frame.messages[-3:],
                plans=len(frame.plan_history),
            )
            if frame.status in {"needs_attention", "failed", "cancelled", "completed"}:
                break
            if frame.status != "waiting":
                continue
            if frame.wait.key.startswith("maintained:"):
                verified = workflow.verifier.verify(P, CASE)
                if verified.acceptance != "satisfied":
                    raise AssertionError("Maintained ready requires actual captured acceptance")
                receipt("condition_verified", verification=verified.model_dump(mode="json"))
                if not revision_changed:
                    workflow.publish_finding("R4")
                    changed = workflow.observe()
                    receipt(
                        "fix_advanced",
                        status=changed.status,
                        invalidated=changed.invalidated_commands,
                    )
                    revision_changed = True
                    continue
                success = report_replies >= 3 and reviewer_replies >= 3
                break
            outgoing = next(
                (
                    result
                    for result in reversed(frame.results)
                    if result.tool.tool_id == "slack.dm.post" and result.status == "completed"
                ),
                None,
            )
            if outgoing is None:
                raise AssertionError("External wait has no confirmed originating request")
            data = json.loads(outgoing.data_json)
            from fyralis.execution.runner import operation_id

            # expect accepts local command identity; lookup the preserved invocation through
            # the prefix-stable operation_id mapping by passing its already namespaced ID.
            assert operation_id(workflow.work_id, outgoing.command_id) == outgoing.command_id
            expectation = workflow.expect(outgoing.command_id, data["resource_id"])
            if data["resource_id"] == "UROHAN":
                report_replies += 1
                revision = (
                    "R2"
                    if report_replies == 1
                    else (json.loads(workflow.sources["finding"].candidate.content)["fix_revision"])
                )
                workflow.reply(expectation, f"report-{report_replies}", revision=revision)
                receipt("controlled_report", revision=revision, response=report_replies)
            elif data["resource_id"] == "UOTHER":
                reviewer_replies += 1
                disposition = "changes_requested" if reviewer_replies == 1 else "accepted"
                workflow.reply(expectation, f"review-{reviewer_replies}", disposition=disposition)
                receipt("controlled_review", disposition=disposition, response=reviewer_replies)
            else:
                raise AssertionError("Work requested an unexpected participant")
        final = workflow.work.read(P, workflow.work_id)
        receipt(
            "qualification_result",
            status="passed" if success else "failed",
            work=final.model_dump(mode="json"),
        )
        if final.status not in {"completed", "failed", "cancelled"}:
            final = workflow.work.control_intent(
                P,
                workflow.work_id,
                command_id="end-controlled-pilot",
                kind="cancel",
                message="End the finite controlled qualification.",
            )
        (root / "final-work.json").write_text(final.model_dump_json(indent=2))
        (root / "remote-writes.json").write_text(json.dumps(remote["writes"], indent=2))
        (root / "sources.json").write_text(
            json.dumps(
                {key: value.model_dump(mode="json") for key, value in workflow.sources.items()},
                indent=2,
            )
        )
    except BaseException as error:
        receipt("qualification_failure", error_type=type(error).__name__, message=str(error)[:2000])
        raise
    finally:
        try:
            # Preserve original failed work and journals before retiring the owned database.
            # A participant/transport exception must not erase its native failure evidence.
            if workflow is not None:
                if hasattr(workflow, "work_id"):
                    current = workflow.work.store.read(P, workflow.work_id)
                    (root / "final-work.json").write_text(current.model_dump_json(indent=2))
                (root / "sources.json").write_text(
                    json.dumps(
                        {
                            key: value.model_dump(mode="json")
                            for key, value in workflow.sources.items()
                        },
                        indent=2,
                    )
                )
                if remote is not None:
                    (root / "remote-writes.json").write_text(json.dumps(remote["writes"], indent=2))
                tables = (
                    "actions",
                    "action_events",
                    "work",
                    "work_events",
                    "work_commands",
                    "work_admissions",
                    "external_expectations",
                    "provider_event_inbox",
                    "external_followups",
                )
                with psycopg.connect(dsn) as conn:
                    for table in tables:
                        exists = conn.execute(
                            "SELECT to_regclass(%s)", ("tool_execution." + table,)
                        ).fetchone()[0]
                        if exists is None:
                            continue
                        rows = conn.execute(
                            sql.SQL(
                                "SELECT row_to_json(t) FROM tool_execution.{} AS t "
                                "WHERE tenant_id=%s"
                            ).format(sql.Identifier(table)),
                            (str(P.tenant_id),),
                        ).fetchall()
                        (root / ("native-" + table + ".json")).write_text(
                            json.dumps([row[0] for row in rows], indent=2)
                        )
            export_complete = True
            receipt("native_receipts_preserved")
        except BaseException as error:
            receipt(
                "database_retained",
                database=name,
                oid=oid,
                reason="Native receipt export failed",
                error_type=type(error).__name__,
            )
            raise
        finally:
            remote_context.close()
        if export_complete:
            with psycopg.connect(admin_dsn, autocommit=True) as admin:
                assert admin.execute(
                    "SELECT oid FROM pg_database WHERE datname=%s", (name,)
                ).fetchone() == (oid,)
                clients = admin.execute(
                    "SELECT pid FROM pg_stat_activity WHERE datid=%s", (oid,)
                ).fetchall()
                assert not clients, clients
                admin.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(name)))
                assert (
                    admin.execute("SELECT 1 FROM pg_database WHERE datname=%s", (name,)).fetchone()
                    is None
                )
            receipt("database_retired", database=name, oid=oid, clients=clients, absent=True)
        else:
            receipt(
                "database_retained", database=name, oid=oid, reason="Native receipt export failed"
            )
    if not success:
        raise SystemExit("Controlled workflow did not achieve its complete qualification gate.")


if __name__ == "__main__":
    main()
