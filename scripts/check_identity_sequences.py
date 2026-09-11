"""Bounded source-only semantic identity gate. Gold is evaluated only after model execution."""

import argparse
import copy
import hashlib
import json
import subprocess
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import psycopg
from psycopg import sql

from fyralis.app import SourceIdentityIngestor
from fyralis.evidence import EvidenceLedger, RevisionCapability, SourceDescriptor
from fyralis.foundation import PrincipalContext, PrincipalId, SourceInstanceId, TenantId
from fyralis.objects import IdentityService, ObjectRegistry
from fyralis.objects.discovery import IDENTITY_PROMPT
from scripts.migrate import apply_migrations
from scripts.run_rook_identity import RecordedModel, source_candidate


def evaluate(expected, observed):
    """Score each release, including all identity decisions and newly created Objects."""
    errors = []
    pending = []
    counts = defaultdict(int)
    order = {g["record_id"]: i for i, g in enumerate(expected)}
    seen_releases = set()
    for snapshot in observed:
        release = snapshot["release_id"]
        if release not in order or release in seen_releases:
            errors.append(dict(error="invalid_release", release=release))
            continue
        seen_releases.add(release)
        labels = defaultdict(set)
        groups = []
        for g in expected[: order[release] + 1]:
            rid = g["record_id"]
            actual = snapshot["records"].get(rid)
            if actual is None:
                errors.append(dict(error="missing_record", release=release, record=rid))
                continue
            mentions = g["mentions"]
            for update in g.get("updates", []):
                if order[update["at_release"]] <= order[release]:
                    mentions = update["mentions"]
            covered = set()
            accounted_creations = set()
            for d in actual["decisions"]:
                candidates = [
                    i for i, m in enumerate(mentions) if [d["start"], d["end"]] in m["spans"]
                ]
                counts["decisions_scored"] += 1
                if d.get("author_fallback") or d.get("binding_kind") == "attributed":
                    pending.append(
                        dict(
                            release=release,
                            record=rid,
                            decision=d,
                            reason="Attribution requires a declared attribution expectation",
                        )
                    )
                    continue  # Speaker attribution must not enter referent-equivalence partitions.
                targets = set(d["object_ids"])
                if d["action"] == "create":
                    accounted_creations.update(targets)
                if len(candidates) != 1:
                    if d["action"] == "not_entity" and not targets:
                        counts["other_no_object_decisions"] += 1
                        continue
                    pending.append(
                        dict(
                            release=release,
                            record=rid,
                            decision=d,
                            reason="unannotated or overlapping identity occurrence",
                        )
                    )
                    continue
                i = candidates[0]
                if i in covered:
                    errors.append(dict(error="duplicate_decision", release=release, record=rid))
                covered.add(i)
                m = mentions[i]
                if d["action"] not in m["actions"] or len(targets) != len(m["entities"]):
                    error = (
                        "unsupported_creation"
                        if d["action"] == "create" and not m["entities"]
                        else "eligibility_or_resolution"
                    )
                    errors.append(
                        dict(error=error, release=release, record=rid, anchor=m["anchor"])
                    )
                    continue
                if any(k != m["kind"] for k in d["kinds"]):
                    errors.append(
                        dict(error="kind", release=release, record=rid, anchor=m["anchor"])
                    )
                keys = [(g["case_id"], e) for e in m["entities"]]
                if len(keys) == 1:
                    labels[keys[0]].update(targets)
                if len(keys) > 1:
                    groups.append((rid, keys, targets))
            for i, m in enumerate(mentions):
                if m["required"] and i not in covered:
                    errors.append(
                        dict(
                            error="missed_eligible_mention",
                            release=release,
                            record=rid,
                            anchor=m["anchor"],
                        )
                    )
            if set(actual["created_object_ids"]) != accounted_creations:
                errors.append(dict(error="creation_accounting", release=release, record=rid))
            if actual.get("unanchored_count", 0):
                errors.append(dict(error="unanchored_decision", release=release, record=rid))
        reverse = defaultdict(set)
        for key, ids in labels.items():
            if len(ids) > 1:
                errors.append(dict(error="false_split", release=release, entity=key))
            for oid in ids:
                reverse[(key[0], oid)].add(key[1])
        for entities in reverse.values():
            if len(entities) > 1:
                errors.append(dict(error="false_merge", release=release, entities=sorted(entities)))
        for rid, keys, ids in groups:
            if any(len(labels[k]) != 1 for k in keys) or ids != set().union(
                *(labels[k] for k in keys)
            ):
                errors.append(dict(error="group_membership", release=release, record=rid))
    if seen_releases != set(order):
        errors.append(dict(error="incomplete_releases", missing=sorted(set(order) - seen_releases)))
    return dict(
        passed=not errors and not pending,
        errors=errors,
        unadjudicated=pending,
        counts=dict(counts),
        releases_scored=len(seen_releases),
        proof_boundary=(
            "Per-release annotated eligibility and identity decisions; "
            "unexpected identities require separate adjudication."
        ),
    )


