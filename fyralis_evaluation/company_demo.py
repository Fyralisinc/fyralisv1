"""Deterministic reduced corpus for the company-demo reliability rehearsal."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from fyralis_evaluation.long_horizon import (
    GeneratedLongHorizonCompany,
    LongHorizonCheckpoint,
    LongHorizonCorpusManifest,
    LongHorizonFact,
    LongHorizonMaterializedCompany,
    LongHorizonMaterializedCorpus,
    LongHorizonOracleEvent,
    LongHorizonQuestion,
    LongHorizonSignal,
    LongHorizonSignalRole,
    MassiveCompanyGenerator,
    OracleOperation,
    _materialized_corpus_digest,
    _metrics,
    _records_digest,
    _write_jsonl_gzip,
    assert_long_horizon_minimums,
    validate_generated_long_horizon_company,
    validate_materialized_corpus,
)
from fyralis_evaluation.native_sources import native_source_profiles

REHEARSAL_KIND = "company-demo-reliability-v1"
REHEARSAL_SIGNAL_COUNT = 200
REHEARSAL_ARC_PREFIXES = ("launch-01-", "incident-01-")


def materialize_company_demo_corpus(
    manifest: LongHorizonCorpusManifest,
    output_dir: Path,
) -> LongHorizonMaterializedCorpus:
    """Generate with massive-company-native-v5, then freeze a scenario-complete reduction."""

    output_dir.mkdir(parents=True, exist_ok=True)
    runtime_dir = output_dir / "runtime"
    oracle_dir = output_dir / "oracle"
    manifest_digest = _records_digest((manifest,))
    profile_file = _write_jsonl_gzip(
        runtime_dir / "native-source-profiles.jsonl.gz",
        native_source_profiles(),
        output_dir,
    )
    companies: list[LongHorizonMaterializedCompany] = []
    scenario_contracts: dict[str, object] = {}
    generator = MassiveCompanyGenerator()
    for spec in manifest.companies:
        generated = generator.generate(manifest, spec)
        reduced, scenarios = _reduce_company(generated)
        validate_generated_long_horizon_company(reduced)
        assert_long_horizon_minimums(reduced.metrics, manifest.minimums)
        prefix = spec.partition.value
        files = {
            "sources": _write_jsonl_gzip(
                runtime_dir / f"{prefix}-sources.jsonl.gz", reduced.sources, output_dir
            ),
            "entities": _write_jsonl_gzip(
                runtime_dir / f"{prefix}-entities.jsonl.gz", reduced.entities, output_dir
            ),
            "native_records": _write_jsonl_gzip(
                runtime_dir / f"{prefix}-native-records.jsonl.gz",
                reduced.native_records,
                output_dir,
            ),
            "signals": _write_jsonl_gzip(
                runtime_dir / f"{prefix}-signals.jsonl.gz", reduced.signals, output_dir
            ),
            "oracle": _write_jsonl_gzip(
                oracle_dir / f"{prefix}-oracle.jsonl.gz", reduced.oracle, output_dir
            ),
            "checkpoints": _write_jsonl_gzip(
                oracle_dir / f"{prefix}-checkpoints.jsonl.gz",
                reduced.checkpoints,
                output_dir,
            ),
        }
        companies.append(
            LongHorizonMaterializedCompany(company=spec, metrics=reduced.metrics, **files)
        )
        scenario_contracts[prefix] = scenarios
    frozen = tuple(companies)
    corpus = LongHorizonMaterializedCorpus(
        generator_version=manifest.generator_version,
        manifest_digest=manifest_digest,
        native_profiles=profile_file,
        source_channel_count=len(native_source_profiles()),
        companies=frozen,
        total_signals=sum(item.metrics.signal_count for item in frozen),
        total_native_records=sum(item.metrics.native_record_count for item in frozen),
        total_semantic_events=sum(item.metrics.semantic_event_count for item in frozen),
        total_questions=sum(item.metrics.question_count for item in frozen),
        corpus_digest=_materialized_corpus_digest(manifest_digest, profile_file, frozen),
    )
    (output_dir / "manifest.json").write_text(
        json.dumps(corpus.model_dump(mode="json"), indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    selection = {
        "schema_version": 1,
        "kind": REHEARSAL_KIND,
        "generator_version": manifest.generator_version,
        "manifest_digest": manifest_digest,
        "corpus_digest": corpus.corpus_digest,
        "runtime_namespace": corpus.runtime_namespace,
        "oracle_namespace": corpus.oracle_namespace,
        "companies": scenario_contracts,
    }
    (output_dir / "selection.json").write_text(
        json.dumps(selection, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return validate_company_demo_corpus(manifest, output_dir)


def validate_company_demo_corpus(
    manifest: LongHorizonCorpusManifest,
    output_dir: Path,
) -> LongHorizonMaterializedCorpus:
    corpus = validate_materialized_corpus(manifest, output_dir)
    selection = json.loads((output_dir / "selection.json").read_text(encoding="utf-8"))
    if selection.get("kind") != REHEARSAL_KIND:
        raise ValueError("company-demo selection kind is invalid")
    if selection.get("manifest_digest") != corpus.manifest_digest:
        raise ValueError("company-demo selection manifest digest changed")
    if selection.get("corpus_digest") != corpus.corpus_digest:
        raise ValueError("company-demo selection corpus digest changed")
    for company in corpus.companies:
        if company.metrics.signal_count != REHEARSAL_SIGNAL_COUNT:
            raise ValueError("company-demo company must contain exactly 200 signals")
        details = selection["companies"][company.company.partition.value]
        ordinals = details["scenario_ordinals"]
        if len(ordinals) != len(set(ordinals.values())):
            raise ValueError("company-demo scenario ordinals must be distinct")
        if not all(1 <= ordinal <= REHEARSAL_SIGNAL_COUNT for ordinal in ordinals.values()):
            raise ValueError("company-demo scenario ordinal is outside the stream")
    return corpus


def _reduce_company(
    generated: GeneratedLongHorizonCompany,
) -> tuple[GeneratedLongHorizonCompany, dict[str, object]]:
    signal_by_id = {item.signal_id: item for item in generated.signals}
    event_by_signal: dict[str, list[LongHorizonOracleEvent]] = {}
    for event in generated.oracle:
        event_by_signal.setdefault(event.signal_id, []).append(event)
    selected_ids = {
        item.signal_id
        for item in generated.signals
        if item.narrative_arc_id is not None
        and item.narrative_arc_id.startswith(REHEARSAL_ARC_PREFIXES)
    }

    def include(signal: LongHorizonSignal) -> None:
        selected_ids.add(signal.signal_id)
        for reference in (signal.duplicate_of, signal.supersedes_signal_id):
            if reference is not None:
                selected_ids.add(reference)
        for event in event_by_signal.get(signal.signal_id, ()):
            selected_ids.update(event.fact.basis_signal_ids)

    for source_key in sorted({item.source_key for item in generated.sources}):
        include(next(item for item in generated.signals if item.source_key == source_key))
    for role in (
        LongHorizonSignalRole.DUPLICATE,
        LongHorizonSignalRole.REVISION,
        LongHorizonSignalRole.PERSPECTIVE_CONFLICT,
    ):
        include(next(item for item in generated.signals if item.role == role))
    include(
        next(
            item
            for item in generated.signals
            if item.role == LongHorizonSignalRole.LONG_DOCUMENT and item.source_key == "wiki"
        )
    )
    include(
        next(
            item
            for item in reversed(generated.signals)
            if item.role == LongHorizonSignalRole.LONG_DOCUMENT
            and item.source_key == "document_drive"
        )
    )
    include(next(item for item in generated.signals if item.required_compartments))
    include(
        next(item for item in generated.signals if (item.arrived_at - item.occurred_at).days >= 120)
    )
    changed = True
    while changed:
        before = len(selected_ids)
        for signal_id in tuple(selected_ids):
            include(signal_by_id[signal_id])
        changed = len(selected_ids) != before
    mandatory_ids = frozenset(selected_ids)
    if len(selected_ids) > REHEARSAL_SIGNAL_COUNT:
        raise ValueError("mandatory company-demo scenarios exceed the signal budget")
    needed = REHEARSAL_SIGNAL_COUNT - len(selected_ids)
    fillers = tuple(
        item
        for item in generated.signals
        if item.role == LongHorizonSignalRole.ROUTINE and item.signal_id not in selected_ids
    )
    targets = tuple(
        round(index * (len(fillers) - 1) / max(1, needed - 1)) for index in range(needed)
    )
    ranked_fillers = sorted(
        enumerate(fillers),
        key=lambda item: (
            min(abs(item[0] - target) for target in targets),
            item[0],
        ),
    )
    for _, signal in ranked_fillers:
        if len(selected_ids) == REHEARSAL_SIGNAL_COUNT:
            break
        include(signal)
    if len(selected_ids) != REHEARSAL_SIGNAL_COUNT:
        raise ValueError("company-demo reducer did not reach exactly 200 signals")
    _align_revision_batch_boundary(generated, selected_ids, mandatory_ids)

    selected = tuple(item for item in generated.signals if item.signal_id in selected_ids)
    ordinal_by_id = {item.signal_id: ordinal for ordinal, item in enumerate(selected, 1)}
    signals = tuple(
        item.model_copy(update={"ordinal": ordinal_by_id[item.signal_id]}) for item in selected
    )
    revision = next(item for item in signals if item.role == LongHorizonSignalRole.REVISION)
    predecessor_ordinal = ordinal_by_id.get(revision.supersedes_signal_id or "")
    if (
        predecessor_ordinal is None
        or predecessor_ordinal % 10
        or revision.ordinal != predecessor_ordinal + 1
    ):
        raise ValueError("company-demo revision must follow a completed predecessor batch")
    native_by_id = {item.delivery_id: item for item in generated.native_records}
    native_records = tuple(native_by_id[item.signal_id] for item in selected)
    oracle = tuple(
        event.model_copy(update={"signal_ordinal": ordinal_by_id[event.signal_id]})
        for event in generated.oracle
        if event.signal_id in selected_ids and set(event.fact.basis_signal_ids) <= selected_ids
    )
    checkpoints, scenario_ordinals = _rehearsal_checkpoints(signals, oracle)
    metrics = _metrics(
        generated.spec,
        generated.sources,
        generated.entities,
        native_records,
        signals,
        oracle,
        checkpoints,
    )
    reduced = GeneratedLongHorizonCompany(
        spec=generated.spec,
        sources=generated.sources,
        entities=generated.entities,
        native_records=native_records,
        signals=signals,
        oracle=oracle,
        checkpoints=checkpoints,
        metrics=metrics,
    )
    return reduced, {
        "signal_count": len(signals),
        "source_count": len({item.source_key for item in signals}),
        "scenario_ordinals": scenario_ordinals,
        "runtime_signal_digest": metrics.signal_digest,
        "oracle_digest": metrics.oracle_digest,
        "checkpoint_digest": metrics.checkpoint_digest,
    }


def _align_revision_batch_boundary(
    generated: GeneratedLongHorizonCompany,
    selected_ids: set[str],
    mandatory_ids: frozenset[str],
) -> None:
    """Place the revision immediately after its predecessor's completed ten-record batch."""

    revision = next(
        item for item in generated.signals if item.role == LongHorizonSignalRole.REVISION
    )
    if revision.supersedes_signal_id is None:
        raise ValueError("company-demo revision has no predecessor")
    selected = tuple(item for item in generated.signals if item.signal_id in selected_ids)
    ordinal_by_id = {item.signal_id: ordinal for ordinal, item in enumerate(selected, 1)}
    predecessor_ordinal = ordinal_by_id[revision.supersedes_signal_id]
    remove_count = predecessor_ordinal % 10
    if remove_count == 0:
        return
    predecessor_index = next(
        index
        for index, item in enumerate(generated.signals)
        if item.signal_id == revision.supersedes_signal_id
    )
    revision_index = next(
        index
        for index, item in enumerate(generated.signals)
        if item.signal_id == revision.signal_id
    )
    removable = [
        item
        for item in generated.signals[:predecessor_index]
        if item.signal_id in selected_ids and item.signal_id not in mandatory_ids
    ]
    replacements = [
        item
        for item in generated.signals[revision_index + 1 :]
        if item.role == LongHorizonSignalRole.ROUTINE and item.signal_id not in selected_ids
    ]
    if len(removable) >= remove_count and len(replacements) >= remove_count:
        for item in removable[-remove_count:]:
            selected_ids.remove(item.signal_id)
        for item in replacements[:remove_count]:
            selected_ids.add(item.signal_id)
        return
    add_count = 10 - remove_count
    additions = [
        item
        for item in generated.signals[:predecessor_index]
        if item.role == LongHorizonSignalRole.ROUTINE and item.signal_id not in selected_ids
    ]
    removable_after = [
        item
        for item in generated.signals[revision_index + 1 :]
        if item.signal_id in selected_ids and item.signal_id not in mandatory_ids
    ]
    if len(additions) < add_count or len(removable_after) < add_count:
        raise ValueError("company-demo reducer cannot align the revision batch boundary")
    for item in additions[-add_count:]:
        selected_ids.add(item.signal_id)
    for item in removable_after[:add_count]:
        selected_ids.remove(item.signal_id)


