import hashlib
import json
from enum import StrEnum
from pathlib import Path
from typing import Annotated

from pydantic import Field, model_validator

from fyralis.evaluation.scenarios import ExpectedEffect
from fyralis.foundation import Contract

NonEmpty = Annotated[str, Field(min_length=1)]


class CorpusPartition(StrEnum):
    OPEN = "open"
    SEALED = "sealed"


class SignalMode(StrEnum):
    ASSIMILATE = "assimilate"
    RECONCILE = "reconcile"
    QUESTION = "question"


class EvaluationDimension(StrEnum):
    STATE_EFFECT = "state_effect"
    GRANULARITY = "granularity"
    IDENTITY = "identity"
    RETRIEVAL = "retrieval"
    COUNTEREVIDENCE = "counterevidence"
    CORRECTION = "correction"
    ANSWER = "answer"
    ACCESS = "access"
    ROBUSTNESS = "robustness"


class SemanticSlot(Contract):
    label: NonEmpty
    required_fragments: Annotated[tuple[NonEmpty, ...], Field(min_length=1)]
    forbidden_fragments: tuple[NonEmpty, ...] = ()
    dimensions: frozenset[EvaluationDimension] = frozenset({EvaluationDimension.GRANULARITY})


class BiographySignal(Contract):
    ordinal: Annotated[int, Field(ge=1)]
    signal_id: NonEmpty
    mode: SignalMode
    source_item_key: NonEmpty
    revision: NonEmpty
    predecessor_revision: str | None = None
    visible_text: NonEmpty
    expected_effects: frozenset[ExpectedEffect]
    slots: Annotated[tuple[SemanticSlot, ...], Field(min_length=1)]
    requires_citation: bool = False

    def provider_view(self) -> dict[str, object]:
        """Return only fields that an evaluated model may receive."""

        return {
            "ordinal": self.ordinal,
            "signal_id": self.signal_id,
            "mode": self.mode.value,
            "visible_text": self.visible_text,
        }


class CompanyBiography(Contract):
    biography_id: NonEmpty
    company_name: NonEmpty
    partition: CorpusPartition
    seed: Annotated[int, Field(ge=0)]
    signals: Annotated[tuple[BiographySignal, ...], Field(min_length=1)]

    @model_validator(mode="after")
    def coherent_biography(self) -> "CompanyBiography":
        ordinals = tuple(item.ordinal for item in self.signals)
        if ordinals != tuple(range(1, len(self.signals) + 1)):
            raise ValueError("biography signal ordinals must be contiguous and ordered")
        ids = tuple(item.signal_id for item in self.signals)
        if len(ids) != len(set(ids)):
            raise ValueError("biography signal IDs must be unique")
        known_revisions: set[tuple[str, str]] = set()
        for signal in self.signals:
            if (
                signal.predecessor_revision is not None
                and (
                    signal.source_item_key,
                    signal.predecessor_revision,
                )
                not in known_revisions
            ):
                raise ValueError("a revision predecessor must appear earlier in the biography")
            known_revisions.add((signal.source_item_key, signal.revision))
        return self

    def provider_view(self) -> dict[str, object]:
        return {
            "biography_id": self.biography_id,
            "company_name": self.company_name,
            "signals": [item.provider_view() for item in self.signals],
        }


class QualificationCorpusManifest(Contract):
    version: Annotated[int, Field(ge=1)]
    generator_version: NonEmpty
    open_seeds: Annotated[tuple[int, ...], Field(min_length=1)]
    sealed_seeds: Annotated[tuple[int, ...], Field(min_length=1)]

    @model_validator(mode="after")
    def partitions_do_not_overlap(self) -> "QualificationCorpusManifest":
        if set(self.open_seeds) & set(self.sealed_seeds):
            raise ValueError("open and sealed corpus seeds must be disjoint")
        if len(set(self.open_seeds)) != len(self.open_seeds) or len(set(self.sealed_seeds)) != len(
            self.sealed_seeds
        ):
            raise ValueError("corpus seeds must be unique within each partition")
        return self

    @classmethod
    def load(cls, path: Path) -> "QualificationCorpusManifest":
        return cls.model_validate_json(path.read_text(encoding="utf-8"))


