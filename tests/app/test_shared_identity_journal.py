from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from threading import Barrier
from types import SimpleNamespace

import pytest

from fyralis.app.semantic_workspace import initial_workspace, transition
from fyralis.workflows.shared_identity import SharedIdentitySessions
from tests.app.test_database_transactions import host_pools as host_pools
from tests.support.app_shared_identity_batch import CONFIG, staged


def test_pooled_journal_commit_loss_racing_updates_and_cold_replay(host_pools, tenant):
    pool, _ = host_pools
    app, ids, principal = staged(pool.connection, tenant, ("The valve inspection is complete.",))
    events = app.evidence.claim_identity_sources(
        tenant,
        ids,
        "journal",
        datetime.now(UTC) + timedelta(minutes=5),
    )
    batch = app.assimilation_batches.begin_or_load(
        events,
        principal,
        CONFIG,
        1,
        policy_id="journal",
        target_size=1,
    ).batch_id
    cold = SharedIdentitySessions(pool.connection)
    cold.begin(tenant, batch, {"member": str(ids[0])}, {})
    queries = []
    lose_reply = True

    @contextmanager
    def measured():
        nonlocal lose_reply
        with pool.connection() as connection:

            def execute(query, *args):
                queries.append(query.split()[0])
                return connection.execute(query, *args)

            yield SimpleNamespace(execute=execute)
        if lose_reply:
            lose_reply = False
            raise TimeoutError("lost committed journal response")

    journal = SharedIdentitySessions(measured)
    first = initial_workspace("approved-inputs", tuple(map(str, ids)))
    with pytest.raises(TimeoutError, match="lost committed"):
        journal.update_workspace(tenant, batch, None, None, first)
    assert cold.load(tenant, batch)["recovery"] == {"workspace": first}
    assert queries == ["UPDATE"]
    queries.clear()
    with pytest.raises(ValueError, match="stale semantic workspace revision"):
        journal.update_workspace(tenant, batch, None, None, first)
    assert queries == ["UPDATE", "SELECT"]

    checkpoint = {"issued": ["original"], "candidate_selectors": {"item": "original"}}
    queries.clear()
    journal.record_recovery(tenant, batch, checkpoint)
    journal.record_recovery(tenant, batch, checkpoint)
    assert queries == ["UPDATE", "UPDATE"]
    assert cold.load(tenant, batch)["recovery"] == {**checkpoint, "workspace": first}
    alternatives = [transition(first, revision=1, working_account=name) for name in ("a", "b")]
    checkpoint = {**checkpoint, "search_history": ["saved"]}
    barrier = Barrier(3, timeout=5)

    def compete(proposal):
        barrier.wait()
        try:
            cold.update_workspace(tenant, batch, first["revision"], first["digest"], proposal)
        except ValueError as error:
            assert str(error) == "stale semantic workspace revision"
            return None
        return proposal

    def save_checkpoint():
        barrier.wait()
        cold.record_recovery(tenant, batch, checkpoint)

    with ThreadPoolExecutor(max_workers=3) as executor:
        writes = [executor.submit(compete, proposal) for proposal in alternatives]
        executor.submit(save_checkpoint).result(timeout=10)
        winners = [saved for job in writes if (saved := job.result(timeout=10)) is not None]
    assert len(winners) == 1
    winner = winners[0]
    assert cold.load(tenant, batch)["recovery"] == {**checkpoint, "workspace": winner}
    for revision, digest in ((winner["revision"], first["digest"]), (0, winner["digest"])):
        with pytest.raises(ValueError, match="stale semantic workspace revision"):
            cold.update_workspace(tenant, batch, revision, digest, first)
    final = transition(winner, revision=2, working_account="complete")
    cold.update_workspace(tenant, batch, winner["revision"], winner["digest"], final)
    assert cold.load(tenant, batch)["recovery"] == {**checkpoint, "workspace": final}
    with pytest.raises(ValueError, match="shared batch session is missing"):
        cold.update_workspace(tenant, "missing-batch", None, None, first)
    with pytest.raises(ValueError, match="shared batch session is missing"):
        cold.record_recovery(tenant, "missing-batch", checkpoint)
