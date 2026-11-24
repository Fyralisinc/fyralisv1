"""Immutable import membership is distinct from pending, published and historical work."""

import hashlib
from datetime import timedelta

import pytest

from fyralis.app.source_trial import (
    TrialImportLimitsV1,
    TrialLiveThinkControllerV1,
    TrialScriptedThinkControllerV1,
    TrialSourceImportError,
    TrialSourceImporterV1,
    TrialThinkControlsV1,
    TrialThinkNoWorkReceiptV1,
    TrialThinkPlannerV1,
)
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock
from tests.support.app_source_trial_postgres import _slack_observation, _spool
from tests.support.ingestion_trial_adapter import notion_observation


def _stage(connect, instant, root):
    old = notion_observation()
    old = old.model_copy(
        update={
            "payload": old.payload.model_copy(
                update={
                    "blocks": (
                        *old.payload.blocks,
                        old.payload.blocks[0].model_copy(
                            update={"block_id": "safety", "text": "Safety"}
                        ),
                        old.payload.blocks[1].model_copy(
                            update={
                                "block_id": "safety-body",
                                "text": "The independent safety baseline is unchanged.",
                            }
                        ),
                    )
                }
            )
        }
    )
    spool = _spool(root / "document", (old,))
    importer = TrialSourceImporterV1(connect, clock=FrozenClock(instant))
    receipt = importer.run((spool,), root / "first.json")
    assert receipt.evidence_count == 2
    ledger = EvidenceLedger(connect, clock=FrozenClock(instant))
    claimed = ledger.claim_outbox(
        receipt.tenant_id, "route-lifecycle", 100, instant + timedelta(hours=1)
    )
    assert len(claimed) == 2
    return importer, spool, receipt, ledger, claimed


def _ack(ledger, receipt, claimed):
    for event in claimed:
        ledger.acknowledge_outbox(receipt.tenant_id, event.event_id, "route-lifecycle")


def _digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_published_document_reimport_preserves_old_receipt_and_has_zero_pending_work(
    connection_factory, instant, tmp_path
):
    importer, spool, original, ledger, claimed = _stage(connection_factory, instant, tmp_path)
    original_bytes = (tmp_path / "first.json").read_bytes()
    _ack(ledger, original, claimed)
    replay = importer.run((spool,), tmp_path / "after-publication.json")
    assert replay.evidence_count == replay.published_evidence_count == 2
    assert replay.pending_routes == replay.planned_batches == 0
    assert importer.run((spool,), tmp_path / "first.json") == original
    assert (tmp_path / "first.json").read_bytes() == original_bytes
    with connection_factory() as connection:
        assert connection.execute("SELECT count(*) FROM evidence.items").fetchone() == (2,)
        assert connection.execute(
            "SELECT status,count(*) FROM evidence.route_outbox GROUP BY status"
        ).fetchall() == [("published", 2)]


def test_published_only_think_is_no_work_and_neither_controller_dispatches(
    connection_factory, instant, tmp_path
):
    importer, spool, original, ledger, claimed = _stage(connection_factory, instant, tmp_path)
    _ack(ledger, original, claimed)
    imported = tmp_path / "consumed.json"
    receipt = importer.run((spool,), imported)
    preflight = tmp_path / "no-work.json"
    plan = TrialThinkPlannerV1(connection_factory).freeze(
        imported,
        _digest(imported),
        TrialThinkControlsV1(assimilation_batch_size=receipt.assimilation_batch_size),
        preflight,
    )
    assert isinstance(plan, TrialThinkNoWorkReceiptV1)
    assert plan.reason == "already_published" and plan.published_evidence_count == 2
    assert plan.historical_evidence_count == 0 and not plan.batches
    assert plan.pending_route_count == plan.physical_call_ceiling == plan.physical_calls == 0
    assert plan.model_calls_external == plan.completed_batches == 0
    assert (
        TrialScriptedThinkControllerV1(connection_factory).run(
            preflight, _digest(preflight), tmp_path / "scripted.json", batch_limit=1
        )
        == plan
    )

    class Forbidden:
        def __getattr__(self, name):
            raise AssertionError("NoWork may not read a model or open an allowance: " + name)

    assert (
        TrialLiveThinkControllerV1(connection_factory, model=Forbidden()).run(
            preflight,
            _digest(preflight),
            tmp_path / "live.json",
            data_egress_acknowledged=False,
            acknowledged_physical_call_ceiling=0,
        )
        == plan
    )


def test_mixed_pending_and_published_import_plans_only_actual_pending_members(
    connection_factory, instant, tmp_path
):
    importer, document, original, ledger, claimed = _stage(connection_factory, instant, tmp_path)
    _ack(ledger, original, claimed)
    slack = _spool(tmp_path / "slack", (_slack_observation(1),))
    imported = tmp_path / "mixed.json"
    receipt = importer.run((document, slack), imported)
    assert receipt.evidence_count == 3
    assert receipt.pending_routes == receipt.planned_batches == 1
    assert receipt.published_evidence_count == 2
    assert receipt.pending_routes + receipt.published_evidence_count == receipt.evidence_count
    plan = TrialThinkPlannerV1(connection_factory).freeze(
        imported,
        _digest(imported),
        TrialThinkControlsV1(assimilation_batch_size=receipt.assimilation_batch_size),
        tmp_path / "pending.json",
    )
    assert not isinstance(plan, TrialThinkNoWorkReceiptV1)
    assert plan.evidence_count == plan.pending_route_count == 1
    with connection_factory() as connection:
        pending = {
            row[0]
            for row in connection.execute(
                "SELECT evidence_id FROM evidence.route_outbox WHERE status='pending'"
            )
        }
    assert {member for batch in plan.batches for member in batch.evidence_ids} == pending


@pytest.mark.parametrize("guard", ["missing-current-route", "invalid-container-binding"])
def test_published_category_cannot_hide_missing_route_or_invalid_binding(
    connection_factory, instant, tmp_path, guard
):
    importer, spool, original, ledger, claimed = _stage(connection_factory, instant, tmp_path)
    _ack(ledger, original, claimed)
    with connection_factory() as connection:
        if guard == "missing-current-route":
            connection.execute(
                "DELETE FROM evidence.route_outbox WHERE event_id=%s", (claimed[0].event_id,)
            )
        else:
            connection.execute(
                "UPDATE objects.evidence_binding_decisions "
                "SET resolver_version='invalid-probe' "
                "WHERE resolver_version='trial-source-reference-v1'"
            )
    with pytest.raises(TrialSourceImportError):
        importer.run((spool,), tmp_path / "invalid.json")
    assert not (tmp_path / "invalid.json").exists()


def test_immutable_receipt_replay_rejects_changed_batch_controls(
    connection_factory, instant, tmp_path
):
    importer, spool, original, ledger, claimed = _stage(connection_factory, instant, tmp_path)
    old_bytes = (tmp_path / "first.json").read_bytes()
    _ack(ledger, original, claimed)
    with pytest.raises(TrialSourceImportError):
        importer.run(
            (spool,),
            tmp_path / "first.json",
            limits=TrialImportLimitsV1(
                assimilation_batch_size=original.assimilation_batch_size + 1
            ),
        )
    assert (tmp_path / "first.json").read_bytes() == old_bytes
