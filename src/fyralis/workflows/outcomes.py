"""One terminal-status mapping for singleton and batch assimilation."""

from fyralis.semantic_loop import RunMode, SemanticDisposition, SemanticRunOutcome
from fyralis.workflows.errors import AssimilationJobConflict
from fyralis.workflows.types import AssimilationStatus


def status_for_outcome(outcome: SemanticRunOutcome) -> AssimilationStatus:
    if outcome.mode != RunMode.ASSIMILATE:
        raise AssimilationJobConflict("assimilation cannot record another Semantic mode")
    if outcome.disposition == SemanticDisposition.FAILED_RETRYABLE:
        return AssimilationStatus.RETRYABLE
    if outcome.disposition in {
        SemanticDisposition.COMPLETED_WITH_WRITES,
        SemanticDisposition.COMPLETED_WITH_INVESTIGATIONS,
        SemanticDisposition.COMPLETED_NO_CHANGE,
        SemanticDisposition.ABSTAINED_NO_WRITE,
    }:
        return AssimilationStatus.COMPLETE
    if outcome.disposition in {
        SemanticDisposition.UNRESOLVED_NO_WRITE,
        SemanticDisposition.FAILED_TERMINAL,
    }:
        return AssimilationStatus.FAILED
    raise AssimilationJobConflict("assimilation received an impossible Semantic disposition")
