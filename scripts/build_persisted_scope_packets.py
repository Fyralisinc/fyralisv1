"""Build transfer packets using real Retrieval/context serialization; zero model calls."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime
from pathlib import Path

import psycopg
from psycopg import sql

from fyralis.evidence import EvidenceLedger
from fyralis.foundation import RunId, TenantId
from fyralis.objects import ObjectRegistry
from fyralis.retrieval import BootstrapMode, BootstrapRequest, PostgresRetrieval
from fyralis.semantic_loop import RunCapability, RunMode, SemanticRunRequest, SemanticTurnRequest
from fyralis.semantic_loop.object_states import ObjectLocalStateSnapshot
from fyralis.semantic_loop.runtime import (
    _ExecutionState,
    _model_evidence_handles,
    _object_local_state_contexts,
    _object_state_target_handles,
    _required_state_review_entry_handles,
)
from fyralis.semantic_loop.types import SemanticPhase, SemanticToolName
from scripts.migrate import apply_migrations
from tests.retrieval.conftest import bind_objects, commit_evidence, principal, register_object
from tests.support.semantic_loop_runtime_state_entry_routing import _target

ROOT = Path(__file__).resolve().parents[1] / "benchmarks/persisted_scope_v1/transfer"


def main():
    cases = json.loads((ROOT / "scenarios.json").read_text())
    db = "fyralis_scope_packets_" + uuid.uuid4().hex[:12]
    with psycopg.connect("postgresql:///postgres", autocommit=True) as c:
        c.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(db)))

    def connect():
        return psycopg.connect("postgresql:///" + db)

    try:
        with connect() as c:
            apply_migrations(c)
        for i, case in enumerate(cases):
            tenant = TenantId("scope-transfer-" + str(i))
            viewer = principal(tenant)
            ledger = EvidenceLedger(connect)
            registry = ObjectRegistry(connect, ledger)
            retrieval = PostgresRetrieval(connect)
            obj = register_object(registry, tenant, case["object"], "owner")
            evidences = []
            for which in ("old", "new"):
                e = commit_evidence(
                    ledger,
                    tenant,
                    source="approved-records",
                    item=which,
                    content=case[which],
                    attributes=(("native_signal_type", "architecture_decisions.adr.decision"),),
                )
                bind_objects(registry, e, (obj,), viewer)
                evidences.append(e)
            context = retrieval.bootstrap(
                tenant,
                viewer,
                BootstrapRequest(
                    mode=BootstrapMode.ASSIMILATION,
                    scope_id=RunId("scope-" + case["id"]),
                    trigger_evidence_id=evidences[1].evidence_id,
                ),
            )
            target = _target(
                object_id=obj.object_id,
                canonical_name=obj.canonical_name,
                evidence_id=evidences[0].evidence_id,
                ordinal=0,
                instant=datetime(2026, 1, 1, tzinfo=UTC),
                write_scope="direct",
                synthesized=False,
            )
            seed = target.current.active_entries[0]
            entries = tuple(
                seed.model_copy(
                    update={
                        "dimension": dim,
                        "statement": text,
                        "entry_id": f"scope-{i}-{j}",
                        "entry_version_id": f"scope-{i}-{j}-v1",
                        "handle": seed.handle.model_copy(update={"token": f"scope-{i}-{j}"}),
                    }
                )
                for j, (dim, text) in enumerate(case["entries"])
            )
            target = target.model_copy(
                update={
                    "current": target.current.model_copy(
                        update={
                            "active_entries": entries,
                            "active_entry_version_ids": tuple(e.entry_version_id for e in entries),
                            "summary": "\n".join(e.statement for e in entries),
                        }
                    )
                }
            )
            snapshot = ObjectLocalStateSnapshot(
                access_scope_digest=context.snapshot.access_scope_digest, targets=(target,)
            )
            state = _ExecutionState(
                exposure=retrieval.expose(tenant, viewer, context),
                context=context,
                object_state_snapshot=snapshot,
            )
            req = SemanticRunRequest(
                tenant_id=tenant,
                semantic_run_id=context.snapshot.scope_id,
                principal=viewer,
                mode=RunMode.ASSIMILATE,
                capabilities=frozenset({RunCapability.OBJECT_STATE}),
                context=context,
            )
            contexts = _object_local_state_contexts(req, state)
            assert sum(len(s.entries) for s in contexts) == len(entries)
            required = tuple(
                h for s in contexts for e in s.entries for h in e.supporting_evidence_handles
            )
            turn = SemanticTurnRequest(
                mode=req.mode,
                phase=SemanticPhase.INVESTIGATION,
                capabilities=req.capabilities,
                instructions="Filled by frozen policy arm",
                context=context,
                object_local_states=contexts,
                object_state_target_handles=_object_state_target_handles(req, state),
                required_state_review_entry_handles=_required_state_review_entry_handles(contexts),
                model_evidence_handles=_model_evidence_handles(
                    req, context, (), required_handles=required
                ),
                allowed_tools=(SemanticToolName.UPDATE_OBJECT_STATE, SemanticToolName.ABSTAIN),
                remaining_search_rounds=0,
            )
            (ROOT / ("original-" + case["id"] + ".json")).write_text(
                json.dumps({"request": turn.model_dump(mode="json")}, indent=2) + "\n"
            )
            print(case["id"], flush=True)
    finally:
        with psycopg.connect("postgresql:///postgres", autocommit=True) as c:
            c.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(db)))


if __name__ == "__main__":
    main()
