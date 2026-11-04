"""Fresh opt-in native demonstration -> State -> Learning capability qualification.

The company and walkthrough are controlled fixtures. No production campaign, account or paused
ledger is reused. Native model discovery may fail; preserve that outcome rather than authoring a
capability on its behalf. Each process contact is reserved in its own append-only receipt.
"""

import argparse
import hashlib
import json
import os
import shutil
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo

from fyralis.app import compose_runtime
from fyralis.app.demonstrations import (
    DemoArtifact,
    DemonstrationImport,
    DemonstrationService,
    DemoStep,
)
from fyralis.app.goal_declarations import GoalDeclarationGrant
from fyralis.foundation import RunId, TenantId
from fyralis.objects import ObjectKind
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.codex_transport import _run_process
from fyralis.retrieval import BootstrapMode, BootstrapRequest
from fyralis.semantic_loop import RunCapability, RunMode, SemanticRunRequest
from fyralis.semantic_loop.scientific_learning import (
    ScientificLearningFrontierRequest,
    ScientificLearningSeedRequest,
)
from scripts.migrate import apply_migrations
from tests.retrieval.conftest import bind_objects, commit_evidence, principal, register_object
from tests.support.app_shared_identity_batch import CONFIG


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--allow-live", action="store_true", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--model", default="gpt-6-sol")
    parser.add_argument("--transfer", action="store_true")
    args = parser.parse_args()
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    contacts = 0
    max_contacts = 24 if args.transfer else 12

    def record(event, **payload):
        with (root / "events.jsonl").open("a") as stream:
            stream.write(
                json.dumps(
                    {"event": event, "at": datetime.now(UTC).isoformat(), **payload}, default=str
                )
                + "\n"
            )
            stream.flush()
            os.fsync(stream.fileno())
        print(event, flush=True)

    def contact(command, prompt, workspace, timeout, environment=None, abort=None):
        nonlocal contacts
        if contacts >= max_contacts:
            raise RuntimeError("Fresh qualification physical-call allowance exhausted")
        contacts += 1
        record(
            "physical_contact_reserved",
            contact=contacts,
            max_contacts=max_contacts,
            model=args.model,
            prompt_sha256=hashlib.sha256(prompt.encode()).hexdigest(),
        )
        (root / f"prompt-{contacts}.txt").write_text(prompt)
        return _run_process(
            command,
            prompt,
            workspace,
            timeout,
            child_environment=environment,
            abort=abort,
            diagnostic_sink=lambda event: record("transport", payload=event),
        )

    model = CodexCliProvider(
        CodexCliConfig(model=args.model, reasoning_effort="medium", timeout_seconds=240),
        runner=contact,
        tool_runner=contact,
        mcp_event_sink=lambda event: record("native_tool", payload=event),
    )
    admin = os.environ.get("FYRALIS_TEST_ADMIN_DSN", "postgresql:///postgres")
    name = "fyralis_demo_live_" + uuid4().hex[:12]
    with psycopg.connect(admin, autocommit=True) as conn:
        conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
        oid = conn.execute("SELECT oid FROM pg_database WHERE datname=%s", (name,)).fetchone()[0]
    record("database_created", name=name, oid=oid, source="empty controlled fixture")
    dsn = make_conninfo(admin, dbname=name)

    def connect():
        return psycopg.connect(dsn)

    try:
        with connect() as conn:
            apply_migrations(conn)
        app = compose_runtime(
            connect, model, scientific_learning_model=model, semantic_config=CONFIG
        )
        tenant = TenantId("controlled-alpen-learning")
        viewer = principal(tenant)
        company = register_object(
            app.objects, tenant, "ControlledAlpen", "company", kind=ObjectKind.ORGANIZATION
        )
        actor = register_object(app.objects, tenant, "Avery", "preparer", kind=ObjectKind.PERSON)
        raw = commit_evidence(
            app.evidence,
            tenant,
            source="shared-walkthrough",
            item="DEMO-11",
            content=(
                "ControlledAlpen's Avery demonstrated preparing bridge audit finding F-11. "
                "The current fix was revision D2. An older passing test had executed D1; "
                "Avery did not use it as evidence for D2, and located a passing D2 execution "
                "with a distinct test artifact. Avery assembled finding ID, repository, "
                "fix revision and executed test evidence for a reviewer. An auditor response "
                "accepting D1 was retained as historical, not D2 approval. Test adequacy and "
                "current auditor acceptance were unresolved. This is one observed walkthrough, "
                "not policy or permission. Separately the company discussed a supplier's "
                "invoice terms, onboarding plans and an uncertain future release date."
            ),
        )
        demos = DemonstrationService(
            connect,
            retrieval=app.retrieval,
            evidence=app.evidence,
            authorize=lambda p, o: (
                GoalDeclarationGrant(actor_object_id=actor.object_id)
                if p == viewer and o == company.object_id
                else None
            ),
        )
        demo = demos.submit(
            viewer,
            DemonstrationImport(
                command_id="shared-demo",
                provider_object_id=company.object_id,
                demonstrator_object_id=actor.object_id,
                scope="Observed preparation of one bridge audit finding",
                raw_evidence_id=raw.evidence_id,
                raw_payload_digest=raw.stable_payload_digest,
                steps=(
                    DemoStep(
                        key="read",
                        action="ControlledAlpen's Avery read F-11's current fix D2 and repository.",
                        artifacts=(DemoArtifact(evidence_id=raw.evidence_id, revision="r1"),),
                        rationale="Identify the exact proposed fix",
                        meaning="observed_practice",
                    ),
                    DemoStep(
                        key="test",
                        action=(
                            "Avery compared a D1 passing test with fix D2, "
                            "then located the D2 execution."
                        ),
                        artifacts=(DemoArtifact(evidence_id=raw.evidence_id, revision="r1"),),
                        rationale="A passing older execution does not test the current fix",
                        meaning="observed_practice",
                    ),
                    DemoStep(
                        key="packet",
                        action=(
                            "Avery prepared exact finding, repository, fix and test references "
                            "for review; old D1 acceptance remained historical."
                        ),
                        artifacts=(DemoArtifact(evidence_id=raw.evidence_id, revision="r1"),),
                        rationale=(
                            "Current review and test adequacy remain unresolved "
                            "until separately verified"
                        ),
                        meaning="observed_practice",
                        omissions=("Reviewer identity was not captured in this walkthrough",),
                    ),
                ),
            ),
        )
        record(
            "demonstration_imported", evidence_id=str(demo), raw_evidence_id=str(raw.evidence_id)
        )
        imported = app.evidence.get(tenant, demo, viewer)
        assert imported is not None
        bind_objects(app.objects, imported, (company, actor), viewer)
        record(
            "controlled_identity_bound",
            evidence_id=str(demo),
            object_ids=[str(company.object_id), str(actor.object_id)],
            scope="Known controlled identities only; no authored procedure or State",
        )
        run = RunId("demo-assimilation")
        context = app.retrieval.bootstrap(
            tenant,
            viewer,
            BootstrapRequest(
                mode=BootstrapMode.ASSIMILATION,
                scope_id=run,
                trigger_evidence_id=demo,
                object_ids=(company.object_id, actor.object_id),
            ),
        )
        record("assimilation_started", context=context.model_dump(mode="json"))
        assimilated = app.semantic_loop.run(
            SemanticRunRequest(
                tenant_id=tenant,
                principal=viewer,
                semantic_run_id=run,
                mode=RunMode.ASSIMILATE,
                capabilities=frozenset({RunCapability.OBJECT_STATE}),
                config=CONFIG,
                context=context,
            )
        )
        record("assimilation_finished", outcome=assimilated.model_dump(mode="json"))
        snapshot = app.retrieval.freeze_snapshot(tenant, viewer, RunId("demo-learning-snapshot"))
        outcome = app.scientific_learning_loop.run_pass_with_tools(
            ScientificLearningFrontierRequest(
                tenant_id=tenant,
                principal=viewer,
                learning_run_id=RunId("demo-learning"),
                learning_scope="company",
            ),
            ScientificLearningSeedRequest(
                tenant_id=tenant, principal=viewer, learning_scope="company", snapshot=snapshot
            ),
        )
        views = app.capabilities.catalog(viewer, (company.object_id, actor.object_id))
        records = [v.record.model_dump(mode="json") for v in views]
        (root / "capabilities.json").write_text(json.dumps(records, indent=2))
        record(
            "native_learning_finished",
            outcome=outcome.model_dump(mode="json"),
            capabilities=records,
            contacts=contacts,
        )
        # This gate demands actual publication, not a prose claim that a procedure was learned.
        if outcome.status != "completed" or not records:
            raise RuntimeError("Native demonstration learning did not publish a capability")
        if args.transfer:
            from scripts.qualify_demo_transfer import transfer

            transfer(app, model, contact, record, root, viewer, demos, demo, views)
    except Exception as error:
        record("qualification_failed", error_type=type(error).__name__, message=str(error)[:2000])
        raise
    finally:
        # Preserve canonical native rows and tool/publication history before retirement.
        with connect() as conn:
            tables = conn.execute(
                "SELECT table_schema,table_name FROM information_schema.tables "
                "WHERE (table_schema='semantic_runs' AND table_name LIKE 'capabil%%') "
                "OR (table_schema='tool_execution' AND table_name IN "
                "('actions','action_events','work','work_events','capability_bindings'))"
            ).fetchall()
            rows = {
                f"{schema}.{table}": conn.execute(
                    sql.SQL("SELECT row_to_json(t) FROM {}.{} t").format(
                        sql.Identifier(schema), sql.Identifier(table)
                    )
                ).fetchall()
                for schema, table in tables
            }
        (root / "canonical-receipts.json").write_text(json.dumps(rows, default=str))
        with psycopg.connect(admin, autocommit=True) as conn:
            assert conn.execute(
                "SELECT oid FROM pg_database WHERE datname=%s", (name,)
            ).fetchone() == (oid,)
            assert conn.execute(
                "SELECT count(*) FROM pg_stat_activity WHERE datid=%s", (oid,)
            ).fetchone() == (0,)
            conn.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(name)))
            assert (
                conn.execute("SELECT 1 FROM pg_database WHERE datname=%s", (name,)).fetchone()
                is None
            )
        record(
            "database_retired",
            name=name,
            oid=oid,
            contacts=contacts,
            free_bytes=shutil.disk_usage(root).free,
        )


if __name__ == "__main__":
    main()
