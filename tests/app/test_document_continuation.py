"""Adjacent sections are durable read context, not new batch triggers."""

from datetime import UTC, datetime

import pytest

from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.connectors import normalize_document
from fyralis.foundation import SourceInstanceId
from fyralis.semantic_loop import RunCapability, reconciliation_request
from tests.app.test_atomic_joint_validator import SOURCE, AtomicProposalModel
from tests.retrieval.test_document_retrieval import _section_blocks
from tests.support.app_shared_identity_batch import CONFIG, staged
from tests.support.retrieval_document_retrieval import _entitlement, _ledger, _occurrence


@pytest.mark.parametrize("recover,revoke", [(False, False), (True, False), (True, True)])
def test_document_continuation_recovers_and_publishes_only_trigger(
    connection_factory, tenant, recover, revoke, monkeypatch
):
    app, _, viewer = staged(
        connection_factory,
        tenant,
        (),
        write_capabilities=frozenset({RunCapability.OBJECT_STATE, RunCapability.GOAL}),
    )
    ledger = _ledger(connection_factory, tenant)
    ledger.append_document_revision(
        normalize_document(
            _occurrence(
                tenant,
                _entitlement(str(viewer.principal_id)),
                blocks=_section_blocks(
                    ("Setup", SOURCE + "\n```\nunfinished setup"),
                    ("Tests", "```\n" + SOURCE + "\nTest results. " * 300),
                    ("Recovery", "Project Lantern recovery notes."),
                ),
            ).model_copy(
                update={
                    "attributes": (("native_signal_type", "architecture_decisions.adr.decision"),)
                }
            )
        ),
        "three-sections",
    )
    manifest = ledger.document_manifest(
        tenant, SourceInstanceId("knowledge-docs"), "annual-plan", viewer
    )
    assert len(manifest.sections) == 3
    ids = tuple(s.evidence_id for s in manifest.sections)
    for event in ledger.claim_document_outbox(
        tenant, "fixture", 10, datetime(2027, 1, 1, tzinfo=UTC)
    ):
        ledger.acknowledge_document_outbox(tenant, event.event_id, "fixture")
    # The shared runner consumes held routes; ordinary document intake defaults to ready.
    with connection_factory() as c:
        c.execute(
            "UPDATE evidence.route_outbox SET identity_ready=false, "
            "identity_command_id='fixture-held' WHERE evidence_id=ANY(%s)",
            (list(ids),),
        )
    calls = []
    initial_reads = []
    incremental_reads = []
    prepare = app.semantic_loop._read_initial_object_state

    def counted(*args, **kwargs):
        if kwargs.get("previous_snapshot") is None:
            initial_reads.append(True)
        else:
            incremental_reads.append(kwargs["previous_snapshot"])
        return prepare(*args, **kwargs)

    monkeypatch.setattr(app.semantic_loop, "_read_initial_object_state", counted)
    advances = []
    advance_snapshots = []
    advance = app.semantic_loop.advance_identity_context

    def advancing(request, prepared, **acquisitions):
        advances.append(request)
        advance_snapshots.append(prepared.state.object_state_snapshot)
        return advance(request, prepared, **acquisitions)

    monkeypatch.setattr(app.semantic_loop, "advance_identity_context", advancing)

    class Model(AtomicProposalModel):
        supports_document_section_reads = True

        def propose_atomic_joint_batch(
            self, request, sources, search, lookup, current, **callbacks
        ):
            calls.append(True)
            initial = reconciliation_request(request, identity_pending=True)
            seed = initial.trigger_evidence_handles[0].token
            item = next(e for e in initial.evidence if e.handle.token == seed)
            assert item.section_ordinal == 1 and item.section_count == 3
            rounds = request.remaining_search_rounds
            read = callbacks["read_document_sections"]
            with pytest.raises(ValueError, match="unique issued"):
                read(("h_unissued",))
            before_read = len(initial_reads)
            before_increment = len(incremental_reads)
            result, turn = read((seed,))
            assert len(initial_reads) == before_read
            if recover and len(calls) > 1:
                assert len(incremental_reads) == before_increment
            else:
                assert len(incremental_reads) == before_increment + 1
                assert incremental_reads[-1] is advance_snapshots[-1]
            assert turn == app.semantic_loop.preview_identity_turn(
                advances[-1], retain_issued_state_entries=True
            )
            second = result["sections"][0]["adjacent_evidence"][0]
            assert len(result["sections"][0]["adjacent_evidence"]) == 1
            assert turn.remaining_search_rounds == rounds
            assert turn.context.trigger == request.context.trigger
            visible = {
                e.handle.token: e
                for e in reconciliation_request(turn, identity_pending=True).evidence
            }
            assert visible[second].section_ordinal == 2
            assert "Test results" in visible[second].content
            if recover and len(calls) == 1:
                raise RuntimeError("interrupt after document read")
            if recover:
                assert second in {e.handle.token for e in initial.evidence}
            result, turn = read((second,))
            visible = {
                e.handle.token: e
                for e in reconciliation_request(turn, identity_pending=True).evidence
            }
            assert {
                visible[h].section_ordinal for h in result["sections"][0]["adjacent_evidence"]
            } == {1, 3}
            proposal = super().propose_atomic_joint_batch(
                turn, sources, search, lookup, current, **callbacks
            )
            # Publication may cite read context, while only section one's route is consumed.
            proposal["response"]["objects"][0]["beliefs"][0]["basis_evidence_handles"] = [second]
            return proposal

    model = Model()
    if recover:
        with pytest.raises(RuntimeError, match="interrupt after document read"):
            SharedIdentityBatchRunner(app, model, CONFIG).run(viewer, ids[:1])
    if revoke:
        ledger.append_document_entitlement(
            tenant,
            SourceInstanceId("knowledge-docs"),
            "annual-plan",
            _entitlement("other-reader", observed_at=datetime(2026, 8, 13, tzinfo=UTC)),
            "revoke-recovery",
        )
        with pytest.raises(ValueError, match="shared source no longer visible"):
            SharedIdentityBatchRunner(app, model, CONFIG).run(viewer, ids[:1])
        assert len(calls) == 1
        with connection_factory() as c:
            assert (
                c.execute(
                    "SELECT count(*) FROM evidence.route_outbox WHERE status <> 'pending'"
                ).fetchone()[0]
                == 0
            )
        return
    result = SharedIdentityBatchRunner(app, model, CONFIG).run(viewer, ids[:1])
    assert result.acknowledged
    with connection_factory() as c:
        rows = c.execute(
            "SELECT evidence_id,status FROM evidence.route_outbox WHERE evidence_id=ANY(%s)",
            (list(ids),),
        ).fetchall()
    by_id = dict(rows)
    assert by_id[str(ids[0])] == "published"
    assert all(by_id[str(i)] == "pending" for i in ids[1:])
