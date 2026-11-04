"""Freeze a small knowledge-preservation company trajectory using native source adapters."""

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

ROOT = Path(__file__).resolve().parents[1] / "benchmarks/knowledge_preservation_v1"


def build():
    assert not (ROOT / "manifest.json").exists(), "Preserve frozen fixture; use a new version"
    spec = json.loads((ROOT / "scenarios.json").read_text())
    original_root = ROOT.parent / "changing_company_story_v2"
    original = LongHorizonMaterializedCorpus.model_validate_json(
        (original_root / "manifest.json").read_text()
    )
    old = original.companies[0]
    sources = [
        json.loads(x)
        for x in gzip.decompress((original_root / old.sources.path).read_bytes()).splitlines()
    ]
    author = LongHorizonEntity(
        entity_id="knowledge-author", entity_type="person", canonical_name="Casey Morgan"
    )
    entities = [author] + [
        LongHorizonEntity(entity_id=c["id"], entity_type="project", canonical_name=c["object"])
        for c in spec["cases"]
    ]
    signals, stages, revisions = [], [], []
    first = {}

    def add(content, stage, entity=None, predecessor=None, control_index=0):
        ordinal = len(signals) + 1
        if stage == 1 and control_index == 3:
            content += "\n" + "\n".join(
                f"Formatting sample {n}: heading spacing and punctuation only; "
                "no substantive change."
                for n in range(1, 161)
            )
        at = datetime(2026, 9, 1, 12, tzinfo=UTC) + timedelta(days=7 * (stage - 1), minutes=ordinal)
        # Controls include grounded paraphrases and genuinely incidental activity.
        source = "wiki" if entity else "monitoring"
        signal = LongHorizonSignal(
            partition=CorpusPartition.OPEN,
            company_id="knowledge-preservation-v1",
            ordinal=ordinal,
            signal_id=f"K{ordinal:03}",
            occurred_at=at,
            arrived_at=at,
            source_key=source,
            source_instance_id=f"knowledge-preservation-v1-{source}",
            source_item_key=predecessor.source_item_key if predecessor else f"knowledge-{ordinal}",
            source_locator=f"https://knowledge.example/{source}/{ordinal}",
            revision_key="r2" if predecessor else "r1",
            predecessor_revision_key="r1" if predecessor else None,
            supersedes_signal_id=predecessor.signal_id if predecessor else None,
            evidence_kind=EvidenceKind.DOCUMENT,
            author_id=author.entity_id,
            role=LongHorizonSignalRole.REVISION
            if predecessor
            else (
                LongHorizonSignalRole.ROUTINE
                if control_index
                else LongHorizonSignalRole.STORY_PRIMARY
            ),
            content=content,
            required_compartments=("leadership",) if control_index == 1 else (),
            entity_ids=(author.entity_id, entity) if entity else (author.entity_id,),
            narrative_arc_id="knowledge-preservation-evolution",
        )
        signals.append(signal)
        return signal

    for stage in range(1, 5):
        if str(stage) in spec["amendments"]:
            amendment = spec["amendments"][str(stage)]
            revisions.append(len(signals) + 1)
            add(amendment["content"], stage, amendment["case"], first[amendment["case"]])
        for case in spec["cases"]:
            signal = add(case["stages"][stage - 1], stage, case["id"])
            if stage == 1:
                first[case["id"]] = signal
        for index, control in enumerate(spec["controls"], 1):
            add(control["content"], stage, control.get("case"), control_index=index)
        stages.append(dict(batch=stage, next_ordinal=len(signals) + 1, normal_members=20))
    records, by_id = [], {}
    for signal in signals:
        record = emit_native_record(signal.native_intent(), by_id)
        records.append(record)
        by_id[signal.signal_id] = record
    files = {
        name: write_records(ROOT, f"runtime/{name}.jsonl.gz", values)
        for name, values in dict(
            sources=sources, entities=entities, signals=signals, native_records=records
        ).items()
    }
    questions = spec["questions"]
    (ROOT / "questions.json").write_text(json.dumps(questions, indent=2) + "\n")
    oracle = write_records(ROOT, "oracle/expectations.jsonl.gz", [spec])
    qfile = write_records(ROOT, "oracle/questions.jsonl.gz", questions)
    profiles = [
        json.loads(x)
        for x in gzip.decompress(
            (original_root / original.native_profiles.path).read_bytes()
        ).splitlines()
    ]
    pfile = write_records(ROOT, "runtime/native_profiles.jsonl.gz", profiles)
    data = old.metrics.model_dump(mode="json")
    data.update(
        company_id="knowledge-preservation-v1",
        signal_count=len(signals),
        native_record_count=len(signals),
        entity_count=len(entities),
        checkpoint_count=4,
        question_count=len(questions),
        semantic_event_count=50,
        revision_count=2,
        delayed_count=0,
        restricted_count=4,
        access_compartment_count=1,
        compartment_counts={"leadership": 4},
        long_document_count=1,
        minimum_long_document_characters=len(signals[14].content),
        total_long_document_characters=len(signals[14].content),
        role_counts=dict(Counter(s.role.value for s in signals)),
        source_counts=dict(Counter(s.source_key for s in signals)),
        signal_digest=files["signals"].uncompressed_sha256,
        native_record_digest=files["native_records"].uncompressed_sha256,
        oracle_digest=oracle.uncompressed_sha256,
        checkpoint_digest=qfile.uncompressed_sha256,
    )
    # Explicitly neutralize inherited story metrics that do not apply to this fixture.
    for key in [
        "perspective_conflict_count",
        "duplicate_count",
        "stale_replica_count",
        "ambiguous_time_count",
    ]:
        if key in data:
            data[key] = 0
    for key in ["time_span_days", "longest_arc_days"]:
        if key in data:
            data[key] = 21
    company = LongHorizonMaterializedCompany(
        company=LongHorizonCompanySpec(
            partition=CorpusPartition.OPEN,
            seed=1,
            company_id="knowledge-preservation-v1",
            company_name="Northstar Knowledge",
        ),
        metrics=LongHorizonMetrics.model_validate_json(json.dumps(data)),
        **files,
        oracle=oracle,
        checkpoints=qfile,
    )
    digest = hashlib.sha256(
        b"".join(bytes.fromhex(f.sha256) for f in (*files.values(), oracle, qfile, pfile))
    ).hexdigest()
    corpus = LongHorizonMaterializedCorpus(
        generator_version="knowledge-preservation-v1",
        manifest_digest=digest,
        corpus_digest=digest,
        native_profiles=pfile,
        source_channel_count=len(sources),
        companies=(company,),
        total_signals=len(signals),
        total_native_records=len(signals),
        total_semantic_events=50,
        total_questions=len(questions),
    )
    (ROOT / "manifest.json").write_text(corpus.model_dump_json(indent=2) + "\n")
    (ROOT / "trajectory.json").write_text(
        json.dumps(
            dict(
                stages=stages,
                revision_ordinals=revisions,
                scenario_sha256=hashlib.sha256((ROOT / "scenarios.json").read_bytes()).hexdigest(),
            ),
            indent=2,
        )
        + "\n"
    )
    print(ROOT)


if __name__ == "__main__":
    build()
