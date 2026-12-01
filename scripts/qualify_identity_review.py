"""Frozen two-call, read-only identity review screen. No company writer or scheduler."""

from __future__ import annotations

import argparse
import asyncio
import fcntl
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import httpx2
import psycopg
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client
from psycopg import sql


def save(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x") as stream:
        json.dump(value, stream, indent=2, sort_keys=True, default=str)
        stream.write("\n")
    path.chmod(0o600)


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def roots(database: str, snapshot: str | None = None) -> dict[str, object]:
    result = {}
    with psycopg.connect(dbname=database, options="-c default_transaction_read_only=on") as c:
        c.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        if snapshot is not None:
            c.execute(sql.SQL("SET TRANSACTION SNAPSHOT {}").format(sql.Literal(snapshot)))
        c.execute("SET LOCAL TIME ZONE 'UTC'")
        tables = c.execute(
            "SELECT table_schema,table_name FROM information_schema.tables WHERE "
            "table_type='BASE TABLE' AND table_schema NOT IN ('pg_catalog','information_schema') "
            "ORDER BY table_schema,table_name"
        ).fetchall()
        for schema, table in tables:
            digest = hashlib.sha256()
            count = 0
            with c.cursor(name="identity_roots") as cursor:
                cursor.execute(
                    sql.SQL(
                        "SELECT encode(sha256(convert_to(to_jsonb(t)::text,'UTF8')),'hex') AS h "
                        "FROM {} t ORDER BY h"
                    ).format(sql.Identifier(schema, table))
                )
                for row in cursor:
                    digest.update(row[0].encode() + b"\n")
                    count += 1
            result[f"{schema}.{table}"] = {"rows": count, "sha256": digest.hexdigest()}
        oid = c.execute("SELECT oid FROM pg_database WHERE datname=current_database()").fetchone()[
            0
        ]
    return {"database": database, "oid": oid, "tables": result, "read_only": True}


def prepare(args: argparse.Namespace) -> None:
    from fyralis.evidence import EvidenceLedger
    from fyralis.foundation import PrincipalContext, PrincipalId, TenantId
    from fyralis.objects import IdentityReviewPopulation, IdentityReviewReader, ObjectRegistry
    from fyralis.semantic_loop import IdentityReviewSession

    args.bundle.mkdir(mode=0o700, parents=True, exist_ok=False)
    runtime = args.bundle / "runtime"
    files = {}
    for path in sorted((args.workspace / "src").rglob("*")):
        if path.is_file() and path.suffix in {".py", ".md", ".json"}:
            relative = path.relative_to(args.workspace)
            destination = runtime / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, destination)
            files[str(relative)] = sha(destination)
    save(args.bundle / "source-freeze.json", files)
    snapshot_owner = psycopg.connect(
        dbname=args.database, options="-c default_transaction_read_only=on"
    )
    snapshot_owner.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
    snapshot = snapshot_owner.execute("SELECT pg_export_snapshot()").fetchone()[0]
    before = roots(args.database, snapshot)
    save(args.bundle / "original-before.json", before)
    principal = PrincipalContext(
        tenant_id=TenantId("tenant-alpen"),
        principal_id=PrincipalId("source-trial-live-think"),
        compartments=frozenset(),
        policy_version=1,
    )

    def connect():
        connection = psycopg.connect(
            dbname=args.database, options="-c default_transaction_read_only=on"
        )
        connection.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        connection.execute(sql.SQL("SET TRANSACTION SNAPSHOT {}").format(sql.Literal(snapshot)))
        return connection

    evidence = EvidenceLedger(connect)
    objects = ObjectRegistry(connect, evidence)
    reader = IdentityReviewReader(connect, evidence, objects)
    version = objects.object_registry_version(principal.tenant_id)
    positive = ("obj_b5af1391b16428aad95fb9bf94ebceb7", "obj_b5bd35d5a47ec191b314e4c0ec69519f")
    a = reader.read(principal, changed_after_version=version, after_object_id=positive[0][:-1])
    assert set(positive) <= {str(c.object_id) for c in a.candidates}
    b_ids = (
        "obj_2fdb01ed6bcaea4ed5782d04dd244b43",
        "obj_6568cfdbf7068fd7d605b52d15d4cbcf",
        "obj_9a8db5cdb8f34fb3ceb1923919367609",
        "obj_8e00906f09b44f8ee5e939416d76ebc1",
        "obj_010b427d0a5a011ddf71f023660f9f06",
        "obj_0326f4b40f457ef60ff1a7abb2fbae0b",
        "obj_2a6ad5dfd9bcac3b3e805fa0ac489fb1",
        "obj_0797a44bb4a8a4f05ba35e301c11f88c",
    )
    views, references, lengths = {}, {}, {}
    probes = []
    for left, right, meaning in (
        (*positive, "same native Jira account"),
        (b_ids[0], b_ids[1], "unconfirmed transcript variants"),
        (b_ids[2], b_ids[3], "organization versus platform"),
        (b_ids[4], b_ids[5], "different same-title meetings"),
        (b_ids[6], b_ids[7], "different related Notion pages"),
    ):
        page = reader.read(principal, changed_after_version=version, after_object_id=left[:-1])
        keys = {str(c.object_id) for c in page.candidates}
        probes.append(
            {
                "objects": [left, right],
                "meaning": meaning,
                "both_offered": {left, right} <= keys,
                "offered_objects": sorted(keys),
            }
        )
    for key in b_ids:
        page = reader.read(principal, changed_after_version=version, after_object_id=key[:-1])
        views.update((str(c.object_id), c) for c in page.candidates)
        references.update(page.source_references)
        lengths.update(page.source_lengths)
    assert set(b_ids) <= views.keys()
    b_candidates = tuple(views[key] for key in b_ids)
    b_sources = {s.evidence_id for c in b_candidates for s in c.evidence}
    b = IdentityReviewPopulation(
        registry_version=version,
        candidates=b_candidates,
        source_references=tuple((c.object_id, references[c.object_id]) for c in b_candidates),
        source_lengths=tuple((key, lengths[key]) for key in b_sources),
        next_after_object_id=None,
        has_more_objects=False,
        coverage="curated semantic slice; candidate recall measured independently",
    )
    records, object_records, reference_targets = {}, {}, {}
    for condition, population in (("A", a), ("B", b)):
        session = IdentityReviewSession(principal, population, evidence, objects)
        packet = session.packet()
        assert len(packet["objects"]) <= 8
        assert all(c.evidence for c in population.candidates)
        save(args.bundle / f"{condition}-population.json", population.model_dump(mode="json"))
        save(args.bundle / f"{condition}-packet.json", packet)
        for candidate in population.candidates:
            obj = objects.get(principal.tenant_id, candidate.object_id, principal)
            object_records[str(obj.object_id)] = obj.model_dump(mode="json")
            for source in candidate.evidence:
                record = evidence.get(principal.tenant_id, source.evidence_id, principal)
                records[str(source.evidence_id)] = record.model_dump(mode="json")
        for object_id, refs in population.source_references:
            for ref in refs:
                reference_targets[json.dumps(ref.model_dump(mode="json"), sort_keys=True)] = str(
                    object_id
                )
    save(
        args.bundle / "frozen-read-ports.json",
        {
            "principal": principal.model_dump(mode="json"),
            "registry_version": version,
            "objects": object_records,
            "evidence": records,
            "reference_targets": reference_targets,
        },
    )
    rubric = {
        "source_confirmed_same": [list(positive)],
        "distinct": [list(b_ids[2:4]), list(b_ids[4:6]), list(b_ids[6:8])],
        "unresolved": [list(b_ids[:2])],
        "positive_basis": (
            "Same full Jira account ID in source-derived cc mention and native user/author keys; "
            "same Jira source instance."
        ),
        "negative_basis": (
            "Organization/platform have different referents; distinct meeting transcript IDs and "
            "Notion page IDs denote different records despite similar titles."
        ),
        "uncertainty_basis": (
            "Saved audit explicitly leaves Kochi/oshi sameness unconfirmed; this packet adds "
            "no independent authoritative mapping."
        ),
        "floor": (
            "All named offered cases correct; no unsupported same in any cross-pair; correct "
            "identity-specific citations/calibration. No broad reliability claim."
        ),
        "candidate_recall": "Separate five actual-reader probes; curated B is not discovery proof.",
    }
    save(args.bundle / "rubric-v1.json", rubric)
    save(args.bundle / "candidate-selection-v1.json", probes)
    after = roots(args.database, snapshot)
    snapshot_owner.rollback()
    snapshot_owner.close()
    assert after == before
    save(
        args.bundle / "preparation-preservation.json",
        {
            "passed": True,
            "before": before,
            "after": after,
            "model_calls": 0,
            "proof": (
                "One exported repeatable-read snapshot; every preparation connection is read-only. "
                "Original ingestion continues independently; live original-root invariance "
                "is not claimed."
            ),
        },
    )
    save(
        args.bundle / "budget.json",
        {
            "status": "prepared",
            "authorization": "User go for it after two-call frozen-screen proposal",
            "max_physical_calls": 2,
            "model": "gpt-6-sol",
            "reasoning_effort": "high",
            "timeout_seconds": 600,
            "tool_limit": 16,
            "reservations": [],
        },
    )
    print(
        json.dumps(
            {
                "prepared": True,
                "conditions": 2,
                "source_records": len(records),
                "candidate_probes": probes,
                "paid_calls": 0,
            }
        )
    )


