"""Bounded shared assessments over selected existing goals; no Person-specific inference."""

from __future__ import annotations

import argparse
import json
import shutil
import time
from pathlib import Path

import psycopg

from fyralis.app import GoalHostPolicy, compose_runtime
from fyralis.foundation import ObjectId, PrincipalContext, PrincipalId, TenantId
from fyralis.product.goals import ProductGoalService
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.conversation_usage import ConversationBudget
from fyralis.semantic_loop import SemanticExecutionConfig
from scripts.qualify_goal_brief_live import Calls, save, sha

ROOT = Path(__file__).resolve().parents[1]


def original_records(connect):
    with connect() as c:
        return {
            "database_oid": c.execute(
                "SELECT oid FROM pg_database WHERE datname=current_database()"
            ).fetchone()[0],
            "goals": c.execute(
                "SELECT md5(string_agg(record::text,E'\\n' ORDER BY version_id)) "
                "FROM semantic_runs.goal_versions"
            ).fetchone()[0],
            "state": c.execute(
                "SELECT md5(string_agg(to_jsonb(s)::text,E'\\n' ORDER BY entry_version_id)) "
                "FROM semantic_runs.object_local_state_entry_versions s"
            ).fetchone()[0],
        }


def prepare(args):
    args.bundle.mkdir(parents=True, exist_ok=False)
    runtime = args.bundle / "runtime"
    shutil.copytree(
        ROOT / "src" / "fyralis",
        runtime / "src" / "fyralis",
        ignore=shutil.ignore_patterns("__pycache__"),
    )
    (runtime / "scripts").mkdir()
    for name in (
        "qualify_goal_interventions.py",
        "qualify_goal_brief_live.py",
        "serve_company_preview.py",
    ):
        shutil.copy2(ROOT / "scripts" / name, runtime / "scripts" / name)
    save(
        args.bundle / "runtime-freeze.json",
        {str(p.relative_to(runtime)): sha(p) for p in runtime.rglob("*") if p.is_file()},
    )

    def connect():
        return psycopg.connect(dbname=args.database, options="-c default_transaction_read_only=on")

    before = original_records(connect)
    with connect() as c:
        rows = c.execute(
            "SELECT g.record FROM semantic_runs.goal_entries e "
            "JOIN semantic_runs.goal_versions g ON g.tenant_id=e.tenant_id "
            "AND g.goal_id=e.goal_id AND g.version=e.current_version "
            "WHERE e.tenant_id=%s AND e.goal_id=ANY(%s)",
            (args.tenant, args.goal_id),
        ).fetchall()
    goals = {g["goal_id"]: g for (g,) in rows}
    assert set(goals) == set(args.goal_id)
    assert all(g["status"] == "active" for g in goals.values())
    save(
        args.bundle / "scope.json",
        {
            "database": args.database,
            "tenant": args.tenant,
            "principal": args.principal,
            "actor": args.actor,
            "goal_ids": args.goal_id,
            "goals": goals,
            "before": before,
            "canonical_writes": False,
            "assimilation_resumed": False,
        },
    )
    save(
        args.bundle / "budget.json",
        {
            "authorization": "Pending explicit fresh allowance; preparation spends zero calls.",
            "max_physical_calls": args.max_calls,
            "status": "prepared",
            "reservations": [],
            "usage": ConversationBudget(
                calls=args.max_calls, input_bytes=32_000_000, input_tokens=2_000_000
            ).snapshot(),
        },
    )
    print(json.dumps({"prepared": str(args.bundle), "goals": len(goals), "calls": 0}), flush=True)


