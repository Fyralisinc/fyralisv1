from __future__ import annotations

import hashlib
import json
import math
from collections import defaultdict
from pathlib import Path
from typing import Annotated, Any

from pydantic import Field, model_validator

from fyralis.foundation import Contract

NonEmpty = Annotated[str, Field(min_length=1)]
Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
MicroNat = Annotated[int, Field(ge=-1_000_000_000_000, le=1_000_000_000_000)]


class CalibratedInterval(Contract):
    feature_family_id: NonEmpty
    bucket_id: NonEmpty
    lower_micro_nats: MicroNat
    upper_micro_nats: MicroNat
    same_count: Annotated[int, Field(ge=0)]
    different_count: Annotated[int, Field(ge=0)]

    @model_validator(mode="after")
    def ordered_interval(self) -> CalibratedInterval:
        if self.lower_micro_nats > self.upper_micro_nats:
            raise ValueError("calibration lower bound cannot exceed upper bound")
        return self


class SourceReliabilityInterval(Contract):
    reliability_class_id: NonEmpty
    lower_ppm: Annotated[int, Field(ge=0, le=1_000_000)]
    upper_ppm: Annotated[int, Field(ge=0, le=1_000_000)]

    @model_validator(mode="after")
    def ordered_interval(self) -> SourceReliabilityInterval:
        if self.lower_ppm > self.upper_ppm:
            raise ValueError("source reliability lower bound cannot exceed upper bound")
        return self


class PromotionKindPolicy(Contract):
    object_kind: NonEmpty
    prior_lower_micro_nats: MicroNat
    promotion_threshold_micro_nats: MicroNat
    novelty_veto_threshold_micro_nats: MicroNat
    positive_family_cap_micro_nats: Annotated[int, Field(gt=0)]
    minimum_effective_roots: Annotated[int, Field(ge=1, le=64)]
    minimum_effective_source_families: Annotated[int, Field(ge=1, le=64)]
    minimum_medoid_edge_micro_nats: MicroNat


class PromotionCalibrationArtifact(Contract):
    calibration_id: NonEmpty
    calibration_version: NonEmpty
    input_digest: Digest
    alpha_m: Annotated[int, Field(gt=0)]
    beta_m: Annotated[int, Field(gt=0)]
    alpha_u: Annotated[int, Field(gt=0)]
    beta_u: Annotated[int, Field(gt=0)]
    confidence_z_milli: Annotated[int, Field(gt=0)]
    minimum_bucket_samples: Annotated[int, Field(ge=1)]
    fit_identity_roots: tuple[NonEmpty, ...]
    qualification_identity_roots: tuple[NonEmpty, ...]
    intervals: tuple[CalibratedInterval, ...]
    source_reliabilities: tuple[SourceReliabilityInterval, ...]
    kind_policies: tuple[PromotionKindPolicy, ...]
    artifact_digest: Digest

    @model_validator(mode="after")
    def validate_artifact(self) -> PromotionCalibrationArtifact:
        if set(self.fit_identity_roots) & set(self.qualification_identity_roots):
            raise ValueError("identity roots cannot cross fit and qualification splits")
        for values, label in (
            (self.fit_identity_roots, "fit roots"),
            (self.qualification_identity_roots, "qualification roots"),
        ):
            if tuple(sorted(set(values))) != values:
                raise ValueError(f"{label} must be unique and stably ordered")
        if (
            tuple(sorted(self.intervals, key=lambda item: (item.feature_family_id, item.bucket_id)))
            != self.intervals
        ):
            raise ValueError("calibration intervals must be stably ordered")
        payload = self.model_dump(mode="json", exclude={"artifact_digest"})
        if _digest(payload) != self.artifact_digest:
            raise ValueError("calibration artifact digest mismatch")
        return self

    def interval(self, feature_family_id: str, bucket_id: str) -> CalibratedInterval:
        for item in self.intervals:
            if item.feature_family_id == feature_family_id and item.bucket_id == bucket_id:
                return item
        return CalibratedInterval(
            feature_family_id=feature_family_id,
            bucket_id=bucket_id,
            lower_micro_nats=0,
            upper_micro_nats=500_000,
            same_count=0,
            different_count=0,
        )


def load_promotion_calibration(path: Path) -> PromotionCalibrationArtifact:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError("promotion calibration must be a JSON object")
    return PromotionCalibrationArtifact.model_validate(_tuplify_artifact(value))