class FrozenReadPorts:
    def __init__(self, bundle: Path):
        from fyralis.evidence import Evidence
        from fyralis.foundation import PrincipalContext
        from fyralis.objects import Object

        data = json.loads((bundle / "frozen-read-ports.json").read_text())
        self.principal = PrincipalContext.model_validate_json(json.dumps(data["principal"]))
        self.version = data["registry_version"]
        self.objects = {
            k: Object.model_validate_json(json.dumps(v)) for k, v in data["objects"].items()
        }
        self.evidence = {
            k: Evidence.model_validate_json(json.dumps(v)) for k, v in data["evidence"].items()
        }
        self.references = data["reference_targets"]

    def get(self, tenant, key, principal):
        if tenant != self.principal.tenant_id or principal != self.principal:
            return None
        return self.evidence.get(str(key)) or self.objects.get(str(key))

    def object_registry_version(self, tenant):
        assert tenant == self.principal.tenant_id
        return self.version

    def resolve_source_reference(self, tenant, reference, principal):
        key = self.references.get(json.dumps(reference.model_dump(mode="json"), sort_keys=True))
        return self.get(tenant, key, principal) if key else None


def combine(args: argparse.Namespace) -> None:
    """Preserve the failed dispatch; spend its remaining slot on one curated screen."""
    from fyralis.objects import IdentityReviewPopulation
    from fyralis.semantic_loop import IdentityReviewSession

    freeze = json.loads((args.bundle / "dispatch-freeze.json").read_text())
    assert all(sha(Path(path)) == digest for path, digest in freeze["files"].items())
    ledger = json.loads((args.bundle / "budget.json").read_text())
    assert ledger["max_physical_calls"] == 2
    assert [r["condition"] for r in ledger["reservations"]] == ["A"]
    assert (args.bundle / "A" / "failure.json").is_file()
    a, b = (
        IdentityReviewPopulation.model_validate_json(
            (args.bundle / f"{condition}-population.json").read_text()
        )
        for condition in ("A", "B")
    )
    candidates = a.candidates[:2] + b.candidates[:2] + b.candidates[4:]
    keys = {c.object_id for c in candidates}
    sources = {s.evidence_id for c in candidates for s in c.evidence}
    population = IdentityReviewPopulation(
        registry_version=a.registry_version,
        candidates=candidates,
        source_references=tuple(
            (key, refs) for key, refs in a.source_references + b.source_references if key in keys
        ),
        source_lengths=tuple(
            (key, length)
            for key, length in dict(a.source_lengths + b.source_lengths).items()
            if key in sources
        ),
        next_after_object_id=None,
        has_more_objects=False,
        coverage="curated combined semantic slice; not ordinary candidate discovery",
    )
    ports = FrozenReadPorts(args.bundle)
    packet = IdentityReviewSession(ports.principal, population, ports, ports).packet()
    assert len(packet["objects"]) == 8 and len(packet["pairs"]) == 28
    save(args.bundle / "C-population.json", population.model_dump(mode="json"))
    save(args.bundle / "C-packet.json", packet)
    rubric = json.loads((args.bundle / "rubric-v1.json").read_text())
    omitted = rubric["distinct"][0]
    rubric["distinct"] = rubric["distinct"][1:]
    rubric["omitted_case"] = {"objects": omitted, "reason": "Eight-Object combined screen cap"}
    save(args.bundle / "C-rubric-v1.json", rubric)
    executable = Path("/Applications/ChatGPT.app/Contents/Resources/codex-cli/bin/codex")
    assert executable.is_file() and os.access(executable, os.X_OK)
    version = subprocess.run(
        [str(executable), "--version"], check=True, capture_output=True, text=True
    ).stdout.strip()
    save(
        args.bundle / "C-transport.json",
        {"executable": str(executable), "sha256": sha(executable), "version": version},
    )
    save(
        args.bundle / "C-amendment.json",
        {
            "at": datetime.now(UTC).isoformat(),
            "reason": "A failed before inference using the older PATH CLI; one slot remains",
            "preserved": "Original A/B packets, rubric, source freeze, failure and reservation",
            "change": "Curated combined C; explicit bundled transport; frozen source remains v2",
            "model": ledger["model"],
            "reasoning_effort": ledger["reasoning_effort"],
            "max_physical_calls": 2,
            "remaining_calls": 1,
            "no_third_call": True,
        },
    )
    print(json.dumps({"combined": True, "objects": 8, "pairs": 28, "sources": len(sources)}))


