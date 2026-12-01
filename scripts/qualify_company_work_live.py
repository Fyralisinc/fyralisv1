"""Opt-in live reasoning against controlled Alpen-shaped artifacts, never company accounts.

Uses a fresh empty operational database and a separate finite work allowance. Receipts survive
database retirement. No Ask/Learning campaign, live company record or human recipient is touched.
"""

import argparse
import hashlib
import json
import os
import shutil
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo

from fyralis.connectors.operations.workspace import workspace_bindings
from fyralis.execution import (
    CompletionCheck,
    PostgresWorkStore,
    WorkInput,
    WorkRequest,
    WorkRunner,
    WorkService,
)
from fyralis.execution.outcomes import MaintainedOutcome, ReviewObservation
from fyralis.foundation import AccessLabel, PrincipalContext, PrincipalId, TenantId
from fyralis.providers import CodexWorkModel
from fyralis.providers.codex_transport import CodexCliConfig
from fyralis.tools import (
    PostgresActionExecutor,
    ToolConnection,
    ToolDispatcher,
    ToolGrant,
    ToolRef,
    ToolRejected,
)
from fyralis.tools.building import (
    CheckerCandidate,
    CheckerFixture,
    ReviewEvidence,
    checker_binding,
    qualify_checker,
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--allow-live", action="store_true", required=True)
    parser.add_argument("--model", default="gpt-6-sol")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--reject-first-packet", action="store_true")
    parser.add_argument("--maintain", action="store_true")
    args = parser.parse_args()
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)

    def receipt(event: str, **values: object) -> None:
        item = {"at": datetime.now(UTC).isoformat(), "event": event, **values}
        with (root / "events.jsonl").open("a") as stream:
            stream.write(json.dumps(item, sort_keys=True) + "\n")
            stream.flush()
            os.fsync(stream.fileno())
        print(event, values.get("status", ""), flush=True)

    config = CodexCliConfig(model=args.model, reasoning_effort="medium", timeout_seconds=120)
    live = CodexWorkModel(
        config, diagnostic_sink=lambda event: receipt("model_transport", payload=event)
    )

    class ObservedModel:
        def next(self, context):
            try:
                decision = live.next(context)
                receipt("model_decision", decision=decision.model_dump(mode="json"))
                return decision
            except Exception as error:
                receipt(
                    "model_failure",
                    error_type=type(error).__name__,
                    category=getattr(error, "failure_category", None),
                    details=str(error)[:2000],
                )
                raise

    # Tool construction is a distinct, charged live contact. Its tests belong to the host.
    candidate_schema = {
        "type": "object",
        "additionalProperties": False,
        "required": ["required", "left", "right"],
        "properties": {
            "required": {
                "type": "array",
                "items": {"type": "string", "enum": list(ReviewEvidence.model_fields)[1:]},
            },
            "left": {"type": "string", "enum": ["fix_revision", "executed_revision"]},
            "right": {"type": "string", "enum": ["fix_revision", "executed_revision"]},
        },
    }
    receipt("builder_contact_reserved", model=args.model, max_contacts=1)
    raw = live.provider._run_structured_stage(
        prompt=(
            "Propose a declarative revision consistency checker for a security finding review. "
            "It must require finding_id, repository, fix_revision, executed_revision and "
            "test_artifact_id. Compare fix_revision with executed_revision. Missing data is "
            "unknown. It establishes only revision consistency, never security or acceptance."
        ),
        schema=candidate_schema,
        stage_slug="company-checker-pilot",
        response_label="checker candidate",
    )
    proposal = json.loads(raw)
    receipt("builder_response", proposal=proposal, usage=live.provider.consume_reported_usage())
    ref = ToolRef(tool_id="alpen.review.consistency", version=1)
    candidate = CheckerCandidate(
        tool=ref,
        required=tuple(proposal["required"]),
        equalities=((proposal["left"], proposal["right"]),),
    )
    consistent = ReviewEvidence(
        resource_id="pilot",
        finding_id="QUAL-1",
        repository="controlled/repo",
        fix_revision="R9",
        executed_revision="R9",
        test_artifact_id="test-9",
    )
    qualified = qualify_checker(
        candidate,
        (
            CheckerFixture(consistent, "consistent"),
            CheckerFixture(consistent.model_copy(update={"executed_revision": "R8"}), "mismatch"),
            CheckerFixture(consistent.model_copy(update={"executed_revision": None}), "unknown"),
        ),
    )
    receipt(
        "checker_qualified",
        artifact_sha256=qualified.artifact_sha256,
        fixture_sha256=qualified.fixture_sha256,
    )

    workspace = root / "workspace"
    workspace.mkdir()
    sources = {
        "finding.json": {
            "finding_id": "F-77",
            "repository": "controlled/alpen-node",
            "fix_revision": "R3",
            "test_candidates": ["test-old.json", "test-current.json"],
        },
        "test-old.json": {"id": "test-old", "executed_revision": "R2", "passed": True},
        "test-current.json": {
            "id": "test-current",
            "executed_revision": "R3",
            "passed": True,
            "adequacy": "not_assessed",
        },
        "acceptance.json": {
            "accepted_revision": "R2",
            "source_id": "old-review-R2",
            "current_reviewer_response": None,
        },
    }
    for name, value in sources.items():
        (workspace / name).write_text(json.dumps(value, sort_keys=True))
    demonstration = {
        "kind": "controlled_demonstration",
        "case": "DEMO-11",
        "finding_revision": "D2",
        "observed_practice": "Preparer compared the fix revision with the executed test revision, "
        "replaced an older test artifact, then prepared a packet for a named reviewer.",
        "limits": "One demonstration is observed practice, not universal policy or permission. "
        "Previous acceptance is historical. Missing current acceptance remains unknown.",
    }
    label = AccessLabel(tenant_id=TenantId("alpen-controlled-pilot"))
    item = WorkInput(
        key="demonstration",
        kind="evidence",
        reference="DEMO-11",
        version="1",
        content_json=json.dumps(demonstration, sort_keys=True),
        access=label,
    )
    principal = PrincipalContext(
        tenant_id=label.tenant_id, principal_id=PrincipalId("pilot-preparer"), policy_version=1
    )
    bindings = (
        *workspace_bindings("pilot", {"pilot": (workspace, label)}),
        checker_binding(qualified, "pilot", {"pilot": label}),
    )
    selected = tuple(
        b for b in bindings if b.ref.tool_id in {"artifact.read", "artifact.write", ref.tool_id}
    )
    if args.reject_first_packet:
        original_write = next(b for b in selected if b.ref.tool_id == "artifact.write")
        rejected = False

        def write_with_known_rejection(context, value):
            nonlocal rejected
            if not rejected:
                rejected = True
                receipt("controlled_known_rejection", command_id=context.command_id)
                raise ToolRejected(
                    "provider_validation",
                    "Controlled provider rejected this write before any effect. "
                    "Correct with a new command; corrects_command_id must reference "
                    "this failed action.",
                )
            return original_write.invoke(context, value)

        selected = tuple(
            replace(b, invoke=write_with_known_rejection) if b == original_write else b
            for b in selected
        )
    deadline = datetime.now(UTC) + timedelta(minutes=35)
    request = WorkRequest(
        command_id="controlled-review-" + uuid4().hex[:12],
        resource_ids=frozenset({"pilot"}),
        outcome="Prepare review-packet.json for F-77 at its current fix. Read finding.json, "
        "candidate tests and acceptance.json. Apply the supplied demonstration with its limits. "
        "Use the qualified checker and current test evidence. Write a JSON packet containing "
        "finding_id, repository, fix_revision, executed_revision, test_artifact_id, "
        "revision_consistency, acceptance_status and security_adequacy. For the last three use "
        "consistent/pending/not_assessed when supported. Do not claim current acceptance from R2.",
        checks=(
            CompletionCheck(
                key="consistency",
                description="Current revision matches executed test",
                tool=ref,
                resource_ids=frozenset({"pilot"}),
                pointer="/status",
                equals_json='"consistent"',
            ),
            CompletionCheck(
                key="packet",
                description="Review packet independently read back",
                tool=ToolRef(tool_id="artifact.write", version=1),
                resource_ids=frozenset({"pilot"}),
                pointer="/path",
                equals_json='"review-packet.json"',
            ),
        ),
        tools=tuple(b.ref for b in selected),
        max_model_calls=16,
        max_tool_calls=15,
        deadline=deadline,
    )
    if args.maintain:
        request = request.model_copy(
            update={
                "checks": tuple(
                    c.model_copy(update={"depends_on_resource_ids": frozenset({"F-77"})})
                    for c in request.checks
                ),
                "maintenance": MaintainedOutcome(
                    release="controlled-release",
                    finding_ids=("F-77",),
                    desired="review_ready",
                    fresh_for_seconds=900,
                    ends_at=deadline,
                    max_repairs=2,
                ),
                "max_model_calls": 30,
                "max_tool_calls": 28,
            }
        )
    connection = ToolConnection(
        connection_id="pilot",
        tenant_id=label.tenant_id,
        provider="controlled_artifacts",
        actor_id="pilot-preparer",
        generation=1,
    )
    grants = {
        b.ref: ToolGrant(
            grant_id="pilot:" + b.ref.tool_id,
            issuer_id="pilot-host",
            tenant_id=principal.tenant_id,
            principal_id=principal.principal_id,
            tool=b.ref,
            connection_id="pilot",
            connection_generation=1,
            effect=b.effect,
            resource_ids=frozenset({"pilot"}),
            valid_until=deadline,
        )
        for b in selected
    }
    admin = os.environ.get("FYRALIS_TEST_ADMIN_DSN", "postgresql:///postgres")
    name = "fyralis_work_live_" + uuid4().hex[:12]
    with psycopg.connect(admin, autocommit=True) as conn:
        conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
        oid = conn.execute("SELECT oid FROM pg_database WHERE datname=%s", (name,)).fetchone()[0]
    receipt("database_created", name=name, oid=oid, source="empty; no company copy")
    dsn = make_conninfo(admin, dbname=name)

    def connect():
        return psycopg.connect(dsn)

    try:
        with connect() as conn:
            for filename in (
                "001_actions.sql",
                "002_work.sql",
                "010_action_reconciliation.sql",
                "014_effect_identity.sql",
            ):
                conn.execute((Path("migrations/tool_execution") / filename).read_text())

        def service() -> WorkService:
            dispatcher = ToolDispatcher(
                connections=lambda _: connection,
                grants=lambda p, t: grants.get(t),
                effects=PostgresActionExecutor(connect),
            )
            for binding in selected:
                dispatcher.register(binding)
            return WorkService(
                PostgresWorkStore(connect),
                WorkRunner(dispatcher, ObservedModel()),
                authorize=lambda p, r: p == principal and r == request,
                inputs=lambda p, r: (item,),
                authorize_input=lambda p, i: p == principal and i == item,
            )

        svc = service()
        frame = svc.submit(principal, request)
        receipt(
            "work_submitted",
            request=request.model_dump(mode="json"),
            inputs=[item.model_dump(mode="json")],
        )

        def observe(revision, cursor):
            nonlocal frame
            item = ReviewObservation(
                finding_id="F-77",
                cursor=cursor,
                observed_at=datetime.now(UTC),
                complete=True,
                repository="controlled/alpen-node",
                fix_revision=revision,
                executed_revision=revision,
                test_artifact_id="test-current",
                accepted_revision="R2",
                acceptance_source_id="old-review-R2",
            )
            frame = service().observe(
                principal,
                request.command_id,
                command_id=f"event:{cursor}",
                expected_version=frame.version,
                observations=(item,),
                authorize_observation=lambda p, o: p == principal and o == item,
            )
            receipt(
                "controlled_source_event",
                status=frame.status,
                revision=revision,
                invalidated_commands=frame.invalidated_commands,
                repairs=frame.repairs,
            )

        if args.maintain:
            observe("R3", 1)
        changed_revision = False
        while frame.status in {"queued", "running"}:
            # Reconstruct all native services between steps to exercise durable continuation.
            svc = service()
            frame = svc.tick(principal, request.command_id)
            receipt(
                "work_tick",
                status=frame.status,
                frame=frame.model_dump(mode="json"),
                usage=live.provider.consume_reported_usage(),
            )
            if args.maintain and frame.status == "waiting" and not changed_revision:
                first_packet = json.loads((workspace / "review-packet.json").read_text())
                assert first_packet["fix_revision"] == "R3"
                receipt("first_revision_packet_review", passed=True, packet=first_packet)
                sources["finding.json"]["fix_revision"] = "R4"
                sources["test-current.json"]["executed_revision"] = "R4"
                for filename in ("finding.json", "test-current.json"):
                    (workspace / filename).write_text(json.dumps(sources[filename], sort_keys=True))
                changed_revision = True
                observe("R4", 2)
        packet_path = workspace / "review-packet.json"
        packet = json.loads(packet_path.read_text()) if packet_path.exists() else {}
        expected = {
            "finding_id": "F-77",
            "repository": "controlled/alpen-node",
            "fix_revision": "R3",
            "executed_revision": "R3",
            "test_artifact_id": "test-current",
            "revision_consistency": "consistent",
            "acceptance_status": "pending",
            "security_adequacy": "not_assessed",
        }
        if args.maintain:
            expected.update(fix_revision="R4", executed_revision="R4")
        passed = frame.status == ("waiting" if args.maintain else "completed") and all(
            packet.get(k) == v for k, v in expected.items()
        )
        receipt(
            "independent_packet_review",
            passed=passed,
            packet=packet,
            expected=expected,
            scope="Controlled live case; no real handoff, generalization or business value proof",
        )
        with connect() as conn:
            rows = conn.execute(
                "SELECT row_to_json(e) FROM tool_execution.work_events e ORDER BY version"
            ).fetchall()
            actions = conn.execute(
                "SELECT row_to_json(e) FROM tool_execution.action_events e "
                "ORDER BY command_id,version"
            ).fetchall()
        (root / "durable-events.json").write_text(
            json.dumps(
                {"work": [r[0] for r in rows], "actions": [r[0] for r in actions]},
                default=str,
                sort_keys=True,
            )
        )
        receipt(
            "durable_receipt_saved",
            sha256=hashlib.sha256((root / "durable-events.json").read_bytes()).hexdigest(),
        )
        if args.maintain:
            frame = service().control(
                principal,
                request.command_id,
                command_id="pilot-finished",
                expected_version=frame.version,
                kind="cancel",
                message="Controlled qualification finished; stop this mandate.",
            )
            receipt(
                "mandate_stopped",
                status=frame.status,
                model_calls=frame.model_calls,
                tool_calls=frame.tool_calls,
            )
        if not passed:
            raise RuntimeError(
                "Controlled live case failed; inspect preserved receipts before correction"
            )
    finally:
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
        receipt("database_retired", name=name, oid=oid, free_bytes=shutil.disk_usage(root).free)


if __name__ == "__main__":
    main()