def run(args):
    assert args.authorize_live, "Fresh explicit allowance required"
    assert args.bundle / "runtime" == ROOT, "Run the frozen runtime"
    frozen = json.loads((args.bundle / "runtime-freeze.json").read_text())
    assert all(sha(ROOT / p) == digest for p, digest in frozen.items())
    scope = json.loads((args.bundle / "scope.json").read_text())
    viewer = PrincipalContext(
        tenant_id=TenantId(scope["tenant"]),
        principal_id=PrincipalId(scope["principal"]),
        policy_version=1,
    )

    def connect():
        return psycopg.connect(
            dbname=scope["database"],
            application_name="goal-intervention-proof",
            options="-c statement_timeout=30000",
        )

    assert original_records(connect) == scope["before"]
    owners = frozenset(ObjectId(g["owner_object_id"]) for g in scope["goals"].values())
    policy = GoalHostPolicy(
        principal=viewer, refresh_owner_object_ids=owners, product_goal_owner_object_ids=owners
    )
    calls = Calls(args.bundle, "shared-goal-assessment")
    assert calls.ledger["status"] == "prepared" and calls.budget.usage.physical_calls == 0
    calls.ledger["authorization"] = "User approved fresh bounded shared goal assessments."
    calls.persist()
    provider = CodexCliProvider(
        CodexCliConfig(model="gpt-6-sol", reasoning_effort="medium", timeout_seconds=240),
        runner=calls.invoke,
        tool_runner=calls.invoke,
        mcp_event_sink=calls.event,
        mcp_tool_result_sink=calls.event,
    )

    class ObservedModel:
        def deliberate(self, request):
            save(args.bundle / f"turn-{time.time_ns()}.json", request.model_dump(mode="json"))
            return provider.deliberate(request)

    runtime = compose_runtime(
        connect,
        ObservedModel(),
        goal_gap_authorizer=lambda p, g: (
            g.goal_id in scope["goal_ids"] and policy.gap_authorizer(p, g)
        ),
        goal_gap_reader_authorizer=policy.product_goal_authorizer,
        goal_graph_reader_authorizer=policy.product_goal_authorizer,
        goal_gap_worker_authorizer=policy.worker_authorizer,
        semantic_config=SemanticExecutionConfig(
            provider_id="codex-cli", model_version="gpt-6-sol:medium"
        ),
    )
    product = ProductGoalService(
        connect=connect,
        retrieval=runtime.retrieval,
        goals=runtime.goals,
        gaps=runtime.goal_gaps,
        goal_next=runtime.goal_next,
        graph=runtime.goal_graphs,
        object_states=runtime.object_states,
        authorizer=policy.product_goal_authorizer,
    )
    results = []
    try:
        for goal_id in scope["goal_ids"]:
            goal = scope["goals"][goal_id]
            runtime.goal_gaps.request_refresh(
                viewer,
                goal_id,
                args.bundle.name + ":" + goal_id,
                expected_goal_version_id=goal["version_id"],
            )
            result = runtime.goal_gap_worker.run_once(viewer, goal_ids=(goal_id,))
            gap = runtime.goal_gaps.get(viewer, goal_id)
            results.append(
                {
                    "goal_id": goal_id,
                    "worker": result.model_dump(mode="json"),
                    "view": gap.model_dump(mode="json"),
                }
            )
            save(args.bundle / f"assessment-{len(results)}.json", results[-1])
            if result.failed or gap.current_gap.freshness != "current":
                raise RuntimeError("Assessment failed; preserve result and stop")
        used = calls.budget.usage.physical_calls
        started = time.monotonic()
        view = product.personal_projection(
            viewer, ObjectId(scope["actor"]), owner_object_ids=owners
        )
        elapsed = time.monotonic() - started
        save(args.bundle / "personal-read.json", view.model_dump(mode="json"))
        # All People assessed through the same publication, never an actor-filtered generation.
        persons = {
            i["person_id"]
            for result in results
            for c in result["view"]["current_gap"]["conditions"]
            for i in c["interventions"]
        }
        for ordinal, person in enumerate(sorted(persons)):
            other = product.personal_projection(viewer, ObjectId(person), owner_object_ids=owners)
            save(args.bundle / f"person-{ordinal}.json", other.model_dump(mode="json"))
        assert original_records(connect) == scope["before"]
        assert calls.budget.usage.physical_calls == used
        save(
            args.bundle / "result.json",
            {
                "status": "completed",
                "goals": len(results),
                "people_with_interventions": len(persons),
                "personal_read_seconds": elapsed,
                "read_model_calls": 0,
                "originals_unchanged": True,
                "usage": calls.budget.snapshot(),
            },
        )
    finally:
        calls.ledger["status"] = "closed"
        calls.persist()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("prepare", "run"))
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--database")
    parser.add_argument("--tenant")
    parser.add_argument("--principal")
    parser.add_argument("--actor")
    parser.add_argument("--goal-id", action="append", default=[])
    parser.add_argument("--max-calls", type=int, default=6, choices=range(1, 13))
    parser.add_argument("--authorize-live", action="store_true")
    args = parser.parse_args()
    args.bundle = args.bundle.resolve()
    if args.mode == "prepare":
        assert all((args.database, args.tenant, args.principal, args.actor, args.goal_id))
        prepare(args)
    else:
        run(args)


if __name__ == "__main__":
    main()
