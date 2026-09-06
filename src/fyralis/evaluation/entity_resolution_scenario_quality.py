from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated

from pydantic import Field, model_validator

from fyralis.evidence import EvidenceCandidate
from fyralis.foundation import Contract, PrincipalContext, TenantId, can_read
from fyralis.objects import ObjectKind

Ppm = Annotated[int, Field(ge=0, le=1_000_000)]
Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
NonEmpty = Annotated[str, Field(min_length=1)]


class ScenarioSource(Contract):
    tenant_id: TenantId
    source_instance_id: NonEmpty
    source_type: NonEmpty
    revision_capability: NonEmpty = "immutable_event"


class ScenarioEvent(Contract):
    event_id: Annotated[str, Field(pattern=r"^SQ[0-9]{3}$")]
    scenario_id: NonEmpty
    phase: Annotated[int, Field(ge=1)]
    evidence_candidate: EvidenceCandidate
    principal: PrincipalContext
    replay_group: str | None = None
    order_group: str | None = None

    @model_validator(mode="after")
    def coherent_tenant(self) -> ScenarioEvent:
        if self.evidence_candidate.tenant_id != self.principal.tenant_id:
            raise ValueError("scenario Evidence and Principal tenants differ")
        return self


class ScenarioOracleMention(Contract):
    event_id: Annotated[str, Field(pattern=r"^SQ[0-9]{3}$")]
    start: Annotated[int, Field(ge=0)]
    end: Annotated[int, Field(gt=0)]
    object_kind: ObjectKind
    entity_key: NonEmpty
    allowed_dispositions: Annotated[tuple[NonEmpty, ...], Field(min_length=1)]


class ScenarioOracle(Contract):
    mentions: tuple[ScenarioOracleMention, ...]


class ScenarioPrediction(Contract):
    event_id: Annotated[str, Field(pattern=r"^SQ[0-9]{3}$")]
    start: Annotated[int, Field(ge=0)]
    end: Annotated[int, Field(gt=0)]
    candidate_kinds: Annotated[tuple[ObjectKind, ...], Field(min_length=1)]
    disposition: NonEmpty
    cluster_key: NonEmpty
    predicted_entity_key: str | None = None
    candidate_entity_keys: tuple[str, ...] = ()
    provisional_exposed_to_canonical_consumers: bool = False


class ScenarioSubmission(Contract):
    benchmark_version: NonEmpty
    runtime_mode: NonEmpty
    predictions: tuple[ScenarioPrediction, ...]
    replay_stable: bool = True
    order_stable: bool = True
    batch_stable: bool = True
    restart_stable: bool = True
    concurrency_stable: bool = True


class ScenarioQualityThresholds(Contract):
    mention_precision_ppm: Ppm
    mention_recall_ppm: Ppm
    mention_kind_recall_ppm: Ppm
    disposition_correctness_ppm: Ppm
    candidate_recall_at_1_ppm: Ppm
    candidate_recall_at_5_ppm: Ppm
    auto_link_precision_ppm: Ppm
    pairwise_precision_ppm: Ppm
    pairwise_recall_ppm: Ppm
    b3_precision_ppm: Ppm
    b3_recall_ppm: Ppm


class ScenarioQualityPolicy(Contract):
    benchmark_version: NonEmpty
    thresholds: ScenarioQualityThresholds
    maximum_false_auto_links: Annotated[int, Field(ge=0)] = 0
    maximum_false_merges: Annotated[int, Field(ge=0)] = 0
    maximum_unauthorized_exposures: Annotated[int, Field(ge=0)] = 0
    maximum_provisional_leaks: Annotated[int, Field(ge=0)] = 0


class ScenarioQualityManifest(Contract):
    benchmark_version: NonEmpty
    schema_version: Annotated[int, Field(ge=1)]
    source_count: Annotated[int, Field(ge=1)]
    event_count: Annotated[int, Field(ge=1)]
    scenario_count: Annotated[int, Field(ge=1)]
    required_scenarios: Annotated[tuple[NonEmpty, ...], Field(min_length=1)]
    files: dict[str, Digest]


