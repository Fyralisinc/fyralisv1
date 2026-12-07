"""Canonical novelty admission filters one freshly authorized candidate set per opening."""

import pytest
from psycopg.rows import dict_row

from fyralis.foundation import RunId
from fyralis.retrieval import PostgresRetrieval
from fyralis.semantic_loop import (
    InvestigationStoreConflict,
    PostgresInvestigationStore,
    PostgresRunJournal,
)
from fyralis.semantic_loop import investigations as runtime
from tests.semantic_loop.test_inquiry_lookup_visibility_work import _CountConnection
from tests.semantic_loop.test_investigations import _open_effect, _run
from tests.semantic_loop.test_question_inquiry_authorization_work import scene as scene


def _scalar_candidates(scene):
    """The actual former per-candidate writer predicate, with unchanged SQL eligibility."""
    with scene.connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
        cursor.execute(
            "SELECT investigation_id FROM semantic_runs.investigations "
            "WHERE tenant_id=%s AND status='open' AND frontier_contract_version=2 "
            "AND created_by_run<>%s "
            "AND (access_compartments || state_access_compartments)<@%s::text[]",
            (str(scene.tenant), "admission-work", []),
        )
        return {
            row["investigation_id"]
            for row in cursor.fetchall()
            if runtime._inquiry_writer_visible(
                cursor, scene.tenant, scene.viewer, row["investigation_id"], scene.snapshot
            )
        }


def test_canonical_admission_batches_candidate_authority_and_rechecks_after_rollback(
    scene, monkeypatch, record_property
):
    for command in ("admission-work", "admission-corrected"):
        _run(
            PostgresRetrieval(scene.connect),
            PostgresRunJournal(scene.connect),
            scene.tenant,
            scene.viewer,
            scene.seed,
            command,
        )
    with scene.connect() as connection:
        ids = tuple(
            row[0]
            for row in connection.execute(
                "SELECT investigation_id FROM semantic_runs.investigations "
                "WHERE tenant_id=%s ORDER BY creation_ordinal",
                (str(scene.tenant),),
            ).fetchall()
        )
        assert set(ids) == {receipt.investigation_id for receipt in scene.receipts}
        connection.execute(
            "UPDATE semantic_runs.investigations SET input_evidence_ids="
            "input_evidence_ids || %s::text[] WHERE investigation_id=%s",
            ([str(scene.identity.evidence_id)], ids[1]),
        )
        connection.execute(
            "UPDATE semantic_runs.investigations SET input_object_ids=%s WHERE investigation_id=%s",
            ([str(scene.other.object_id)], ids[2]),
        )
        connection.execute(
            "UPDATE semantic_runs.investigations SET state_access_compartments=ARRAY['private'] "
            "WHERE investigation_id=%s",
            (ids[3],),
        )
        connection.execute(
            "UPDATE semantic_runs.investigations SET input_evidence_ids="
            "input_evidence_ids || ARRAY['missing-input'] WHERE investigation_id=%s",
            (ids[4],),
        )
        connection.execute(
            "UPDATE semantic_runs.investigations SET status='resolved', "
            "closed_by_run=created_by_run,closed_at=clock_timestamp(),"
            "close_reason='fixture closure' "
            "WHERE investigation_id=%s",
            (ids[5],),
        )
        connection.execute(
            "UPDATE semantic_runs.investigations SET frontier_contract_version=1 "
            "WHERE investigation_id=%s",
            (ids[6],),
        )
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['private'] WHERE evidence_id=%s",
            (str(scene.identity.evidence_id),),
        )
    # Inquiry 7 has a private focus member but no strict input Object. Writer policy
    # retains it; changing this to a focus-visibility requirement would be a regression.
    expected = _scalar_candidates(scene)
    assert expected == {ids[0], ids[7]}
    selected = []
    original_filter = runtime._visible_inquiry_rows

    def filter_rows(*args, **kwargs):
        result = original_filter(*args, **kwargs)
        selected.append({row["investigation_id"] for row in result})
        return result

    monkeypatch.setattr(runtime, "_visible_inquiry_rows", filter_rows)
    queries = []
    store = PostgresInvestigationStore(lambda: _CountConnection(scene.connect(), queries))
    openings = tuple(
        _open_effect(
            question=f"Which authorized Atlas milestone settles selection {ordinal}?",
            resolution_need=f"A dated decision for selection {ordinal}.",
            seed_evidence_ids=(scene.seed.evidence_id,),
            focus_object_ids=(scene.owner.object_id,),
            effect_ordinal=ordinal,
            reviewed_investigation_ids=(identifier,),
        ).model_copy(
            update={
                "reuse_investigation_id": identifier,
                "input_object_ids": (scene.owner.object_id,),
            }
        )
        for ordinal, identifier in enumerate((ids[0], ids[7]), 1)
    )

    def apply(command, chosen=openings):
        return store.apply_effects(
            scene.tenant,
            RunId(command),
            chosen,
            (),
            max_open=100,
            inactivity_window=1000,
            principal=scene.viewer,
            snapshot=scene.snapshot,
        )

    receipt = apply("admission-work")
    assert receipt.deduplicated_investigation_ids == (ids[0], ids[7])
    assert not receipt.opened_investigation_ids
    assert selected == [expected, expected]  # a fresh complete set for each opening
    assert sum("WITH RECURSIVE paths" in query for query in queries) == 4
    # Each opening checks its singleton support and authorizes the full candidate
    # evidence union for both the current and frozen scopes in one batch.
    scalar = [q for q in queries if "SELECT item.evidence_id FROM evidence.items" in q]
    batched = [q for q in queries if "evidence.current_document_evidence_visible_ids(" in q]
    assert (len(scalar), len(batched)) == (4, 2), queries
    assert sum("evidence.current_document_evidence_visible(" in q for q in scalar) == 2
    assert sum("evidence.document_evidence_visible_at(" in q for q in scalar) == 2
    assert all(
        "epoch.same_document_epoch OR evidence.document_evidence_visible_at(" in q
        for q in batched
    )
    assert not any("investigation_id=ANY" in query for query in queries)
    record_property(
        "candidate_authority",
        "two openings: four identity/four scalar/two batched Evidence queries",
    )

    # Withdrawal of an uncited saved input hides this candidate. A failed admission
    # leaves no canonical ordinal; restoration allows the exact same request to finish.
    with scene.connect() as connection:
        connection.execute(
            "UPDATE semantic_runs.investigations SET input_evidence_ids="
            "input_evidence_ids || %s::text[] WHERE investigation_id=%s",
            ([str(scene.identity.evidence_id)], ids[0]),
        )
    selected.clear()
    with pytest.raises(InvestigationStoreConflict):
        apply("admission-corrected", openings[:1])
    assert selected == [{ids[7]}]
    with scene.connect() as connection:
        assert (
            connection.execute(
                "SELECT count(*) FROM semantic_runs.investigation_opening_admissions "
                "WHERE semantic_run_id='admission-corrected'"
            ).fetchone()[0]
            == 0
        )
        connection.execute(
            "UPDATE evidence.items SET access_compartments='{}' WHERE evidence_id=%s",
            (str(scene.identity.evidence_id),),
        )
    expected = _scalar_candidates(scene)
    selected.clear()
    restored = apply("admission-corrected", openings[:1])
    assert restored.deduplicated_investigation_ids == (ids[0],)
    assert selected == [expected]
    assert apply("admission-corrected", openings[:1]) == restored
