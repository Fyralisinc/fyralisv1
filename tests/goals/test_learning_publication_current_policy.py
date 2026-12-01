"""Approval remains subject to current capacity and inquiry admission at commit."""

import json
from unittest.mock import patch

import pytest
from jsonschema import Draft202012Validator, ValidationError
from psycopg.errors import CheckViolation

from fyralis.foundation import EvidenceId, RunId
from fyralis.providers.learning_wire import decode_learning_effect, learning_effect_schema
from fyralis.semantic_loop import PostgresRunJournal
from fyralis.semantic_loop.investigations import (
    InvestigationDecisionEffect,
    InvestigationDisposition,
)
from tests.goals.test_learning_publication_review import (
    PublicationReviewModel,
    current_writer_race,
    reviewed_output,
    sealed_research,
)
from tests.goals.test_learning_publication_review import maintained as maintained
from tests.goals.test_learning_publication_review import pending_shared as pending_shared
from tests.goals.test_learning_publication_review import (
    postgres_database_url as postgres_database_url,
)
from tests.semantic_loop.test_investigations import _run
from tests.support.providers_learning_material import request_with_entries


def test_current_research_cannot_submit_publication_review_metadata():
    metadata = {
        "decision": "review_inquiry_publication",
        "novelty_reason": None,
        "reuse_investigation_id": None,
    }
    for required in (False, True):
        # A valid post-ack decision is not an advertised ordinary research effect.
        # Current and legacy research keep their own independent-review requirement.
        with pytest.raises(ValidationError):
            Draft202012Validator(
                learning_effect_schema(capability_review_required=required)
            ).validate(metadata)
    output, issues = decode_learning_effect(
        {"result": metadata},
        request_with_entries(),
    )
    assert output is None and issues[0]["path"] == "/result/decision"


def close_controlled_fixture(app, loop, request, identifier, *, apply=None):
    with app.connect() as connection:
        evidence_id = connection.execute(
            "SELECT evidence_id FROM semantic_runs.investigation_seed_evidence "
            "WHERE tenant_id=%s AND investigation_id=%s ORDER BY evidence_id LIMIT 1",
            (str(request.tenant_id), identifier),
        ).fetchone()[0]
    evidence = app.evidence.get(request.tenant_id, EvidenceId(evidence_id), request.principal)
    assert evidence is not None
    run_id = RunId("controlled-publication-close-" + identifier)
    context = _run(
        app.retrieval,
        PostgresRunJournal(app.connect),
        request.tenant_id,
        request.principal,
        evidence,
        str(run_id),
    )
    (apply or loop._investigations.apply_effects)(
        request.tenant_id,
        run_id,
        (),
        (
            InvestigationDecisionEffect(
                effect_ordinal=1,
                investigation_id=identifier,
                disposition=InvestigationDisposition.RESOLVED,
                reason="Controlled test closes this fixture to exercise current admission.",
                evidence_ids=(evidence.evidence_id,),
                matched_evidence_sequence=evidence.evidence_sequence,
            ),
        ),
        principal=request.principal,
        snapshot=context.snapshot,
        max_open=2,
        inactivity_window=10_000,
    )


class DistinctReviewModel(PublicationReviewModel):
    def run_learning_pass_with_tools(
        self, request, select, prepare, *, resume_seed_ids=None, goal_reasoning=None
    ):
        if resume_seed_ids is None:
            return super().run_learning_pass_with_tools(request, select, prepare)
        self.sessions += 1
        for identifier in resume_seed_ids:
            result = prepare(identifier)
            assert (
                result.submit(reviewed_output(result, distinct=True))["status"]
                == "publication_pending"
            )