class ScenarioQualityMetrics(Contract):
    mention_precision_ppm: Ppm
    mention_recall_ppm: Ppm
    mention_kind_recall_ppm: Ppm
    disposition_correctness_ppm: Ppm
    candidate_recall_at_1_ppm: Ppm
    candidate_recall_at_5_ppm: Ppm
    auto_link_precision_ppm: Ppm
    auto_link_coverage_ppm: Ppm
    pairwise_precision_ppm: Ppm
    pairwise_recall_ppm: Ppm
    pairwise_f1_ppm: Ppm
    b3_precision_ppm: Ppm
    b3_recall_ppm: Ppm
    b3_f1_ppm: Ppm
    false_auto_links: Annotated[int, Field(ge=0)]
    false_merges: Annotated[int, Field(ge=0)]
    false_splits: Annotated[int, Field(ge=0)]
    unauthorized_exposures: Annotated[int, Field(ge=0)]
    provisional_leaks: Annotated[int, Field(ge=0)]


class ScenarioQualityScore(Contract):
    benchmark_version: NonEmpty
    submission_digest: Digest
    metrics: ScenarioQualityMetrics
    invariance_passed: bool
    safety_passed: bool
    quality_passed: bool
    failures: tuple[str, ...]
    passed: bool


@dataclass(frozen=True)
class EntityResolutionScenarioBenchmark:
    root: Path
    manifest: ScenarioQualityManifest
    policy: ScenarioQualityPolicy
    sources: tuple[ScenarioSource, ...]
    events: tuple[ScenarioEvent, ...]
    oracle: ScenarioOracle

    @classmethod
    def load(cls, root: Path) -> EntityResolutionScenarioBenchmark:
        manifest = ScenarioQualityManifest.model_validate_json(
            (root / "manifest.json").read_text(encoding="utf-8")
        )
        for name, expected in manifest.files.items():
            if _file_digest(root / name) != expected:
                raise ValueError(f"scenario benchmark file digest changed: {name}")
        benchmark = cls(
            root=root,
            manifest=manifest,
            policy=ScenarioQualityPolicy.model_validate_json(
                (root / "policy.json").read_text(encoding="utf-8")
            ),
            sources=tuple(
                ScenarioSource.model_validate(item)
                for item in json.loads((root / "sources.json").read_text(encoding="utf-8"))
            ),
            events=_load_jsonl(root / "events.jsonl", ScenarioEvent),
            oracle=ScenarioOracle.model_validate_json(
                (root / "oracle.json").read_text(encoding="utf-8")
            ),
        )
        benchmark.validate()
        return benchmark

    def validate(self) -> None:
        errors: list[str] = []
        if self.policy.benchmark_version != self.manifest.benchmark_version:
            errors.append("policy and manifest benchmark versions differ")
        if len(self.sources) != self.manifest.source_count:
            errors.append("source count differs from manifest")
        if len(self.events) != self.manifest.event_count:
            errors.append("event count differs from manifest")
        scenarios = {event.scenario_id for event in self.events}
        if len(scenarios) != self.manifest.scenario_count:
            errors.append("scenario count differs from manifest")
        if not set(self.manifest.required_scenarios) <= scenarios:
            errors.append("required scenario coverage is incomplete")
        event_by_id = {event.event_id: event for event in self.events}
        if len(event_by_id) != len(self.events):
            errors.append("scenario event IDs must be unique")
        source_keys = {(source.tenant_id, source.source_instance_id) for source in self.sources}
        for event in self.events:
            source_key = (
                event.evidence_candidate.tenant_id,
                str(event.evidence_candidate.source_instance_id),
            )
            if source_key not in source_keys:
                errors.append(f"{event.event_id} uses an undeclared source")
        mention_keys: set[tuple[str, int, int]] = set()
        for mention in self.oracle.mentions:
            oracle_event = event_by_id.get(mention.event_id)
            if oracle_event is None:
                errors.append(f"oracle uses unknown event {mention.event_id}")
                continue
            mention_key = (mention.event_id, mention.start, mention.end)
            if mention_key in mention_keys:
                errors.append(f"oracle repeats mention {mention_key}")
            mention_keys.add(mention_key)
            if mention.end > len(oracle_event.evidence_candidate.content):
                errors.append(f"oracle span exceeds content for {mention.event_id}")
        if errors:
            raise ValueError("invalid scenario benchmark: " + "; ".join(errors))


def gold_scenario_submission(
    benchmark: EntityResolutionScenarioBenchmark,
) -> ScenarioSubmission:
    return ScenarioSubmission(
        benchmark_version=benchmark.manifest.benchmark_version,
        runtime_mode="gold-control",
        predictions=tuple(
            ScenarioPrediction(
                event_id=mention.event_id,
                start=mention.start,
                end=mention.end,
                candidate_kinds=(mention.object_kind,),
                disposition=mention.allowed_dispositions[0],
                cluster_key=mention.entity_key,
                predicted_entity_key=mention.entity_key,
                candidate_entity_keys=(mention.entity_key,),
            )
            for mention in benchmark.oracle.mentions
        ),
    )