def observe_decision(connect, registry, tenant, principal, command, result):
    with connect() as connection:
        (raw,) = connection.execute(
            "SELECT output_json FROM objects.identity_runs WHERE tenant_id=%s AND command_id=%s",
            (str(tenant), command),
        ).fetchone()
    bindings = {}
    for key in result.binding_ids:
        binding = registry.get_binding(tenant, key, principal)
        assert binding is not None
        objects = [registry.representative(tenant, oid, principal) for oid in binding.object_ids]
        assert all(o is not None for o in objects)
        bindings[(binding.mention.start, binding.mention.end)] = dict(
            object_ids=[str(o.object_id) for o in objects],
            kinds=[o.kind.value for o in objects],
            binding_kind=binding.resolution_kind.value,
        )
    decisions = []
    for p in raw["proposals"]:
        span = p["mention"]
        bound = bindings.get((span["start"], span["end"]), dict(object_ids=[], kinds=[]))
        decisions.append(
            dict(
                start=span["start"],
                end=span["end"],
                action=p["action"],
                author_fallback=p.get("author_fallback", False),
                reason=p["reason"],
                support=p["support"],
                **bound,
            )
        )
    return dict(
        decisions=decisions,
        created_object_ids=list(result.created_object_ids),
        unanchored_count=len(raw.get("unanchored_mentions", [])),
        command=command,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", required=True, action="store_true")
    parser.parse_args()
    fixture = Path("benchmarks/identity_sequences_v3")
    manifest = json.loads((fixture / "manifest.json").read_text())
    for name, digest in manifest["sha256"].items():
        if hashlib.sha256((fixture / name).read_bytes()).hexdigest() != digest:
            raise RuntimeError("frozen identity sequence fixture changed")
    sources = [json.loads(line) for line in (fixture / "sources.jsonl").read_text().splitlines()]
    if len(sources) > 18 or manifest["max_physical_calls"] != 24:
        raise RuntimeError("identity gate exceeds its frozen scope")
    out = Path("artifacts/identity-sequences") / datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
    out.mkdir(parents=True)
    (out / "source-inputs.json").write_text(json.dumps(sources, indent=2))
    (out / "identity-policy.txt").write_text(IDENTITY_PROMPT)
    runtime_files = [
        *Path("src/fyralis/objects").glob("*.py"),
        Path("src/fyralis/providers/codex_cli.py"),
        Path("src/fyralis/app/identity_ingestion.py"),
        Path("scripts/run_rook_identity.py"),
        Path(__file__),
    ]
    runtime_hashes = {}
    for path in runtime_files:
        relative = path.relative_to(Path.cwd()) if path.is_absolute() else path
        destination = out / "runtime" / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(path.read_bytes())
        runtime_hashes[str(relative)] = hashlib.sha256(path.read_bytes()).hexdigest()
    model = RecordedModel(out, 24)
    name = "fyralis_identity_sequences_" + uuid4().hex[:12]
    receipt = {
        "status": "running",
        "database": name,
        "model": model.model_version,
        "cap": 24,
        "timeout_seconds": 240,
        "assimilation_calls": 0,
        "replay_extra_calls": 0,
        "fixture": manifest,
        "records": [],
        "runtime_sha256": runtime_hashes,
    }
    (out / "preflight.json").write_text(json.dumps(receipt, indent=2))
    with psycopg.connect("postgresql:///postgres", autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))

    def connect():
        return psycopg.connect("postgresql:///" + name)

    observed = []
    records = {}
    by_evidence = {}
    try:
        with connect() as c:
            apply_migrations(c)
        ledger = EvidenceLedger(connect)
        registry = ObjectRegistry(connect, ledger)
        ingestor = SourceIdentityIngestor(ledger, IdentityService(connect, ledger, registry, model))
        registered = set()
        for row in sources:
            tenant = TenantId("identity-sequences:" + row["case_id"])
            principal = PrincipalContext(
                tenant_id=tenant, principal_id=PrincipalId("identity-gate"), policy_version=1
            )
            key = (tenant, row["source"])
            if key not in registered:
                ledger.register_source(
                    SourceDescriptor(
                        tenant_id=tenant,
                        source_instance_id=SourceInstanceId("rook:" + row["source"]),
                        descriptor_version=1,
                        source_type=row["source"],
                        semantic_role="authored identity qualification source",
                        authority_notes="source text and native fields only",
                        freshness_notes="ordered source release",
                        revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
                    )
                )
                registered.add(key)
            candidate = source_candidate(row, tenant)
            result = ingestor.ingest(candidate, principal, row["record_id"])
            before = model.calls
            assert ingestor.ingest(candidate, principal, row["record_id"]) == result
            assert model.calls == before
            by_evidence[result.evidence_id] = row["record_id"]
            for evidence_id, resolved in (
                (result.evidence_id, result.identities),
                *result.reconsidered,
            ):
                command = row["record_id"] + (
                    ":identity"
                    if evidence_id == result.evidence_id
                    else ":reconsider:" + str(evidence_id)
                )
                records[by_evidence[evidence_id]] = observe_decision(
                    connect, registry, tenant, principal, command, resolved
                )
            observed.append(dict(release_id=row["record_id"], records=copy.deepcopy(records)))
            receipt["records"].append(row["record_id"])
        # Gold never participates in source construction, model context, or committed decisions.
        assessment = evaluate(json.loads((fixture / "expected.json").read_text()), observed)
        receipt.update(
            status=(
                "passed"
                if assessment["passed"]
                else "semantic_failed"
                if assessment["errors"]
                else "needs_adjudication"
            ),
            assessment=assessment,
        )
    except KeyboardInterrupt:
        receipt.update(status="paused", reason="user interrupt")
    except Exception as error:
        receipt.update(status="failed", error_type=type(error).__name__, error=str(error))
    finally:
        receipt["model_calls"] = model.calls
        receipt["database_removed"] = False
        (out / "observed.json").write_text(json.dumps(observed, indent=2))
        try:
            subprocess.run(
                [
                    "pg_dump",
                    "--dbname",
                    "postgresql:///" + name,
                    "--file",
                    str(out / "database.sql"),
                ],
                check=True,
            )
            if receipt["status"] == "passed":
                with psycopg.connect("postgresql:///postgres", autocommit=True) as admin:
                    admin.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(name)))
                receipt["database_removed"] = True
        except Exception as error:
            receipt.update(status="failed", export_or_cleanup_error=str(error))
        (out / "receipt.json").write_text(json.dumps(receipt, indent=2))
    print(
        json.dumps({"artifact": str(out), "status": receipt["status"], "model_calls": model.calls})
    )
    return 0 if receipt["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
