import json
from pathlib import Path

from fyralis.evaluation.company_demo_live_canary import (
    LIVE_CANARY_SIGNAL_COUNT,
    materialize_company_demo_live_canary,
    validate_company_demo_live_canary,
)
from fyralis.evaluation.long_horizon import (
    LongHorizonCorpusManifest,
    LongHorizonSignal,
    _read_models,
)

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "src" / "fyralis" / "evaluation" / "company_demo_rehearsal_manifest_v1.json"
PARENT = ROOT / "artifacts" / "evaluation" / "company-demo-reliability-v1" / "corpus"
CORPUS = ROOT / "artifacts" / "evaluation" / "company-demo-live-canary-v1" / "corpus"


def test_frozen_live_canary_is_three_open_ten_signal_batches() -> None:
    manifest = LongHorizonCorpusManifest.load(MANIFEST)
    corpus = validate_company_demo_live_canary(manifest, PARENT, CORPUS)
    company = corpus.companies[0]
    signals = _read_models(CORPUS / company.signals.path, LongHorizonSignal)
    selection = json.loads((CORPUS / "selection.json").read_text(encoding="utf-8"))

    assert len(signals) == LIVE_CANARY_SIGNAL_COUNT
    assert company.company.partition.value == "open"
    assert selection["batch_size"] == 10
    assert selection["batch_contract"] == {
        "initial_attribution": 8,
        "compaction": 18,
        "correction": 27,
        "public_correction_corroboration": 28,
        "long_document": 30,
    }
    assert any(item.required_compartments for item in signals)


def test_live_canary_materialization_is_digest_stable(tmp_path: Path) -> None:
    manifest = LongHorizonCorpusManifest.load(MANIFEST)
    expected = validate_company_demo_live_canary(manifest, PARENT, CORPUS)

    rebuilt = materialize_company_demo_live_canary(manifest, PARENT, tmp_path)

    assert rebuilt.corpus_digest == expected.corpus_digest
    assert (tmp_path / "selection.json").read_bytes() == (CORPUS / "selection.json").read_bytes()
