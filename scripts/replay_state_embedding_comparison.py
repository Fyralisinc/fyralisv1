"""Replay a frozen comparison with exact retained OpenAI vectors; never calls a provider."""

import argparse
import hashlib
import json
import traceback
import uuid
from datetime import UTC, datetime
from pathlib import Path

import psycopg
from psycopg import sql

from fyralis.evidence import EvidenceLedger
from fyralis.foundation import TenantId
from fyralis.objects import ObjectRegistry
from fyralis.semantic_loop import PostgresObjectLocalStateStore
from scripts.migrate import apply_migrations
from tests.retrieval.conftest import principal, register_object
from tests.support.semantic_loop_state_discovery import answer_snapshot, seed


class EqualVectors:
    model_id = "constant-control"
    model_digest = hashlib.sha256(b"retrieval-comparison-constant-v1").hexdigest()
    dimensions = 512

    def embed(self, texts):
        return tuple((1.0,) + (0.0,) * 511 for _ in texts)


class RecordedEmbeddings:
    model_id = "recorded-openai-text-embedding-3-small-512"
    model_digest = hashlib.sha256(b"recorded-openai-state-comparison-v1").hexdigest()
    dimensions = 512

    def __init__(self, path):
        self.calls = []
        records = json.loads(path.read_text())
        self.vectors = {
            text: tuple(vector)
            for record in records
            for text, vector in zip(record["texts"], record["vectors"], strict=True)
        }

    def embed(self, texts):
        # Exact text lookup: no fake vector, approximate match, fallback or network.
        result = tuple(self.vectors[text] for text in texts)
        self.calls.append({"texts": list(texts)})
        return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--recorded", type=Path, required=True, help="Frozen receipt directory")
    args = parser.parse_args()
    fixture_path = args.recorded / "fixture.json"
    vector_path = args.recorded / "embedding_calls.json"
    fixture = json.loads(fixture_path.read_text())
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
    out = Path("artifacts/evaluation/dependent-repair-v1/embedding-replay") / stamp
    out.mkdir(parents=True, exist_ok=False)
    fixture_bytes = fixture_path.read_bytes()
    (out / "fixture.json").write_bytes(fixture_bytes)
    runner_bytes = Path(__file__).read_bytes()
    (out / "runner.py").write_bytes(runner_bytes)
    receipt = {
        "live": False,
        "physical_provider_calls": 0,
        "recorded_vectors_sha256": hashlib.sha256(vector_path.read_bytes()).hexdigest(),
        "call_cap": 0,
        "automatic_retries": 0,
        "fixture_sha256": hashlib.sha256(fixture_bytes).hexdigest(),
        "runner_sha256": hashlib.sha256(runner_bytes).hexdigest(),
        "scope": "direct State seeding and retrieval only; no assimilation or answer model",
        "results": [],
    }
    # Freeze the actual retrieval implementation too; do not rely on a dirty checkout's HEAD.
    receipt["runtime_sha256"] = {
        str(p): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in (
            Path("src/fyralis/semantic_loop/state_discovery.py"),
            Path("src/fyralis/semantic_loop/object_states.py"),
            Path("src/fyralis/providers/openai_embeddings.py"),
        )
    }
    (out / "preflight.json").write_text(json.dumps(receipt, indent=2) + "\n")
    live = RecordedEmbeddings(vector_path)
    name = "fyralis_retrieval_compare_" + uuid.uuid4().hex[:12]
    tenant = TenantId("retrieval-comparison-v1")
    with psycopg.connect("postgresql:///postgres", autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))

    def connect():
        return psycopg.connect("postgresql:///" + name)

    try:
        with connect() as connection:
            apply_migrations(connection)
        evidence = EvidenceLedger(connect)
        registry = ObjectRegistry(connect, evidence)
        people = {
            person: register_object(registry, tenant, person, person.lower())
            for person in sorted({p for row in fixture["states"] for p in row["people"]})
        }
        owners = {}
        sources = {}
        expected_current = {}
        hidden_owners = set()
        for row in fixture["states"]:
            key = row["key"]
            if key not in owners:
                owners[key] = register_object(registry, tenant, row["owner"], key)
            viewer = principal(tenant, "restricted") if row.get("restricted") else principal(tenant)
            receipt["stage"] = "seed:" + key + ":" + str(row.get("version", 1))
            source = seed(
                connect,
                evidence,
                registry,
                tenant,
                owners[key],
                row["text"],
                viewer=viewer,
                participants=tuple(people[p] for p in row["people"]),
                entry_id=key,
                version=row.get("version", 1),
                close=row.get("close", False),
            )
            source_key = key + ":v" + str(row.get("version", 1))
            sources[str(source.evidence_id)] = source_key
            for prior in expected_current:
                if prior.startswith(key + "-v"):
                    expected_current[prior] = False
            if not row.get("close"):
                expected_current[key + "-v" + str(row.get("version", 1))] = True
            if row.get("restricted"):
                hidden_owners.add(owners[key].object_id)
        viewer = principal(tenant)
        snapshot = answer_snapshot(connect, tenant, viewer)
        arms = {
            "native_off": PostgresObjectLocalStateStore(connect),
            "matched_lexical": PostgresObjectLocalStateStore(
                connect, embedding_transport=EqualVectors()
            ),
        }
        if live:
            arms["openai"] = PostgresObjectLocalStateStore(connect, embedding_transport=live)
        receipt["source_ids"] = sources
        for arm, store in arms.items():
            for case in fixture["questions"]:
                receipt["stage"] = arm + ":" + case["id"]
                result = store.search(
                    tenant,
                    viewer,
                    snapshot,
                    case["text"],
                    seed_object_ids=tuple(people[p].object_id for p in case["seeds"]),
                    max_entries=fixture["budget"],
                    max_objects=fixture["budget"],
                )
                entries = (
                    [hit.entry for hit in result.discovered_entries]
                    if result.discovered_entries
                    else [
                        entry
                        for target in result.targets
                        if target.current
                        for entry in target.current.active_entries
                    ]
                )
                selected_owners = {target.object_id for target in result.targets}
                assert not selected_owners & hidden_owners
                support = {str(e) for entry in entries for e in entry.full_support_evidence_ids}
                neighboring = {
                    str(e)
                    for hit in result.discovered_entries
                    for e in hit.neighboring_evidence_ids
                }
                returned = {sources[e] for e in support | neighboring}
                assert not any(key.startswith("secret-roadmap:") for key in returned)
                for hit in result.discovered_entries:
                    assert hit.is_current == expected_current[hit.entry.entry_version_id]
                before = len(live.calls) if live else 0
                replay = store.search(
                    tenant,
                    viewer,
                    snapshot,
                    case["text"],
                    seed_object_ids=tuple(people[p].object_id for p in case["seeds"]),
                    max_entries=fixture["budget"],
                    max_objects=fixture["budget"],
                )
                assert replay == result
                assert not live or len(live.calls) == before
                expected = set(case["expected_sources"])
                receipt["results"].append(
                    {
                        "arm": arm,
                        "case": case["id"],
                        "ranked_entries": [e.entry_version_id for e in entries],
                        "support_sources": sorted(sources[e] for e in support),
                        "neighbor_sources": sorted(sources[e] for e in neighboring),
                        "expected_sources": sorted(expected),
                        "source_recall": len(returned & expected) / len(expected)
                        if expected
                        else None,
                        "complete": expected <= returned if expected else None,
                        "acl_pass": True,
                        "currentness_pass": True,
                        "replay_extra_calls": 0,
                    }
                )
        with connect() as connection:
            raw_count = connection.execute(
                "SELECT count(*) FROM retrieval.evidence_embeddings"
            ).fetchone()[0]
        assert raw_count == 0
        receipt["evidence_vectors"] = raw_count
        receipt["summary"] = {}
        for arm in arms:
            rows = [r for r in receipt["results"] if r["arm"] == arm and r["complete"] is not None]
            receipt["summary"][arm] = {
                "complete_cases": sum(r["complete"] for r in rows),
                "cases": len(rows),
                "mean_source_recall": sum(r["source_recall"] for r in rows) / len(rows),
            }
        receipt["status"] = "completed"
    except Exception as error:
        traceback.print_exc()
        receipt.update(status="failed", error_type=type(error).__name__)
    finally:
        with psycopg.connect("postgresql:///postgres", autocommit=True) as admin:
            admin.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(name)))
        receipt["database_removed"] = True
        receipt["replayed_embedding_requests"] = len(live.calls) if live else 0
        if live:
            (out / "embedding_calls.json").write_text(json.dumps(live.calls) + "\n")
        (out / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n")
        print(
            json.dumps(
                {
                    "artifact": str(out),
                    **{k: v for k, v in receipt.items() if k not in ("results", "source_ids")},
                }
            )
        )
    return 0 if receipt["status"] == "completed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