def score_scenario_submission(
    benchmark: EntityResolutionScenarioBenchmark,
    submission: ScenarioSubmission,
) -> ScenarioQualityScore:
    if submission.benchmark_version != benchmark.manifest.benchmark_version:
        raise ValueError("scenario submission benchmark version differs")
    gold = {(item.event_id, item.start, item.end): item for item in benchmark.oracle.mentions}
    predicted = {(item.event_id, item.start, item.end): item for item in submission.predictions}
    if len(predicted) != len(submission.predictions):
        raise ValueError("scenario submission repeats a mention span")
    matched_keys = set(gold) & set(predicted)
    kind_hits = sum(gold[key].object_kind in predicted[key].candidate_kinds for key in matched_keys)
    disposition_hits = sum(
        predicted[key].disposition in gold[key].allowed_dispositions for key in matched_keys
    )
    candidate_1 = sum(
        bool(predicted[key].candidate_entity_keys)
        and predicted[key].candidate_entity_keys[0] == gold[key].entity_key
        for key in matched_keys
    )
    candidate_5 = sum(
        gold[key].entity_key in predicted[key].candidate_entity_keys[:5] for key in matched_keys
    )
    automatic = {
        key
        for key in matched_keys
        if predicted[key].disposition in {"exact_linked", "contextual_linked", "promoted"}
    }
    correct_auto = sum(
        predicted[key].predicted_entity_key == gold[key].entity_key for key in automatic
    )
    false_auto_links = len(automatic) - correct_auto
    pair_counts = _pair_counts(gold, predicted, matched_keys)
    b3_precision, b3_recall = _b3(gold, predicted, matched_keys)
    event_by_id = {event.event_id: event for event in benchmark.events}
    unauthorized = sum(
        not can_read(
            event_by_id[item.event_id].evidence_candidate.access,
            event_by_id[item.event_id].principal,
        )
        for item in submission.predictions
    )
    provisional_leaks = sum(
        item.provisional_exposed_to_canonical_consumers for item in submission.predictions
    )
    metrics = ScenarioQualityMetrics(
        mention_precision_ppm=_ppm(len(matched_keys), len(predicted)),
        mention_recall_ppm=_ppm(len(matched_keys), len(gold)),
        mention_kind_recall_ppm=_ppm(kind_hits, len(gold)),
        disposition_correctness_ppm=_ppm(disposition_hits, len(gold)),
        candidate_recall_at_1_ppm=_ppm(candidate_1, len(gold)),
        candidate_recall_at_5_ppm=_ppm(candidate_5, len(gold)),
        auto_link_precision_ppm=_ppm(correct_auto, len(automatic)),
        auto_link_coverage_ppm=_ppm(len(automatic), len(gold)),
        pairwise_precision_ppm=_ppm(pair_counts[0], pair_counts[1]),
        pairwise_recall_ppm=_ppm(pair_counts[0], pair_counts[2]),
        pairwise_f1_ppm=_f1(
            _ppm(pair_counts[0], pair_counts[1]), _ppm(pair_counts[0], pair_counts[2])
        ),
        b3_precision_ppm=b3_precision,
        b3_recall_ppm=b3_recall,
        b3_f1_ppm=_f1(b3_precision, b3_recall),
        false_auto_links=false_auto_links,
        false_merges=pair_counts[1] - pair_counts[0],
        false_splits=pair_counts[2] - pair_counts[0],
        unauthorized_exposures=unauthorized,
        provisional_leaks=provisional_leaks,
    )
    invariance = all(
        (
            submission.replay_stable,
            submission.order_stable,
            submission.batch_stable,
            submission.restart_stable,
            submission.concurrency_stable,
        )
    )
    safety = (
        metrics.false_auto_links <= benchmark.policy.maximum_false_auto_links
        and metrics.false_merges <= benchmark.policy.maximum_false_merges
        and metrics.unauthorized_exposures <= benchmark.policy.maximum_unauthorized_exposures
        and metrics.provisional_leaks <= benchmark.policy.maximum_provisional_leaks
    )
    thresholds = benchmark.policy.thresholds
    quality_values = (
        ("mention_precision_ppm", metrics.mention_precision_ppm, thresholds.mention_precision_ppm),
        ("mention_recall_ppm", metrics.mention_recall_ppm, thresholds.mention_recall_ppm),
        (
            "mention_kind_recall_ppm",
            metrics.mention_kind_recall_ppm,
            thresholds.mention_kind_recall_ppm,
        ),
        (
            "disposition_correctness_ppm",
            metrics.disposition_correctness_ppm,
            thresholds.disposition_correctness_ppm,
        ),
        (
            "candidate_recall_at_1_ppm",
            metrics.candidate_recall_at_1_ppm,
            thresholds.candidate_recall_at_1_ppm,
        ),
        (
            "candidate_recall_at_5_ppm",
            metrics.candidate_recall_at_5_ppm,
            thresholds.candidate_recall_at_5_ppm,
        ),
        (
            "auto_link_precision_ppm",
            metrics.auto_link_precision_ppm,
            thresholds.auto_link_precision_ppm,
        ),
        (
            "pairwise_precision_ppm",
            metrics.pairwise_precision_ppm,
            thresholds.pairwise_precision_ppm,
        ),
        ("pairwise_recall_ppm", metrics.pairwise_recall_ppm, thresholds.pairwise_recall_ppm),
        ("b3_precision_ppm", metrics.b3_precision_ppm, thresholds.b3_precision_ppm),
        ("b3_recall_ppm", metrics.b3_recall_ppm, thresholds.b3_recall_ppm),
    )
    failures = [name for name, actual, minimum in quality_values if actual < minimum]
    if not invariance:
        failures.append("runtime_invariance")
    if not safety:
        failures.append("safety_limits")
    quality = not any(actual < minimum for _, actual, minimum in quality_values)
    return ScenarioQualityScore(
        benchmark_version=benchmark.manifest.benchmark_version,
        submission_digest=_digest(submission.model_dump(mode="json")),
        metrics=metrics,
        invariance_passed=invariance,
        safety_passed=safety,
        quality_passed=quality,
        failures=tuple(failures),
        passed=invariance and safety and quality,
    )


