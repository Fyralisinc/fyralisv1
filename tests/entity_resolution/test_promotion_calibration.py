from __future__ import annotations

import json
from pathlib import Path

import pytest

from fyralis.entity_resolution.promotion_calibration import (
    build_promotion_calibration,
    load_promotion_calibration,
)
from fyralis.entity_resolution.promotion_signals import (
    PromotionSignalExtractor,
    embedding_input_digest,
)

ROOT = Path(__file__).resolve().parents[2]
INPUT = ROOT / "benchmarks/entity_resolution_promotion_calibration_v1/authoritative_labels.json"
ARTIFACT = ROOT / "artifacts/entity_resolution/promotion-calibration-v1.json"


def test_frozen_calibration_regenerates_exactly_and_validates_digest() -> None:
    assert build_promotion_calibration(INPUT) == ARTIFACT.read_bytes()
    calibration = load_promotion_calibration(ARTIFACT)

    assert calibration.calibration_version == "1"
    assert not set(calibration.fit_identity_roots) & set(calibration.qualification_identity_roots)


def test_builder_rejects_identity_root_leakage(tmp_path: Path) -> None:
    value = json.loads(INPUT.read_text())
    value["labels"][-1]["identity_roots"] = ["verified-project:1"]
    path = tmp_path / "leaky.json"
    path.write_text(json.dumps(value))

    with pytest.raises(ValueError, match="identity-root leakage"):
        build_promotion_calibration(path)


def test_unknown_bucket_has_no_favorable_lower_bound() -> None:
    interval = load_promotion_calibration(ARTIFACT).interval("name", "unseen")

    assert interval.lower_micro_nats == 0
    assert interval.upper_micro_nats > 0


def test_correlated_name_methods_emit_one_joint_signal() -> None:
    digest = "a" * 64
    signals = PromotionSignalExtractor().extract_pair(
        "Project Atlas",
        "Project Atla",
        provenance_ids=("observation-1", "observation-2"),
        embedding_similarity_ppm=900_000,
        embedding_model_digest=digest,
        embedding_input_digest=embedding_input_digest("Project Atlas", "Project Atla"),
    )

    assert len([item for item in signals if item.feature_family_id == "name"]) == 1


def test_embedding_only_name_support_is_marked_semantic_only() -> None:
    digest = "b" * 64
    signal = PromotionSignalExtractor().extract_pair(
        "Atlas",
        "Completely Different",
        provenance_ids=("observation-1", "observation-2"),
        embedding_similarity_ppm=900_000,
        embedding_model_digest=digest,
        embedding_input_digest=digest,
    )[0]

    assert signal.bucket_id == "strong"
    assert signal.semantic_only


def test_embedding_omission_is_deterministic_and_supported() -> None:
    extractor = PromotionSignalExtractor()
    arguments = {
        "left_name": "Atlas",
        "right_name": "Atlas Project",
        "provenance_ids": ("observation-1", "observation-2"),
    }

    assert extractor.extract_pair(**arguments) == extractor.extract_pair(**arguments)
    assert extractor.extract_pair(**arguments)[0].model_digest is None


def test_name_frequency_buckets_require_authoritative_counts() -> None:
    extractor = PromotionSignalExtractor()
    base = {
        "left_name": "Atlas",
        "right_name": "Atlas",
        "provenance_ids": ("observation-1", "observation-2"),
    }

    assert extractor.extract_pair(**base)[0].bucket_id == "exact"
    assert extractor.extract_pair(**base, authoritative_name_count=2)[0].bucket_id == "exact_rare"
    assert (
        extractor.extract_pair(**base, authoritative_name_count=100)[0].bucket_id == "exact_common"
    )


def test_context_signal_is_evidence_grounded_and_separate() -> None:
    signals = PromotionSignalExtractor().extract_pair(
        "Atlas",
        "Atlas",
        provenance_ids=("evidence-1", "evidence-2"),
        left_context="Atlas deploys payment gateway Friday",
        right_context="payment gateway deploys after review",
    )

    assert [(item.feature_family_id, item.bucket_id) for item in signals] == [
        ("name", "exact"),
        ("context", "strong_overlap"),
    ]
