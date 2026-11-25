#!/usr/bin/env python3
"""Bounded internal Fyralis project pilot using original records, never synthetic events."""

import argparse
import asyncio
import hashlib
import json
import os
import secrets
import subprocess
import time
import traceback
import uuid
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path

from pydantic import SecretStr

from fyralis.app import GoalApiHttpApp, GoalHostPolicy, SharedIdentityBatchRunner, compose_runtime
from fyralis.evidence import EvidenceCandidate, EvidenceKind, RevisionCapability, SourceDescriptor
from fyralis.evidence.signal_types import signal_type_description
from fyralis.foundation import AccessLabel, ObjectId, PrincipalContext
from fyralis.objects import ObjectKind, RegisterObjectRequest
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.codex_transport import _run_process
from fyralis.providers.conversation_usage import ConversationBudget, ConversationUsage
from fyralis.semantic_loop import (
    INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION,
    INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
    RunCapability,
    SemanticExecutionConfig,
)
from scripts.migrate import apply_migrations


def campaign_budget(prior_usage=None):
    """Continue one finite campaign without resetting measured counters or call ordinals."""
    budget = ConversationBudget(calls=8, input_bytes=8_000_000, input_tokens=600_000)
    provenance = None
    if prior_usage is not None:
        raw = prior_usage.read_bytes()
        saved = json.loads(raw)
        defaults = asdict(ConversationUsage())
        old_fields = set(defaults) - {
            "reported_input_calls",
            "in_flight_calls",
            "unknown_input_calls",
        }
        if not isinstance(saved, dict) or set(saved) not in (old_fields, set(defaults)):
            raise ValueError("Prior usage must contain the exact measured counter fields")
        # Preserve the old wire/readable totals; omitted invocation coverage defaults
        # remain unproven and ConversationBudget refuses dispatch rather than inferring 0.
        saved = {**defaults, **saved}
        for name, default in defaults.items():
            value = saved[name]
            if value is None and default is None:
                continue
            if type(value) is not int or value < 0:
                raise ValueError(
                    "Prior usage counters must be nonnegative integers or nullable tokens"
                )
        measured_bytes = sum(
            saved[name] for name in ("prompt_bytes", "response_schema_bytes", "mcp_response_bytes")
        )
        if (
            saved["physical_calls"] > 8
            or measured_bytes > 8_000_000
            or (saved["input_tokens"] is not None and saved["input_tokens"] > 600_000)
        ):
            raise ValueError("Prior usage already exceeds the fixed campaign allowance")
        if saved["reported_turns"] > saved["physical_calls"]:
            raise ValueError("Prior reported turns exceed physical calls")
        for part, total in (
            ("cached_input_tokens", "input_tokens"),
            ("reasoning_output_tokens", "output_tokens"),
        ):
            if saved[part] is not None and saved[total] is not None and saved[part] > saved[total]:
                raise ValueError("Prior token breakdown exceeds its measured total")
        budget.usage = ConversationUsage(**saved)
        provenance = {
            "path": str(prior_usage.resolve()),
            "sha256": hashlib.sha256(raw).hexdigest(),
        }
    return budget, {"prior_usage": provenance, "starting_usage": budget.snapshot()}


def resume_context(receipts, corpus, prior_usage):
    """Validate the one saved, completed initial batch before reusing its pilot database."""
    if receipts is None:
        return None
    if prior_usage is None:
        raise ValueError("Resume requires the preserved run's --prior-usage")
    frozen_corpus = (receipts / "corpus.json").read_bytes()
    if json.loads(frozen_corpus) != corpus:
        raise ValueError("Resume corpus differs from the preserved run")
    if prior_usage.read_bytes() != (receipts / "usage.json").read_bytes():
        raise ValueError("Resume prior usage differs from the preserved run")
    initial_bytes = (receipts / "initial-assimilation.json").read_bytes()
    initial = json.loads(initial_bytes)
    if (
        initial.get("acknowledged") is not True
        or initial.get("batch", {}).get("status") != "complete"
    ):
        raise ValueError("Resume requires an acknowledged complete initial assimilation")
    configuration_bytes = (receipts / "configuration.json").read_bytes()
    configuration = json.loads(configuration_bytes)
    database = configuration["database"]
    if not isinstance(database, str) or not database.startswith("fyralis_internal_goal_"):
        raise ValueError("Resume database is not an isolated internal pilot")
    return {
        "receipts": str(receipts.resolve()),
        "database": database,
        "initial_batch_id": initial["batch"]["batch_id"],
        "configuration_sha256": hashlib.sha256(configuration_bytes).hexdigest(),
        "corpus_sha256": hashlib.sha256(frozen_corpus).hexdigest(),
        "initial_assimilation_sha256": hashlib.sha256(initial_bytes).hexdigest(),
    }


