import gzip
from collections import Counter
from pathlib import Path
from types import ModuleType

from pytest import MonkeyPatch

from fyralis.evaluation import (
    CorpusPartition,
    LongHorizonMaterializedCorpus,
    LongHorizonSignal,
    NativeSourceRecord,
)
from scripts import run_automatic_scientific_learning_live_canary as historical
from scripts import run_canonical_learning_20_canary as canonical
from scripts import run_chronological_automatic_learning_live_canary as chronological
from scripts import run_full_system_e2e_100 as full
from scripts import run_multisource_automatic_learning_pilot_200 as pilot
from scripts import run_multisource_automatic_learning_scale_1000 as scale

ROOT = Path(__file__).resolve().parents[2]
CORPUS_ROOT = ROOT / "artifacts" / "evaluation" / "phase9-long-horizon-v3"
REQUIRED_SOURCE_KEYS = frozenset(
    {"issue_tracker", "executive_email", "wiki", "document_drive"}
)
SLACK_SOURCE_KEYS = frozenset({"team_chat", "incident_chat"})


def _preserve(monkeypatch: MonkeyPatch, module: ModuleType, *names: str) -> None:
    for name in names:
        monkeypatch.setattr(module, name, getattr(module, name))


def test_scale_wrapper_freezes_effective_config_and_runtime_digest_paths(
    monkeypatch: MonkeyPatch,
) -> None:
    _preserve(
        monkeypatch,
        pilot,
        "KIND",
        "ARTIFACT_ROOT",
        "RUN_ROOT",
        "PREFLIGHT",
        "SIGNAL_COUNT",
        "BATCH_SIZE",
        "RESTART_AFTER",
        "EXPECTED_BATCH_COUNT",
        "SEMANTIC_CALL_LIMIT",
        "LEARNING_CALL_LIMIT",
    )
    _preserve(
        monkeypatch,
        chronological,
        "KIND",
        "ARTIFACT_ROOT",
        "RUN_ROOT",
        "PREFLIGHT",
        "SIGNAL_COUNT",
        "BATCH_SIZE",
        "RESTART_AFTER",
        "EXPECTED_BATCH_COUNT",
        "SEMANTIC_CALL_LIMIT",
        "LEARNING_CALL_LIMIT",
    )
    _preserve(monkeypatch, historical, "EPISODE_DIMENSION")
    _preserve(
        monkeypatch,
        full,
        "KIND",
        "ARTIFACT_ROOT",
        "RUN_ROOT",
        "PREFLIGHT",
        "SIGNAL_COUNT",
        "BATCH_SIZE",
        "RESTART_AFTER",
        "EXPECTED_BATCH_COUNT",
        "SEMANTIC_CALL_LIMIT",
        "LEARNING_CALL_LIMIT",
        "TOTAL_CALL_LIMIT",
        "RENDERED_PROMPT_LIMIT",
        "_ProviderFreeSemanticModel",
        "_ProviderFreeScientificLearningModel",
        "_materialize_runtime_slice",
        "_RUNTIME_PATHS",
    )

    scale._configure_runner()

    assert (
        full.SIGNAL_COUNT,
        full.BATCH_SIZE,
        full.RESTART_AFTER,
        full.EXPECTED_BATCH_COUNT,
        full.SEMANTIC_CALL_LIMIT,
        full.LEARNING_CALL_LIMIT,
        full.TOTAL_CALL_LIMIT,
        full.RENDERED_PROMPT_LIMIT,
    ) == (1_000, 20, 500, 50, 120, 180, 300, 100_000)
    required_runtime_paths = {
        "src/fyralis/evidence/signal_types.py",
        "src/fyralis/evidence/signal_types.md",
        "src/fyralis/semantic_loop/tools.py",
        "src/fyralis/semantic_loop/belief_reconciliation.py",
        "scripts/run_multisource_automatic_learning_scale_1000.py",
        "migrations/manifest.json",
        "migrations/semantic_runs/020_scientific_learning_v7.sql",
        "migrations/semantic_runs/021_scientific_learning_v8.sql",
        "migrations/semantic_runs/022_scientific_learning_v9.sql",
        "migrations/semantic_runs/023_scientific_learning_v10.sql",
        "migrations/semantic_runs/024_scientific_learning_v11.sql",
        "migrations/semantic_runs/025_investigation_question_capacity.sql",
        "migrations/semantic_runs/026_inline_search_replay.sql",
        "scripts/migrate.py",
    }
    assert required_runtime_paths <= set(full._RUNTIME_PATHS)
    assert all((ROOT / relative).is_file() for relative in required_runtime_paths)


def test_scale_selector_materializes_1000_plus_revision_with_source_breadth(
    tmp_path: Path,
    monkeypatch: MonkeyPatch,
) -> None:
    _preserve(monkeypatch, canonical, "SIGNAL_COUNT")
    _preserve(monkeypatch, chronological, "SIGNAL_COUNT")
    _preserve(monkeypatch, full, "SIGNAL_COUNT", "BATCH_SIZE")
    chronological.SIGNAL_COUNT = scale.SIGNAL_COUNT
    full.SIGNAL_COUNT = scale.SIGNAL_COUNT
    full.BATCH_SIZE = scale.BATCH_SIZE

    source_corpus = LongHorizonMaterializedCorpus.model_validate_json(
        (CORPUS_ROOT / "manifest.json").read_text(encoding="utf-8")
    )
    source_company = next(
        item for item in source_corpus.companies if item.company.partition == CorpusPartition.OPEN
    )

    slice_root, corpus, company, initial, revision = chronological._materialize_runtime_slice(
        CORPUS_ROOT,
        source_corpus,
        source_company,
        tmp_path,
    )

    with gzip.open(slice_root / company.signals.path, "rt", encoding="utf-8") as stream:
        signals = tuple(LongHorizonSignal.model_validate_json(line) for line in stream)
    with gzip.open(slice_root / company.native_records.path, "rt", encoding="utf-8") as stream:
        native_records = tuple(NativeSourceRecord.model_validate_json(line) for line in stream)
    source_counts = Counter(item.source_key for item in native_records[:-1])

    assert len(initial) == 1_000
    assert len(initial) // scale.BATCH_SIZE == scale.EXPECTED_BATCH_COUNT == 50
    assert tuple(item.ordinal for item in initial) == tuple(range(1, 1_001))
    assert len(signals) == len(native_records) == 1_001
    assert signals[-1] == revision
    assert revision.ordinal == 1_001
    assert revision.supersedes_signal_id in {item.signal_id for item in initial}
    assert company.metrics.signal_count == 1_001
    assert company.signals.record_count == company.native_records.record_count == 1_001
    assert corpus.total_signals == corpus.total_native_records == 1_001
    assert len(source_counts) >= 40
    assert set(source_counts) >= REQUIRED_SOURCE_KEYS
    assert set(source_counts) & SLACK_SOURCE_KEYS
