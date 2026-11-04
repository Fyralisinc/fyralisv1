#!/usr/bin/env python3
"""One frozen, two-launch native Learning canary; no background or retry machinery."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import time
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from unittest.mock import patch
from uuid import uuid4

import psycopg
from psycopg import sql

from fyralis.app import compose_runtime
from fyralis.evidence import EvidenceCandidate, EvidenceKind, RevisionCapability, SourceDescriptor
from fyralis.foundation import AccessLabel, FrozenClock, RunId, SourceInstanceId, TenantId
from fyralis.objects import ObjectKind
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.codex_transport import _run_process
from fyralis.retrieval import BootstrapMode, BootstrapRequest
from fyralis.semantic_loop import (
    ObjectLocalStateFormationContext,
    RunCapability,
    RunMode,
    SemanticRunRequest,
    make_object_local_state_entry_effect,
    make_object_local_state_entry_mutation,
)
from fyralis.semantic_loop.goals import GoalOperation
from fyralis.semantic_loop.scientific_learning import (
    ScientificLearningFrontierRequest,
    ScientificLearningSeedRequest,
)
from scripts.migrate import apply_migrations
from tests.retrieval.conftest import bind_objects, principal, register_object

ROOT = Path("/Users/rachinkalakheti/fyralis-capability-autonomy-alpen-20261022-01")
MODEL = "gpt-6.1-sol"


def save(path: Path, value: Any) -> None:
    path.write_text(json.dumps(value, indent=2, default=str) + "\n")


def append(path: Path, value: Any) -> None:
    with path.open("a") as stream:
        stream.write(json.dumps(value, default=str) + "\n")


def deny(*args: Any, **kwargs: Any) -> Any:
    raise AssertionError("Unexpected physical provider/process dispatch")


def verify_frozen(root: Path) -> None:
    frozen = json.loads((root / "runtime-manifest.json").read_text())
    for path, digest in frozen["files"].items():
        assert hashlib.sha256(Path(path).read_bytes()).hexdigest() == digest, path


def claim_launch(directory: Path, phase: str) -> None:
    budget = json.loads((directory / "budget.json").read_text())
    assert budget["status"] == "open" and budget["limit"] == 2
    expected = 1 if phase == "discovery" else 2
    assert budget["used"] == expected - 1, "Launch already spent or wrong stage"
    with (directory / f"launch-{expected}-intent.json").open("x") as stream:
        stream.write(
            json.dumps({"phase": phase, "model": MODEL, "reasoning": "high", "timeout": 300})
        )
    budget["used"] += 1
    save(directory / "budget.json", budget)


class CapturedProvider(CodexCliProvider):
    def run_learning_pass_with_tools(self, request, select, prepare, **options):
        self.discovery = request
        self.prepared = {}

        def prepared(seed_id):
            value = prepare(seed_id)
            self.prepared[seed_id] = value
            return value

        save(self.stage / "discovery.json", request.model_dump(mode="json"))
        return super().run_learning_pass_with_tools(request, select, prepared, **options)


class Trial:
    def __init__(self, root: Path, lane: str):
        self.root, self.lane = root, lane
        self.directory = root / lane
        self.directory.mkdir(exist_ok=True)
        self.packet = json.loads((root / "source-packet.json").read_text())
        self.tenant = TenantId("alpen-capability-autonomy")
        self.viewer = principal(self.tenant)
        self.clock = FrozenClock(datetime(2026, 10, 23, 5, tzinfo=UTC))
        self.meta_path = self.directory / "database.json"
        self.meta = json.loads(self.meta_path.read_text()) if self.meta_path.exists() else None

    def connect(self):
        assert self.meta and not self.meta.get("retired")
        return psycopg.connect("postgresql:///" + self.meta["database"])

    def compose(self, provider):
        return compose_runtime(
            self.connect,
            provider,
            scientific_learning_model=provider,
            clock=self.clock,
            goal_gap_authorizer=lambda p, g: p == self.viewer,
            goal_gap_reader_authorizer=lambda p, g: p == self.viewer,
            goal_next_authorizer=lambda p, g: False,
        )

    def create(self):
        assert self.meta is None, "Never reuse or replace an existing lane"
        name = "fyralis_cap_autonomy_" + uuid4().hex[:12]
        with psycopg.connect("postgresql:///postgres", autocommit=True) as c:
            c.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
            oid = c.execute("SELECT oid FROM pg_database WHERE datname=%s", (name,)).fetchone()[0]
        self.meta = {
            "database": name,
            "oid": oid,
            "source": None,
            "purpose": "empty isolated native capability canary",
            "lane": self.lane,
        }
        save(self.meta_path, self.meta)
        with self.connect() as c:
            apply_migrations(c)
        app = self.compose(None)
        objects = {}
        for row in self.packet["objects"]:
            objects[row["object_id"]] = register_object(
                app.objects,
                self.tenant,
                row["canonical_name"],
                row["object_id"],
                kind=ObjectKind(row["object_kind"]),
            ).object_id
        self.mapping = {"objects": objects, "evidence": {}, "states": {}}
        save(self.directory / "mapping.json", self.mapping)
        self.restore(app, later=False)
        self.check_inputs(app, later=False)

    def restore(self, app, *, later: bool):
        self.mapping = json.loads((self.directory / "mapping.json").read_text())
        from fyralis.foundation import EvidenceId, ObjectId

        def mapped(key):
            return ObjectId(self.mapping["objects"][key])

        wanted_states = self.packet["late_state_ids" if later else "initial_state_ids"]
        wanted = {e for key in wanted_states for e in self.packet["support_closures"][key]}
        if not later:
            wanted |= set(self.packet["goal"]["supporting_evidence_ids"])
            wanted |= set(self.packet["goal"]["operation_evidence_ids"])
        source_id = SourceInstanceId("frozen-alpen-originals")
        restored_objects = tuple(
            app.objects.get(self.tenant, mapped(key), self.viewer)
            for key in self.mapping["objects"]
        )
        app.evidence.register_source(
            SourceDescriptor(
                tenant_id=self.tenant,
                source_instance_id=source_id,
                descriptor_version=1,
                source_type="archived-original",
                semantic_role="exact original company evidence",
                authority_notes="Original report, not proof of unreported completion",
                freshness_notes="Frozen processing-order replay",
                revision_capability=RevisionCapability.IMMUTABLE_EVENT,
            )
        )
        for row in sorted(self.packet["sources"], key=lambda r: r["evidence_sequence"]):
            if row["evidence_id"] not in wanted or row["evidence_id"] in self.mapping["evidence"]:
                continue
            evidence = app.evidence.append(
                EvidenceCandidate(
                    tenant_id=self.tenant,
                    source_instance_id=source_id,
                    source_item_key=row["evidence_id"],
                    revision_key="frozen-original",
                    kind=EvidenceKind(row["evidence_kind"]),
                    content=row["content"],
                    source_created_at=datetime.fromisoformat(row["source_created_at"])
                    if row["source_created_at"]
                    else None,
                    source_updated_at=datetime.fromisoformat(row["source_updated_at"])
                    if row["source_updated_at"]
                    else None,
                    author_locator=row["author_locator"],
                    source_locator=row["source_locator"],
                    access=AccessLabel(tenant_id=self.tenant),
                ),
                "restore:" + row["evidence_id"],
            ).evidence
            self.mapping["evidence"][row["evidence_id"]] = str(evidence.evidence_id)
            bind_objects(
                app.objects,
                evidence,
                tuple(
                    obj
                    for obj in restored_objects
                    if obj is not None and obj.canonical_name in evidence.candidate.content
                ),
                self.viewer,
            )
        trigger = EvidenceId(self.mapping["evidence"][sorted(wanted)[0]])
        goal = self.packet["goal"]
        for row in self.packet["states"]:
            if row["entry_version_id"] not in wanted_states:
                continue
            owner = app.objects.get(self.tenant, mapped(row["object_id"]), self.viewer)
            assert owner is not None
            run_id = RunId("restore:" + row["entry_version_id"])
            context = app.retrieval.bootstrap(
                self.tenant,
                self.viewer,
                BootstrapRequest(
                    mode=BootstrapMode.ASSIMILATION,
                    scope_id=run_id,
                    trigger_evidence_id=trigger,
                    object_ids=(owner.object_id,),
                ),
            )
            app.journal.begin_or_load(
                SemanticRunRequest(
                    tenant_id=self.tenant,
                    semantic_run_id=run_id,
                    principal=self.viewer,
                    mode=RunMode.ASSIMILATE,
                    capabilities=frozenset({RunCapability.OBJECT_STATE}),
                    context=context,
                )
            )
            head = (
                app.object_states.load(
                    self.tenant, self.viewer, context.snapshot, (owner.object_id,)
                )
                .targets[0]
                .current
            )
            sources = tuple(
                EvidenceId(self.mapping["evidence"][key])
                for key in self.packet["support_closures"][row["entry_version_id"]]
            )
            grounds = tuple(mapped(key) for key in row["grounded_object_ids"])
            identifier = "restored:" + row["entry_version_id"]
            predecessor = (
                next((e for e in head.active_entries if e.dimension == row["dimension"]), None)
                if head
                else None
            )
            mutation = make_object_local_state_entry_mutation(
                operation_ordinal=1,
                operation="revise" if predecessor else "add",
                entry_id=predecessor.entry_id if predecessor else identifier,
                entry_version=predecessor.entry_version + 1 if predecessor else 1,
                entry_version_id=identifier + ":1",
                dimension=row["dimension"],
                statement=row["statement"],
                basis_evidence_ids=sources,
                grounded_object_ids=grounds,
                predecessor_version_id=predecessor.entry_version_id if predecessor else None,
                close_disposition=None,
                close_reason=None,
            )
            effect = make_object_local_state_entry_effect(
                effect_ordinal=1,
                object_id=owner.object_id,
                expected_object_version=owner.object_version,
                expected_state_version=0 if head is None else head.state_version,
                expected_prior_effect_digest=None if head is None else head.effect_digest,
                supporting_evidence_ids=sources,
                grounded_object_ids=tuple(dict.fromkeys((owner.object_id, *grounds))),
                entry_mutations=(mutation,),
                active_entry_version_ids=(
                    *(
                        key
                        for key in (head.active_entry_version_ids if head else ())
                        if predecessor is None or key != predecessor.entry_version_id
                    ),
                    mutation.entry_version_id,
                ),
                access_scope_digest=context.snapshot.access_scope_digest,
                formation_context=ObjectLocalStateFormationContext(
                    turn_request_digest="1" * 64,
                    model_evidence_ids=sources,
                    trigger_evidence_ids=sources,
                ),
            )
            app.object_states.apply_effects(self.tenant, run_id, self.viewer, (effect,))
            self.mapping["states"][row["entry_version_id"]] = mutation.entry_version_id
        if not later:
            supports = tuple(
                EvidenceId(self.mapping["evidence"][key]) for key in goal["supporting_evidence_ids"]
            )
            app.goals.apply(
                self.tenant,
                context.snapshot.scope_id,
                self.viewer,
                (
                    GoalOperation(
                        goal_id=goal["goal_id"],
                        operation="add",
                        ordinal=1,
                        expected_version=0,
                        owner_object_id=mapped(goal["owner_object_id"]),
                        desired_state=goal["desired_state"],
                        standing=goal["standing"],
                        grounded_object_ids=tuple(
                            mapped(key) for key in goal["grounded_object_ids"]
                        ),
                        operation_evidence_ids=supports,
                        supporting_evidence_ids=supports,
                        reason="Read-only export of the actual inferred Alpen Goal",
                        access_scope_digest=context.snapshot.access_scope_digest,
                    ),
                ),
                expected_publication_sequence=0,
            )
        save(self.directory / "mapping.json", self.mapping)

    def check_inputs(self, app, *, later: bool):
        expected = set(self.packet["initial_state_ids"])
        if later:
            expected |= set(self.packet["late_state_ids"])
        with self.connect() as c:
            rows = c.execute(
                "SELECT entry_version_id,statement FROM "
                "semantic_runs.object_local_state_entry_versions"
            ).fetchall()
            by_id = dict(rows)
            assert len(rows) == len(expected)
            for row in self.packet["states"]:
                if row["entry_version_id"] in expected:
                    assert (
                        by_id[self.mapping["states"][row["entry_version_id"]]] == row["statement"]
                    )
            originals = dict(c.execute("SELECT evidence_id,content FROM evidence.items").fetchall())
            for row in self.packet["sources"]:
                key = self.mapping["evidence"].get(row["evidence_id"])
                if key:
                    assert originals[key] == row["content"]
            if not later:
                late_sources = {
                    key
                    for s in self.packet["late_state_ids"]
                    for key in self.packet["support_closures"][s]
                }
                assert not late_sources & set(self.mapping["evidence"])
                assert c.execute(
                    "SELECT count(*) FROM semantic_runs.capability_versions"
                ).fetchone() == (0,)
        save(
            self.directory / ("inputs-later.json" if later else "inputs-initial.json"),
            {
                "exact_statements": len(rows),
                "exact_originals": len(originals),
                "later": later,
                "empty_initial_catalog": not later,
                "packet_sha256": hashlib.sha256(
                    (self.root / "source-packet.json").read_bytes()
                ).hexdigest(),
            },
        )

    def run_stage(self, phase: str, *, scripted=None):
        stage = self.directory / phase
        stage.mkdir(exist_ok=False)
        self.mapping = json.loads((self.directory / "mapping.json").read_text())
        provider = CapturedProvider(
            CodexCliConfig(model=MODEL, reasoning_effort="high", timeout_seconds=300),
            runner=deny,
            tool_runner=lambda *args: transport(*args),
            diagnostic_sink=lambda e: append(stage / "diagnostics.jsonl", e),
            mcp_event_sink=lambda e: append(stage / "host-events.jsonl", e),
            mcp_tool_result_sink=lambda e: append(stage / "tool-results.jsonl", e),
        )
        provider.stage = stage
        app = self.compose(provider)
        provider.app = app
        if phase == "update":
            gate = json.loads((self.directory / "discovery-gate.json").read_text())
            assert gate["passed"], "No update dispatch after a failed discovery gate"
            self.restore(app, later=True)
            self.check_inputs(app, later=True)
        snapshot = app.retrieval.bootstrap(
            self.tenant,
            self.viewer,
            BootstrapRequest(
                mode=BootstrapMode.ASSIMILATION,
                scope_id=RunId(phase + ":snapshot"),
                trigger_evidence_id=next(iter(self.mapping["evidence"].values())),
                object_ids=tuple(self.mapping["objects"].values()),
            ),
        ).snapshot
        app.goal_gaps.request_refresh(self.viewer, self.packet["goal"]["goal_id"], phase)
        session = app.goal_reasoning.pending(
            self.viewer, limit=1, goal_ids=(self.packet["goal"]["goal_id"],)
        )
        provider.session = session
        physical = 0

        def transport(command, prompt, workspace, timeout, environment, abort):
            nonlocal physical
            save(
                stage / "launch.json",
                {
                    "command": command,
                    "native_deadline": timeout,
                    "effective_deadline": min(timeout, 300),
                    "model": MODEL,
                },
            )
            (stage / "prompt.txt").write_text(prompt)
            assert not any(name in prompt for name in ("Harness micro", "Harness macro"))
            if phase == "discovery":
                late = next(
                    row
                    for row in self.packet["sources"]
                    if row["evidence_id"]
                    in self.packet["support_closures"][self.packet["late_state_ids"][0]]
                )
                assert late["content"] not in prompt
            for path in workspace.iterdir():
                if path.is_file():
                    shutil.copyfile(path, stage / path.name)
            start = time.monotonic()
            try:
                assert physical == 0
                assert command[command.index("--model") + 1] == MODEL
                if scripted is None:
                    verify_frozen(self.root)
                    assert json.loads((self.root / "qualification.json").read_text())["passed"]
                    claim_launch(self.root, phase)
                else:
                    assert self.lane == "qualification"
                    claim_launch(self.directory, phase)
                if scripted is not None:
                    return scripted(
                        provider,
                        phase,
                        command,
                        prompt,
                        workspace,
                        min(timeout, 300),
                        environment,
                        abort,
                    )
                physical += 1
                return _run_process(
                    command,
                    prompt,
                    workspace,
                    min(timeout, 300),
                    child_environment=environment,
                    diagnostic_sink=lambda e: append(stage / "diagnostics.jsonl", e),
                    interaction_sink=lambda e: append(stage / "interactions.jsonl", e),
                    abort=abort,
                )
            finally:
                save(
                    stage / "transport-duration.json",
                    {"elapsed_seconds": time.monotonic() - start, "physical_launches": physical},
                )
                for path in workspace.iterdir():
                    if path.is_file():
                        shutil.copyfile(path, stage / path.name)

        with closing(session):
            try:
                result = app.scientific_learning_loop.run_pass_with_tools(
                    ScientificLearningFrontierRequest(
                        tenant_id=self.tenant,
                        principal=self.viewer,
                        learning_run_id=RunId("capability-autonomy:" + phase),
                        learning_scope="company",
                    ),
                    ScientificLearningSeedRequest(
                        tenant_id=self.tenant,
                        principal=self.viewer,
                        learning_scope="company",
                        snapshot=snapshot,
                        fallback_owner_object_id=self.mapping["objects"][
                            self.packet["goal"]["owner_object_id"]
                        ],
                    ),
                    goal_reasoning=session,
                )
                save(stage / "learning-result.json", result.model_dump(mode="json"))
                save(
                    stage / "goal-result.json",
                    {"completed": session.completed, "result": session.result},
                )
                assert result.status == "completed" and session.completed
            except BaseException as error:
                save(stage / "failure.json", {"type": type(error).__name__, "error": str(error)})
                raise
            finally:
                for key, question in getattr(provider, "prepared", {}).items():
                    save(
                        stage / (hashlib.sha256(key.encode()).hexdigest()[:12] + "-context.json"),
                        question.current().model_dump(mode="json"),
                    )
                self.capture(phase)
        return self.structural_gate(phase)

    def capture(self, phase):
        from psycopg.rows import dict_row

        data = {}
        with self.connect() as c, c.cursor(row_factory=dict_row) as cursor:
            tables = cursor.execute(
                "SELECT schemaname,tablename FROM pg_tables WHERE "
                "schemaname IN ('semantic_runs','evidence','objects','retrieval')"
            ).fetchall()
            for table in tables:
                rows = cursor.execute(
                    sql.SQL("SELECT * FROM {}.{}").format(
                        sql.Identifier(table["schemaname"]), sql.Identifier(table["tablename"])
                    )
                ).fetchall()
                if rows:
                    data[table["schemaname"] + "." + table["tablename"]] = rows
        save(self.directory / (phase + "-native.json"), data)

    def structural_gate(self, phase):
        app = self.compose(None)
        with self.connect() as c:
            rows = c.execute(
                "SELECT DISTINCT ON(capability_id) record FROM "
                "semantic_runs.capability_versions ORDER BY capability_id,version DESC"
            ).fetchall()
        heads = [r[0] for r in rows]
        macros = [
            r
            for r in heads
            if len(
                {
                    s["component"]["capability_id"]
                    for s in r["definition"]["steps"]
                    if s["component"]
                }
            )
            >= 2
        ]
        gap = app.goal_gaps.get(self.viewer, self.packet["goal"]["goal_id"])
        save(self.directory / (phase + "-goal-read.json"), gap.model_dump(mode="json"))
        links = [u for condition in gap.current_gap.conditions for u in condition.capability_uses]
        result = {
            "phase": phase,
            "capabilities": len(heads),
            "composed_macros": len(macros),
            "goal_links": len(links),
            "goal_freshness": gap.current_gap.freshness,
            "semantic_review_required": True,
            "passed": bool(macros and links and gap.current_gap.freshness == "current"),
        }
        if phase == "update":
            prior = json.loads((self.directory / "discovery-native.json").read_text())
            old_ids = {r["capability_id"] for r in prior["semantic_runs.capability_versions"]}
            result["updated_existing"] = [
                r["capability_id"]
                for r in heads
                if r["capability_id"] in old_ids and r["version"] > 1
            ]
            result["episodes"] = sum(bool(r["episodes"]) for r in heads)
            result["passed"] &= bool(result["updated_existing"] and result["episodes"])
        save(self.directory / (phase + "-structural-gate.json"), result)
        return result

    def retire(self):
        if self.meta is None or self.meta.get("retired"):
            return
        self.capture("retirement")
        with psycopg.connect("postgresql:///postgres", autocommit=True) as c:
            row = c.execute(
                "SELECT oid FROM pg_database WHERE datname=%s", (self.meta["database"],)
            ).fetchone()
            assert row == (self.meta["oid"],)
            assert not c.execute("SELECT pid FROM pg_stat_activity WHERE datid=%s", row).fetchall()
            c.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(self.meta["database"])))
            assert (
                c.execute(
                    "SELECT oid FROM pg_database WHERE datname=%s", (self.meta["database"],)
                ).fetchone()
                is None
            )
        self.meta["retired"] = True
        save(self.meta_path, self.meta)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("qualify", "stage1", "stage2", "close"))
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args()
    if args.mode == "qualify":
        from scripts.qualify_capability_autonomy_alpen import qualify

        if (args.root / "runtime-manifest.json").exists():
            verify_frozen(args.root)
        with patch.object(subprocess, "Popen", deny):
            qualify(args.root)
    elif args.mode == "close":
        for lane in ("qualification", "live"):
            Trial(args.root, lane).retire()
        budget = json.loads((args.root / "budget.json").read_text())
        budget["status"] = "closed"
        budget["unused_closed"] = budget["limit"] - budget["used"]
        save(args.root / "budget.json", budget)
    else:
        trial = Trial(args.root, "live")
        assert json.loads((args.root / "qualification.json").read_text())["passed"]
        if args.mode == "stage1":
            trial.create()
        result = trial.run_stage("discovery" if args.mode == "stage1" else "update")
        print(json.dumps(result))
        if not result["passed"]:
            raise SystemExit("Failed structural gate; no further launch authorized")


if __name__ == "__main__":
    main()
