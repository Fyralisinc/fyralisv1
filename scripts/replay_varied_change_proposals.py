"""Provider-free admission/persistence replay of the original six State proposals."""

import json
import uuid
from datetime import UTC, datetime

import psycopg
from psycopg import sql

from fyralis.semantic_loop import SemanticTurnResponse
from scripts import run_varied_change_validation as v
from scripts.run_story_stage_continuation import sha, verify, write


def main():
    source = v.ROOT / "live-20260907T040433Z"
    source_hash = verify(source)
    rows = list(map(json.loads, (source / "model-calls.jsonl").read_text().splitlines()))
    selected = iter((1, 2, 3, 4, 6, 7))
    root = v.ROOT / "original-proposal-replay-v1"
    root.mkdir(exist_ok=False)
    db = "fyralis_proposal_replay_" + uuid.uuid4().hex[:12]
    url = "postgresql:///" + db
    with psycopg.connect("postgresql:///postgres", autocommit=True) as c:
        c.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(db)))

    def connect():
        return psycopg.connect(url)

    with connect() as c:
        v.story.apply_migrations(c)

    def bindings(request):
        context = request["context"]
        names = {o["handle"]["token"]: o["canonical_name"] for o in context["resolved_objects"]}
        result = {("object", name): token for token, name in names.items()}
        result.update(
            {
                ("evidence", e["source_item_key"], e["revision_key"]): e["handle"]["token"]
                for e in context["visible_evidence"]
            }
        )
        for obj in request["object_local_states"]:
            for entry in obj["entries"]:
                result[("entry", names[obj["object_handle"]["token"]], entry["dimension"])] = entry[
                    "entry"
                ]["token"]
        return result

    class SavedProvider:
        def deliberate(self, request):
            ordinal = next(selected)
            original = next(
                d["request"] for d in rows if d["event"] == "started" and d["ordinal"] == ordinal
            )
            response = next(
                d["response"] for d in rows if d["event"] == "completed" and d["ordinal"] == ordinal
            )
            new = request.model_dump(mode="json")
            oldbindings = bindings(original)
            newbindings = bindings(new)
            mapping = {
                token: newbindings[key] for key, token in oldbindings.items() if key in newbindings
            }

            def rebind(value):
                if isinstance(value, dict):
                    return {
                        k: (mapping[val] if k == "token" else rebind(val))
                        for k, val in value.items()
                    }
                if isinstance(value, list):
                    return [rebind(x) for x in value]
                return value

            rebound = rebind(response)
            write(root / f"call-{ordinal}-original.json", response)
            write(root / f"call-{ordinal}-request.json", new)
            write(root / f"call-{ordinal}-rebound.json", rebound)
            return SemanticTurnResponse.model_validate_json(json.dumps(rebound))

    outcomes = []
    try:
        for case in v.CASES:
            tenant = v.TenantId("replay-" + case["id"])
            viewer = v.principal(tenant)
            ledger = v.EvidenceLedger(connect)
            registry = v.ObjectRegistry(connect, ledger)
            objects = tuple(
                v.register_object(registry, tenant, n, "obj-" + str(i))
                for i, n in enumerate(case["objects"])
            )
            retrieval = v.PostgresRetrieval(connect)
            store = v.PostgresObjectLocalStateStore(connect)
            loop = v.SemanticLoop(
                SavedProvider(),
                retrieval,
                retrieval,
                v.TrustedAdmission(ledger, registry),
                v.MemoryLedger(connect),
                v.PostgresRunJournal(connect),
                object_state_store=store,
            )
            config = v.SemanticExecutionConfig(
                prompt_version=v.STATE_ONLY_PROMPT_VERSION,
                protocol_version=v.STATE_ONLY_PROTOCOL_VERSION,
                max_search_rounds=0,
                max_semantic_repairs=0,
                max_protocol_corrections=0,
            )
            for step in ("initial", "change"):
                at = datetime(2026, 9, 1 if step == "initial" else 2, tzinfo=UTC)
                evidence = v.commit_evidence(
                    ledger,
                    tenant,
                    source="approved-plans",
                    item=step,
                    content=case[step],
                    source_created_at=at,
                    source_updated_at=at,
                    attributes=(("native_signal_type", "architecture_decisions.adr.decision"),),
                )
                v.bind_objects(
                    registry, evidence, tuple(objects[i] for i in case[step + "_bindings"]), viewer
                )
                context = retrieval.bootstrap(
                    tenant,
                    viewer,
                    v.BootstrapRequest(
                        mode=v.BootstrapMode.ASSIMILATION,
                        scope_id=v.RunId(case["id"] + "-" + step),
                        trigger_evidence_id=evidence.evidence_id,
                    ),
                )
                req = v.SemanticRunRequest(
                    tenant_id=tenant,
                    semantic_run_id=context.snapshot.scope_id,
                    principal=viewer,
                    mode=v.RunMode.ASSIMILATE,
                    capabilities=frozenset({v.RunCapability.OBJECT_STATE}),
                    context=context,
                    config=config,
                )
                result = loop.run(req)
                write(
                    root / (case["id"] + "-" + step + "-result.json"),
                    result.model_dump(mode="json"),
                )
                assert str(result.disposition) == "completed_with_writes", result
                assert loop.run(req).replayed
            context = retrieval.bootstrap(
                tenant,
                viewer,
                v.BootstrapRequest(
                    mode=v.BootstrapMode.ASSIMILATION,
                    scope_id=v.RunId(case["id"] + "-after"),
                    trigger_evidence_id=evidence.evidence_id,
                ),
            )
            state = store.load(
                tenant, viewer, context.snapshot, tuple(o.object_id for o in objects)
            )
            write(root / (case["id"] + "-state.json"), state.model_dump(mode="json"))
            statements = [
                e.statement for t in state.targets if t.current for e in t.current.active_entries
            ]
            if case["id"] == "cancellation":
                assert not any("schedules Project Birch to launch" in s for s in statements)
                assert any("cancelled" in s for s in statements)
                assert any("audit record" in s for s in statements)
            if case["id"] == "deadline":
                assert any("October 18, 2026" in s for s in statements)
                assert not any("October 8, 2026" in s for s in statements)
            outcomes.append({"case": case["id"], "passed": True, "statements": statements})
    finally:
        v.story.dump_postgres_database(url, root / "database.dump")
        write(
            root / "receipt.json",
            {
                "database": db,
                "physical_calls": 0,
                "source_unchanged": verify(source) == source_hash,
                "source_manifest": source_hash,
                "outcomes": outcomes,
                "completed": len(outcomes) == 3,
                "boundary": "Saved proposals with handles rebound by Object name, "
                "entry dimension and source key; no model generation.",
            },
        )
        write(
            root / "manifest.json",
            {str(p.relative_to(root)): sha(p) for p in root.rglob("*") if p.is_file()},
        )
    print(json.dumps(outcomes), flush=True)


if __name__ == "__main__":
    main()