def discovered_objects(connection, tenant):
    return connection.execute(
        "SELECT object_id,canonical_name,object_kind FROM objects.objects WHERE tenant_id=%s",
        (str(tenant),),
    ).fetchall()


def wait_for_first_gap_review(receipts, assessment_id):
    decision_path = receipts / "first-gap-review.json"
    (receipts / "first-gap-review-request.json").write_text(
        json.dumps(
            {
                "assessment_id": assessment_id,
                "answer_file": "first-view.json",
                "required_decision": {"assessment_id": assessment_id, "decision": "continue"},
            },
            indent=2,
        )
        + "\n"
    )
    print(f"Awaiting semantic review: {decision_path}", flush=True)
    deadline = time.monotonic() + 1800
    while not decision_path.exists():
        if time.monotonic() >= deadline:
            raise TimeoutError("First gap semantic review was not supplied within 30 minutes")
        time.sleep(1)
    if json.loads(decision_path.read_text()) != {
        "assessment_id": assessment_id,
        "decision": "continue",
    }:
        raise ValueError("First gap semantic review did not authorize continuation")


def load_corpus(path):
    corpus = json.loads(path.read_text())
    if (
        not corpus.get("goal_text")
        or not corpus.get("owner_names")
        or not corpus.get("authorization")
    ):
        raise ValueError("Corpus requires approved goal, owner names and original authorization")
    if not corpus.get("search_marker"):
        raise ValueError("Corpus requires the held original's discovery marker")
    records = corpus["records"]
    if not 3 <= len(records) <= 12 or len({r["id"] for r in records}) != len(records):
        raise ValueError("Corpus requires 3-12 uniquely identified original records")
    if {r["phase"] for r in records} != {"initial", "search", "followup"}:
        raise ValueError("Corpus requires initial, omitted Search and follow-up records")
    for record in records:
        original = Path(record["source_path"]).read_bytes()
        if hashlib.sha256(original).hexdigest() != record["source_sha256"]:
            raise ValueError(f"Original source digest changed: {record['id']}")
        if not record["content"] or record["content"].encode() not in original:
            raise ValueError(f"Record is not an exact original excerpt: {record['id']}")
        if datetime.fromisoformat(record["occurred_at"]).tzinfo is None:
            raise ValueError("Original occurrence time must be timezone-aware")
        signal_type_description(record["native_signal_type"])
        if not record["authority_notes"]:
            raise ValueError("Original record authority must be explicit")
        if not record.get("time_provenance"):
            raise ValueError("Original source time basis must be explicit")
    return corpus


def candidate_for(record, viewer):
    locator = record.get("source_locator", record["source_path"])
    # Git time identifies a revision. A copied receipt's capture time is not its event time.
    revision_time = (
        datetime.fromisoformat(record["occurred_at"]) if locator.startswith("git://") else None
    )
    return EvidenceCandidate(
        tenant_id=viewer.tenant_id,
        source_instance_id="internal-original-" + record["id"],
        source_item_key=record["id"],
        revision_key=record["source_sha256"],
        kind=EvidenceKind(record.get("kind", "document")),
        content=record["content"],
        source_created_at=None,
        source_updated_at=revision_time,
        author_locator=record.get("author_locator"),
        source_locator=locator,
        access=AccessLabel(tenant_id=viewer.tenant_id, required_compartments=viewer.compartments),
        attributes=(
            ("native_signal_type", record["native_signal_type"]),
            ("original_source_sha256", record["source_sha256"]),
            ("original_source_path", record["source_path"]),
            ("source_time_basis", record["time_provenance"]),
            ("record_copy_or_revision_timestamp", record["occurred_at"]),
            ("pilot_origin", "original_internal_development_record_excerpt"),
        ),
    )