def test_approved_distinct_opening_waits_for_capacity_then_publishes_without_model(pending_shared):
    app, _, model, loop, frontier, seed, frozen, _ = current_writer_race(
        pending_shared, DistinctReviewModel
    )
    pending = loop.run_pass_with_tools(frontier, seed, resume_publication_review=True)
    assert pending.status == "publication_pending"
    assert pending.outcomes[1].publication_block == "capacity" and model.sessions == 2
    with app.connect() as connection:
        remaining = connection.execute(
            "SELECT investigation_id FROM semantic_runs.investigations "
            "WHERE question LIKE '%Capacity fixture case 2%' AND status='open'"
        ).fetchone()[0]
    close_controlled_fixture(app, loop, seed, remaining)
    with patch.object(
        model, "run_learning_pass_with_tools", side_effect=AssertionError("No model")
    ):
        completed = loop.run_pass_with_tools(frontier, seed)
    assert completed.status == "completed"
    assert completed.outcomes[0].investigation_ids != completed.outcomes[1].investigation_ids
    assert sealed_research(app.connect) == frozen


def test_candidate_closed_after_approval_is_revalidated_at_current_writer(pending_shared):
    app, _, model, loop, frontier, seed, frozen, _ = current_writer_race(pending_shared)
    original = loop._investigations.apply_effects
    closed = []

    def close_after_approval(*args, **kwargs):
        with app.connect() as connection:
            approved = connection.execute(
                "SELECT publication_review->'decision'->>'reuse_investigation_id' "
                "FROM semantic_runs.attempts WHERE publication_review->>'status'='completed'"
            ).fetchone()
        if approved is not None and not closed:
            closed.append(approved[0])
            close_controlled_fixture(app, loop, seed, approved[0], apply=original)
        return original(*args, **kwargs)

    with patch.object(loop._investigations, "apply_effects", side_effect=close_after_approval):
        completed = loop.run_pass_with_tools(frontier, seed, resume_publication_review=True)
    assert completed.status == "completed" and model.sessions == 2
    assert completed.outcomes[0].investigation_ids == tuple(closed)
    assert completed.outcomes[1].investigation_ids != tuple(closed)
    assert sealed_research(app.connect) == frozen
    with app.connect() as connection:
        review = connection.execute(
            "SELECT publication_review FROM semantic_runs.attempts "
            "WHERE publication_review IS NOT NULL"
        ).fetchone()[0]
        assert review["status"] == "pending"
        assert review["history"][0]["status"] == "completed"
    with patch.object(
        model, "run_learning_pass_with_tools", side_effect=AssertionError("No model")
    ):
        assert loop.run_pass_with_tools(frontier, seed).replayed


def test_publication_review_storage_requires_nonnull_version_and_status_but_allows_legacy_null(
    pending_shared,
):
    app, _, _, _, _, _, frozen, _ = current_writer_race(pending_shared)
    with app.connect() as connection:
        identifier, record = connection.execute(
            "SELECT semantic_run_id,publication_review FROM semantic_runs.attempts "
            "WHERE publication_review IS NOT NULL"
        ).fetchone()
        for invalid in (
            {key: value for key, value in record.items() if key not in {"version", "status"}},
            {**record, "version": None},
            {**record, "status": None},
            {**record, "status": "unrecognized"},
            None,
        ):
            with pytest.raises(CheckViolation), connection.transaction():
                connection.execute(
                    "UPDATE semantic_runs.attempts SET publication_review=%s::jsonb "
                    "WHERE semantic_run_id=%s",
                    (json.dumps(invalid), identifier),
                )
        connection.execute(
            "UPDATE semantic_runs.attempts SET publication_review=NULL WHERE semantic_run_id=%s",
            (identifier,),
        )
        assert connection.execute(
            "SELECT publication_review FROM semantic_runs.attempts WHERE semantic_run_id=%s",
            (identifier,),
        ).fetchone() == (None,)
        connection.execute(
            "UPDATE semantic_runs.attempts SET publication_review=%s::jsonb "
            "WHERE semantic_run_id=%s",
            (json.dumps(record), identifier),
        )
    assert sealed_research(app.connect) == frozen
