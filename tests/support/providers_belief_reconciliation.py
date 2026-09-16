"""Shared scenario builders; contains no test cases."""

from datetime import UTC, datetime

from fyralis.foundation import HandleKind, RunHandle
from fyralis.semantic_loop.belief_reconciliation import (
    BeliefReconciliationRequest,
    ReconciliationBeliefContext,
    ReconciliationEvidence,
    ReconciliationIssuedObject,
    ReconciliationObjectContext,
    ReconciliationSignalType,
    ReconciliationSource,
)
from fyralis.semantic_loop.object_states import (
    ObjectLocalStateEntryHandle,
    ObjectLocalStateLifecycle,
)

NOW = datetime(2026, 9, 2, tzinfo=UTC)


SOURCE = RunHandle(kind=HandleKind.SOURCE_INSTANCE, token="jira")


ATLAS = RunHandle(kind=HandleKind.OBJECT, token="atlas")


ALICE = RunHandle(kind=HandleKind.OBJECT, token="alice")


EVIDENCE = RunHandle(kind=HandleKind.EVIDENCE, token="e2")


BELIEF = ObjectLocalStateEntryHandle(token="belief-1")


SIGNAL_TYPE = "issue_tracker.issue.fields.description"


def _request() -> BeliefReconciliationRequest:
    return BeliefReconciliationRequest(
        signal_type_catalog_version="test-v1",
        signal_types=(
            ReconciliationSignalType(
                signal_type=SIGNAL_TYPE,
                description="A Jira issue description; not an unseen structured status field.",
            ),
        ),
        sources=(
            ReconciliationSource(
                handle=SOURCE,
                source_type="issue_tracker",
                semantic_role="Project workflow records.",
                authority_notes="Authoritative for status.",
                freshness_notes="Source time is event time.",
            ),
        ),
        evidence=(
            ReconciliationEvidence(
                handle=EVIDENCE,
                content="Alice moves Atlas from queued to blocked.",
                source_handle=SOURCE,
                signal_type=SIGNAL_TYPE,
                recorded_at=NOW,
                source_updated_at=NOW,
                source_item_key="ATLAS-1",
                revision_key="2",
                predecessor_revision_key="1",
                bound_object_handles=(ATLAS, ALICE),
            ),
        ),
        trigger_evidence_handles=(EVIDENCE,),
        object_catalog=(
            ReconciliationIssuedObject(
                object=ATLAS,
                kind="project",
                canonical_name="Atlas",
            ),
            ReconciliationIssuedObject(
                object=ALICE,
                kind="person",
                canonical_name="Alice",
            ),
        ),
        objects=(
            ReconciliationObjectContext(
                object=ATLAS,
                kind="project",
                canonical_name="Atlas",
                write_scope="direct",
                beliefs=(
                    ReconciliationBeliefContext(
                        belief=BELIEF,
                        topic="execution status",
                        lifecycle=ObjectLocalStateLifecycle.CONTINUOUS,
                        statement="Atlas is currently queued.",
                        basis_evidence_handles=(EVIDENCE,),
                        support_evidence_count=16,
                    ),
                ),
            ),
        ),
        company_timeline_cutoff=NOW,
    )


def _unaffected_belief() -> dict[str, object]:
    return {
        "belief": "belief-1",
        "decision": "unaffected",
        "stable_question": None,
        "current_answer": None,
        "retains_existing_meaning": False,
        "admission_path": None,
        "consequence": None,
        "basis_evidence_handles": [],
    }


def _unaffected_object() -> dict[str, object]:
    return {
        "object": "atlas",
        "beliefs": [_unaffected_belief()],
        "remove": [],
    }
