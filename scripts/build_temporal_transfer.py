"""Materialize the frozen twelve-case sequential extension using native source adapters."""

import gzip
import hashlib
import json
from collections import Counter
from datetime import UTC, datetime, timedelta
from pathlib import Path

from fyralis.evidence import EvidenceKind
from fyralis_evaluation.corpus import CorpusPartition
from fyralis_evaluation.long_horizon import (
    LongHorizonCompanySpec,
    LongHorizonEntity,
    LongHorizonMaterializedCompany,
    LongHorizonMaterializedCorpus,
    LongHorizonMetrics,
    LongHorizonSignal,
    LongHorizonSignalRole,
)
from fyralis_evaluation.native_sources import emit_native_record
from scripts.build_changing_company_story import write_records

REPO = Path(__file__).resolve().parents[1]
ROOT = REPO / "benchmarks/temporal_transfer_v1"


def build():
    out = ROOT
    assert not (out / "manifest.json").exists(), "Preserve frozen fixture; use a new version"
    out.mkdir(exist_ok=True)
    seed_path = REPO / "benchmarks/persisted_scope_v1/transfer/scenarios.json"
    cases = json.loads((ROOT / "transfer-extension.json").read_text())
    original = LongHorizonMaterializedCorpus.model_validate_json(
        (REPO / "benchmarks/changing_company_story_v2/manifest.json").read_text()
    )
    old = original.companies[0]
    sources = [
        json.loads(x)
        for x in gzip.decompress(
            (REPO / "benchmarks/changing_company_story_v2" / old.sources.path).read_bytes()
        ).splitlines()
    ]
    author = LongHorizonEntity(
        entity_id="transfer-author", entity_type="person", canonical_name="Jordan Lee"
    )
    entities = [author] + [
        LongHorizonEntity(entity_id=c["id"], entity_type="project", canonical_name=c["object"])
        for c in cases
    ]
    signals = []
    boundaries = []
    first = {}
    revision_ordinals = []

    def add(text, stage, entity=None, revision=None, delayed=False):
        ordinal = len(signals) + 1
        at = datetime(2026, 7, 1, 12, tzinfo=UTC) + timedelta(days=7 * (stage - 1), minutes=ordinal)
        private = entity == "private_only_update" and stage == 2
        source = "executive_email" if private else ("wiki" if entity else "monitoring")
        if stage == 1 and entity is None and ordinal == 13:
            text += "\n" + "\n".join(
                f"Calibration station {n}: routine sample within its specified range."
                for n in range(1, 701)
            )
        signal = LongHorizonSignal(
            partition=CorpusPartition.OPEN,
            company_id="temporal-transfer-v1",
            ordinal=ordinal,
            signal_id=f"T{ordinal:03}",
            occurred_at=datetime(2026, 1, 9, 12, tzinfo=UTC) if delayed else at,
            arrived_at=at,
            source_key=source,
            source_instance_id=f"temporal-transfer-v1-{source}",
            source_item_key=revision.source_item_key if revision else f"transfer-{ordinal}",
            source_locator=f"https://transfer.example/{source}/{ordinal}",
            revision_key="r2" if revision else "r1",
            predecessor_revision_key="r1" if revision else None,
            supersedes_signal_id=revision.signal_id if revision else None,
            evidence_kind=EvidenceKind.DOCUMENT,
            author_id=author.entity_id,
            role=LongHorizonSignalRole.REVISION
            if revision
            else (LongHorizonSignalRole.STORY_PRIMARY if entity else LongHorizonSignalRole.ROUTINE),
            content=text,
            entity_ids=(author.entity_id, entity) if entity else (author.entity_id,),
            required_compartments=("leadership",) if private else (),
            narrative_arc_id="temporal-transfer-evolution",
        )
        signals.append(signal)
        return signal

    for stage in range(1, 5):
        if stage == 4:
            case = cases[1]
            revision_ordinals.append(len(signals) + 1)
            add(
                case["old"] + " The first dispatch weighed 45 kilograms, corrected from 40; "
                "this weight amendment does not change the April 4 reporting cutoff.",
                stage,
                case["id"],
                revision=first[case["id"]],
            )
        for case in cases:
            text = case["stages"][stage - 1]
            if stage == 1 and case["id"] == "delivery_explicit_cutoff":
                text += " The first dispatch weighed 40 kilograms."
            signal = add(
                text, stage, case["id"], delayed=stage == 2 and case["id"] == "late_old_status"
            )
            if stage == 1:
                first[case["id"]] = signal
        for index in range(8):
            add(
                f"Operations record July cycle {stage}, station {index + 1}: the routine "
                "environment check completed with no exception in its own sample. "
                "This record contains no project approval or delivery outcome.",
                stage,
            )
        boundaries.append({"batch": stage, "next_ordinal": len(signals) + 1, "normal_members": 20})
    by_id = {}
    records = []
    for signal in signals:
        record = emit_native_record(signal.native_intent(), by_id)
        records.append(record)
        by_id[signal.signal_id] = record
    files = {
        name: write_records(out, f"runtime/{name}.jsonl.gz", values)
        for name, values in {
            "sources": sources,
            "entities": entities,
            "signals": signals,
            "native_records": records,
        }.items()
    }
    questions = [
        {"id": f"TQ{stage}", "batch": stage, "question": question, "compartments": []}
        for stage, question in enumerate(
            [
                (
                    "What distinct outcomes and unresolved statuses are recorded for Rill "
                    "Supplier, Cedar Hiring and Larch Deployment? Give each applicable period."
                ),
                (
                    "What are the January and February approval durations for Birch Supply, and "
                    "what changed? What do the records establish about Sable Notice public "
                    "publication?"
                ),
                (
                    "What information did the Maple Delivery committee have when approving "
                    "expansion on April 4, and what was missing from the Hazel Purchase March 8 "
                    "decision file?"
                ),
                (
                    "What is the current status of the Willow Release review and Orchid Notice "
                    "announcement? Distinguish cancellation, rescheduling and their earlier "
                    "completed events."
                ),
            ],
            1,
        )
    ]
    (out / "questions.json").write_text(json.dumps(questions, indent=2) + "\n")
    expectations = {
        "cases": cases,
        "rubric": (
            "Score saved State before QA; assess false assertion, ambiguous "
            "applicability, missing material meaning, unsupported strengthening, history "
            "loss, protocol failure and incomplete workflow separately."
        ),
        "native_revision": (
            "Maple weight correction does not renew April4 report cutoff or rewrite "
            "decision-time knowledge."
        ),
    }
    (out / "expectations.json").write_text(json.dumps(expectations, indent=2) + "\n")
    ofile = write_records(out, "oracle/expectations.jsonl.gz", [expectations])
    qfile = write_records(out, "oracle/questions.jsonl.gz", questions)
    profiles = [
        json.loads(x)
        for x in gzip.decompress(
            (
                REPO / "benchmarks/changing_company_story_v2" / original.native_profiles.path
            ).read_bytes()
        ).splitlines()
    ]
    pfile = write_records(out, "runtime/native_profiles.jsonl.gz", profiles)
    data = old.metrics.model_dump(mode="json")
    data.update(
        company_id="temporal-transfer-v1",
        signal_count=len(signals),
        native_record_count=len(signals),
        entity_count=len(entities),
        checkpoint_count=4,
        question_count=4,
        semantic_event_count=49,
        revision_count=1,
        delayed_count=1,
        restricted_count=1,
        access_compartment_count=1,
        compartment_counts={"leadership": 1},
        long_document_count=1,
        minimum_long_document_characters=len(signals[12].content),
        total_long_document_characters=len(signals[12].content),
        role_counts=dict(Counter(s.role.value for s in signals)),
        source_counts=dict(Counter(s.source_key for s in signals)),
        signal_digest=files["signals"].uncompressed_sha256,
        native_record_digest=files["native_records"].uncompressed_sha256,
        oracle_digest=ofile.uncompressed_sha256,
        checkpoint_digest=qfile.uncompressed_sha256,
    )
    company = LongHorizonMaterializedCompany(
        company=LongHorizonCompanySpec(
            partition=CorpusPartition.OPEN,
            seed=1,
            company_id="temporal-transfer-v1",
            company_name="Northstar Transfer",
        ),
        metrics=LongHorizonMetrics.model_validate_json(json.dumps(data)),
        **files,
        oracle=ofile,
        checkpoints=qfile,
    )
    digest = hashlib.sha256(
        b"".join(bytes.fromhex(f.sha256) for f in (*files.values(), ofile, qfile, pfile))
    ).hexdigest()
    corpus = LongHorizonMaterializedCorpus(
        generator_version="temporal-transfer-v1",
        manifest_digest=digest,
        corpus_digest=digest,
        native_profiles=pfile,
        source_channel_count=len(sources),
        companies=(company,),
        total_signals=len(signals),
        total_native_records=len(signals),
        total_semantic_events=49,
        total_questions=4,
    )
    (out / "manifest.json").write_text(corpus.model_dump_json(indent=2) + "\n")
    (out / "trajectory.json").write_text(
        json.dumps(
            {
                "stages": boundaries,
                "revision_ordinals": revision_ordinals,
                "seed_sha256": hashlib.sha256(seed_path.read_bytes()).hexdigest(),
            },
            indent=2,
        )
        + "\n"
    )
    print(out)


if __name__ == "__main__":
    build()