def stage_records(app, viewer, records):
    result = []
    for record in records:
        candidate = candidate_for(record, viewer)
        app.evidence.register_source(
            SourceDescriptor(
                tenant_id=viewer.tenant_id,
                source_instance_id=candidate.source_instance_id,
                descriptor_version=1,
                source_type=record.get("source_type", record["native_signal_type"].split(".")[0]),
                semantic_role="Original internal Fyralis development record excerpt",
                authority_notes=record["authority_notes"],
                freshness_notes=record["time_provenance"] + " Exact frozen excerpt coverage only.",
                revision_capability=RevisionCapability.IMMUTABLE_EVENT,
            )
        )
        result.append(
            app.evidence.append_for_identity(
                candidate, "internal-record:" + record["id"]
            ).evidence.evidence_id
        )
    return tuple(result)


def invoke(host, token, path, *, method="GET", body=None, authenticated=True):
    sent = []
    headers = [(b"content-type", b"application/json")]
    if authenticated:
        headers.append((b"authorization", ("Bearer " + token).encode()))

    async def receive():
        return {"type": "http.request", "body": json.dumps(body or {}).encode()}

    async def send(message):
        sent.append(message)

    asyncio.run(
        host(
            {
                "type": "http",
                "path": path,
                "method": method,
                "headers": headers,
                "query_string": b"",
            },
            receive,
            send,
        )
    )
    return {"status": sent[0]["status"], "body": json.loads(sent[1]["body"])}


