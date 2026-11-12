"Native interaction projection checks; semantic issuance is covered by the full loop."

from concurrent.futures import ThreadPoolExecutor

import pytest

from fyralis.app.capability_inquiries import CapabilityIssuedQuestion
from fyralis.app.human_requests import HumanInteraction, HumanRequestStore
from fyralis.foundation import FrozenClock, ObjectId, RunId
from fyralis.retrieval import PostgresRetrieval
from fyralis.semantic_loop import (
    CapabilityHumanQuestion,
    LearningObservation,
    ScientificLearningFrontierRequest,
    ScientificLearningSeedRequest,
)
from tests.retrieval.conftest import principal


def test_suppressed_delivery_can_be_reconsidered_without_repeating_actual_contact(
    connection_factory, tenant, instant
):
    viewer = principal(tenant)
    clock = FrozenClock(instant)
    store = HumanRequestStore(connection_factory, clock)
    snapshot = PostgresRetrieval(connection_factory, clock=clock).freeze_snapshot(
        tenant, viewer, RunId("interaction-projection")
    )
    frontier = ScientificLearningFrontierRequest(
        tenant_id=tenant,
        principal=viewer,
        learning_run_id=RunId("interaction-projection"),
        learning_scope="company",
    )
    seed = ScientificLearningSeedRequest(
        tenant_id=tenant,
        principal=viewer,
        learning_scope="company",
        snapshot=snapshot,
    )

    def issue(identifier, text, *, justified=True):
        store.issue(
            frontier,
            seed,
            CapabilityIssuedQuestion(
                question_id=identifier,
                investigation_id="one-inquiry",
                question=text,
                resolution_need="Understand the release constraint",
                human_question=CapabilityHumanQuestion(
                    question=text,
                    condition="Understand the release constraint",
                    recipient_object_id=ObjectId("maya"),
                    routing_reason="Named participant",
                    value={
                        "expected_understanding": "Clarify the unrecorded release requirement.",
                        "why_it_matters": "Explain completion versus release readiness.",
                        "why_ask_now": "The participant can clarify missing release context.",
                    }
                    if justified
                    else None,
                    routing_observations=(
                        LearningObservation(
                            entry_version_id="participation", quote="Maya participated"
                        ),
                    ),
                ),
            ),
        )

    def decline(identifier):
        command = HumanInteraction(command_id=identifier, expected_revision=1, action="decline")
        saved = store.interact(viewer, identifier, command)
        assert store.interact(viewer, identifier, command) == saved

    issue("first", "What remained before release?")
    # Historical delivery replay stays readable/idempotent; no new unjustified delivery.
    issue("first", "What remained before release?", justified=False)
    with pytest.raises(ValueError, match="Justify this interruption"):
        issue("unjustified", "Where exactly is the known record?", justified=False)
    with pytest.raises(PermissionError):
        store.metadata(tenant, "unjustified")
    issue("suppressed", "Where is that requirement recorded?")
    assert store.metadata(tenant, "suppressed")["state"] == "superseded"
    decline("first")
    issue("reconsidered", "Where is that requirement recorded?")
    assert store.metadata(tenant, "reconsidered")["state"] == "open"
    decline("reconsidered")
    with ThreadPoolExecutor(max_workers=2) as threads:
        list(threads.map(lambda identifier: issue(identifier, "Who confirmed it?"), ("a", "b")))
    assert sorted(store.metadata(tenant, i)["state"] for i in ("a", "b")) == ["open", "superseded"]
    # An actual decline suppresses verbatim repetition; blocked delivery is not a decline.
    issue("declined-repeat", "What remained before release?")
    assert store.metadata(tenant, "declined-repeat")["state"] == "superseded"
