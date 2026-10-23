"""Freeze/qualify a personal Goal pipeline in an existing isolated preview with one fresh ledger."""

import argparse
import json
import shutil
import sys
from datetime import UTC, datetime
from pathlib import Path

import psycopg

from scripts.qualify_goal_brief_live import Calls, save, sha


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "run"))
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--workspace", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--database")
    parser.add_argument("--tenant")
    parser.add_argument("--principal")
    parser.add_argument("--person")
    parser.add_argument("--compatible-migrations", type=Path)
    parser.add_argument("--authorization")
    parser.add_argument("--parent-bundle", type=Path)
    parser.add_argument("--command-id", default="qualification-1")
    parser.add_argument("--max-calls", type=int, default=8)
    args = parser.parse_args()
    if args.action == "prepare":
        if not all(
            (args.database, args.tenant, args.principal, args.person, args.compatible_migrations)
        ):
            parser.error(
                "prepare requires the exact preview, identity and compatible migration bundle"
            )
        args.bundle.mkdir(mode=0o700, parents=True, exist_ok=False)
        frozen = args.bundle / "runtime"
        hashes = {}
        paths_to_freeze = [
            *sorted((args.workspace / "src").rglob("*")),
            args.workspace / "scripts/qualify_person_goals_live.py",
            args.workspace / "scripts/qualify_goal_brief_live.py",
        ]
        for path in paths_to_freeze:
            if path.is_file() and path.suffix in {".py", ".md", ".json"}:
                relative = path.relative_to(args.workspace)
                target = frozen / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(path, target)
                hashes[str(relative)] = sha(target)
        save(args.bundle / "source-freeze.json", hashes)
        shutil.copy2(Path(__file__), args.bundle / "harness.py")
        shutil.copytree(args.compatible_migrations, frozen / "migrations")
        relative = "semantic_runs/090_person_goal_views.sql"
        shutil.copy2(args.workspace / "migrations" / relative, frozen / "migrations" / relative)
        manifest = json.loads((frozen / "migrations/manifest.json").read_text())
        paths = next(
            c["migrations"] for c in manifest["components"] if c["name"] == "semantic_runs"
        )
        if relative not in paths:
            paths.append(relative)
        (frozen / "migrations/manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
        sys.path.insert(0, str(frozen / "src"))
        from fyralis.app.person_goal_material import PersonGoalMaterial
        from fyralis.foundation import ObjectId, PrincipalContext

        def read_connect():
            return psycopg.connect(
                dbname=args.database, options="-c default_transaction_read_only=on"
            )

        with read_connect() as c:
            identity = c.execute(
                "SELECT oid FROM pg_database WHERE datname=current_database()"
            ).fetchone()
            assert identity is not None
            owners = sorted(
                r[0]
                for r in c.execute(
                    "SELECT DISTINCT owner_object_id FROM semantic_runs.goal_entries "
                    "WHERE tenant_id=%s",
                    (args.tenant,),
                )
            )
        principal = PrincipalContext(
            tenant_id=args.tenant, principal_id=args.principal, policy_version=1
        )
        material = PersonGoalMaterial(
            read_connect,
            principal,
            ObjectId(args.person),
            authorizer=lambda p, g: str(g.owner_object_id) in owners,
        )
        material.prepare()
        save(args.bundle / "preflight-material.json", material.data)
        save(args.bundle / "preflight-packet.json", material.packet())
        save(
            args.bundle / "target.json",
            {
                "database": args.database,
                "oid": identity[0],
                "principal": principal.model_dump(mode="json"),
                "person": args.person,
                "owners": owners,
                "preflight_model_calls": 0,
                "preflight_database_writes": 0,
                "accessible_active_goals": len(material.data["goals"]),
            },
        )
        print(json.dumps({"prepared": str(args.bundle), "model_calls": 0}), flush=True)
        return
    if not args.authorization or not 1 <= args.max_calls <= 8:
        parser.error("run requires fresh human spending authorization and at most eight calls")
    if (args.bundle / "budget.json").exists():
        parser.error("This ledger already exists; never reopen/reset it")
    target = json.loads((args.bundle / "target.json").read_text())
    prior = None
    if args.parent_bundle is not None:
        prior = json.loads((args.parent_bundle / "budget.json").read_text())
        parent_target = json.loads((args.parent_bundle / "target.json").read_text())
        assert prior["status"] == "closed"
        assert all(
            target[k] == parent_target[k]
            for k in ("database", "oid", "principal", "person", "owners")
        )
        assert args.max_calls == prior["max_physical_calls"]
    frozen = args.bundle / "runtime"
    hashes = json.loads((args.bundle / "source-freeze.json").read_text())
    assert all(sha(frozen / p) == h == sha(args.workspace / p) for p, h in hashes.items())
    sys.path.insert(0, str(frozen / "src"))
    from fyralis.app.migrations import apply_migrations, load_migration_bundle
    from fyralis.app.person_goals import PersonGoalService
    from fyralis.foundation import ObjectId, PrincipalContext
    from fyralis.providers import CodexCliConfig, CodexCliProvider
    from fyralis.providers.conversation_usage import ConversationBudget

    def connect():
        return psycopg.connect(
            dbname=target["database"], application_name="person-goal-qualification"
        )

    with connect() as c:
        identity = c.execute(
            "SELECT oid FROM pg_database WHERE datname=current_database()"
        ).fetchone()
        assert identity is not None and identity[0] == target["oid"]
        apply_migrations(c, load_migration_bundle(frozen / "migrations"))
    save(
        args.bundle / "budget.json",
        {
            "authorization": args.authorization,
            "max_physical_calls": args.max_calls,
            "status": "prepared",
            "reservations": prior["reservations"] if prior else [],
            "parent_bundle": str(args.parent_bundle) if prior else None,
            "parent_budget_sha256": sha(args.parent_bundle / "budget.json") if prior else None,
            "usage": prior["usage"]
            if prior
            else ConversationBudget(
                calls=args.max_calls, input_bytes=32_000_000, input_tokens=2_000_000
            ).snapshot(),
        },
    )
    calls = Calls(args.bundle, "personal-goal-source-review")
    try:
        config = CodexCliConfig(model="gpt-6-sol", reasoning_effort="high", timeout_seconds=600)
        save(
            args.bundle / "transport.json",
            {
                "model": config.model,
                "reasoning_effort": config.reasoning_effort,
                "executable": config.executable,
                "executable_sha256": sha(Path(config.executable)),
            },
        )
        provider = CodexCliProvider(
            config,
            tool_runner=calls.invoke,
            mcp_event_sink=calls.event,
            mcp_tool_result_sink=calls.event,
        )
        principal = PrincipalContext.model_validate_json(json.dumps(target["principal"]))
        person = ObjectId(target["person"])
        owners = frozenset(ObjectId(o) for o in target["owners"])

        def permitted(p, g):
            return p == principal and g.tenant_id == p.tenant_id and g.owner_object_id in owners

        service = PersonGoalService(
            connect,
            owner_object_ids=owners,
            reader_authorizer=permitted,
            model=provider,
            authorizer=lambda p, o: p == principal and o == person,
            person_object_id=person,
        )
        result = service.prepare(principal, person, args.command_id)
        save(args.bundle / "result.json", result)
        save(args.bundle / "saved-view.json", service.read(principal, person))
        save(args.bundle / "idle.json", service.run_once(principal))
        print(json.dumps(result), flush=True)
    except Exception as error:
        save(args.bundle / "failure.json", {"type": type(error).__name__, "message": str(error)})
        raise
    finally:
        calls.ledger["status"] = "closed"
        calls.ledger["closed_at"] = datetime.now(UTC).isoformat()
        calls.persist()


if __name__ == "__main__":
    main()
