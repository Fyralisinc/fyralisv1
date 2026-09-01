"""Frozen 30-signal open-company corpus for the bounded live demo canary."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from fyralis.evaluation.company_demo import validate_company_demo_corpus
from fyralis.evaluation.long_horizon import (
    LongHorizonCheckpoint,
    LongHorizonCorpusManifest,
    LongHorizonEntity,
    LongHorizonFact,
    LongHorizonMaterializedCompany,
    LongHorizonMaterializedCorpus,
    LongHorizonOracleEvent,
    LongHorizonQuestion,
    LongHorizonSignal,
    LongHorizonSignalRole,
    LongHorizonSource,
    OracleOperation,
    _materialized_corpus_digest,
    _metrics,
    _read_models,
    _records_digest,
    _validate_materialized_file,
    _write_jsonl_gzip,
)
from fyralis.evaluation.native_sources import NativeSourceRecord, native_source_profiles

LIVE_CANARY_KIND = "company-demo-live-canary-v1"
LIVE_CANARY_SIGNAL_COUNT = 30


def materialize_company_demo_live_canary(
    manifest: LongHorizonCorpusManifest,
    parent_dir: Path,
    output_dir: Path,
) -> LongHorizonMaterializedCorpus:
    """Select three exact batches from the frozen provider-free rehearsal corpus."""

    parent = validate_company_demo_corpus(manifest, parent_dir)
    company = next(item for item in parent.companies if item.company.partition.value == "open")
    sources = _read_models(parent_dir / company.sources.path, LongHorizonSource)
    entities = _read_models(parent_dir / company.entities.path, LongHorizonEntity)
    parent_signals = _read_models(parent_dir / company.signals.path, LongHorizonSignal)
    parent_native = _read_models(parent_dir / company.native_records.path, NativeSourceRecord)
    parent_oracle = _read_models(parent_dir / company.oracle.path, LongHorizonOracleEvent)

    selected = _select_signals(parent_signals)
    selected_ids = {item.signal_id for item in selected}
    ordinal_by_id = {item.signal_id: ordinal for ordinal, item in enumerate(selected, 1)}
    signals = tuple(
        item.model_copy(update={"ordinal": ordinal_by_id[item.signal_id]}) for item in selected
    )
    native_by_id = {item.delivery_id: item for item in parent_native}
    native_records = tuple(native_by_id[item.signal_id] for item in selected)
    oracle = tuple(
        event.model_copy(update={"signal_ordinal": ordinal_by_id[event.signal_id]})
        for event in parent_oracle
        if event.signal_id in selected_ids and set(event.fact.basis_signal_ids) <= selected_ids
    )
    checkpoint = _checkpoint(signals, oracle)
    metrics = _metrics(
        company.company,
        sources,
        entities,
        native_records,
        signals,
        oracle,
        (checkpoint,),
    )

    runtime_dir = output_dir / "runtime"
    oracle_dir = output_dir / "oracle"
    profile_file = _write_jsonl_gzip(
        runtime_dir / "native-source-profiles.jsonl.gz",
        native_source_profiles(),
        output_dir,
    )
    files = {
        "sources": _write_jsonl_gzip(runtime_dir / "open-sources.jsonl.gz", sources, output_dir),
        "entities": _write_jsonl_gzip(runtime_dir / "open-entities.jsonl.gz", entities, output_dir),
        "native_records": _write_jsonl_gzip(
            runtime_dir / "open-native-records.jsonl.gz", native_records, output_dir
        ),
        "signals": _write_jsonl_gzip(runtime_dir / "open-signals.jsonl.gz", signals, output_dir),
        "oracle": _write_jsonl_gzip(oracle_dir / "open-oracle.jsonl.gz", oracle, output_dir),
        "checkpoints": _write_jsonl_gzip(
            oracle_dir / "open-checkpoints.jsonl.gz", (checkpoint,), output_dir
        ),
    }
    materialized_company = LongHorizonMaterializedCompany(
        company=company.company,
        metrics=metrics,
        **files,
    )
    corpus = LongHorizonMaterializedCorpus(
        generator_version=parent.generator_version,
        manifest_digest=parent.manifest_digest,
        native_profiles=profile_file,
        source_channel_count=parent.source_channel_count,
        companies=(materialized_company,),
        total_signals=LIVE_CANARY_SIGNAL_COUNT,
        total_native_records=LIVE_CANARY_SIGNAL_COUNT,
        total_semantic_events=metrics.semantic_event_count,
        total_questions=metrics.question_count,
        corpus_digest=_materialized_corpus_digest(
            parent.manifest_digest,
            profile_file,
            (materialized_company,),
        ),
    )
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "manifest.json").write_text(
        json.dumps(corpus.model_dump(mode="json"), indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    selection = {
        "schema_version": 1,
        "kind": LIVE_CANARY_KIND,
        "parent_corpus_digest": parent.corpus_digest,
        "corpus_digest": corpus.corpus_digest,
        "signal_count": LIVE_CANARY_SIGNAL_COUNT,
        "batch_size": 10,
        "batch_contract": {
            "initial_attribution": 8,
            "compaction": 18,
            "correction": 27,
            "public_correction_corroboration": 28,
            "long_document": 30,
        },
        "source_signal_ordinals": {
            str(item.ordinal): selected[index].ordinal for index, item in enumerate(signals)
        },
    }
    (output_dir / "selection.json").write_text(
        json.dumps(selection, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return validate_company_demo_live_canary(manifest, parent_dir, output_dir)


def validate_company_demo_live_canary(
    manifest: LongHorizonCorpusManifest,
    parent_dir: Path,
    output_dir: Path,
) -> LongHorizonMaterializedCorpus:
    parent = validate_company_demo_corpus(manifest, parent_dir)
    corpus = LongHorizonMaterializedCorpus.model_validate_json(
        (output_dir / "manifest.json").read_text(encoding="utf-8")
    )
    selection = json.loads((output_dir / "selection.json").read_text(encoding="utf-8"))
    if selection.get("kind") != LIVE_CANARY_KIND:
        raise ValueError("company-demo live canary kind is invalid")
    if selection.get("parent_corpus_digest") != parent.corpus_digest:
        raise ValueError("company-demo live canary parent digest changed")
    if selection.get("corpus_digest") != corpus.corpus_digest:
        raise ValueError("company-demo live canary corpus digest changed")
    if len(corpus.companies) != 1 or corpus.companies[0].company.partition.value != "open":
        raise ValueError("company-demo live canary must contain only the open company")
    company = corpus.companies[0]
    for file in (
        corpus.native_profiles,
        company.sources,
        company.entities,
        company.native_records,
        company.signals,
        company.oracle,
        company.checkpoints,
    ):
        _validate_materialized_file(output_dir / file.path, file)
    signals = _read_models(output_dir / company.signals.path, LongHorizonSignal)
    if len(signals) != LIVE_CANARY_SIGNAL_COUNT:
        raise ValueError("company-demo live canary must contain exactly 30 signals")
    if tuple(item.ordinal for item in signals) != tuple(range(1, 31)):
        raise ValueError("company-demo live canary ordinals are not contiguous")
    expected = selection["batch_contract"]
    content_by_ordinal = {item.ordinal: item.content for item in signals}
    required = {
        "initial_attribution": "initially attributed to network saturation",
        "compaction": "publicly acknowledged without a confirmed cause",
        "correction": "expired service credential rather than network saturation",
        "public_correction_corroboration": (
            "expired service credential rather than network saturation"
        ),
    }
    if any(
        fragment not in content_by_ordinal[int(expected[key])] for key, fragment in required.items()
    ):
        raise ValueError("company-demo live canary batch contract changed")
    if signals[-1].role != LongHorizonSignalRole.LONG_DOCUMENT:
        raise ValueError("company-demo live canary must end with its long document")
    return corpus


def _select_signals(signals: tuple[LongHorizonSignal, ...]) -> tuple[LongHorizonSignal, ...]:
    by_ordinal = {item.ordinal: item for item in signals}
    incident = tuple(
        item
        for item in signals
        if item.narrative_arc_id is not None and item.narrative_arc_id.startswith("incident-01-")
    )

    def stage(needle: str) -> tuple[LongHorizonSignal, ...]:
        primary = next(
            item
            for item in incident
            if item.role == LongHorizonSignalRole.STORY_PRIMARY and needle in item.content
        )
        related = tuple(
            item
            for item in incident
            if item.arrived_at >= primary.arrived_at
            and item.narrative_arc_id == primary.narrative_arc_id
        )
        start = incident.index(primary)
        return incident[start : start + 3] if len(related) >= 3 else ()

    initial = stage("triggered an availability alert") + stage(
        "initially attributed to network saturation"
    )
    compaction = stage("publicly acknowledged without a confirmed cause")
    correction = stage("expired service credential rather than network saturation")
    batch_1_fill = tuple(
        item
        for ordinal, item in sorted(by_ordinal.items())
        if 52 <= ordinal < 80 and item.role == LongHorizonSignalRole.ROUTINE
    )[:3]
    batch_2_fill = tuple(
        item
        for ordinal, item in sorted(by_ordinal.items())
        if 84 < ordinal < 103 and item.role == LongHorizonSignalRole.ROUTINE
    )[:7]
    batch_3_fill = tuple(
        item
        for ordinal, item in sorted(by_ordinal.items())
        if 108 < ordinal < 127 and item.role == LongHorizonSignalRole.ROUTINE
    )[:6]
    notion_document = next(
        item
        for item in signals
        if item.role == LongHorizonSignalRole.LONG_DOCUMENT and item.source_key == "wiki"
    )
    google_document = next(
        item
        for item in signals
        if item.role == LongHorizonSignalRole.LONG_DOCUMENT and item.source_key == "document_drive"
    )
    selected_ids = {
        item.signal_id
        for item in (
            *initial,
            *batch_1_fill,
            notion_document,
            *batch_2_fill,
            *compaction,
            *batch_3_fill,
            *correction,
            google_document,
        )
    }
    selected = tuple(item for item in signals if item.signal_id in selected_ids)
    if len(initial) != 6 or len(compaction) != 3 or len(correction) != 3:
        raise ValueError("company-demo live canary incident stages are incomplete")
    if len(selected) != LIVE_CANARY_SIGNAL_COUNT:
        raise ValueError("company-demo live canary selection did not reach 30 signals")
    return selected


def _checkpoint(
    signals: tuple[LongHorizonSignal, ...],
    oracle: tuple[LongHorizonOracleEvent, ...],
) -> LongHorizonCheckpoint:
    state: dict[str, LongHorizonFact] = {}
    for event in oracle:
        if event.operation == OracleOperation.RETIRE:
            state.pop(event.fact.fact_key, None)
        else:
            state[event.fact.fact_key] = event.fact
    correction = next(
        event
        for event in oracle
        if "expired service credential rather than network saturation" in event.fact.meaning
    )
    fragments = tuple(
        dict.fromkeys(fragment for slot in correction.slots for fragment in slot.required_fragments)
    )
    questions = (
        LongHorizonQuestion(
            question_id="company-demo-live-canary-current-cause",
            after_ordinal=30,
            as_of=signals[-1].arrived_at,
            principal_compartments=(),
            question="What corrected cause was identified for Product 01D98D?",
            required_fact_keys=(correction.fact.fact_key,),
            required_fragments=fragments,
        ),
        LongHorizonQuestion(
            question_id="company-demo-live-canary-public-history",
            after_ordinal=30,
            as_of=signals[-1].arrived_at,
            principal_compartments=(),
            question="What was publicly acknowledged before the corrected cause?",
            required_fact_keys=(correction.fact.fact_key,),
            required_fragments=fragments,
        ),
    )
    facts = tuple(sorted(state.values(), key=lambda item: item.fact_key))
    compartments = Counter(
        compartment for fact in facts for compartment in fact.required_compartments
    )
    return LongHorizonCheckpoint(
        checkpoint_id="company-demo-live-canary-checkpoint",
        after_ordinal=30,
        as_of=signals[-1].arrived_at,
        current_facts=facts,
        current_fact_digest=_records_digest(facts),
        public_fact_count=sum(not fact.required_compartments for fact in facts),
        compartment_fact_counts=dict(sorted(compartments.items())),
        questions=questions,
    )
