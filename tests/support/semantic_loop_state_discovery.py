"""Shared scenario builders; contains no test cases."""

import hashlib
from datetime import datetime

from fyralis.foundation import RunId
from fyralis.retrieval import BootstrapMode, BootstrapRequest, PostgresRetrieval
from fyralis.semantic_loop import PostgresObjectLocalStateStore, PostgresRunJournal
from fyralis.semantic_loop.object_states import (
    ObjectLocalStateCloseDisposition,
    ObjectLocalStateFormationContext,
    make_object_local_state_entry_effect,
    make_object_local_state_entry_mutation,
)
from tests.retrieval.conftest import bind_objects, commit_evidence, principal
from tests.support.semantic_loop_object_states import _start_run


class MeaningVectors:
    dimensions = 512
    model_id = "meaning-test"
    model_digest = hashlib.sha256(b"meaning-test").hexdigest()

    def __init__(self):
        self.calls = []

    def embed(self, texts):
        self.calls.append(texts)
        return tuple(self.vector(text) for text in texts)

    def vector(self, text):
        # Paraphrases deliberately have no shared lexical terms.
        key = 0 if ("receiving reviewer" in text or "handoff bottleneck" in text) else 1
        return tuple(1.0 if i == key else 0.0 for i in range(512))


def seed(
    connect,
    evidence_ledger,
    registry,
    tenant,
    owner,
    text,
    *,
    viewer=None,
    participants=(),
    version=1,
    close=False,
    entry_id=None,
    statement=None,
    source_created_at: datetime | None = None,
    source_locator: str | None = None,
):
    viewer = viewer or principal(tenant)
    entry_id = entry_id or f"{owner.object_id}-role"
    evidence = commit_evidence(
        evidence_ledger,
        tenant,
        source=entry_id,
        item=str(version),
        content="SOURCE ONLY: "
        + ", ".join(x.canonical_name for x in (owner, *participants))
        + ": "
        + text,
        compartments=viewer.compartments,
        source_created_at=source_created_at,
        locator=source_locator,
    )
    bind_objects(registry, evidence, (owner, *participants), viewer)
    retrieval = PostgresRetrieval(connect)
    journal = PostgresRunJournal(connect)
    store = PostgresObjectLocalStateStore(connect)
    run_id = f"seed-{entry_id}-{version}"
    context = _start_run(retrieval, journal, tenant, viewer, evidence, run_id)
    target = store.load(tenant, viewer, context.snapshot, (owner.object_id,)).targets[0]
    current = target.current
    previous = None if current is None else current.active_entries[0]
    mutation = make_object_local_state_entry_mutation(
        operation_ordinal=1,
        operation="close" if close else "add" if previous is None else "revise",
        dimension="delivery responsibility",
        entry_id=entry_id,
        entry_version=version,
        entry_version_id=f"{entry_id}-v{version}",
        statement=None if close else text if statement is None else statement,
        basis_evidence_ids=(evidence.evidence_id,),
        grounded_object_ids=tuple(sorted((owner.object_id, *(p.object_id for p in participants)))),
        predecessor_version_id=None if previous is None else previous.entry_version_id,
        close_disposition=ObjectLocalStateCloseDisposition.RESOLVED if close else None,
        close_reason="Assignment ended" if close else None,
    )
    store.apply_effects(
        tenant,
        RunId(run_id),
        viewer,
        (
            make_object_local_state_entry_effect(
                effect_ordinal=1,
                object_id=owner.object_id,
                expected_object_version=target.object_version,
                expected_state_version=0 if current is None else current.state_version,
                expected_prior_effect_digest=None if current is None else current.effect_digest,
                supporting_evidence_ids=(evidence.evidence_id,),
                grounded_object_ids=mutation.grounded_object_ids,
                entry_mutations=(mutation,),
                active_entry_version_ids=() if close else (mutation.entry_version_id,),
                access_scope_digest=context.snapshot.access_scope_digest,
                formation_context=ObjectLocalStateFormationContext(
                    turn_request_digest="9" * 64,
                    model_evidence_ids=(evidence.evidence_id,),
                    trigger_evidence_ids=(evidence.evidence_id,),
                ),
            ),
        ),
    )
    return evidence


def answer_snapshot(connect, tenant, viewer, question="handoff bottleneck"):
    return (
        PostgresRetrieval(connect)
        .bootstrap(
            tenant,
            viewer,
            BootstrapRequest(
                mode=BootstrapMode.ANSWER,
                scope_id=RunId("state-query"),
                question=question,
            ),
        )
        .snapshot
    )
