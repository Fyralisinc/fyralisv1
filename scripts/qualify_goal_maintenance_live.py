"""One authorized six-call assessment/Next maintenance run in the existing Alpen preview copy."""

import argparse
import hashlib
import json
import shutil
from datetime import UTC, datetime
from pathlib import Path

import psycopg

from fyralis.answering import GoalNextResolveRequest
from fyralis.app import GoalHostPolicy, compose_runtime
from fyralis.foundation import ObjectId, PrincipalContext, PrincipalId, TenantId
from fyralis.product.goals import ProductGoalService
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.conversation_usage import ConversationBudget
from fyralis.semantic_loop import (
    INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION,
    INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
    SemanticExecutionConfig,
)
from scripts.qualify_goal_brief_live import Calls, save, sha

ROOT = Path(__file__).resolve().parents[1]
DATABASE = "fyralis_goal_brief_live_20261013_02"
DATABASE_OID = 517453042
GOAL = "goal:10f757cdd29afa38401af81fa36e5282"


def prepare(bundle: Path, parent: Path | None = None) -> None:
    bundle.mkdir(mode=0o700, parents=True, exist_ok=False)
    runtime = bundle / "runtime"
    shutil.copytree(
        ROOT / "src" / "fyralis",
        runtime / "src" / "fyralis",
        ignore=shutil.ignore_patterns("__pycache__"),
    )
    scripts = runtime / "scripts"
    scripts.mkdir()
    for name in ("qualify_goal_maintenance_live.py", "qualify_goal_brief_live.py"):
        shutil.copy2(ROOT / "scripts" / name, scripts / name)
    files = {
        str(path.relative_to(runtime)): sha(path) for path in runtime.rglob("*") if path.is_file()
    }
    save(bundle / "runtime-freeze.json", {"files": files})
    prior = json.loads((parent / "budget.json").read_text()) if parent else None
    if prior is not None:
        assert prior["status"] == "closed" and prior["max_physical_calls"] == 6
    used = prior["usage"] if prior else {}
    limit = 6 - used.get("physical_calls", 0)
    assert limit > 0
    remaining_bytes = 32_000_000 - sum(
        used.get(key, 0) for key in ("prompt_bytes", "response_schema_bytes", "mcp_response_bytes")
    )
    remaining_tokens = 2_000_000 - (used.get("input_tokens") or 0)
    save(
        bundle / "budget.json",
        {
            "authorization": "User allows six fresh calls for the audit Goal in the preview copy.",
            "max_physical_calls": limit,
            "parent_budget": str(parent / "budget.json") if parent else None,
            "parent_budget_sha256": sha(parent / "budget.json") if parent else None,
            "remaining_input_bytes": remaining_bytes,
            "remaining_input_tokens": remaining_tokens,
            "status": "prepared",
            "reservations": [],
            "usage": ConversationBudget(
                calls=limit, input_bytes=remaining_bytes, input_tokens=remaining_tokens
            ).snapshot(),
        },
    )
    save(
        bundle / "scope.json",
        {
            "database": DATABASE,
            "database_oid": DATABASE_OID,
            "goal_id": GOAL,
            "original_database_writes": False,
            "assimilation_resumed": False,
            "company_snapshot": "Historical Alpen snapshot; company completeness unqualified.",
        },
    )
    print(json.dumps({"prepared": str(bundle), "physical_calls": 0}), flush=True)


