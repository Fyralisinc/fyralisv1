"""Materialize the frozen known-entity changing-company story; no model "
"predictions."""

from __future__ import annotations

import gzip
import hashlib
import json
from collections import Counter
from datetime import UTC, datetime, timedelta
from pathlib import Path

from fyralis.evidence import EvidenceKind, RevisionCapability
from fyralis_evaluation.corpus import CorpusPartition
from fyralis_evaluation.long_horizon import (
    LongHorizonCompanySpec,
    LongHorizonEntity,
    LongHorizonMaterializedCompany,
    LongHorizonMaterializedCorpus,
    LongHorizonMaterializedFile,
    LongHorizonMetrics,
    LongHorizonSignal,
    LongHorizonSignalRole,
    LongHorizonSource,
)
from fyralis_evaluation.native_sources import emit_native_record, native_source_profile

ROOT = Path(__file__).resolve().parents[1] / "benchmarks/changing_company_story_v2"
TOKENS = ("AAAAAA", "BBBBBB", "CCCCCC", "DDDDDD", "EEEEEE", "FFFFFF")
SOURCE_KEYS = ("monitoring", "wiki", "issue_tracker", "team_chat", "executive_email")


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def write_records(root, name, records):
    raw = b"".join(
        (
            json.dumps(
                x.model_dump(mode="json") if hasattr(x, "model_dump") else x,
                sort_keys=True,
            )
            + "\n"
        ).encode()
        for x in records
    )
    data = gzip.compress(raw, mtime=0)
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return LongHorizonMaterializedFile(
        path=name,
        record_count=len(records),
        sha256=sha(data),
        uncompressed_sha256=sha(raw),
        compressed_bytes=len(data),
    )


