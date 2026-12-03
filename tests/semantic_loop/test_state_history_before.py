"""Select a bounded historical baseline before entry hydration, retaining native read fences."""

from datetime import timedelta

import pytest

from fyralis.foundation import FrozenClock, RunId
from fyralis.retrieval import PostgresRetrieval
from fyralis.semantic_loop import PostgresObjectLocalStateStore, PostgresRunJournal
from fyralis.semantic_loop.object_states import (
    ObjectLocalStateConflict,
    ObjectLocalStateFormationContext,
    ObjectLocalStateRevisionSupportMode,
    make_object_local_state_entry_effect,
    make_object_local_state_entry_mutation,
)
from tests.retrieval.conftest import bind_objects, commit_evidence, principal, register_object
from tests.support.semantic_loop_object_states import _start_run


def test_history_time_bound_hydrates_only_selected_baseline_and_keeps_read_fences(
    connection_factory, instant, evidence_ledger, object_registry, tenant, monkeypatch
):
    from fyralis.semantic_loop import object_states

    clock = FrozenClock(instant)
    retrieval = PostgresRetrieval(connection_factory)
    journal = PostgresRunJournal(connection_factory, clock=clock)
    store = PostgresObjectLocalStateStore(connection_factory, clock=clock)
    viewer = principal(tenant)
    atlas = register_object(object_registry, tenant, "Atlas", "history-before-atlas")
    versions, sources = [], []
    for ordinal in range(1, 5):
        clock._instant = instant + timedelta(days=ordinal)
        source = commit_evidence(
            evidence_ledger,
            tenant,
            source=f"history-before-{ordinal}",
            item="status",
            content=f"Atlas reached stage {ordinal}.",
        )
        sources.append(source)
        bind_objects(object_registry, source, (atlas,), viewer)
        run_id = RunId(f"history-before-{ordinal}")
        context = _start_run(retrieval, journal, tenant, viewer, source, str(run_id))
        target = store.load(tenant, viewer, context.snapshot, (atlas.object_id,)).targets[0]
        mutation = make_object_local_state_entry_mutation(
            operation_ordinal=1,
            operation="add" if ordinal == 1 else "revise",
            dimension="Rollout stage",
            entry_id="history-stage",
            entry_version=ordinal,
            entry_version_id=f"history-stage-{ordinal}",
            statement=source.candidate.content,
            basis_evidence_ids=(source.evidence_id,),
            grounded_object_ids=(atlas.object_id,),
            predecessor_version_id=None if ordinal == 1 else f"history-stage-{ordinal - 1}",
            close_disposition=None,
            close_reason=None,
            support_mode=ObjectLocalStateRevisionSupportMode.REPLACE,
        )
        effect = make_object_local_state_entry_effect(
            effect_ordinal=1,
            object_id=atlas.object_id,
            expected_object_version=target.object_version,
            expected_state_version=ordinal - 1,
            expected_prior_effect_digest=None if ordinal == 1 else target.current.effect_digest,
            supporting_evidence_ids=(source.evidence_id,),
            grounded_object_ids=(atlas.object_id,),
            entry_mutations=(mutation,),
            active_entry_version_ids=(mutation.entry_version_id,),
            access_scope_digest=context.snapshot.access_scope_digest,
            formation_context=ObjectLocalStateFormationContext(
                turn_request_digest="1" * 64,
                model_evidence_ids=(source.evidence_id,),
                trigger_evidence_ids=(source.evidence_id,),
            ),
        )
        store.apply_effects(tenant, run_id, viewer, (effect,))
        versions.append(store.load_version(tenant, viewer, atlas.object_id, ordinal))
    snapshot = retrieval.freeze_snapshot(tenant, viewer, RunId("history-before-read"))
    current = versions[-1]
    calls = []
    original = object_states._visible_entry_records_at_snapshot

    def record(*args):
        calls.append(args[-1])
        return original(*args)

    monkeypatch.setattr(object_states, "_visible_entry_records_at_snapshot", record)
    history = store.load_history(
        tenant, viewer, snapshot, current, before=versions[1].created_at, max_candidates=1
    )
    assert [item.state_version for item in history] == [2]
    assert history[0].active_entries[0].statement == "Atlas reached stage 2."
    assert calls == [("history-stage-2",)]
    calls.clear()
    complete = store.load_history(tenant, viewer, snapshot, current)
    assert [item.state_version for item in complete] == [1, 2, 3]
    assert [item.active_entries[0].statement for item in complete] == [
        f"Atlas reached stage {ordinal}." for ordinal in range(1, 4)
    ]
    assert calls == [
        ("history-stage-1", "history-stage-2", "history-stage-3"),
    ]  # One union read authorizes returned candidates; the freshness head is not rehydrated.
    calls.clear()
    assert (
        store.load_history(
            tenant,
            viewer,
            snapshot,
            current,
            before=versions[0].created_at - timedelta(microseconds=1),
            max_candidates=1,
        )
        == ()
    )
    assert calls == []  # An empty bounded history does not hydrate its unrelated current head.
    # A later requested cutoff cannot escape the original snapshot/head boundary.
    earlier = snapshot.model_copy(update={"frozen_at": versions[1].created_at})
    assert [
        item.state_version
        for item in store.load_history(
            tenant, viewer, earlier, versions[1], before=snapshot.frozen_at, max_candidates=1
        )
    ] == [1]
    with pytest.raises(ObjectLocalStateConflict, match="changed at the snapshot"):
        store.load_history(
            tenant, viewer, earlier, current, before=versions[0].created_at, max_candidates=1
        )
    with pytest.raises(ObjectLocalStateConflict, match="changed at the snapshot"):
        store.load_history(tenant, viewer, snapshot, versions[0], before=instant, max_candidates=1)
    with pytest.raises(ObjectLocalStateConflict, match="access scope changed"):
        store.load_history(
            tenant,
            principal(tenant, "leadership"),
            snapshot,
            current,
            before=versions[1].created_at,
            max_candidates=1,
        )
    with pytest.raises(ValueError, match="timezone-aware"):
        store.load_history(
            tenant, viewer, snapshot, current, before=instant.replace(tzinfo=None), max_candidates=1
        )
    # Candidate original Evidence remains subject to the frozen source cutoff. No older
    # baseline is substituted after the bounded candidate is rejected by the native reader.
    no_sources = snapshot.model_copy(update={"evidence_cutoff_sequence": 0})
    assert (
        store.load_history(
            tenant, viewer, no_sources, current, before=versions[1].created_at, max_candidates=1
        )
        == ()
    )
    # The returned candidate is authorized afresh even when its cutoff/head recipe
    # is unchanged. Restoring the same source restores the exact prior result.
    with connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['revoked'] "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (str(tenant), str(sources[1].evidence_id)),
        )
    calls.clear()
    assert (
        store.load_history(
            tenant, viewer, snapshot, current, before=versions[1].created_at, max_candidates=1
        )
        == ()
    )
    assert calls == [("history-stage-2",)]
    with connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY[]::text[] "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (str(tenant), str(sources[1].evidence_id)),
        )
    calls.clear()
    assert (
        store.load_history(
            tenant, viewer, snapshot, current, before=versions[1].created_at, max_candidates=1
        )
        == history
    )
    assert calls == [("history-stage-2",)]
    # Skipping discarded entry hydration must still validate the current State's
    # stored envelope, including its active-entry-set digest.
    with connection_factory() as connection:
        connection.execute(
            "UPDATE semantic_runs.object_local_state_effects SET active_entry_set_digest=%s "
            "WHERE tenant_id=%s AND object_id=%s AND state_version=%s",
            ("0" * 64, str(tenant), str(atlas.object_id), current.state_version),
        )
    calls.clear()
    with pytest.raises(ValueError, match="active State-entry set digest does not match"):
        store.load_history(
            tenant, viewer, snapshot, current, before=versions[1].created_at, max_candidates=1
        )
    assert calls == []
    with connection_factory() as connection:
        connection.execute(
            "UPDATE semantic_runs.object_local_state_effects SET active_entry_set_digest=%s "
            "WHERE tenant_id=%s AND object_id=%s AND state_version=%s",
            (
                current.active_entry_set_digest,
                str(tenant),
                str(atlas.object_id),
                current.state_version,
            ),
        )
    assert (
        store.load_history(
            tenant, viewer, snapshot, current, before=versions[1].created_at, max_candidates=1
        )
        == history
    )