def run(bundle: Path, parent: Path | None = None) -> None:
    frozen = json.loads((bundle / "runtime-freeze.json").read_text())
    assert all(sha(bundle / "runtime" / name) == digest for name, digest in frozen["files"].items())
    assert bundle / "runtime" == ROOT, "Execute the saved runtime, not mutable workspace code"
    viewer = PrincipalContext(
        tenant_id=TenantId("tenant-alpen"),
        principal_id=PrincipalId("source-trial-live-think"),
        policy_version=1,
    )

    def connect():
        return psycopg.connect(
            dbname=DATABASE,
            application_name="goal-maintenance-six-call-check",
            options="-c statement_timeout=30000",
        )

    def originals():
        with connect() as c:
            assert (
                c.execute(
                    "SELECT oid FROM pg_database WHERE datname=current_database()"
                ).fetchone()[0]
                == DATABASE_OID
            )
            return {
                "goals": c.execute(
                    "SELECT md5(string_agg(record::text,E'\\n' ORDER BY version_id)) "
                    "FROM semantic_runs.goal_versions"
                ).fetchone()[0],
                "state": c.execute(
                    "SELECT md5(string_agg(to_jsonb(s)::text,E'\\n' ORDER BY entry_version_id)) "
                    "FROM semantic_runs.object_local_state_entry_versions s"
                ).fetchone()[0],
                "gap_assessments": c.execute(
                    "SELECT count(*) FROM semantic_runs.goal_gap_assessments"
                ).fetchone()[0],
                "next_runs": c.execute(
                    "SELECT count(*) FROM semantic_runs.goal_next_runs"
                ).fetchone()[0],
            }

    before = originals()
    save(bundle / "before.json", before)
    with connect() as c:
        record = c.execute(
            "SELECT record FROM semantic_runs.goal_versions WHERE goal_id=%s "
            "ORDER BY version DESC LIMIT 1",
            (GOAL,),
        ).fetchone()[0]
    owner = ObjectId(record["owner_object_id"])
    policy = GoalHostPolicy(
        principal=viewer,
        refresh_owner_object_ids=frozenset({owner}),
        next_owner_object_ids=frozenset({owner}),
        product_goal_owner_object_ids=frozenset({owner}),
    )
    calls = Calls(bundle, "audit-maintenance")
    budget_record = calls.ledger
    if parent is not None:
        assert budget_record["parent_budget"] == str(parent / "budget.json")
        assert sha(parent / "budget.json") == budget_record["parent_budget_sha256"]
        previous_usage = calls.budget.usage
        calls.budget = ConversationBudget(
            calls=calls.limit,
            input_bytes=budget_record["remaining_input_bytes"],
            input_tokens=budget_record["remaining_input_tokens"],
        )
        calls.budget.usage = previous_usage
    config = CodexCliConfig(model="gpt-6-sol", reasoning_effort="high", timeout_seconds=600)
    save(
        bundle / "transport.json",
        {
            "model": config.model,
            "reasoning_effort": config.reasoning_effort,
            "executable": config.executable,
            "executable_sha256": sha(Path(config.executable)),
        },
    )
    provider = CodexCliProvider(
        config,
        runner=calls.invoke,
        tool_runner=calls.invoke,
        mcp_event_sink=calls.event,
        mcp_tool_result_sink=calls.event,
    )
    originals_in_request = []
    actual_transport = calls.invoke

    def guarded_transport(command, prompt, workspace, timeout, environment=None, abort=None):
        if parent is not None:
            assert sha(parent / "budget.json") == budget_record["parent_budget_sha256"]
        if parent is None and calls.budget.usage.physical_calls == 0:
            assert originals_in_request
            assert "GOAL_GAP_CONTRACT goal-gap-v10" in prompt
            assert all(
                content in prompt
                or json.dumps(content)[1:-1] in prompt
                or json.dumps(content, ensure_ascii=False)[1:-1] in prompt
                for content in originals_in_request
            )
            save(
                bundle / "source-preflight.json",
                {
                    "physical_calls": 0,
                    "original_goal_support_complete_in_native_context": True,
                    "original_goal_support_complete_in_rendered_request": True,
                    "prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
                },
            )
        return actual_transport(command, prompt, workspace, timeout, environment, abort)

    provider._runner = guarded_transport
    provider._tool_runner = guarded_transport

    class SourceGuard:
        def deliberate(self, request):
            if request.allow_goal_gap and calls.budget.usage.physical_calls == 0:
                shown = {e.handle: e for e in request.context.visible_evidence}
                support = runtime.retrieval.hydrate_evidence(
                    viewer.tenant_id,
                    viewer,
                    request.context.snapshot,
                    tuple(record["supporting_evidence_ids"]),
                )
                assert support.evidence
                for evidence in support.evidence:
                    assert evidence.handle in shown
                    assert shown[evidence.handle].content == evidence.content
                    assert shown[evidence.handle].source_created_at == evidence.source_created_at
                    assert shown[evidence.handle].source_updated_at == evidence.source_updated_at
                    originals_in_request.append(evidence.content)
            return provider.deliberate(request)

    runtime = compose_runtime(
        connect,
        SourceGuard(),
        goal_gap_authorizer=lambda p, g: g.goal_id == GOAL and policy.gap_authorizer(p, g),
        goal_next_authorizer=lambda p, g: g.goal_id == GOAL and policy.next_authorizer(p, g),
        goal_gap_worker_authorizer=policy.worker_authorizer,
        goal_graph_reader_authorizer=policy.product_goal_authorizer,
        semantic_config=SemanticExecutionConfig(
            provider_id="codex-cli",
            model_version="gpt-6-sol:high",
            prompt_version=INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION,
            protocol_version=INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
        ),
    )
    product = ProductGoalService(
        retrieval=runtime.retrieval,
        goals=runtime.goals,
        gaps=runtime.goal_gaps,
        goal_next=runtime.goal_next,
        graph=runtime.goal_graphs,
        object_states=runtime.object_states,
        connect=connect,
        authorizer=policy.product_goal_authorizer,
    )
    before_view = product.focus(viewer, GOAL, include_state=False)
    save(bundle / "view-before.json", before_view.model_dump(mode="json"))
    try:
        # The saved v8 brief is cut off. Explicitly backfill the current v9 contract once, then
        # let the actual independent worker publish assessment and maintain Next.
        if parent is None:
            runtime.goal_gaps.request_refresh(
                viewer,
                GOAL,
                "maintained-v9-" + bundle.name,
                expected_goal_version_id=record["version_id"],
            )
        else:
            # Explicitly correct a host-profile preflight failure using a new immutable command.
            # Preserve the old failed request and reuse the successful saved assessment.
            old = json.loads((parent / "view-after.json").read_text())
            assert old["latest_next"]["failure_code"] == "inline_search_scope_mismatch"
            assert before_view.gap.assessment_id == old["gap"]["assessment_id"]
            assert before_view.gap.freshness == "current"
            corrected = runtime.goal_next.prepare(
                viewer,
                GOAL,
                GoalNextResolveRequest(
                    command_id="corrected-question-profile:" + bundle.name,
                    expected_goal_version_id=record["version_id"],
                    expected_gap_assessment_id=before_view.gap.assessment_id,
                ),
            )
            runtime.goal_next._store.register(viewer, corrected)
        result = runtime.goal_gap_worker.run_once(viewer, goal_ids=(GOAL,), max_refreshes=1)
        view = product.focus(viewer, GOAL, include_state=False)
        save(bundle / "worker-result.json", result.model_dump(mode="json"))
        save(bundle / "view-after.json", view.model_dump(mode="json"))
        used = calls.budget.usage.physical_calls
        read_again = product.focus(viewer, GOAL, include_state=False)
        assert (read_again.goal, read_again.gap, read_again.latest_next) == (
            view.goal,
            view.gap,
            view.latest_next,
        )
        assert calls.budget.usage.physical_calls == used
        if result.failed == result.next_failed == 0 and result.next_processed == 1:
            idle = runtime.goal_gap_worker.run_once(viewer, goal_ids=(GOAL,), max_refreshes=1)
            assert idle.processed == idle.next_processed == 0
            assert calls.budget.usage.physical_calls == used
            save(bundle / "idle-proof.json", idle.model_dump(mode="json"))
        print(
            json.dumps(
                {
                    "result": result.model_dump(mode="json"),
                    "physical_calls": used,
                    "next_status": view.latest_next.status if view.latest_next else None,
                }
            ),
            flush=True,
        )
    except Exception as error:
        save(bundle / "failure.json", {"type": type(error).__name__, "error": str(error)})
        raise
    finally:
        after = originals()
        save(bundle / "after.json", after)
        assert before["goals"] == after["goals"] and before["state"] == after["state"]
        calls.ledger["status"] = "closed"
        calls.ledger["closed_at"] = datetime.now(UTC).isoformat()
        calls.persist()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("prepare", "run"))
    parser.add_argument("--bundle", required=True, type=Path)
    parser.add_argument("--authorize-six-calls", action="store_true")
    parser.add_argument("--parent-bundle", type=Path)
    args = parser.parse_args()
    if not args.authorize_six_calls:
        parser.error("Requires explicit fresh six-call authorization")
    (prepare if args.mode == "prepare" else run)(
        args.bundle.resolve(), args.parent_bundle.resolve() if args.parent_bundle else None
    )


if __name__ == "__main__":
    main()