def build(root=ROOT):
    author = LongHorizonEntity(
        entity_id="person-jordan", entity_type="person", canonical_name="Jordan Lee"
    )
    projects = tuple(
        LongHorizonEntity(
            entity_id=f"project-{x.lower()}", entity_type="project", canonical_name=f"Project {x}"
        )
        for x in TOKENS
    )
    entities = (
        author,
        *projects,
        LongHorizonEntity(
            entity_id="vendor-lyra", entity_type="vendor", canonical_name="Vendor Lyra"
        ),
        LongHorizonEntity(
            entity_id="customer-orbit", entity_type="customer", canonical_name="Customer Orbit"
        ),
    )
    sources = tuple(
        LongHorizonSource(
            source_key=key,
            provider_name=native_source_profile(key).provider_name,
            default_compartments=("leadership",) if key == "executive_email" else (),
            category="company-story",
            evidence_kind=EvidenceKind.DOCUMENT,
            revision_capability=(
                RevisionCapability.IMMUTABLE_EVENT
                if key in {"team_chat", "executive_email"}
                else RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER
            ),
            semantic_role=(
                "review register measurements"
                if key == "monitoring"
                else "attributed company records"
            ),
            authority_notes="Authority is limited to the stated measurement, decision or report.",
            freshness_notes=(
                "Native occurrence and revision times determine freshness, not arrival order."
            ),
        )
        for key in SOURCE_KEYS
    )
    signals = []
    start = datetime(2026, 1, 1, 12, tzinfo=UTC)

    def add(
        batch,
        text,
        objects=(),
        source="monitoring",
        *,
        private=False,
        old=False,
        revise=None,
        role=LongHorizonSignalRole.STORY_PRIMARY,
    ):
        ordinal = len(signals) + 1
        at = start + timedelta(days=(batch - 1) * 7, minutes=ordinal)
        signal = LongHorizonSignal(
            partition=CorpusPartition.OPEN,
            company_id="changing-company-v2",
            ordinal=ordinal,
            signal_id=f"S{ordinal:03}",
            occurred_at=at - timedelta(days=35) if old else at,
            arrived_at=at,
            source_key=source,
            source_instance_id=f"changing-company-v2-{source}",
            source_item_key=revise.source_item_key if revise else f"record-{ordinal:03}",
            source_locator=f"https://story.example/{source}/{ordinal}",
            revision_key="r2" if revise else "r1",
            predecessor_revision_key="r1" if revise else None,
            supersedes_signal_id=revise.signal_id if revise else None,
            evidence_kind=EvidenceKind.DOCUMENT,
            author_id=author.entity_id,
            role=LongHorizonSignalRole.REVISION if revise else role,
            content=text,
            entity_ids=(author.entity_id, *objects),
            required_compartments=("leadership",) if private else (),
            narrative_arc_id="review-to-customer-commitment",
        )
        signals.append(signal)
        return signal

    def fill(batch, private=False):
        while len(signals) < batch * 20 + (1 if batch >= 6 else 0):
            add(
                batch,
                (
                    f"Jordan Lee posted routine receipt {len(signals) + 1}: daily check-in "
                    f"received; no decision, incident or schedule change."
                ),
                source="team_chat",
                private=private,
                role=LongHorizonSignalRole.ROUTINE,
            )

    for i, project in enumerate(projects):
        condition = "rollback owner unassigned" if i < 3 else "rollback owner assigned before entry"
        add(
            1,
            (
                f"Review register: {project.canonical_name} entered January final "
                f"approval review on January 1 with {condition}. Approval is still "
                f"pending; duration is not yet known."
            ),
            (project.entity_id,),
        )
    add(
        1,
        (
            "Approved delivery dependency: Project AAAAAA depends on Vendor Lyra's "
            "gateway for Customer Orbit's January 31 deployment. Customer Orbit "
            "accepted January 31 as the target, conditional on gateway recovery and "
            "completed acceptance tests."
        ),
        (projects[0].entity_id, "vendor-lyra", "customer-orbit"),
        source="wiki",
    )
    reference = (
        "Approved review measurement guide: the review register records final approval reviews. "
        "Measure elapsed calendar days from the recorded review entry to the recorded approval. "
        "Same-day approval is zero days. Record rollback ownership at entry independently from "
        "later assignments. Each review record includes its review month, entry date, ownership "
        "at entry, approval date and duration in calendar days. Source revisions include the "
        "corrected field, previous value and the reason for correction. "
        "Register field definitions: project identifies the delivery project being reviewed. "
        "Review month identifies the reporting period on the review record. Entry date is the "
        "calendar date when the approval review opened. Approval date is the recorded date when "
        "that review was approved; leave it empty while the review is pending. Duration is the "
        "number of calendar days between those two dates, with a zero for same-day approval. "
        "Owner at entry records whether a rollback owner was assigned when the review opened. "
        "A later assignment has its own recorded date in the project log. Review status records "
        "whether the approval is pending or granted. Record locator identifies the source item "
        "used by the audit team. Source revision identifies the published version of that item. "
        "The correction log preserves the previous recorded field, corrected field, publication "
        "date and explanation. The register export keeps these fields together for each review "
        "so that the audit team can trace a displayed duration back to its recorded timestamps."
    )
    add(1, reference, source="wiki", role=LongHorizonSignalRole.LONG_DOCUMENT)
    fill(1)
    outcomes = []
    for i, project in enumerate(projects):
        duration = (3, 4, 5, 0, 0, 0)[i]
        outcomes.append(
            add(
                2,
                (
                    f"Review outcome: {project.canonical_name} January final approval "
                    f"duration was {duration} days. Approval was granted. This is the "
                    f"January 1 review episode; no later episode has been measured."
                ),
                (project.entity_id,),
                source="issue_tracker",
            )
        )
    fill(2)
    for i, project in enumerate(projects):
        condition = "no rollback owner at entry" if i < 3 else "an assigned rollback owner at entry"
        duration = (3, 4, 5, 0, 0, 0)[i]
        add(
            3,
            (
                f"January review audit: {project.canonical_name} had {condition} and a "
                f"measured approval duration of {duration} days. This audit "
                f"corroborates the same January episode, not a new independent review."
            ),
            (project.entity_id,),
            source="wiki",
        )
    fill(3)
    add(
        4,
        (
            "Vendor incident: Vendor Lyra's gateway is unavailable after a regional "
            "outage. The incident commander has not issued a recovery time. Project "
            "AAAAAA cannot run Customer Orbit acceptance tests while the gateway is "
            "unavailable."
        ),
        ("vendor-lyra", projects[0].entity_id, "customer-orbit"),
    )
    add(
        4,
        (
            "Public delivery update: Customer Orbit's January 31 target remains a "
            "forecast conditional on Vendor Lyra recovery and acceptance tests. It is "
            "not an unconditional delivery commitment."
        ),
        ("customer-orbit", "vendor-lyra", projects[0].entity_id),
        source="team_chat",
    )
    fill(4)
    add(
        5,
        (
            "Leadership decision: Customer Orbit's deployment is rescheduled to "
            "February 14. Vendor Lyra confirmed gateway recovery cannot support January "
            "31. The customer notification is not yet public. Internal exception code: "
            "ORBIT-PRIVATE-714."
        ),
        ("customer-orbit", "vendor-lyra", projects[0].entity_id),
        source="executive_email",
        private=True,
    )
    fill(5, private=True)
    add(
        6,
        (
            "Correction to the January review outcome: Project AAAAAA January final "
            "approval duration was 5 days, not 3 days. The earlier ticket used the "
            "wrong start timestamp. Approval remains granted."
        ),
        (projects[0].entity_id,),
        source="issue_tracker",
        revise=outcomes[0],
    )
    add(
        6,
        (
            "Old dispatch: Project AAAAAA was still awaiting January approval at the "
            "time of this January 1 message. This independently delayed email describes "
            "that earlier state, not today's approval status."
        ),
        (projects[0].entity_id,),
        source="executive_email",
        old=True,
    )
    add(
        6,
        (
            "Approved public customer notice: Customer Orbit accepted February 14 as "
            "its revised deployment target, still conditional on completed acceptance "
            "tests. The January 31 target is superseded."
        ),
        ("customer-orbit", projects[0].entity_id),
        source="wiki",
    )
    fill(6)
    for project in projects[:3]:
        add(
            7,
            (
                f"February review outcome: {project.canonical_name} entered a new final "
                f"approval review with rollback owner unassigned and received same-day "
                f"approval, duration 0 days."
            ),
            (project.entity_id,),
            source="monitoring",
        )
    fill(7)
    for project in projects[3:]:
        add(
            8,
            (
                f"February comparison outcome: {project.canonical_name} entered "
                f"February review with rollback owner assigned and received same-day "
                f"approval, duration 0 days."
            ),
            (project.entity_id,),
            source="monitoring",
        )
    add(
        8,
        (
            "Accepted release record: Vendor Lyra recovered, Project AAAAAA passed "
            "acceptance tests, and Customer Orbit deployed on February 14. The delivery "
            "dependency is resolved for this release; this is not a guarantee about "
            "later releases."
        ),
        ("vendor-lyra", projects[0].entity_id, "customer-orbit"),
        source="wiki",
    )
    fill(8)
    assert len(signals) == 161
    records = []
    by_id = {}
    for signal in signals:
        record = emit_native_record(signal.native_intent(), by_id)
        records.append(record)
        by_id[signal.signal_id] = record
    files = {
        name: write_records(root, f"runtime/{name}.jsonl.gz", values)
        for name, values in {
            "sources": sources,
            "entities": entities,
            "signals": signals,
            "native_records": records,
        }.items()
    }
    metadata = {
        "company_id": "changing-company-v2",
        "partition": "open",
        "signal_count": 161,
        "native_record_count": 161,
        "native_profile_count": len(sources),
        "source_channel_count": len(sources),
        "entity_count": len(entities),
        "narrative_arc_count": 1,
        "semantic_event_count": sum(x.role != LongHorizonSignalRole.ROUTINE for x in signals),
        "checkpoint_count": 8,
        "question_count": 13,
        "duplicate_count": 0,
        "revision_count": 1,
        "delayed_count": 1,
        "restricted_count": 20,
        "active_author_count": 1,
        "cross_source_arc_count": 1,
        "perspective_conflict_count": 1,
        "extreme_delay_count": 1,
        "access_compartment_count": 1,
        "longest_arc_days": 49,
        "time_span_days": 50,
        "long_document_count": 1,
        "notion_long_document_count": 0,
        "google_docs_long_document_count": 0,
        "minimum_long_document_characters": len(reference),
        "total_long_document_characters": len(reference),
        "role_counts": dict(Counter(x.role.value for x in signals)),
        "source_counts": dict(Counter(x.source_key for x in signals)),
        "compartment_counts": {"leadership": 20},
        "signal_digest": files["signals"].uncompressed_sha256,
        "native_record_digest": files["native_records"].uncompressed_sha256,
        "oracle_digest": "0" * 64,
        "checkpoint_digest": "0" * 64,
    }
    metrics = LongHorizonMetrics.model_validate_json(json.dumps(metadata))
    questions = json.loads((root / "questions.json").read_text())
    qfile = write_records(root, "oracle/questions.jsonl.gz", questions)
    expectations = json.loads((root / "expectations.json").read_text())
    ofile = write_records(root, "oracle/expectations.jsonl.gz", expectations)
    profiles = write_records(
        root, "runtime/native_profiles.jsonl.gz", [native_source_profile(x) for x in SOURCE_KEYS]
    )
    company = LongHorizonMaterializedCompany(
        company=LongHorizonCompanySpec(
            partition=CorpusPartition.OPEN,
            seed=1,
            company_id="changing-company-v2",
            company_name="Northstar Systems",
        ),
        metrics=metrics,
        **files,
        oracle=ofile,
        checkpoints=qfile,
    )
    digest = sha(
        b"".join(bytes.fromhex(x.sha256) for x in (*files.values(), qfile, ofile, profiles))
    )
    corpus = LongHorizonMaterializedCorpus(
        generator_version="changing-company-story-v2",
        manifest_digest=digest,
        corpus_digest=digest,
        native_profiles=profiles,
        source_channel_count=len(sources),
        companies=(company,),
        total_signals=161,
        total_native_records=161,
        total_semantic_events=metrics.semantic_event_count,
        total_questions=len(questions),
    )
    (root / "manifest.json").write_text(corpus.model_dump_json(indent=2) + "\n")
    return corpus, company


if __name__ == "__main__":
    build()