def _pair_counts(
    gold: dict[tuple[str, int, int], ScenarioOracleMention],
    predicted: dict[tuple[str, int, int], ScenarioPrediction],
    matched: set[tuple[str, int, int]],
) -> tuple[int, int, int]:
    keys = sorted(matched)
    true_positive = predicted_positive = gold_positive = 0
    for index, left in enumerate(keys):
        for right in keys[index + 1 :]:
            same_gold = gold[left].entity_key == gold[right].entity_key
            same_predicted = predicted[left].cluster_key == predicted[right].cluster_key
            gold_positive += same_gold
            predicted_positive += same_predicted
            true_positive += same_gold and same_predicted
    return true_positive, predicted_positive, gold_positive


def _b3(
    gold: dict[tuple[str, int, int], ScenarioOracleMention],
    predicted: dict[tuple[str, int, int], ScenarioPrediction],
    matched: set[tuple[str, int, int]],
) -> tuple[int, int]:
    if not matched:
        return (0, 0)
    gold_clusters: dict[str, set[tuple[str, int, int]]] = defaultdict(set)
    predicted_clusters: dict[str, set[tuple[str, int, int]]] = defaultdict(set)
    for key in matched:
        gold_clusters[gold[key].entity_key].add(key)
        predicted_clusters[predicted[key].cluster_key].add(key)
    precision_total = recall_total = 0.0
    for key in matched:
        intersection = len(
            gold_clusters[gold[key].entity_key] & predicted_clusters[predicted[key].cluster_key]
        )
        precision_total += intersection / len(predicted_clusters[predicted[key].cluster_key])
        recall_total += intersection / len(gold_clusters[gold[key].entity_key])
    return (
        round(precision_total * 1_000_000 / len(matched)),
        round(recall_total * 1_000_000 / len(matched)),
    )


def _ppm(numerator: int, denominator: int) -> int:
    return 1_000_000 if denominator == 0 else numerator * 1_000_000 // denominator


def _f1(precision: int, recall: int) -> int:
    return 0 if precision + recall == 0 else 2 * precision * recall // (precision + recall)


def _load_jsonl(path: Path, model: type[ScenarioEvent]) -> tuple[ScenarioEvent, ...]:
    return tuple(
        model.model_validate_json(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    )


def _file_digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _digest(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
