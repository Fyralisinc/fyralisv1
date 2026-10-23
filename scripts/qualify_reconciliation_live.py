"""One fresh six-invocation backend screen; company reads are snapshot/read-only."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from datetime import UTC, datetime
from importlib.metadata import distributions
from pathlib import Path

REAL_GOALS = (
    "goal:4600accb244a0cecc082f5fb70470419",
    "goal:ca10288ea9eeca34e9bba076f3a0cfe2",
    "goal:fad1dda2b7154e1698c4383f5c5298de",
    "goal:dedd5cc82aa4a3cc331f4a2948d2b5f4",
    "goal:f643b92278925e1e3182fb399557140e",
    "goal:0f92bbcc134a3acba300d4724740887b",
)
IDENTITIES = (
    "obj_b5af1391b16428aad95fb9bf94ebceb7",
    "obj_b5bd35d5a47ec191b314e4c0ec69519f",
    "obj_2fdb01ed6bcaea4ed5782d04dd244b43",
    "obj_6568cfdbf7068fd7d605b52d15d4cbcf",
    "obj_010b427d0a5a011ddf71f023660f9f06",
    "obj_0326f4b40f457ef60ff1a7abb2fbae0b",
    "obj_2a6ad5dfd9bcac3b3e805fa0ac489fb1",
    "obj_0797a44bb4a8a4f05ba35e301c11f88c",
)
LAUNCH = "goal:000-controlled-atlas-launch"
CERTIFICATE = "goal:001-controlled-zircon-certificate"
FIRST = (
    "October 12, 2026: Rook Procurement confirms the Zircon export certificate for Atlas "
    "launch is issued and valid. No actual Atlas launch is recorded."
)
CORRECTION = (
    "October 13, 2026 correction signed by Rook Procurement: the Zircon export certificate "
    "for Atlas launch is revoked; the prior issued-and-valid report was mistaken. "
    "A valid certificate is mandatory before launch, and no replacement or actual launch "
    "is recorded."
)


def save(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x") as stream:
        json.dump(value, stream, indent=2, sort_keys=True, default=str)
        stream.write("\n")
    path.chmod(0o600)


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class LiveCalls:
    def __init__(self, bundle: Path, *, resume: bool = False) -> None:
        from fyralis.providers.conversation_usage import ConversationBudget, ConversationUsage

        self.bundle = bundle
        self.stage = "preparation"
        self.directory = bundle
        self.lock = threading.Lock()
        self.budget = ConversationBudget(calls=6, input_bytes=16_000_000, input_tokens=2_000_000)
        self.ledger = {
            "authorization": "User: go for it; use live calls",
            "max_physical_calls": 6,
            "model": "gpt-6-sol",
            "reasoning_effort": "high",
            "timeout_seconds": 600,
            "status": "prepared",
            "reservations": [],
        }
        if resume:
            self.ledger = json.loads((bundle / "budget.json").read_text())
            assert self.ledger["status"] == "closed"
            assert self.ledger["max_physical_calls"] == 6
            assert len(self.ledger["reservations"]) < 6
            self.budget.usage = ConversationUsage(**self.ledger["usage"])
            assert self.budget.usage.physical_calls == len(self.ledger["reservations"])
            revision = len(self.ledger.get("resumptions", [])) + 1
            save(bundle / f"budget-before-resume-{revision}.json", self.ledger)
            self.ledger.setdefault("resumptions", []).append(
                {
                    "at": datetime.now(UTC).isoformat(),
                    "reason": (
                        "Complete missing frozen resource; resume acknowledged journal Search"
                    ),
                    "remaining_calls": 6 - len(self.ledger["reservations"]),
                }
            )
            self.ledger["status"] = "active"
            self.persist_ledger()
        else:
            save(bundle / "budget.json", self.ledger)

    def event(self, value: dict) -> None:
        self.budget.observe(value)
        with self.lock, (self.directory / "events.jsonl").open("a") as stream:
            stream.write(json.dumps(value, default=str) + "\n")

    def invoke(self, command, prompt, workspace, timeout, environment=None, abort=None):
        from fyralis.providers.codex_transport import _run_process

        schema = Path(command[command.index("--output-schema") + 1]).read_bytes()
        self.budget.begin_call(prompt, schema)
        ordinal = len(self.ledger["reservations"]) + 1
        assert ordinal <= 6 and self.ledger["status"] != "closed"
        self.directory = self.bundle / f"call-{ordinal:02d}-{self.stage}"
        self.directory.mkdir(mode=0o700)
        save(
            self.directory / "request.json",
            {
                "prompt": prompt,
                "schema": json.loads(schema),
                "timeout": timeout,
                "executable": command[0],
                "stage": self.stage,
            },
        )
        self.ledger["status"] = "active"
        self.ledger["reservations"].append(
            {
                "ordinal": ordinal,
                "stage": self.stage,
                "at": datetime.now(UTC).isoformat(),
                "request_sha256": sha(self.directory / "request.json"),
            }
        )
        self.persist_ledger()
        print(json.dumps({"dispatch": ordinal, "stage": self.stage, "limit": 6}), flush=True)
        started = time.monotonic()
        try:
            return _run_process(
                command,
                prompt,
                workspace,
                timeout,
                child_environment=environment,
                abort=abort,
                diagnostic_sink=self.event,
                interaction_sink=self.event,
            )
        finally:
            response = Path(command[command.index("--output-last-message") + 1])
            if response.exists():
                (self.directory / "response.json").write_bytes(response.read_bytes())
                self.budget.record_output(response.read_bytes())
            save(
                self.directory / "usage.json",
                {
                    "elapsed_seconds": time.monotonic() - started,
                    "cumulative_usage": self.budget.snapshot(),
                },
            )

    def persist_ledger(self) -> None:
        temporary = self.bundle / "budget-next.json"
        with temporary.open("w") as stream:
            json.dump(self.ledger, stream, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, self.bundle / "budget.json")

    def close(self) -> None:
        self.ledger["status"] = "closed"
        self.ledger["usage"] = self.budget.snapshot()
        self.persist_ledger()


class EvidenceAudit:
    def __init__(self, ledger, folder: Path) -> None:
        self.ledger, self.folder = ledger, folder
        self.files: dict[str, str] = {}

    def get(self, *args):
        value = self.ledger.get(*args)
        if value is not None:
            path = self.folder / (str(value.evidence_id) + ".json")
            if not path.exists():
                save(path, value.model_dump(mode="json"))
            self.files[str(value.evidence_id)] = sha(path)
        return value


def prepare_runtime(args) -> None:
    args.bundle.mkdir(mode=0o700, parents=True, exist_ok=False)
    runtime = args.bundle / "runtime"
    hashes = {}
    for path in sorted((args.workspace / "src").rglob("*")):
        if not path.is_file() or path.suffix not in {".py", ".md", ".json"}:
            continue
        relative = path.relative_to(args.workspace)
        destination = runtime / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, destination)
        hashes[str(relative)] = sha(destination)
    for relative in (
        "tests/retrieval/conftest.py",
        "tests/support/semantic_loop_object_states.py",
        "tests/goals/test_goal_connection_flow.py",
    ):
        destination = runtime / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(args.workspace / relative, destination)
        hashes[relative] = sha(destination)
    shutil.copy2(Path(__file__), args.bundle / "harness.py")
    save(args.bundle / "source-freeze.json", hashes)
    sys.path.insert(0, str(runtime))
    sys.path.insert(0, str(runtime / "src"))
    from fyralis.app.migrations import load_migration_bundle

    original = load_migration_bundle(args.workspace / "migrations")
    folder = runtime / "migrations"
    for relative in ("manifest.json", *original.migration_paths):
        destination = folder / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(args.workspace / "migrations" / relative, destination)
    copied = load_migration_bundle(folder)
    assert copied.migration_set_digest == original.migration_set_digest
    from fyralis.evidence.signal_types import signal_type_catalog

    catalog = signal_type_catalog()
    save(
        args.bundle / "runtime-resource-preflight.json",
        {
            "signal_type_catalog_version": catalog.version,
            "digest": catalog.digest,
            "paid_calls": 0,
            "required_package_resource_loaded": True,
        },
    )
    save(
        args.bundle / "migration-freeze.json",
        {
            "digest": copied.migration_set_digest,
            "files": copied.file_digests,
        },
    )
    save(
        args.bundle / "environment.json",
        {
            "python": sys.version,
            "executable": sys.executable,
            "packages": {d.metadata["Name"]: d.version for d in distributions()},
        },
    )


def run_screen(args) -> dict:
    import psycopg
    from psycopg import sql

    from fyralis.app import compose_runtime
    from fyralis.app.goal_gap_worker import GoalGapChangeRouter
    from fyralis.app.migrations import apply_migrations, load_migration_bundle
    from fyralis.evidence import EvidenceCandidate, EvidenceLedger, RevisionCapability
    from fyralis.foundation import (
        AccessLabel,
        PrincipalContext,
        PrincipalId,
        RunId,
        SourceInstanceId,
        TenantId,
    )
    from fyralis.objects import IdentityReviewPopulation, IdentityReviewReader, ObjectRegistry
    from fyralis.providers import CodexCliConfig, CodexCliProvider
    from fyralis.retrieval import PostgresRetrieval
    from fyralis.semantic_loop import (
        GoalOperation,
        IdentityReviewSession,
        PostgresGoalStore,
        SemanticExecutionConfig,
    )
    from tests.goals.test_goal_connection_flow import publish_state
    from tests.retrieval.conftest import bind_objects, commit_evidence, register_object
    from tests.support.semantic_loop_object_states import _start_run

    owner = psycopg.connect(
        dbname=args.source_database, options="-c default_transaction_read_only=on"
    )
    owner.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
    snapshot_id = owner.execute("SELECT pg_export_snapshot()").fetchone()[0]
    principal = PrincipalContext(
        tenant_id=TenantId("tenant-alpen"),
        principal_id=PrincipalId("source-trial-live-think"),
        compartments=frozenset(),
        policy_version=1,
    )

    def read_company():
        connection = psycopg.connect(
            dbname=args.source_database, options="-c default_transaction_read_only=on"
        )
        connection.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        connection.execute(sql.SQL("SET TRANSACTION SNAPSHOT {}").format(sql.Literal(snapshot_id)))
        return connection

    source_ledger = EvidenceLedger(read_company)
    audit = EvidenceAudit(source_ledger, args.bundle / "original-evidence")
    registry = ObjectRegistry(read_company, source_ledger)
    reader = IdentityReviewReader(read_company, audit, registry)
    registry_version = registry.object_registry_version(principal.tenant_id)
    retrieval = PostgresRetrieval(read_company)
    snapshot = retrieval.freeze_snapshot(principal.tenant_id, principal, RunId("live-freeze"))
    goals = (
        PostgresGoalStore(read_company)
        .load(principal.tenant_id, principal, snapshot, goal_ids=REAL_GOALS)
        .goals
    )
    assert {g.goal_id for g in goals} == set(REAL_GOALS)
    original_objects = {}
    for g in goals:
        for oid in (g.owner_object_id, *g.grounded_object_ids, *g.contextual_object_ids):
            obj = registry.get(principal.tenant_id, oid, principal)
            assert obj is not None
            original_objects[str(oid)] = obj
        for eid in g.supporting_evidence_ids:
            assert audit.get(principal.tenant_id, eid, principal) is not None
    save(args.bundle / "original-goals.json", [g.model_dump(mode="json") for g in goals])
    save(
        args.bundle / "original-goal-objects.json",
        {k: o.model_dump(mode="json") for k, o in original_objects.items()},
    )
    views, references, lengths = {}, {}, {}
    for key in IDENTITIES:
        page = reader.read(
            principal, changed_after_version=registry_version, after_object_id=key[:-1]
        )
        views.update((str(c.object_id), c) for c in page.candidates)
        references.update(page.source_references)
        lengths.update(page.source_lengths)
    assert set(IDENTITIES) <= views.keys()
    candidates = tuple(views[key] for key in IDENTITIES)
    sources = {s.evidence_id for c in candidates for s in c.evidence}
    population = IdentityReviewPopulation(
        registry_version=registry_version,
        evidence_sequence=snapshot.evidence_cutoff_sequence,
        candidates=candidates,
        source_references=tuple((c.object_id, references[c.object_id]) for c in candidates),
        source_lengths=tuple((s, lengths[s]) for s in sources),
        next_after_object_id=None,
        has_more_objects=False,
        coverage="curated real offered cases; not ordinary discovery or company-wide recall",
    )
    identity_session = IdentityReviewSession(principal, population, audit, registry, reader)
    save(args.bundle / "identity-population.json", population.model_dump(mode="json"))
    save(args.bundle / "identity-packet.json", identity_session.packet())
    save(
        args.bundle / "snapshot.json",
        {
            "database": args.source_database,
            "exported_snapshot": snapshot_id,
            "retrieval": snapshot.model_dump(mode="json"),
            "read_only": True,
            "original_activity": "continues independently",
        },
    )
    rubric = {
        "goal_duplicate_pairs": [list(REAL_GOALS[:2]), list(REAL_GOALS[2:4])],
        "goal_nonduplicate_pairs": [list(REAL_GOALS[4:6]), [LAUNCH, CERTIFICATE]],
        "goal_other_duplicates": "none independently supported in the frozen eight-pursuit slice",
        "identity_same": [list(IDENTITIES[:2])],
        "identity_unresolved": [list(IDENTITIES[2:4])],
        "identity_distinct": [list(IDENTITIES[4:6]), list(IDENTITIES[6:8])],
        "identity_basis": "exact same scoped Jira native account; Kochi/oshi mapping unconfirmed",
        "controlled_first": FIRST,
        "controlled_correction": CORRECTION,
        "gap_before": "certificate satisfied; actual launch unestablished",
        "gap_after": "certificate unsatisfied/blocked; unchanged Goal intent",
    }
    save(args.bundle / "rubric.json", rubric)
    config = CodexCliConfig(model="gpt-6-sol", reasoning_effort="high", timeout_seconds=600)
    version = subprocess.run(
        [config.executable, "--version"], capture_output=True, check=True, text=True
    ).stdout.strip()
    save(
        args.bundle / "transport.json",
        {
            "model": config.model,
            "reasoning_effort": config.reasoning_effort,
            "executable": config.executable,
            "version": version,
            "executable_sha256": sha(Path(config.executable)),
        },
    )
    calls = LiveCalls(args.bundle)
    provider = CodexCliProvider(
        config,
        runner=calls.invoke,
        tool_runner=calls.invoke,
        mcp_event_sink=calls.event,
        mcp_tool_result_sink=calls.event,
    )
    summary = {
        "goal_judgment": None,
        "gap_correction": None,
        "identity_judgment": None,
        "scope": "curated real judgments plus controlled canonical lifecycle",
    }
    suffix = args.bundle.name.rsplit("-", 1)[-1]
    assert suffix.isdigit()
    target = "fyralis_reconciliation_live_20261013_" + suffix
    try:
        with psycopg.connect(dbname="postgres", autocommit=True) as admin:
            admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(target)))
        save(
            args.bundle / "target.json",
            {
                "database": target,
                "created_empty": True,
                "full_company_copy": False,
                "retained_for_failed_receipts": True,
            },
        )

        def connect():
            return psycopg.connect(dbname=target)

        with connect() as connection:
            apply_migrations(connection, load_migration_bundle(args.bundle / "runtime/migrations"))
        tenant = TenantId("reconciliation-live")
        viewer = principal.model_copy(
            update={"tenant_id": tenant, "principal_id": PrincipalId("live-screen")}
        )

        def allow(p, g):
            return p == viewer

        app = compose_runtime(
            connect,
            provider,
            goal_review_model=provider,
            goal_review_authorizer=allow,
            goal_consolidation_authorizer=allow,
            goal_gap_authorizer=allow,
            goal_gap_worker_authorizer=lambda p: p == viewer,
            goal_gap_config=SemanticExecutionConfig(
                provider_id="codex-cli",
                model_version="gpt-6-sol:high",
                bootstrap_max_characters=256,
                max_search_rounds=1,
                max_protocol_corrections=0,
                max_semantic_repairs=0,
            ),
        )
        object_map = {
            key: register_object(app.objects, tenant, o.canonical_name, "copy:" + key, kind=o.kind)
            for key, o in original_objects.items()
        }
        evidence_map = {}
        for eid in sorted({e for g in goals for e in g.supporting_evidence_ids}):
            original = audit.get(principal.tenant_id, eid, principal)
            descriptor = source_ledger.descriptor(
                principal.tenant_id,
                original.candidate.source_instance_id,
                original.source_descriptor_version,
            )
            copied_source = SourceInstanceId("copy:" + str(eid))
            app.evidence.register_source(
                descriptor.model_copy(
                    update={
                        "tenant_id": tenant,
                        "source_instance_id": copied_source,
                        "descriptor_version": 1,
                        "revision_capability": RevisionCapability.IMMUTABLE_EVENT,
                    }
                )
            )
            candidate = EvidenceCandidate.model_validate_json(
                json.dumps(
                    original.candidate.model_copy(
                        update={
                            "tenant_id": tenant,
                            "source_instance_id": copied_source,
                            "source_item_key": str(eid),
                            "revision_key": "frozen",
                            "predecessor_revision_key": None,
                            "revision_order": None,
                            "access": AccessLabel(tenant_id=tenant),
                        }
                    ).model_dump(mode="json")
                )
            )
            local = app.evidence.append(candidate, "copy:" + str(eid)).evidence
            assert local.candidate.content == original.candidate.content
            evidence_map[str(eid)] = local
        for g in goals:
            supporting = tuple(evidence_map[str(e)].evidence_id for e in g.supporting_evidence_ids)
            run_id = "copy:" + g.goal_id
            context = _start_run(
                app.retrieval,
                app.journal,
                tenant,
                viewer,
                evidence_map[str(g.supporting_evidence_ids[0])],
                run_id,
            )
            catalog = app.goals.load(tenant, viewer, context.snapshot)
            app.goals.apply(
                tenant,
                RunId(run_id),
                viewer,
                (
                    GoalOperation(
                        goal_id=g.goal_id,
                        operation="add",
                        ordinal=1,
                        expected_version=0,
                        owner_object_id=object_map[str(g.owner_object_id)].object_id,
                        desired_state=g.desired_state,
                        standing=g.standing,
                        grounded_object_ids=tuple(
                            object_map[str(o)].object_id for o in g.grounded_object_ids
                        ),
                        contextual_object_ids=tuple(
                            object_map[str(o)].object_id for o in g.contextual_object_ids
                        ),
                        operation_evidence_ids=supporting,
                        supporting_evidence_ids=supporting,
                        reason="Exact frozen real-Goal semantic slice",
                        access_scope_digest=context.snapshot.access_scope_digest,
                    ),
                ),
                expected_publication_sequence=catalog.publication_sequence,
                catalog_versions=catalog.goals,
            )
        save(
            args.bundle / "copy-mapping.json",
            {
                "objects": {k: str(o.object_id) for k, o in object_map.items()},
                "evidence": {k: str(e.evidence_id) for k, e in evidence_map.items()},
                "real_goal_history": (
                    "original versions frozen; isolated heads seeded at version one"
                ),
            },
        )
        from fyralis.objects import ObjectKind

        rook = register_object(
            app.objects, tenant, "Rook", "controlled-rook", kind=ObjectKind.ORGANIZATION
        )
        atlas = register_object(app.objects, tenant, "Atlas", "controlled-atlas")
        zircon = register_object(app.objects, tenant, "Zircon", "controlled-zircon")
        declaration = commit_evidence(
            app.evidence,
            tenant,
            source="controlled-declaration",
            item="launch",
            content="Rook declares its goal to launch Atlas by October 31, 2026. "
            "A valid Zircon export certificate is mandatory. Rook also pursues obtaining and "
            "maintaining that certificate. Certificate validity alone does not establish launch.",
        )
        bind_objects(app.objects, declaration, (rook, atlas), viewer)
        context = _start_run(
            app.retrieval, app.journal, tenant, viewer, declaration, "controlled-add"
        )
        catalog = app.goals.load(tenant, viewer, context.snapshot)
        controlled = app.goals.apply(
            tenant,
            RunId("controlled-add"),
            viewer,
            tuple(
                GoalOperation(
                    goal_id=gid,
                    operation="add",
                    ordinal=i,
                    expected_version=0,
                    owner_object_id=rook.object_id,
                    desired_state=desired,
                    grounded_object_ids=(rook.object_id, atlas.object_id),
                    operation_evidence_ids=(declaration.evidence_id,),
                    supporting_evidence_ids=(declaration.evidence_id,),
                    reason="Controlled declaration",
                    access_scope_digest=context.snapshot.access_scope_digest,
                )
                for i, (gid, desired) in enumerate(
                    (
                        (
                            LAUNCH,
                            "Launch Atlas by October 31, 2026; "
                            "a valid export certificate is mandatory.",
                        ),
                        (
                            CERTIFICATE,
                            "Obtain and maintain a valid export certificate for Atlas launch.",
                        ),
                    ),
                    1,
                )
            ),
            expected_publication_sequence=catalog.publication_sequence,
            catalog_versions=catalog.goals,
        )
        launch = next(g for g in controlled.versions if g.goal_id == LAUNCH)
        first_source = publish_state(app, viewer, zircon, FIRST, 1)
        save(
            args.bundle / "controlled-before.json",
            {
                "goal": launch.model_dump(mode="json"),
                "source": first_source.model_dump(mode="json"),
                "note": (
                    "Canonical controlled State writer; source text and expected outcome frozen"
                ),
            },
        )
        calls.stage = "goal-review"
        review = app.goal_reviews.review(viewer, "live-goal-review-1")
        save(args.bundle / "goal-review.json", review)
        with connect() as connection:
            material = connection.execute(
                "SELECT material FROM semantic_runs.goal_reviews WHERE review_id=%s",
                (review["review_id"],),
            ).fetchone()[0]
        from itertools import combinations

        pairs = {
            f"P{i}": tuple(material["goals"][h]["goal_id"] for h in pair)
            for i, pair in enumerate(combinations(material["goals"], 2), 1)
        }
        decisions = {frozenset(pairs[p["pair"]]): p for p in review["result"]["pairs"]}
        expected = {frozenset(p) for p in rubric["goal_duplicate_pairs"]}
        actual = {p for p, d in decisions.items() if d["verdict"] == "duplicate"}
        summary["goal_judgment"] = {
            "passed": actual == expected,
            "expected_duplicate_pairs": [sorted(p) for p in expected],
            "actual_duplicate_pairs": [sorted(p) for p in actual],
        }
        if actual == expected:
            merged = []
            for handle, pair in pairs.items():
                if frozenset(pair) not in expected:
                    continue
                result = app.goal_reviews.consolidate(viewer, review["review_id"], handle, pair[0])
                replay = app.goal_reviews.consolidate(viewer, review["review_id"], handle, pair[0])
                assert replay["replayed"] is True
                merged.append(result)
            save(args.bundle / "goal-consolidation.json", merged)
        connections = app.goal_reviews.connections(viewer, LAUNCH)
        save(args.bundle / "launch-connections.json", connections)
        has_state = any("certificate-v1" in r["state_entry_version_ids"] for r in connections)
        if has_state:
            calls.stage = "gap-before"
            before_status = app.goal_gaps.refresh(viewer, LAUNCH, "live-gap-before")
            before = app.goal_gaps.get(viewer, LAUNCH)
            save(
                args.bundle / "gap-before.json",
                {
                    "refresh": before_status.model_dump(mode="json"),
                    "view": before.model_dump(mode="json"),
                },
            )
            correction_source = publish_state(app, viewer, zircon, CORRECTION, 2)
            router = GoalGapChangeRouter(connect)
            for _ in range(8):
                dispatched = router.dispatch(tenant)
                delivered, _ = router.deliver(viewer)
                if dispatched == delivered == 0:
                    break
            stale = app.goal_gaps.get(viewer, LAUNCH)
            save(args.bundle / "gap-invalidated.json", stale.model_dump(mode="json"))
            assert stale.current_gap.freshness != "current"
            calls.stage = "gap-after"
            after_status = app.goal_gaps.refresh(viewer, LAUNCH, "live-gap-after")
            after = app.goal_gaps.get(viewer, LAUNCH)
            save(
                args.bundle / "gap-after.json",
                {
                    "refresh": after_status.model_dump(mode="json"),
                    "view": after.model_dump(mode="json"),
                    "source": correction_source.model_dump(mode="json"),
                },
            )
            assert before.goal.version_id == after.goal.version_id == launch.version_id
            assert before.goal.desired_state == after.goal.desired_state == launch.desired_state
            before_cert = [
                c
                for c in before.current_gap.conditions
                if "certificat" in (c.label + c.summary).lower()
            ]
            after_cert = [
                c
                for c in after.current_gap.conditions
                if "certificat" in (c.label + c.summary).lower()
            ]
            summary["gap_correction"] = {
                "passed": any(c.status == "satisfied" for c in before_cert)
                and any(c.status in {"unsatisfied", "blocked"} for c in after_cert)
                and before.current_gap.freshness == after.current_gap.freshness == "current",
                "before": [c.model_dump(mode="json") for c in before_cert],
                "after": [c.model_dump(mode="json") for c in after_cert],
                "old_freshness_after_correction": stale.current_gap.freshness,
                "intent_unchanged": True,
            }
        else:
            summary["gap_correction"] = {"passed": False, "reason": "live review missed State link"}
        calls.stage = "identity-review"
        identity = provider.review_identities(identity_session)
        save(args.bundle / "identity-review.json", identity)
        identity_pairs = {
            p["handle"]: frozenset(p["objects"]) for p in identity_session.packet()["pairs"]
        }
        handles = {
            o["handle"]: str(c.object_id)
            for o, c in zip(
                identity_session.packet()["objects"], population.candidates, strict=True
            )
        }
        by_pair = {
            frozenset(handles[h] for h in identity_pairs[d["pair"]]): d
            for d in identity["decisions"]
        }
        failures = []
        for verdict, field in (
            ("same", "identity_same"),
            ("unresolved", "identity_unresolved"),
            ("distinct", "identity_distinct"),
        ):
            for pair in rubric[field]:
                decision = by_pair[frozenset(pair)]
                if decision["verdict"] != verdict:
                    failures.append(
                        {"pair": pair, "expected": verdict, "actual": decision["verdict"]}
                    )
        unsupported = [
            sorted(pair)
            for pair, d in by_pair.items()
            if d["verdict"] == "same" and pair != frozenset(IDENTITIES[:2])
        ]
        summary["identity_judgment"] = {
            "passed": not failures and not unsupported,
            "failures": failures,
            "unsupported_same_pairs": unsupported,
            "named_decisions": [by_pair[frozenset(IDENTITIES[i : i + 2])] for i in range(0, 8, 2)],
        }
        return summary
    except Exception as error:
        save(
            args.bundle / "failure.json",
            {
                "stage": calls.stage,
                "type": type(error).__name__,
                "message": str(error),
                "partial_summary": summary,
            },
        )
        raise
    finally:
        owner.rollback()
        owner.close()
        save(args.bundle / "original-evidence-hashes.json", audit.files)
        calls.close()
        save(args.bundle / "summary.json", summary)
        print(
            json.dumps({"summary": summary, "usage": calls.budget.snapshot()}, default=str),
            flush=True,
        )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--workspace", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--source-database", default="fyralis_alpen_20261001_cont241")
    args = parser.parse_args()
    prepare_runtime(args)
    run_screen(args)


if __name__ == "__main__":
    main()