def _rehearsal_checkpoints(
    signals: tuple[LongHorizonSignal, ...],
    oracle: tuple[LongHorizonOracleEvent, ...],
) -> tuple[tuple[LongHorizonCheckpoint, ...], dict[str, int]]:
    signal_by_id = {item.signal_id: item for item in signals}
    incident_primary = tuple(
        item
        for item in signals
        if item.role == LongHorizonSignalRole.STORY_PRIMARY
        and item.narrative_arc_id is not None
        and item.narrative_arc_id.startswith("incident-01-")
    )
    launch_primary = tuple(
        item
        for item in signals
        if item.role == LongHorizonSignalRole.STORY_PRIMARY
        and item.narrative_arc_id is not None
        and item.narrative_arc_id.startswith("launch-01-")
    )
    if len(incident_primary) != 6 or len(launch_primary) != 6:
        raise ValueError("company-demo lifecycle arcs are incomplete")
    scenario_signals = {
        "initial_formation": incident_primary[0],
        "initial_attribution": incident_primary[1],
        "compaction": incident_primary[2],
        "correction_reactivation": incident_primary[3],
        "lifecycle_complete": incident_primary[5],
        "causal_delay": launch_primary[2],
        "duplicate": next(item for item in signals if item.role == LongHorizonSignalRole.DUPLICATE),
        "source_revision": next(
            item for item in signals if item.role == LongHorizonSignalRole.REVISION
        ),
        "perspective_conflict": next(
            item for item in signals if item.role == LongHorizonSignalRole.PERSPECTIVE_CONFLICT
        ),
        "restricted": next(item for item in signals if item.required_compartments),
        "notion_long_document": next(
            item
            for item in signals
            if item.role == LongHorizonSignalRole.LONG_DOCUMENT and item.source_key == "wiki"
        ),
        "google_docs_long_document": next(
            item
            for item in signals
            if item.role == LongHorizonSignalRole.LONG_DOCUMENT
            and item.source_key == "document_drive"
        ),
    }
    scenario_ordinals = {key: value.ordinal for key, value in scenario_signals.items()}
    focus_ordinals = (
        scenario_ordinals["initial_formation"],
        scenario_ordinals["initial_attribution"],
        scenario_ordinals["compaction"],
        scenario_ordinals["correction_reactivation"],
        scenario_ordinals["lifecycle_complete"],
    )
    checkpoint_focus = {min(200, ((ordinal + 9) // 10) * 10): ordinal for ordinal in focus_ordinals}
    if len(checkpoint_focus) != 5:
        raise ValueError("company-demo lifecycle stages must fall in five distinct batches")
    events_by_ordinal: dict[int, list[LongHorizonOracleEvent]] = {}
    for event in oracle:
        events_by_ordinal.setdefault(event.signal_ordinal, []).append(event)
    state: dict[str, LongHorizonFact] = {}
    checkpoints: list[LongHorizonCheckpoint] = []
    for signal in signals:
        for event in events_by_ordinal.get(signal.ordinal, ()):
            if event.operation == OracleOperation.RETIRE:
                state.pop(event.fact.fact_key, None)
            else:
                state[event.fact.fact_key] = event.fact
        focus_ordinal = checkpoint_focus.get(signal.ordinal)
        if focus_ordinal is None:
            continue
        facts = tuple(sorted(state.values(), key=lambda item: item.fact_key))
        focus = next(iter(events_by_ordinal.get(focus_ordinal, ())), None)
        if focus is None:
            raise ValueError("company-demo checkpoint focus has no oracle event")
        fragments = tuple(
            dict.fromkeys(fragment for slot in focus.slots for fragment in slot.required_fragments)
        )
        question = LongHorizonQuestion(
            question_id=f"{signal.company_id}-demo-q-{len(checkpoints) + 1}",
            after_ordinal=signal.ordinal,
            as_of=signal.arrived_at,
            principal_compartments=focus.fact.required_compartments,
            question=f"What is the current {focus.fact.predicate.replace('_', ' ')}?",
            required_fact_keys=(focus.fact.fact_key,),
            required_fragments=fragments,
            forbidden_fragments=(
                ()
                if focus.predecessor_meaning is None
                else (focus.predecessor_meaning.rstrip("."),)
            ),
        )
        compartments = Counter(
            compartment for fact in facts for compartment in fact.required_compartments
        )
        checkpoints.append(
            LongHorizonCheckpoint(
                checkpoint_id=f"{signal.company_id}-demo-checkpoint-{len(checkpoints) + 1}",
                after_ordinal=signal.ordinal,
                as_of=signal.arrived_at,
                current_facts=facts,
                current_fact_digest=_records_digest(facts),
                public_fact_count=sum(not fact.required_compartments for fact in facts),
                compartment_fact_counts=dict(sorted(compartments.items())),
                questions=(question,),
            )
        )
    if len(checkpoints) != 5:
        raise ValueError("company-demo reducer did not build five checkpoints")
    if any(signal_by_id[event.signal_id].ordinal != event.signal_ordinal for event in oracle):
        raise ValueError("company-demo oracle remapping failed")
    return tuple(checkpoints), scenario_ordinals
