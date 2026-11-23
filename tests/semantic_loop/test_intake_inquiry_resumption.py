"""Intake origin removes no inquiry visibility, relevance or reservation boundary."""

import pytest

from fyralis.foundation import FrozenClock, RunId
from fyralis.retrieval import PostgresRetrieval
from fyralis.semantic_loop import (
    InvestigationDecisionEffect,
    InvestigationDisposition,
    PostgresRunJournal,
    learning_compat,
)
from tests.retrieval.conftest import bind_objects, commit_evidence, principal, register_object
from tests.semantic_loop.test_investigations import _open_effect, _run
from tests.support.semantic_loop_scientific_learning import ScientificModel, _runtime


@pytest.mark.parametrize(
    "restriction",
    ["opening_access", "private_progress", "revoked_seed", "unrelated", "legacy", "pending"],
)
def test_intake_resumption_preserves_visibility_and_relevance(
    connection_factory, instant, evidence_ledger, object_registry, tenant, restriction
):
    model = ScientificModel()
    loop, frontier, seed = _runtime(
        connection_factory, instant, evidence_ledger, object_registry, tenant, model
    )
    viewer = seed.principal
    with connection_factory() as connection:
        focus_id = connection.execute(
            "SELECT object_id FROM objects.objects WHERE canonical_name='Atlas'"
        ).fetchone()[0]
    focus = object_registry.get(tenant, focus_id, viewer)
    if restriction == "unrelated":
        focus = register_object(object_registry, tenant, "Unrelated project", "unrelated-inquiry")
    opening_viewer = principal(tenant, "secret") if restriction == "opening_access" else viewer
    evidence = commit_evidence(
        evidence_ledger,
        tenant,
        source="intake-resumption-control",
        item="question",
        content=f"{focus.canonical_name} readiness comparison remains unresolved.",
        compartments=frozenset({"secret"}) if restriction == "opening_access" else frozenset(),
    )
    bind_objects(object_registry, evidence, (focus,), opening_viewer)
    journal = PostgresRunJournal(connection_factory, clock=FrozenClock(instant))
    context = _run(
        PostgresRetrieval(connection_factory),
        journal,
        tenant,
        opening_viewer,
        evidence,
        "intake-control-open",
    )
    receipt = loop._investigations.apply_effects(
        tenant,
        RunId("intake-control-open"),
        (
            _open_effect(
                question="Missing rollback ownership may be associated with readiness waits.",
                resolution_need="A matched release outcome.",
                seed_evidence_ids=(evidence.evidence_id,),
                focus_object_ids=(focus.object_id,),
                access_compartments=tuple(sorted(opening_viewer.compartments)),
            ),
        ),
        (),
        principal=opening_viewer,
        snapshot=context.snapshot,
        max_open=100,
        inactivity_window=10_000,
    )
    inquiry_id = receipt.opened_investigation_ids[0]
    if restriction == "private_progress":
        private = principal(tenant, "secret")
        evidence = commit_evidence(
            evidence_ledger,
            tenant,
            source="private-intake-progress",
            item="outcome",
            content=f"{focus.canonical_name} secret comparison marker: PRIVATE-INTAKE.",
            compartments=frozenset({"secret"}),
        )
        bind_objects(object_registry, evidence, (focus,), private)
        context = _run(
            PostgresRetrieval(connection_factory),
            journal,
            tenant,
            private,
            evidence,
            "private-intake-progress",
        )
        loop._investigations.apply_effects(
            tenant,
            RunId("private-intake-progress"),
            (),
            (
                InvestigationDecisionEffect(
                    effect_ordinal=1,
                    investigation_id=inquiry_id,
                    disposition=InvestigationDisposition.KEEP_OPEN,
                    reason="The private comparison advances the question.",
                    evidence_ids=(evidence.evidence_id,),
                    matched_evidence_sequence=evidence.evidence_sequence,
                    working_state="PRIVATE-INTAKE",
                    next_needed="The remaining comparison outcome.",
                ),
            ),
            principal=private,
            snapshot=context.snapshot,
            max_open=100,
            inactivity_window=10_000,
        )
    elif restriction == "revoked_seed":
        with connection_factory() as connection:
            connection.execute(
                "UPDATE evidence.items SET access_compartments=ARRAY['secret'] "
                "WHERE evidence_id=%s",
                (str(evidence.evidence_id),),
            )
    elif restriction == "legacy":
        with connection_factory() as connection:
            connection.execute(
                "UPDATE semantic_runs.investigations SET frontier_contract_version=1,"
                "materiality=NULL,resolution_need=NULL,focus_object_ids='{}' "
                "WHERE investigation_id=%s",
                (inquiry_id,),
            )
    if restriction == "pending":
        first = learning_compat.run_frontier_once(loop, frontier)
        assert (
            model.discovery_requests[-1].resumable_investigations[0].investigation_id == inquiry_id
        )
        with connection_factory() as connection:
            assert connection.execute(
                "SELECT seed_json->>'resume_investigation_id' FROM semantic_runs.learning_seeds "
                "WHERE seed_id=%s",
                (first.seed_ids[0],),
            ).fetchone() == (inquiry_id,)
        # Intake has no creating Learning scope; an outstanding claim still prevents duplication.
        frontier = frontier.model_copy(
            update={"learning_scope": "other", "learning_run_id": RunId("other-pending-frontier")}
        )
    learning_compat.run_frontier_once(loop, frontier)
    assert inquiry_id not in {
        inquiry.investigation_id
        for inquiry in model.discovery_requests[-1].resumable_investigations
    }
    assert "PRIVATE-INTAKE" not in model.discovery_requests[-1].model_dump_json()


def test_learning_origin_keeps_its_creating_scope_and_population(
    connection_factory, instant, evidence_ledger, object_registry, tenant
):
    model = ScientificModel(investigate=True)
    loop, frontier, seed = _runtime(
        connection_factory, instant, evidence_ledger, object_registry, tenant, model
    )
    first = learning_compat.run_frontier_once(loop, frontier)
    outcome = learning_compat.run_next_seed(
        loop, seed.model_copy(update={"seed_id": first.seed_ids[0]})
    )
    inquiry_id = outcome.investigation_ids[0]
    # The fresh scope has unprocessed observed State, but cannot inherit another scope's case.
    learning_compat.run_frontier_once(
        loop,
        frontier.model_copy(
            update={"learning_scope": "different-scope", "learning_run_id": RunId("other-scope")}
        ),
    )
    assert inquiry_id not in {
        inquiry.investigation_id
        for inquiry in model.discovery_requests[-1].resumable_investigations
    }
