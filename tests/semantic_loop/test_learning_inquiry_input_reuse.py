"""Repeated inquiry ancestry shares support work only in one fresh authority boundary."""

import json
from datetime import timedelta
from unittest.mock import patch

import pytest

from fyralis.foundation import FrozenClock, RunId
from fyralis.retrieval import PostgresRetrieval
from fyralis.semantic_loop import (
    PostgresInvestigationStore,
    PostgresRunJournal,
    SemanticRunConflict,
    learning_compat,
)
from fyralis.semantic_loop.scientific_learning import LearningSeedProposal
from tests.retrieval.conftest import bind_objects, commit_evidence, principal, register_object
from tests.semantic_loop.test_investigations import _open_effect, _run
from tests.support.semantic_loop_scientific_learning import ScientificModel, _runtime


@pytest.mark.parametrize("mutation", ["source_withdrawal", "changed_inputs"])
def test_inquiry_reuse_keeps_fresh_source_and_changed_record_checks(
    connection_factory, instant, evidence_ledger, object_registry, tenant, mutation
):
    viewer = principal(tenant)
    owner = register_object(object_registry, tenant, "Quasar", "inquiry-reuse-owner")
    source = commit_evidence(
        evidence_ledger,
        tenant,
        source="inquiry-reuse",
        item="public",
        content="Quasar still needs an operating approval.",
    )
    private = commit_evidence(
        evidence_ledger,
        tenant,
        source="inquiry-reuse",
        item="private",
        content="A separately restricted operating approval.",
        compartments=frozenset({"restricted"}),
    )
    bind_objects(object_registry, source, (owner,), viewer)
    opening = _run(
        PostgresRetrieval(connection_factory),
        PostgresRunJournal(connection_factory, clock=FrozenClock(instant)),
        tenant,
        viewer,
        source,
        "inquiry-reuse-open",
    )
    receipt = PostgresInvestigationStore(
        connection_factory, clock=FrozenClock(instant)
    ).apply_effects(
        tenant,
        RunId("inquiry-reuse-open"),
        (
            _open_effect(
                question="Who approves Quasar operations?",
                resolution_need="A dated approval from the authorized operator.",
                focus_object_ids=(owner.object_id,),
                seed_evidence_ids=(source.evidence_id,),
            ),
        ),
        (),
        principal=viewer,
        snapshot=opening.snapshot,
        max_open=100,
        inactivity_window=1000,
    )
    inquiry = receipt.opened_investigation_ids[0]
    loop, frontier, request = _runtime(
        connection_factory, instant, evidence_ledger, object_registry, tenant, ScientificModel()
    )
    seed_id = learning_compat.run_frontier_once(loop, frontier).seed_ids[0]
    with connection_factory() as c:
        seed = c.execute(
            "SELECT seed_json FROM semantic_runs.learning_seeds WHERE seed_id=%s", (seed_id,)
        ).fetchone()[0]
    context = loop.prepare_question(
        request, seed_id, LearningSeedProposal.model_validate_json(json.dumps(seed))
    ).model_copy(update={"open_inquiry_candidates": ({"investigation_id": inquiry},)})
    first = context.model_copy(update={"working_explanation": "First issued account."})
    second = context.model_copy(update={"working_explanation": "Another issued account."})
    assert str(source.evidence_id) not in first.model_dump_json()
    import fyralis.semantic_loop.investigations as inquiries

    with patch.object(
        inquiries, "_writer_support_visible", wraps=inquiries._writer_support_visible
    ) as checks:
        with loop.capabilities.authorization_boundary() as checked:
            loop._authorize_learning_contexts(request, (first,), completed=True)
            loop._authorize_learning_contexts(request, (second,), completed=True)
            assert checks.call_count == 1
            other_reader = request.model_copy(
                update={
                    "principal": viewer.model_copy(update={"principal_id": "another-reader"}),
                }
            )
            loop._authorize_learning_contexts(other_reader, (first,), completed=True)
            assert checks.call_count == 2
            another_snapshot = request.model_copy(
                update={
                    "snapshot": request.snapshot.model_copy(
                        update={
                            "frozen_at": request.snapshot.frozen_at + timedelta(seconds=1),
                        }
                    ),
                }
            )
            loop._authorize_learning_contexts(another_snapshot, (first,), completed=True)
            # Completed inquiry support is checked against current authority, not
            # the historical snapshot timestamp, so this identical predicate reuses
            # the uninterrupted boundary's check.
            assert checks.call_count == 2
            if mutation == "changed_inputs":
                with connection_factory() as c:
                    original = c.execute(
                        "SELECT input_evidence_ids FROM semantic_runs.investigations "
                        "WHERE investigation_id=%s",
                        (inquiry,),
                    ).fetchone()[0]
                    c.execute(
                        "UPDATE semantic_runs.investigations SET input_evidence_ids=%s "
                        "WHERE investigation_id=%s",
                        ([*original, str(private.evidence_id)], inquiry),
                    )
                with pytest.raises(SemanticRunConflict, match="no longer authorized"):
                    loop._authorize_learning_contexts(
                        request,
                        (context.model_copy(update={"working_explanation": "Changed."}),),
                        completed=True,
                    )
                assert not checked
                with connection_factory() as c:
                    c.execute(
                        "UPDATE semantic_runs.investigations SET input_evidence_ids=%s "
                        "WHERE investigation_id=%s",
                        (original, inquiry),
                    )
                loop._authorize_learning_contexts(request, (first,), completed=True)
        if mutation == "source_withdrawal":
            with connection_factory() as c:
                c.execute(
                    "UPDATE evidence.items SET access_compartments=ARRAY['revoked'] "
                    "WHERE evidence_id=%s",
                    (str(source.evidence_id),),
                )
            with pytest.raises(SemanticRunConflict, match="no longer authorized"):
                loop._authorize_learning_contexts(request, (first,), completed=True)
            with connection_factory() as c:
                c.execute(
                    "UPDATE evidence.items SET access_compartments='{}' WHERE evidence_id=%s",
                    (str(source.evidence_id),),
                )
            loop._authorize_learning_contexts(request, (first,), completed=True)
        assert checks.call_count == 4