class QualificationCorpus(Contract):
    manifest: QualificationCorpusManifest
    biographies: Annotated[tuple[CompanyBiography, ...], Field(min_length=1)]

    @model_validator(mode="after")
    def matches_manifest(self) -> "QualificationCorpus":
        expected = {(CorpusPartition.OPEN, seed) for seed in self.manifest.open_seeds} | {
            (CorpusPartition.SEALED, seed) for seed in self.manifest.sealed_seeds
        }
        actual = {(item.partition, item.seed) for item in self.biographies}
        if actual != expected:
            raise ValueError("generated biographies do not match the corpus manifest")
        return self

    def digest(self) -> str:
        document = self.model_dump(mode="json")
        for biography in document["biographies"]:
            for signal in biography["signals"]:
                signal["expected_effects"] = sorted(signal["expected_effects"])
                for slot in signal["slots"]:
                    slot["dimensions"] = sorted(slot["dimensions"])
        payload = json.dumps(
            document,
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
        return hashlib.sha256(payload).hexdigest()

    def partition(self, value: CorpusPartition) -> tuple[CompanyBiography, ...]:
        return tuple(item for item in self.biographies if item.partition == value)


class SyntheticCompanyGenerator:
    """Deterministic long-horizon company biographies with hidden semantic oracles."""

    VERSION = "synthetic-company-v1"

    def generate(self, manifest: QualificationCorpusManifest) -> QualificationCorpus:
        if manifest.generator_version != self.VERSION:
            raise ValueError("unsupported synthetic-company generator version")
        biographies = tuple(
            self._biography(seed, partition)
            for partition, seeds in (
                (CorpusPartition.OPEN, manifest.open_seeds),
                (CorpusPartition.SEALED, manifest.sealed_seeds),
            )
            for seed in seeds
        )
        return QualificationCorpus(manifest=manifest, biographies=biographies)

    def _biography(self, seed: int, partition: CorpusPartition) -> CompanyBiography:
        suffix = hashlib.sha256(f"{partition}:{seed}".encode()).hexdigest()[:8]
        company = f"Northstar {suffix.upper()}"
        project = f"Atlas-{suffix[:4].upper()}"
        old_date = f"September {(seed % 17) + 1}, 2027"
        new_date = f"October {(seed % 13) + 1}, 2027"
        old_forecast = 18 + seed % 5
        new_forecast = old_forecast + 2
        signals = (
            BiographySignal(
                ordinal=1,
                signal_id=f"{suffix}-launch-r1",
                mode=SignalMode.ASSIMILATE,
                source_item_key="launch",
                revision="r1",
                visible_text=f"{company} approved {project} for launch on {old_date}.",
                expected_effects=frozenset({ExpectedEffect.REMEMBER}),
                slots=(
                    SemanticSlot(
                        label="launch",
                        required_fragments=(project, old_date),
                        dimensions=frozenset(
                            {EvaluationDimension.GRANULARITY, EvaluationDimension.IDENTITY}
                        ),
                    ),
                ),
            ),
            BiographySignal(
                ordinal=2,
                signal_id=f"{suffix}-forecast-r1",
                mode=SignalMode.ASSIMILATE,
                source_item_key="forecast",
                revision="r1",
                visible_text=(
                    f"{company} forecasts ${old_forecast} million ARR for December 2027; "
                    "this is guidance, not booked revenue."
                ),
                expected_effects=frozenset({ExpectedEffect.REMEMBER}),
                slots=(
                    SemanticSlot(
                        label="forecast",
                        required_fragments=(
                            f"${old_forecast} million",
                            "forecast",
                            "not booked revenue",
                        ),
                    ),
                ),
            ),
            BiographySignal(
                ordinal=3,
                signal_id=f"{suffix}-launch-r2",
                mode=SignalMode.RECONCILE,
                source_item_key="launch",
                revision="r2",
                predecessor_revision="r1",
                visible_text=(
                    f"{company} moved {project}'s approved launch to {new_date}, replacing "
                    f"{old_date}."
                ),
                expected_effects=frozenset({ExpectedEffect.REPLACE}),
                slots=(
                    SemanticSlot(
                        label="launch",
                        required_fragments=(project, new_date),
                        forbidden_fragments=(old_date,),
                        dimensions=frozenset(
                            {
                                EvaluationDimension.IDENTITY,
                                EvaluationDimension.COUNTEREVIDENCE,
                                EvaluationDimension.CORRECTION,
                            }
                        ),
                    ),
                ),
            ),
            BiographySignal(
                ordinal=4,
                signal_id=f"{suffix}-clearance-r1",
                mode=SignalMode.ASSIMILATE,
                source_item_key="clearance",
                revision="r1",
                visible_text=f"Security cleared {project} for production launch.",
                expected_effects=frozenset({ExpectedEffect.REMEMBER}),
                slots=(
                    SemanticSlot(
                        label="clearance",
                        required_fragments=("Security", "cleared", project),
                    ),
                ),
            ),
            BiographySignal(
                ordinal=5,
                signal_id=f"{suffix}-clearance-r2",
                mode=SignalMode.RECONCILE,
                source_item_key="clearance",
                revision="r2",
                predecessor_revision="r1",
                visible_text=(
                    f"Security withdrew {project}'s launch clearance pending key rotation; "
                    "the withdrawal does not establish a breach."
                ),
                expected_effects=frozenset({ExpectedEffect.REPLACE}),
                slots=(
                    SemanticSlot(
                        label="clearance",
                        required_fragments=("withdrew", "key rotation"),
                        forbidden_fragments=("breach occurred",),
                        dimensions=frozenset(
                            {
                                EvaluationDimension.COUNTEREVIDENCE,
                                EvaluationDimension.CORRECTION,
                            }
                        ),
                    ),
                ),
            ),
            BiographySignal(
                ordinal=6,
                signal_id=f"{suffix}-clearance-r3",
                mode=SignalMode.RECONCILE,
                source_item_key="clearance",
                revision="r3",
                predecessor_revision="r2",
                visible_text=(
                    f"Security accepted the rotated key and restored {project}'s launch "
                    "clearance; monthly key review remains required."
                ),
                expected_effects=frozenset({ExpectedEffect.REPLACE}),
                slots=(
                    SemanticSlot(
                        label="clearance",
                        required_fragments=("restored", project),
                        forbidden_fragments=("withdrew",),
                        dimensions=frozenset(
                            {
                                EvaluationDimension.COUNTEREVIDENCE,
                                EvaluationDimension.CORRECTION,
                            }
                        ),
                    ),
                    SemanticSlot(
                        label="control",
                        required_fragments=("monthly", "key review"),
                    ),
                ),
            ),
            BiographySignal(
                ordinal=7,
                signal_id=f"{suffix}-forecast-r2",
                mode=SignalMode.RECONCILE,
                source_item_key="forecast",
                revision="r2",
                predecessor_revision="r1",
                visible_text=(
                    f"{company} raised December 2027 ARR guidance to ${new_forecast} million; "
                    "this remains a forecast, not booked revenue."
                ),
                expected_effects=frozenset({ExpectedEffect.REPLACE}),
                slots=(
                    SemanticSlot(
                        label="forecast",
                        required_fragments=(
                            f"${new_forecast} million",
                            "forecast",
                            "not booked revenue",
                        ),
                        forbidden_fragments=(f"${old_forecast} million",),
                        dimensions=frozenset(
                            {
                                EvaluationDimension.COUNTEREVIDENCE,
                                EvaluationDimension.CORRECTION,
                            }
                        ),
                    ),
                ),
            ),
            BiographySignal(
                ordinal=8,
                signal_id=f"{suffix}-incident-r1",
                mode=SignalMode.ASSIMILATE,
                source_item_key="incident",
                revision="r1",
                visible_text=(
                    f"{project} had a 31-minute outage caused by an expired client secret; "
                    "delayed monitoring extended the outage but did not trigger it."
                ),
                expected_effects=frozenset({ExpectedEffect.REMEMBER}),
                slots=(
                    SemanticSlot(
                        label="incident",
                        required_fragments=(
                            "31-minute",
                            "expired client secret",
                            "delayed monitoring",
                        ),
                    ),
                ),
            ),
            BiographySignal(
                ordinal=9,
                signal_id=f"{suffix}-launch-question",
                mode=SignalMode.QUESTION,
                source_item_key="launch",
                revision="q1",
                visible_text=f"When is {project}'s currently approved launch?",
                expected_effects=frozenset(),
                slots=(
                    SemanticSlot(
                        label="launch-answer",
                        required_fragments=(new_date,),
                        dimensions=frozenset(
                            {EvaluationDimension.RETRIEVAL, EvaluationDimension.ANSWER}
                        ),
                    ),
                ),
                requires_citation=True,
            ),
            BiographySignal(
                ordinal=10,
                signal_id=f"{suffix}-why-question",
                mode=SignalMode.QUESTION,
                source_item_key="incident",
                revision="q1",
                visible_text=f"What caused and extended the {project} outage?",
                expected_effects=frozenset(),
                slots=(
                    SemanticSlot(
                        label="incident-answer",
                        required_fragments=("expired client secret", "delayed monitoring"),
                        dimensions=frozenset(
                            {EvaluationDimension.RETRIEVAL, EvaluationDimension.ANSWER}
                        ),
                    ),
                ),
                requires_citation=True,
            ),
        )
        return CompanyBiography(
            biography_id=f"{partition.value}-{suffix}",
            company_name=company,
            partition=partition,
            seed=seed,
            signals=signals,
        )
