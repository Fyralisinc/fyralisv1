"""Shared scenario builders; contains no test cases."""

import gzip
from datetime import datetime
from pathlib import Path

from fyralis.evidence import EvidenceKind
from fyralis.foundation import Contract, SourceInstanceId
from fyralis_evaluation.corpus import CorpusPartition, SemanticSlot
from fyralis_evaluation.long_horizon import (
    LongHorizonCheckpoint,
    LongHorizonFact,
    LongHorizonMaterializedCorpus,
    LongHorizonOracleEvent,
    LongHorizonQuestion,
    LongHorizonSignal,
    LongHorizonSignalRole,
    OracleOperation,
)
from fyralis_evaluation.scenarios import ExpectedEffect

ROOT = (
    (Path(__file__).resolve().parents[2] / "tests/evaluation/test_corpus_executor.py")
    .resolve()
    .parents[2]
)


CORPUS_DIR = ROOT / "artifacts" / "evaluation" / "phase9-long-horizon-v3"


def _corpus() -> LongHorizonMaterializedCorpus:
    return LongHorizonMaterializedCorpus.model_validate_json(
        (CORPUS_DIR / "manifest.json").read_text(encoding="utf-8")
    )


def _tiny_signal(
    ordinal: int,
    signal_id: str,
    revision: str,
    instant: datetime,
    content: str,
    *,
    predecessor: str | None = None,
    supersedes: str | None = None,
    entity_ids: tuple[str, ...] | None = None,
) -> LongHorizonSignal:
    return LongHorizonSignal(
        partition=CorpusPartition.OPEN,
        company_id="tiny-open",
        ordinal=ordinal,
        signal_id=signal_id,
        occurred_at=instant,
        arrived_at=instant,
        source_key="wiki",
        source_instance_id=SourceInstanceId("tiny-open-wiki"),
        source_item_key="atlas-launch",
        source_locator=f"https://confluence.example/atlas/{revision}",
        revision_key=revision,
        predecessor_revision_key=predecessor,
        evidence_kind=EvidenceKind.DOCUMENT,
        author_id="person-author",
        role=(
            LongHorizonSignalRole.REVISION
            if predecessor is not None
            else LongHorizonSignalRole.STORY_PRIMARY
        ),
        content=content,
        entity_ids=("person-author", "project-001") if entity_ids is None else entity_ids,
        narrative_arc_id="atlas-launch",
        supersedes_signal_id=supersedes,
    )


def _tiny_oracle(
    signal: LongHorizonSignal,
    fact: LongHorizonFact,
    operation: OracleOperation,
    *,
    predecessor: str | None = None,
) -> LongHorizonOracleEvent:
    return LongHorizonOracleEvent(
        signal_id=signal.signal_id,
        signal_ordinal=signal.ordinal,
        narrative_arc_id="atlas-launch",
        expected_effects=frozenset(
            {
                ExpectedEffect.REMEMBER
                if operation == OracleOperation.REMEMBER
                else ExpectedEffect.REPLACE
            }
        ),
        operation=operation,
        fact=fact,
        predecessor_meaning=predecessor,
        slots=(SemanticSlot(label="launch date", required_fragments=(fact.meaning,)),),
    )


def _tiny_checkpoint(
    checkpoint_id: str,
    signal: LongHorizonSignal,
    fact: LongHorizonFact,
    required: str,
    forbidden: tuple[str, ...],
) -> LongHorizonCheckpoint:
    question = LongHorizonQuestion(
        question_id=f"question-{signal.revision_key}",
        after_ordinal=signal.ordinal,
        as_of=signal.arrived_at,
        question="What is the current launch date for project-001?",
        required_fact_keys=(fact.fact_key,),
        required_fragments=(required,),
        forbidden_fragments=forbidden,
    )
    return LongHorizonCheckpoint(
        checkpoint_id=checkpoint_id,
        after_ordinal=signal.ordinal,
        as_of=signal.arrived_at,
        current_facts=(fact,),
        current_fact_digest="d" * 64,
        public_fact_count=1,
        compartment_fact_counts={},
        questions=(question,),
    )


def _write_models(path: Path, records: tuple[Contract, ...]) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(path, "wt", encoding="utf-8") as stream:
        for record in records:
            stream.write(record.model_dump_json() + "\n")
    return str(path.relative_to(path.parents[1]))