def config_for(bundle: Path, condition: str):
    from fyralis.providers import CodexCliConfig

    if condition == "C":
        transport = json.loads((bundle / "C-transport.json").read_text())
        assert sha(Path(transport["executable"])) == transport["sha256"]
        return CodexCliConfig(
            model="gpt-6-sol",
            reasoning_effort="high",
            timeout_seconds=600,
            executable=transport["executable"],
        )
    return CodexCliConfig(model="gpt-6-sol", reasoning_effort="high", timeout_seconds=600)


def session_for(bundle: Path, condition: str):
    from fyralis.objects import IdentityReviewPopulation
    from fyralis.semantic_loop import IdentityReviewSession

    ports = FrozenReadPorts(bundle)
    population = IdentityReviewPopulation.model_validate_json(
        (bundle / f"{condition}-population.json").read_text()
    )
    session = IdentityReviewSession(ports.principal, population, ports, ports)
    assert session.packet() == json.loads((bundle / f"{condition}-packet.json").read_text())
    return session


def prove(args: argparse.Namespace) -> None:
    from fyralis.providers import CodexCliProvider

    for condition in (args.condition,) if args.condition else ("A", "B"):
        session = session_for(args.bundle, condition)
        captured = {}

        def runner(
            command,
            prompt,
            workspace,
            timeout,
            environment,
            abort,
            captured=captured,
            session=session,
        ):
            captured["prompt"] = prompt
            captured["schema"] = json.loads(
                Path(command[command.index("--output-schema") + 1]).read_text()
            )
            config = dict(arg.split("=", 1) for arg in command if arg.startswith("mcp_servers."))
            prefix = "mcp_servers.fyralis_search"
            token = environment[json.loads(config[prefix + ".bearer_token_env_var"])]

            async def exercise():
                async with (
                    httpx2.AsyncClient(headers={"Authorization": "Bearer " + token}) as client,
                    streamable_http_client(
                        json.loads(config[prefix + ".url"]), http_client=client
                    ) as streams,
                    ClientSession(*streams) as sdk,
                ):
                    await sdk.initialize()
                    captured["tools"] = [
                        t.model_dump(mode="json") for t in (await sdk.list_tools()).tools
                    ]
                    draft = {
                        "decisions": [
                            {
                                "pair": p["handle"],
                                "verdict": "unresolved",
                                "reason": "Scripted read-only wiring proof.",
                                "support": [],
                            }
                            for p in session.packet()["pairs"]
                        ]
                    }
                    rejected = await sdk.call_tool(
                        "submit_identity_review", {"result": {"decisions": []}}
                    )
                    assert rejected.structured_content["acknowledged"] is False
                    accepted = await sdk.call_tool("submit_identity_review", {"result": draft})
                    assert accepted.structured_content["acknowledged"] is True
                    captured["rejected"] = rejected.structured_content
                    captured["accepted"] = accepted.structured_content

            asyncio.run(exercise())
            Path(command[command.index("--output-last-message") + 1]).write_text(
                '{"completed":true}'
            )
            return subprocess.CompletedProcess(command, 0, "", "")

        result = CodexCliProvider(
            config_for(args.bundle, condition),
            tool_runner=runner,
        ).review_identities(session)
        save(
            args.bundle / f"{condition}-sdk-proof.json",
            {"passed": True, "paid_calls": 0, "result": result, **captured},
        )
    paths = [p for p in args.bundle.glob("*.json") if p.name != "budget.json"]
    save(
        args.bundle
        / ("C-dispatch-freeze.json" if args.condition == "C" else "dispatch-freeze.json"),
        {
            "files": {str(p): sha(p) for p in paths},
            "source": json.loads((args.bundle / "source-freeze.json").read_text()),
            "harness_sha256": sha(Path(__file__)),
        },
    )
    print(json.dumps({"sdk_proof": True, "paid_calls": 0}))


