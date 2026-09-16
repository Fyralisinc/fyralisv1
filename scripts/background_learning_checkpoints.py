"""Evaluation-only wait boundary using the same five-batch worker as the runtime.

Production ingestion calls execute_runtime directly and runs Learning in a separate process.
These scenario runners explicitly wait after their requested ingestion segment so their QA can
inspect any due Learning result. A segment with fewer than five new batches invokes no model.
"""

from typing import Any

from fyralis_evaluation.companyyear import (
    CompanyYearCorpusExecutor,
    CorpusExecutionState,
    _worker_principal_from_state,
)
from fyralis_evaluation.companyyear_bundle import CorpusExecutionJournal


def execute_checkpoint(
    executor: CompanyYearCorpusExecutor, *args: Any, **kwargs: Any
) -> CorpusExecutionState:
    state = executor.execute_runtime(*args, **kwargs)
    worker = executor.application.learning_worker
    if worker is None:
        return state
    result = worker.run_once(_worker_principal_from_state(state))
    journal_path = kwargs.get("journal_path")
    if journal_path is not None and result["status"] in {"completed", "failed"}:
        journal = CorpusExecutionJournal(journal_path, state.execution_id)
        journal.append(
            "automatic_learning_snapshot",
            "completed",
            event_id=result["job_id"] + ":snapshot",
            corpus_time=state.updated_at,
            ordinal=state.next_ordinal - 1,
            details={"snapshot": result["snapshot"]},
        )
        journal.append(
            "automatic_learning_checkpoint",
            result["status"],
            event_id=result["job_id"],
            corpus_time=state.updated_at,
            ordinal=state.next_ordinal - 1,
            details=result,
        )
    return state