def build_promotion_calibration(input_path: Path) -> bytes:
    raw = input_path.read_bytes()
    parsed = json.loads(raw)
    if not isinstance(parsed, dict) or not isinstance(parsed.get("labels"), list):
        raise ValueError("calibration input requires a labels array")
    labels: list[dict[str, Any]] = parsed["labels"]
    allowed_authorities = {"verified_match", "verified_conflict", "accepted_safety_fixture"}
    splits: dict[str, set[str]] = defaultdict(set)
    for label in labels:
        if label.get("label_authority") not in allowed_authorities:
            raise ValueError("calibration label lacks authoritative provenance")
        split = label.get("split")
        if split not in {"fit", "qualification"}:
            raise ValueError("calibration label split must be fit or qualification")
        roots = label.get("identity_roots")
        if not isinstance(roots, list) or not roots:
            raise ValueError("calibration label requires identity roots")
        for root in roots:
            if not isinstance(root, str) or not root:
                raise ValueError("calibration identity roots must be non-empty strings")
            splits[split].add(root)
    if splits["fit"] & splits["qualification"]:
        raise ValueError("identity-root leakage across fit and qualification splits")

    config = parsed.get("configuration")
    if not isinstance(config, dict):
        raise ValueError("calibration input requires configuration")
    minimum = _strict_int(config, "minimum_bucket_samples")
    alpha_m = _strict_int(config, "alpha_m")
    beta_m = _strict_int(config, "beta_m")
    alpha_u = _strict_int(config, "alpha_u")
    beta_u = _strict_int(config, "beta_u")
    z_milli = _strict_int(config, "confidence_z_milli")

    counts: dict[tuple[str, str], list[int]] = defaultdict(lambda: [0, 0])
    source_counts: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for label in labels:
        if label["split"] != "fit":
            continue
        outcome = label.get("outcome")
        if outcome not in {"same", "different"}:
            raise ValueError("calibration outcome must be same or different")
        buckets = label.get("feature_buckets")
        if not isinstance(buckets, dict):
            raise ValueError("calibration label requires feature buckets")
        for family, bucket in buckets.items():
            if not isinstance(family, str) or not isinstance(bucket, str):
                raise ValueError("feature buckets must map strings to strings")
            counts[(family, bucket)][0 if outcome == "same" else 1] += 1
        source_class = label.get("source_reliability_class")
        if not isinstance(source_class, str) or not source_class:
            raise ValueError("calibration label requires a source reliability class")
        source_counts[source_class][0 if outcome == "same" else 1] += 1

    intervals = []
    for (family, bucket), (same, different) in sorted(counts.items()):
        if same + different < minimum:
            lower, upper = 0, 500_000
        else:
            lower, upper = _likelihood_interval(
                same,
                different,
                alpha_m=alpha_m,
                beta_m=beta_m,
                alpha_u=alpha_u,
                beta_u=beta_u,
                z=z_milli / 1_000,
            )
        intervals.append(
            {
                "feature_family_id": family,
                "bucket_id": bucket,
                "lower_micro_nats": lower,
                "upper_micro_nats": upper,
                "same_count": same,
                "different_count": different,
            }
        )
    reliabilities = []
    for source_class, (same, different) in sorted(source_counts.items()):
        total = same + different
        mean = (1 + same) / (2 + total)
        radius = (z_milli / 1_000) * math.sqrt(mean * (1 - mean) / (3 + total))
        reliabilities.append(
            {
                "reliability_class_id": source_class,
                "lower_ppm": max(0, math.floor((mean - radius) * 1_000_000)),
                "upper_ppm": min(1_000_000, math.ceil((mean + radius) * 1_000_000)),
            }
        )
    artifact: dict[str, Any] = {
        "calibration_id": "fyralis-csep-calibration",
        "calibration_version": "1",
        "input_digest": hashlib.sha256(raw).hexdigest(),
        "alpha_m": alpha_m,
        "beta_m": beta_m,
        "alpha_u": alpha_u,
        "beta_u": beta_u,
        "confidence_z_milli": z_milli,
        "minimum_bucket_samples": minimum,
        "fit_identity_roots": sorted(splits["fit"]),
        "qualification_identity_roots": sorted(splits["qualification"]),
        "intervals": intervals,
        "source_reliabilities": reliabilities,
        "kind_policies": parsed.get("kind_policies", []),
    }
    artifact["artifact_digest"] = _digest(artifact)
    return (json.dumps(artifact, sort_keys=True, separators=(",", ":")) + "\n").encode()


def _likelihood_interval(
    same: int,
    different: int,
    *,
    alpha_m: int,
    beta_m: int,
    alpha_u: int,
    beta_u: int,
    z: float,
) -> tuple[int, int]:
    m = (alpha_m + same) / (alpha_m + beta_m + same + different)
    u = (alpha_u + different) / (alpha_u + beta_u + same + different)
    m_radius = z * math.sqrt(m * (1 - m) / (alpha_m + beta_m + same + different + 1))
    u_radius = z * math.sqrt(u * (1 - u) / (alpha_u + beta_u + same + different + 1))
    epsilon = 1e-9
    lower = math.log(max(epsilon, m - m_radius) / min(1.0, u + u_radius))
    upper = math.log(min(1.0, m + m_radius) / max(epsilon, u - u_radius))
    return math.floor(lower * 1_000_000), math.ceil(upper * 1_000_000)


def _strict_int(value: dict[str, Any], key: str) -> int:
    result = value.get(key)
    if isinstance(result, bool) or not isinstance(result, int) or result <= 0:
        raise ValueError(f"{key} must be a positive integer")
    return result


def _tuplify_artifact(value: dict[str, Any]) -> dict[str, Any]:
    copied = dict(value)
    for key in (
        "fit_identity_roots",
        "qualification_identity_roots",
        "intervals",
        "source_reliabilities",
        "kind_policies",
    ):
        item = copied.get(key)
        if isinstance(item, list):
            copied[key] = tuple(item)
    return copied


def _digest(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()
    ).hexdigest()