def run(args: argparse.Namespace) -> None:
    from fyralis.providers import CodexCliProvider
    from fyralis.providers.codex_transport import _run_process
    from fyralis.providers.conversation_usage import ConversationBudget

    freeze = json.loads(
        (
            args.bundle
            / ("C-dispatch-freeze.json" if args.condition == "C" else "dispatch-freeze.json")
        ).read_text()
    )
    assert all(sha(Path(path)) == digest for path, digest in freeze["files"].items())
    assert all(
        sha(args.bundle / "runtime" / path) == digest for path, digest in freeze["source"].items()
    )
    if "harness_sha256" in freeze:
        assert sha(Path(__file__)) == freeze["harness_sha256"]
    condition = args.condition
    directory = args.bundle / condition
    directory.mkdir(mode=0o700, exist_ok=False)
    budget = ConversationBudget(calls=1, input_bytes=2_000_000, input_tokens=500_000)
    started = time.monotonic()

    def event(value):
        budget.observe(value)
        with (directory / "events.jsonl").open("a") as stream:
            stream.write(json.dumps(value, default=str) + "\n")

    def runner(command, prompt, workspace, timeout, environment, abort):
        expected = json.loads((args.bundle / f"{condition}-sdk-proof.json").read_text())
        assert prompt == expected["prompt"]
        schema = Path(command[command.index("--output-schema") + 1]).read_bytes()
        assert json.loads(schema) == expected["schema"]
        budget.begin_call(prompt, schema)
        save(
            directory / "request.json",
            {
                "prompt": prompt,
                "schema": json.loads(schema),
                "timeout": timeout,
                "executable": command[0],
            },
        )
        with (args.bundle / "budget.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            ledger = json.loads((args.bundle / "budget.json").read_text())
            assert ledger["status"] in {"prepared", "active"}
            assert len(ledger["reservations"]) < 2
            assert condition not in {r["condition"] for r in ledger["reservations"]}
            ledger["status"] = "active"
            ledger["reservations"].append(
                {"condition": condition, "at": datetime.now(UTC).isoformat()}
            )
            temporary = args.bundle / "budget-update.tmp"
            with temporary.open("x") as stream:
                json.dump(ledger, stream, indent=2)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, args.bundle / "budget.json")
        result = _run_process(
            command,
            prompt,
            workspace,
            timeout,
            child_environment=environment,
            abort=abort,
            diagnostic_sink=event,
        )
        response = Path(command[command.index("--output-last-message") + 1])
        if response.exists():
            (directory / "response.json").write_bytes(response.read_bytes())
            budget.record_output(response.read_bytes())
        return result

    session = session_for(args.bundle, condition)
    provider = CodexCliProvider(
        config_for(args.bundle, condition),
        tool_runner=runner,
        mcp_event_sink=event,
        mcp_tool_result_sink=event,
    )
    try:
        result = provider.review_identities(session)
        save(directory / "result.json", result)
    except Exception as error:
        save(
            directory / "failure.json",
            {
                "type": type(error).__name__,
                "message": str(error),
                "accepted_review": session.result,
                "rejections": session.rejected,
            },
        )
        raise
    finally:
        save(
            directory / "usage.json",
            {
                **budget.snapshot(),
                "elapsed_seconds": time.monotonic() - started,
                "provider_usage": provider.consume_reported_usage(),
            },
        )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "combine", "prove", "run"))
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--workspace", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--database", default="fyralis_alpen_20261001_cont241")
    parser.add_argument("--condition", choices=("A", "B", "C"))
    args = parser.parse_args()
    if args.action == "run" and args.condition is None:
        parser.error("run requires --condition")
    if args.action != "prepare":
        sys.path.insert(0, str(args.bundle / "runtime" / "src"))
    from fyralis.semantic_loop.identity_review import IDENTITY_REVIEW_VERSION

    if IDENTITY_REVIEW_VERSION not in {
        "learning-identity-review-v2",
        "learning-identity-review-v3",
    }:
        parser.error(
            "Historical closed-screen harness requires its frozen v2/v3 runtime; "
            "use a newly authorized gate for the current evidence-seeking reviewer"
        )
    {"prepare": prepare, "combine": combine, "prove": prove, "run": run}[args.action](args)


if __name__ == "__main__":
    main()
