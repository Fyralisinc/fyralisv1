"""Current answer content and historical question facets both survive comparison selection."""

from datetime import timedelta

from fyralis.evidence import EvidenceLedger
from fyralis.foundation import RunId
from fyralis.objects import ObjectRegistry
from fyralis.retrieval import PostgresRetrieval
from fyralis.semantic_loop import (
    ObjectLocalStateFormationContext,
    PostgresObjectLocalStateStore,
    PostgresRunJournal,
)
from fyralis.semantic_loop.object_states import (
    make_object_local_state_entry_effect,
    make_object_local_state_entry_mutation,
)
from tests.goals.test_unified_goal_reasoning import (
    postgres_database_url as postgres_database_url,
)
from tests.retrieval.conftest import bind_objects, commit_evidence, principal, register_object
from tests.support.semantic_loop_object_states import _start_run
from tests.support.semantic_loop_state_discovery import answer_snapshot


def test_broad_title_update_and_old_facet_survive_named_subject_pressure_and_reauthorization(
    connection_factory,
    tenant,
    instant,
):
    viewer = principal(tenant)
    evidence = EvidenceLedger(connection_factory)
    objects = ObjectRegistry(connection_factory, evidence)
    store = PostgresObjectLocalStateStore(connection_factory)
    atlas = register_object(objects, tenant, "Atlas", "atlas")
    research = register_object(objects, tenant, "Research Program", "research")
    sources = {}
    for ordinal, (owner, entries) in enumerate(
        (
            (
                atlas,
                tuple(
                    (
                        f"atlas-{i}",
                        f"What Atlas status was reported in update {i}?",
                        "Atlas reported status remains planned. " * 20,
                        1,
                    )
                    for i in range(14)
                ),
            ),
            (
                research,
                (
                    (
                        "old-note",
                        "What did the planned permissionless-challenging write-up cover?",
                        "The August 14 permissionless-challenging write-up describes design scope; "
                        "it does not establish later review or publication.",
                        1,
                    ),
                    (
                        "newer-summary",
                        "What work did the fortnightly research report describe?",
                        "The September 14 permissionless-challenging write-up was ready for review; "
                        "verified publication is still unknown. The September 18 report records later "
                        "research progress, not acceptance.",
                        35,
                    ),
                    (
                        "sre-acceptance",
                        "What does the read-only AI SRE bot require for Atlas?",
                        "The read-only AI SRE bot is reported Done. Acceptance requirements include "
                        "alert-to-Slack operation; verified outcomes remain unknown.",
                        30,
                    ),
                ),
            ),
        )
    ):
        raw = []
        for version, _dimension, statement, days in entries:
            source = commit_evidence(
                evidence,
                tenant,
                source=version,
                item="1",
                content=owner.canonical_name + ": " + statement,
                source_created_at=instant - timedelta(days=40) + timedelta(days=days),
            )
            bind_objects(objects, source, (owner,), viewer)
            sources[version] = source
            raw.append(source)
        run = f"content-coverage-seed-{ordinal}"
        context = _start_run(
            PostgresRetrieval(connection_factory),
            PostgresRunJournal(connection_factory),
            tenant,
            viewer,
            raw[0],
            run,
        )
        target = store.load(tenant, viewer, context.snapshot, (owner.object_id,)).targets[0]
        mutations = tuple(
            make_object_local_state_entry_mutation(
                operation_ordinal=i,
                operation="add",
                dimension=dimension,
                entry_id=version,
                entry_version=1,
                entry_version_id=version + "-v1",
                statement=statement,
                basis_evidence_ids=(source.evidence_id,),
                grounded_object_ids=(owner.object_id,),
                predecessor_version_id=None,
                close_disposition=None,
                close_reason=None,
            )
            for i, ((version, dimension, statement, _days), source) in enumerate(
                zip(entries, raw, strict=True), 1
            )
        )
        support = tuple(sorted((source.evidence_id for source in raw), key=str))
        store.apply_effects(
            tenant,
            RunId(run),
            viewer,
            (
                make_object_local_state_entry_effect(
                    effect_ordinal=1,
                    object_id=owner.object_id,
                    expected_object_version=target.object_version,
                    expected_state_version=0,
                    expected_prior_effect_digest=None,
                    supporting_evidence_ids=support,
                    grounded_object_ids=(owner.object_id,),
                    entry_mutations=mutations,
                    active_entry_version_ids=tuple(m.entry_version_id for m in mutations),
                    access_scope_digest=context.snapshot.access_scope_digest,
                    formation_context=ObjectLocalStateFormationContext(
                        turn_request_digest="9" * 64,
                        model_evidence_ids=support,
                        trigger_evidence_ids=(raw[0].evidence_id,),
                        search_evidence_ids=tuple(source.evidence_id for source in raw[1:]),
                    ),
                ),
            ),
        )

    question = (
        "Compare the permissionless-challenging write-up and read-only AI SRE bot for Atlas. "
        "Distinguish reported status, acceptance requirements, verified outcomes and unknowns."
    )
    snapshot = answer_snapshot(connection_factory, tenant, viewer, question)
    limits = {"max_entries": 3, "max_characters": 1800, "include_discovery_leads": True}
    found, prepared = store._prepare_lexical_search_many(
        tenant,
        viewer,
        snapshot,
        (question,),
        **limits,
    )
    expected = {"old-note-v1", "newer-summary-v1", "sre-acceptance-v1"}

    def versions(state):
        return {
            entry.entry_version_id
            for target in state.targets
            for entry in target.current.active_entries
        }

    assert versions(found[0]) == expected
    assert found[0].selection_truncated
    # All three facts have one owner: distributing by owner cannot establish topic coverage.
    assert len(found[0].targets) == 1
    assert found[0].targets[0].object_id == research.object_id
    assert len(found[0].entry_priority) == 17
    assert {lead.entry.entry_version_id for lead in found[0].discovery_leads} == {
        f"atlas-{i}-v1" for i in range(14)
    }
    reused, _ = store._prepare_lexical_search_many(
        tenant,
        viewer,
        snapshot,
        (question,),
        previous=prepared,
        **limits,
    )
    assert reused == found
    assert store.search(tenant, viewer, snapshot, question, **limits) == found[0]

    source = sources["newer-summary"].evidence_id
    try:
        with connection_factory() as connection:
            connection.execute(
                "UPDATE evidence.items SET access_compartments=ARRAY['revoked'] "
                "WHERE tenant_id=%s AND evidence_id=%s",
                (str(tenant), str(source)),
            )
        denied = store.search(tenant, viewer, snapshot, question, **limits)
        assert "newer-summary-v1" not in versions(denied)
        assert "newer-summary-v1" not in denied.entry_priority
        assert all(
            lead.entry.entry_version_id != "newer-summary-v1" for lead in denied.discovery_leads
        )
    finally:
        with connection_factory() as connection:
            connection.execute(
                "UPDATE evidence.items SET access_compartments='{}' "
                "WHERE tenant_id=%s AND evidence_id=%s",
                (str(tenant), str(source)),
            )
    assert store.search(tenant, viewer, snapshot, question, **limits) == found[0]