def main():
    import psycopg
    from psycopg import sql
    from psycopg.conninfo import make_conninfo

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus", required=True, type=Path)
    parser.add_argument("--receipts", type=Path)
    parser.add_argument(
        "--prior-usage", type=Path, help="Preserved campaign usage to carry forward"
    )
    parser.add_argument(
        "--resume-receipts", type=Path, help="Reuse a preserved completed initial batch"
    )
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--live", action="store_true")
    mode.add_argument("--preflight-only", action="store_true")
    args = parser.parse_args()
    corpus = load_corpus(args.corpus)
    if args.preflight_only:
        if args.prior_usage is not None or args.resume_receipts is not None:
            parser.error("Continuation arguments apply only to --live")
        validation_viewer = PrincipalContext(
            tenant_id="internal-pilot-preflight", principal_id="preflight", policy_version=1
        )
        for record in corpus["records"]:
            candidate_for(record, validation_viewer)
        print(
            json.dumps(
                {
                    "valid_original_records": len(corpus["records"]),
                    "phases": {
                        p: sum(r["phase"] == p for r in corpus["records"])
                        for p in ("initial", "search", "followup")
                    },
                    "physical_call_limit": 8,
                    "input_token_limit": 600000,
                    "database_created": False,
                    "provider_calls": 0,
                }
            )
        )
        return 0
    if args.receipts is None:
        parser.error("--live requires a new --receipts directory")
    resume = resume_context(args.resume_receipts, corpus, args.prior_usage)
    budget, accounting = campaign_budget(args.prior_usage)
    initial_replay_required = resume is not None
    args.receipts.mkdir(parents=True, exist_ok=False)
    root = Path(__file__).resolve().parents[1]

    def save(name, value):
        (args.receipts / name).write_text(json.dumps(value, sort_keys=True, indent=2) + "\n")

    save("campaign-accounting.json", accounting)
    if resume is not None:
        save("resume-provenance.json", resume)
    save("usage.json", budget.snapshot())
    save("corpus.json", corpus)
    for record in corpus["records"]:
        source_copy = args.receipts / "original-records" / (record["id"] + ".txt")
        source_copy.parent.mkdir(exist_ok=True)
        source_copy.write_bytes(Path(record["source_path"]).read_bytes())

    def event(value):
        budget.observe(value)
        with (args.receipts / "events.jsonl").open("a") as stream:
            stream.write(json.dumps(value, sort_keys=True) + "\n")

    def run_process(command, prompt, workspace, timeout, environment=None, abort=None):
        if initial_replay_required:
            raise RuntimeError("Saved initial assimilation must replay without a provider call")
        schema = Path(command[command.index("--output-schema") + 1])
        response = Path(command[command.index("--output-last-message") + 1])
        budget.begin_call(prompt, schema.read_bytes())
        ordinal = budget.snapshot()["physical_calls"]
        save(
            f"call-{ordinal:02d}-request.json",
            {
                "prompt": prompt,
                "schema": json.loads(schema.read_text()),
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
                abort=abort,
                diagnostic_sink=event,
            )
            save(
                f"call-{ordinal:02d}-process.json",
                {
                    "returncode": result.returncode,
                    "stderr": result.stderr,
                    "elapsed_seconds": time.monotonic() - started,
                },
            )
            return result
        except BaseException as error:
            save(
                f"call-{ordinal:02d}-error.json",
                {
                    "type": type(error).__name__,
                    "error": str(error),
                    "elapsed_seconds": time.monotonic() - started,
                },
            )
            raise
        finally:
            if response.exists():
                budget.record_output(response.read_bytes())
                (args.receipts / f"call-{ordinal:02d}-response.json").write_bytes(
                    response.read_bytes()
                )
            save("usage.json", budget.snapshot())

    provenance = {}
    paths = [
        *sorted((root / "src").rglob("*.py")),
        *sorted((root / "migrations").rglob("*.sql")),
        root / "src/fyralis/evidence/signal_types.md",
        Path(__file__).resolve(),
    ]
    for path in paths:
        name = str(path.relative_to(root))
        current = path.read_bytes()
        baseline = subprocess.run(
            ["git", "show", f"main:{name}"], cwd=root, capture_output=True, check=False
        )
        provenance[name] = {
            "runtime_sha256": hashlib.sha256(current).hexdigest(),
            "main_sha256": hashlib.sha256(baseline.stdout).hexdigest()
            if baseline.returncode == 0
            else None,
            "matches_main": baseline.returncode == 0 and baseline.stdout == current,
        }
        dest = args.receipts / "runtime-source" / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(current)
    database = resume["database"] if resume else "fyralis_internal_goal_" + uuid.uuid4().hex[:12]
    save(
        "configuration.json",
        {
            "created_at": datetime.now(UTC).isoformat(),
            "database": database,
            "database_preserved": True,
            "resumed_from": resume,
            "physical_call_limit": 8,
            "input_token_limit": 600000,
            **accounting,
            "main_head": subprocess.check_output(
                ["git", "rev-parse", "main"], cwd=root, text=True
            ).strip(),
            "runtime_head": subprocess.check_output(
                ["git", "rev-parse", "HEAD"], cwd=root, text=True
            ).strip(),
            "provenance": provenance,
            "boundary": "Internal Fyralis development records, explicit approved pursuit and local "
            "operator account. Not an external customer, connector capture or SSO pilot.",
        },
    )
    admin_dsn = os.environ.get("FYRALIS_TEST_ADMIN_DSN", "postgresql:///postgres")
    if resume is None:
        with psycopg.connect(admin_dsn, autocommit=True) as admin:
            admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
    dsn = make_conninfo(admin_dsn, dbname=database)

    def connect():
        return psycopg.connect(dsn)

    if resume is None:
        with connect() as conn:
            apply_migrations(conn)

    class RecordedProvider(CodexCliProvider):
        def __init__(self):
            super().__init__(
                CodexCliConfig(model="gpt-5.6-sol", reasoning_effort="medium", timeout_seconds=240),
                runner=run_process,
                tool_runner=run_process,
                mcp_event_sink=event,
                mcp_tool_result_sink=event,
            )
            self.question_requests = []

        def deliberate(self, request):
            self.question_requests.append(request)
            save(
                f"question-request-{len(self.question_requests):02d}.json",
                request.model_dump(mode="json"),
            )
            return super().deliberate(request)

    model = RecordedProvider()
    config = SemanticExecutionConfig(
        provider_id="codex-cli",
        model_version="gpt-5.6-sol:medium",
        prompt_version=INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION,
        protocol_version=INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
        max_search_rounds=2,
        max_protocol_corrections=1,
        max_semantic_repairs=1,
        max_new_investigations_per_run=0,
    )
    gap_config = SemanticExecutionConfig(
        provider_id="codex-cli",
        model_version="gpt-5.6-sol:medium",
        bootstrap_max_characters=256,
        max_search_rounds=1,
        max_protocol_corrections=0,
        max_semantic_repairs=0,
    )
    viewer = PrincipalContext(
        tenant_id="fyralis-internal-project-pilot",
        principal_id="authenticated-local-project-operator",
        policy_version=1,
    )

    def compose(policy=None):
        return compose_runtime(
            connect,
            model,
            identity_model=model,
            belief_reconciliation_model=model,
            semantic_config=config,
            normal_write_capabilities=frozenset({RunCapability.SEARCH, RunCapability.OBJECT_STATE}),
            goal_gap_config=gap_config,
            goal_declaration_authorizer=None if policy is None else policy.declaration_authorizer,
            goal_clarification_authorizer=None
            if policy is None
            else policy.clarification_authorizer,
            goal_gap_authorizer=None if policy is None else policy.gap_authorizer,
            goal_gap_worker_authorizer=None if policy is None else policy.worker_authorizer,
        )

    app = compose()
    started = time.monotonic()
    try:
        initial = stage_records(
            app, viewer, [r for r in corpus["records"] if r["phase"] == "initial"]
        )
        runner = SharedIdentityBatchRunner(app, model, config)
        initial_calls_before = budget.snapshot()["physical_calls"]
        initial_result = runner.run(viewer, initial)
        save("initial-assimilation.json", initial_result.model_dump(mode="json"))
        if not initial_result.acknowledged:
            raise ValueError("Original initial record assimilation did not complete")
        if resume is not None:
            if (
                not initial_result.replayed
                or initial_result.batch.batch_id != resume["initial_batch_id"]
                or budget.snapshot()["physical_calls"] != initial_calls_before
            ):
                raise ValueError("Saved initial assimilation did not replay exactly without calls")
            save(
                "initial-replay.json",
                {
                    "batch_id": initial_result.batch.batch_id,
                    "replayed": True,
                    "new_physical_calls": 0,
                },
            )
        initial_replay_required = False
        with connect() as conn:
            objects = discovered_objects(conn, viewer.tenant_id)
        save("automatically-discovered-objects.json", [list(row) for row in objects])
        owner = None
        for name in corpus["owner_names"]:
            matches = [
                row
                for row in objects
                if row[1].casefold() == name.casefold() and row[2] in ("project", "organization")
            ]
            if len(matches) > 1:
                raise ValueError("Discovered owner name is ambiguous")
            if matches:
                owner = ObjectId(matches[0][0])
                break
        if owner is None:
            raise ValueError("Original records did not establish an unambiguous Fyralis owner")
        actor = app.objects.register(
            RegisterObjectRequest(
                tenant_id=viewer.tenant_id,
                kind=ObjectKind.PERSON,
                canonical_name="Authenticated local project operator",
            ),
            "pilot-account-setup",
        ).object
        policy = GoalHostPolicy(
            principal=viewer,
            actor_object_id=actor.object_id,
            declaration_owner_object_ids=frozenset({owner}),
            refresh_owner_object_ids=frozenset({owner}),
        )
        app = compose(policy)
        token = secrets.token_urlsafe(40)
        host = GoalApiHttpApp(app, bearer_secret=SecretStr(token), policy=policy)
        save("host-policy.json", policy.model_dump(mode="json"))
        declaration = {
            "command_id": "approved-internal-pursuit",
            "owner_object_id": str(owner),
            "desired_state": corpus["goal_text"],
            "grounded_object_ids": [str(owner)],
        }
        save("goal-declaration-request.json", declaration)
        rejected = invoke(
            host, token, "/goals", method="POST", body=declaration, authenticated=False
        )
        save("api-unauthenticated.json", rejected)
        if rejected["status"] != 401:
            raise ValueError("Goal API accepted unauthenticated request")
        created = invoke(host, token, "/goals", method="POST", body=declaration)
        save("goal-declaration-response.json", created)
        if created["status"] != 201:
            raise ValueError("Authenticated Goal declaration did not create pursuit")
        goal_id = created["body"]["goal"]["goal_id"]
        omitted = stage_records(
            app, viewer, [r for r in corpus["records"] if r["phase"] == "search"]
        )
        before_api = budget.snapshot()["physical_calls"]
        first_read = invoke(host, token, f"/goals/{goal_id}")
        queued = invoke(
            host,
            token,
            f"/goals/{goal_id}/gap/refresh",
            method="POST",
            body={"command_id": "initial-assessment"},
        )
        save("api-initial-read.json", first_read)
        save("api-queued-refresh.json", queued)
        if first_read["status"] != 200 or queued["status"] != 202:
            raise ValueError("Authenticated read/queue API failed")
        if budget.snapshot()["physical_calls"] != before_api:
            raise ValueError("Read or queue unexpectedly invoked inference")
        first_worker = app.goal_gap_worker.run_once(viewer, max_refreshes=1)
        save("first-worker.json", first_worker.model_dump(mode="json"))
        first = app.goal_gaps.get(viewer, goal_id)
        save("first-view.json", first.model_dump(mode="json"))
        answer = first.current_gap.answer
        if answer is None or first.current_gap.freshness != "current":
            raise ValueError("First gap did not release a current answer")
        marker = corpus["search_marker"]
        omitted_initial = marker not in model.question_requests[0].model_dump_json()
        discovered = any(
            result.new_result_count > 0 and marker in item.content
            for turn in model.question_requests
            for result in turn.search_results
            for item in result.results.visible_evidence
        )
        cited = any(c.evidence_id in omitted for s in answer.segments for c in s.citations)
        if not (omitted_initial and discovered and cited and answer.searches):
            raise ValueError(
                "Actual Search did not reveal omitted source text and cite the original"
            )
        wait_for_first_gap_review(args.receipts, first.current_gap.assessment_id)
        followup = stage_records(
            app, viewer, [r for r in corpus["records"] if r["phase"] == "followup"]
        )
        runner = SharedIdentityBatchRunner(app, model, config)
        updated = runner.run(viewer, (*omitted, *followup))
        save("followup-assimilation.json", updated.model_dump(mode="json"))
        if not updated.acknowledged:
            raise ValueError("Original follow-up record assimilation did not complete")
        second_worker = app.goal_gap_worker.run_once(viewer, max_refreshes=1)
        save("second-worker.json", second_worker.model_dump(mode="json"))
        final_api = invoke(host, token, f"/goals/{goal_id}")
        save("api-final-read.json", final_api)
        final = app.goal_gaps.get(viewer, goal_id)
        save("final-view.json", final.model_dump(mode="json"))
        if (
            second_worker.invalidated < 1
            or second_worker.processed != 1
            or final.current_gap.freshness != "current"
            or final.current_gap.assessment_id == first.current_gap.assessment_id
        ):
            raise ValueError(
                "Original follow-up did not trigger a new current automatic assessment"
            )
        save("history.json", app.goal_gaps.history(viewer, goal_id).model_dump(mode="json"))
        before_replay = budget.snapshot()["physical_calls"]
        with connect() as conn:
            refresh_id = conn.execute(
                "SELECT refresh_id FROM semantic_runs.goal_gap_refreshes "
                "WHERE tenant_id=%s AND assessment_id=%s AND status='completed'",
                (str(viewer.tenant_id), final.current_gap.assessment_id),
            ).fetchone()[0]
        app.goal_gaps.run_refresh(viewer, refresh_id)
        replayed = runner.run(viewer, (*omitted, *followup))
        save("source-replay.json", replayed.model_dump(mode="json"))
        replayed_goal = invoke(host, token, "/goals", method="POST", body=declaration)
        save("goal-declaration-replay.json", replayed_goal)
        no_calls = budget.snapshot()["physical_calls"] == before_replay
        summary = {
            "mechanical_gate_passed": bool(
                no_calls and replayed.replayed and replayed_goal["status"] == 200
            ),
            "actual_search_revealed_omitted_original_text": discovered,
            "initial_packet_omitted_marker": omitted_initial,
            "initial_answer_cites_omitted_original": cited,
            "automatic_refreshes": second_worker.processed,
            "first_inquiry_count": len(first.current_gap.supporting_questions),
            "final_inquiry_count": len(final.current_gap.supporting_questions),
            "inquiry_receipt": None
            if updated.batch.terminal_outcome.investigation_receipt is None
            else updated.batch.terminal_outcome.investigation_receipt.model_dump(mode="json"),
            "replay_physical_calls": budget.snapshot()["physical_calls"] - before_replay,
            "elapsed_seconds": time.monotonic() - started,
        }
    except BaseException as error:
        summary = {
            "mechanical_gate_passed": False,
            "type": type(error).__name__,
            "error": str(error),
            "elapsed_seconds": time.monotonic() - started,
        }
        save("failure.json", {**summary, "traceback": traceback.format_exc()})
    summary["source_drift"] = [
        n
        for n, v in provenance.items()
        if hashlib.sha256((root / n).read_bytes()).hexdigest() != v["runtime_sha256"]
    ]
    if summary["source_drift"]:
        summary["mechanical_gate_passed"] = False
    save("results.json", summary)
    save("usage.json", budget.snapshot())
    print(json.dumps(summary), flush=True)
    return 0 if summary["mechanical_gate_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
