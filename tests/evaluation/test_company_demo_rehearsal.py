import json
from pathlib import Path

from fyralis.evaluation.company_demo import (
    REHEARSAL_ARC_PREFIXES,
    REHEARSAL_SIGNAL_COUNT,
    materialize_company_demo_corpus,
    validate_company_demo_corpus,
)
from fyralis.evaluation.long_horizon import (
    LongHorizonCorpusManifest,
    LongHorizonSignal,
    iter_materialized,
)

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "src" / "fyralis" / "evaluation" / "company_demo_rehearsal_manifest_v1.json"
CORPUS = ROOT / "artifacts" / "evaluation" / "company-demo-reliability-v1" / "corpus"


def test_frozen_company_demo_corpus_covers_the_exact_rehearsal_contract() -> None:
    manifest = LongHorizonCorpusManifest.load(MANIFEST)
    corpus = validate_company_demo_corpus(manifest, CORPUS)
    selection = json.loads((CORPUS / "selection.json").read_text(encoding="utf-8"))

    assert corpus.generator_version == "massive-company-native-v5"
    assert corpus.runtime_namespace != corpus.oracle_namespace
    assert len(corpus.companies) == 2
    for company in corpus.companies:
        metrics = company.metrics
        contract = selection["companies"][company.company.partition.value]
        signals = tuple(
            LongHorizonSignal.model_validate_json(json.dumps(item))
            for item in iter_materialized(CORPUS / company.signals.path)
        )
        assert metrics.signal_count == REHEARSAL_SIGNAL_COUNT
        assert len({item.source_key for item in signals}) == 48
        assert metrics.checkpoint_count == metrics.question_count == 5
        assert metrics.duplicate_count >= 1
        assert metrics.revision_count >= 1
        assert metrics.perspective_conflict_count >= 1
        assert metrics.restricted_count >= 1
        assert metrics.notion_long_document_count >= 1
        assert metrics.google_docs_long_document_count >= 1
        assert all(
            any(
                item.narrative_arc_id is not None and item.narrative_arc_id.startswith(prefix)
                for item in signals
            )
            for prefix in REHEARSAL_ARC_PREFIXES
        )
        lifecycle = (
            contract["scenario_ordinals"]["initial_formation"],
            contract["scenario_ordinals"]["initial_attribution"],
            contract["scenario_ordinals"]["compaction"],
            contract["scenario_ordinals"]["correction_reactivation"],
            contract["scenario_ordinals"]["lifecycle_complete"],
        )
        assert lifecycle == tuple(sorted(lifecycle))
        assert len({((ordinal + 9) // 10) * 10 for ordinal in lifecycle}) == 5


def test_company_demo_materialization_is_digest_stable(tmp_path: Path) -> None:
    manifest = LongHorizonCorpusManifest.load(MANIFEST)
    expected = validate_company_demo_corpus(manifest, CORPUS)

    rebuilt = materialize_company_demo_corpus(manifest, tmp_path)

    assert rebuilt.corpus_digest == expected.corpus_digest
    assert (tmp_path / "selection.json").read_bytes() == (CORPUS / "selection.json").read_bytes()
