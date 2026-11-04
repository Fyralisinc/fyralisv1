"""Prepare/read original company sources through native context; no canonical company writes."""

import argparse
import hashlib
import json
import subprocess
from pathlib import Path

import psycopg

from fyralis.app import compose_runtime
from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner, _BatchSession
from fyralis.foundation import EvidenceId, ObjectId, PrincipalContext, PrincipalId, RunId, TenantId
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.codex_transport import _run_process
from fyralis.providers.conversation_usage import ConversationBudget
from fyralis.retrieval import BootstrapMode, BootstrapRequest, RetrievalBudget
from fyralis.semantic_loop import (
    INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION,
    INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
    RunCapability,
    SemanticExecutionConfig,
    reconciliation_request,
)
from tests.support.goal_selection import CORPUS, cases


def save(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n")


class PreparationJournal:
    """Evaluation-only receipts for existing read callbacks; no company session writes."""

    def __init__(self, directory):
        self.path = directory / "context-events.jsonl"

    def record(self, kind, value):
        with self.path.open("a") as stream:
            stream.write(json.dumps({"kind": kind, "value": value}) + "\n")

    def record_recovery(self, tenant, batch, value):
        self.record("context_checkpoint", value)

    def record_lookup(self, tenant, batch, source, names):
        self.record("identity_lookup", {"source": source, "names": names})

    def record_search(self, tenant, batch, value):
        self.record("search", value)


def verify_context(app, principal, session, turn, case):
    """Reject inherited fixture metadata and missing source bytes before provider dispatch."""
    projected = reconciliation_request(turn, identity_pending=True)
    assert app.config.company_state_owner_object_id is not None, "company owner not configured"
    assert projected.company_state_fallback_handle is not None, "company owner not issued"
    exposure = app.retrieval.expose(principal.tenant_id, principal, turn.context)
    ids = {e.handle: e.evidence_id for e in exposure.evidence}
    originals = {s["evidence_id"]: s for s in json.loads(CORPUS.read_text())["sources"]}
    requested = set(case["evidence_ids"])
    delivered = []
    source_context = {s.handle: s for s in turn.context.source_context}
    source_descriptors = {s.handle: s for s in projected.sources}
    for item in projected.evidence:
        identifier = str(ids[item.handle])
        original = app.evidence.get(principal.tenant_id, EvidenceId(identifier), principal)
        assert original is not None, "original source no longer authorized"
        candidate = original.candidate
        descriptor = app.evidence.descriptor(
            principal.tenant_id,
            candidate.source_instance_id,
            original.source_descriptor_version,
        )
        assert (
            source_context[item.source_handle].descriptor_version == descriptor.descriptor_version
        )
        for field in ("source_type", "semantic_role", "authority_notes", "freshness_notes"):
            assert getattr(source_descriptors[item.source_handle], field) == getattr(
                descriptor, field
            ), f"source descriptor {field} changed"
        if item.handle not in projected.trigger_evidence_handles:
            continue
        assert identifier in requested, "unexpected trigger"
        assert item.content == candidate.content, "source text changed or truncated"
        assert (
            hashlib.sha256(item.content.encode()).hexdigest()
            == (originals[identifier]["content_sha256"])
        ), "original source hash changed"
        assert item.recorded_at == original.recorded_at, "capture time changed"
        assert item.source_created_at == candidate.source_created_at, "source creation time changed"
        assert item.source_updated_at == candidate.source_updated_at, "source revision time changed"
        assert item.revision_key == candidate.revision_key, "revision identity changed"
        assert item.predecessor_revision_key == candidate.predecessor_revision_key
        original_context = next(e for e in turn.context.visible_evidence if e.handle == item.handle)
        assert original_context.source_locator == candidate.source_locator, "source locator changed"
        assert item.source_item_key == candidate.source_item_key, "source item identity changed"
        delivered.append(identifier)
    assert set(delivered) == requested, "missing original triggers"
    assert projected.company_timeline_cutoff == max(e.recorded_at for e in projected.evidence)
    return {
        "source_ids": delivered,
        "company_timeline_cutoff": projected.company_timeline_cutoff.isoformat(),
        "source_descriptors": [s.model_dump(mode="json") for s in projected.sources],
        "objects": len(projected.object_catalog),
        "state_entries": sum(len(o.beliefs) for o in projected.objects),
        "goals": len(projected.goals),
        "goal_catalog_complete": projected.goal_catalog_complete,
        "search_rounds_available": turn.remaining_search_rounds,
        "snapshot": session.snapshot.model_dump(mode="json"),
        "company_state_owner_object_id": str(app.config.company_state_owner_object_id),
        "company_state_fallback_handle": projected.company_state_fallback_handle.model_dump(
            mode="json"
        ),
        "boundary": "Native authorized preparation/read callbacks; no canonical publication/review",
    }


def prepare_case(app, provider, principal, case, directory):
    sources = tuple(EvidenceId(s) for s in case["evidence_ids"])
    bootstrap = BootstrapRequest(
        mode=BootstrapMode.ASSIMILATION,
        scope_id=RunId(
            "goal-selection:" + hashlib.sha256(str(directory).encode()).hexdigest()[:24]
        ),
        trigger_evidence_ids=sources,
        budget=RetrievalBudget(max_results=10, max_characters=app.config.bootstrap_max_characters),
    )
    initial = app.retrieval.bootstrap(principal.tenant_id, principal, bootstrap)
    runner = SharedIdentityBatchRunner(app, provider, app.config)
    runner.sessions = PreparationJournal(directory)
    session = _BatchSession(
        runner,
        principal,
        sources,
        str(bootstrap.scope_id),
        bootstrap,
        initial.snapshot,
        {"lookups": {}, "searches": []},
        initial_context=initial,
    )
    turn, cards = runner.prepare_context(session)
    checks = verify_context(app, principal, session, turn, case)
    save(
        directory / "prepared-turn.json",
        {
            **turn.model_dump(mode="json"),
            "protocol_version": turn.protocol_version,
        },
    )
    save(directory / "identity-sources.json", cards)
    save(directory / "preflight.json", checks)
    return session, turn, cards


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--database", required=True)
    parser.add_argument("--expected-database-oid", type=int, required=True)
    parser.add_argument("--live", action="store_true", help="Requires fresh spending authorization")
    args = parser.parse_args()
    out = args.directory.resolve()
    out.mkdir(parents=True, exist_ok=False)
    corpus = json.loads(CORPUS.read_text())
    # Spend any fresh allowance on the observed failure and unexecuted reuse case first.
    priority = {"scoped_done_work": 0, "reuse_audit_goal": 1, "base_fee_step": 2}
    campaign = sorted(cases(), key=lambda case: priority.get(case["name"], 3))
    save(out / "review-rubric.json", {
        **corpus["company_reassessment_review"],
        "cases": {c["name"]: c["company_reassessment"] for c in corpus["cases"]},
    })
    principal = PrincipalContext(
        tenant_id=TenantId("tenant-alpen"),
        principal_id=PrincipalId("source-trial-live-think"),
        policy_version=1,
    )

    def connect():
        return psycopg.connect(
            dbname=args.database,
            application_name="goal-selection-read-only",
            options="-c default_transaction_read_only=on -c statement_timeout=30000",
        )

    with connect() as connection:
        assert (
            connection.execute(
                "SELECT oid FROM pg_database WHERE datname=current_database()"
            ).fetchone()[0]
            == args.expected_database_oid
        ), "database identity changed"
        assert connection.execute("SHOW transaction_read_only").fetchone()[0] == "on"
    budget = ConversationBudget(calls=6, input_bytes=4_000_000, input_tokens=300_000)
    current = None
    case_dir = out

    def event(value):
        budget.observe(value)
        with (case_dir / "events.jsonl").open("a") as stream:
            stream.write(json.dumps(value) + "\n")
        save(out / "usage.json", budget.snapshot())

    def transport(command, prompt, workspace, timeout, environment=None, abort=None):
        schema = Path(command[command.index("--output-schema") + 1]).read_bytes()
        response = Path(command[command.index("--output-last-message") + 1])
        save(case_dir / "request.json", {"prompt": prompt, "schema": json.loads(schema)})
        if not args.live:
            response.write_text(
                json.dumps(
                    {
                        "result": {
                            "identity_batch": None,
                            "response": {
                                "kind": "finalize",
                                "objects": [],
                                "goal_updates": [],
                                "open_investigations": [],
                                "investigation_decisions": [],
                            },
                        }
                    }
                )
            )
            return subprocess.CompletedProcess(command, 0, "", "")
        budget.begin_call(prompt, schema)
        save(out / "usage.json", budget.snapshot())
        try:
            return _run_process(
                command,
                prompt,
                workspace,
                timeout,
                child_environment=environment,
                abort=abort,
                diagnostic_sink=event,
            )
        finally:
            if response.exists():
                raw = response.read_bytes()
                budget.record_output(raw)
                (case_dir / "raw-response.json").write_bytes(raw)
            save(out / "usage.json", budget.snapshot())

    provider = CodexCliProvider(
        CodexCliConfig(model="gpt-6-sol", reasoning_effort="high", timeout_seconds=600),
        runner=transport,
        tool_runner=transport,
        mcp_event_sink=event,
        mcp_tool_result_sink=event,
    )
    app = compose_runtime(
        connect,
        provider,
        identity_model=provider,
        semantic_config=SemanticExecutionConfig(
            company_state_owner_object_id=ObjectId("obj_9a8db5cdb8f34fb3ceb1923919367609"),
            provider_id="codex-cli-v1",
            model_version="gpt-6-sol:high",
            prompt_version=INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION,
            protocol_version=INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
        ),
        normal_write_capabilities=frozenset(
            {
                RunCapability.SEARCH,
                RunCapability.OBJECT_STATE,
                RunCapability.GOAL,
            }
        ),
    )
    save(
        out / "scope.json",
        {
            "mode": "live_read_only_company_reassessment"
            if args.live
            else "native_context_preparation",
            "database": args.database,
            "database_oid": args.expected_database_oid,
            "principal": principal.model_dump(mode="json"),
            "semantic_config": app.config.model_dump(mode="json"),
            "cases": [c["name"] for c in campaign],
            "limits": {"physical_calls": 6, "input_bytes": 4_000_000, "input_tokens": 300_000},
            "company_writes": 0,
            "assessment_run": "held",
            "boundary": "Native preparation/read tools; no canonical publication/review",
        },
    )
    try:
        for case in campaign:
            current = case["name"]
            case_dir = out / current
            case_dir.mkdir()
            session, turn, sources = prepare_case(app, provider, principal, case, case_dir)
            result = provider.propose_atomic_joint_batch(
                turn,
                sources,
                session.search,
                session.lookup,
                session.turn,
                lookup_goals=session.lookup_goals,
            )
            save(case_dir / "proposal.json", result)
            print(
                json.dumps({"case": current, "status": "proposed" if args.live else "prepared"}),
                flush=True,
            )
        save(
            out / "status.json",
            {"status": "awaiting_source_adjudication" if args.live else "prepared"},
        )
    except Exception as error:
        save(
            out / "failure.json",
            {"case": current, "type": type(error).__name__, "error": str(error)},
        )
        raise
    finally:
        save(out / "usage.json", budget.snapshot())


if __name__ == "__main__":
    main()
