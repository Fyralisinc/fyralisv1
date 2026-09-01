from pathlib import Path

import pytest
from pydantic import ValidationError

from fyralis.evaluation import (
    CorpusPartition,
    QualificationConfiguration,
    QualificationCorpusManifest,
    SyntheticCompanyGenerator,
)

MANIFEST = (
    Path(__file__).resolve().parents[2]
    / "src"
    / "fyralis"
    / "evaluation"
    / "phase9_corpus_manifest.json"
)
CONFIGURATION = MANIFEST.with_name("phase9_qualification_config.json")


def test_phase9_corpus_is_deterministic_long_horizon_and_partitioned() -> None:
    manifest = QualificationCorpusManifest.load(MANIFEST)
    generator = SyntheticCompanyGenerator()

    first = generator.generate(manifest)
    second = generator.generate(manifest)

    assert first == second
    assert first.digest() == second.digest()
    assert len(first.partition(CorpusPartition.OPEN)) == 4
    assert len(first.partition(CorpusPartition.SEALED)) == 4
    assert all(len(item.signals) == 10 for item in first.biographies)
    assert all(
        tuple(signal.ordinal for signal in item.signals) == tuple(range(1, 11))
        for item in first.biographies
    )


def test_provider_view_never_exposes_oracle_fields() -> None:
    corpus = SyntheticCompanyGenerator().generate(QualificationCorpusManifest.load(MANIFEST))

    provider_view = corpus.biographies[0].provider_view()
    serialized = str(provider_view)

    assert "expected_effects" not in serialized
    assert "required_fragments" not in serialized
    assert "forbidden_fragments" not in serialized
    assert "predecessor_revision" not in serialized


def test_manifest_rejects_open_sealed_overlap() -> None:
    with pytest.raises(ValidationError, match="must be disjoint"):
        QualificationCorpusManifest(
            version=1,
            generator_version=SyntheticCompanyGenerator.VERSION,
            open_seeds=(1,),
            sealed_seeds=(1,),
        )


def test_frozen_qualification_configuration_requires_the_complete_matrix_and_disables_live() -> (
    None
):
    configuration = QualificationConfiguration.load(CONFIGURATION)

    assert len(configuration.execution_variants) == 7
    assert len(configuration.robustness_variants) == 7
    assert configuration.thresholds.minimum_full_system_pass_rate == 1.0
    assert configuration.thresholds.maximum_critical_failures == 0
    assert not configuration.live.enabled
    assert configuration.live.open_physical_call_limit == 0
    assert len(configuration.digest()) == 64
