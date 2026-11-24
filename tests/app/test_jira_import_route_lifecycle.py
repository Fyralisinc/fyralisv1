"""Native Jira history is preserved without inventing an assimilation route."""

import hashlib
from datetime import timedelta

import pytest

from fyralis.app.source_trial import (
    TrialCanonicalImportReceiptV3,
    TrialSourceImportError,
    TrialThinkControlsV1,
    TrialThinkNoWorkReceiptV1,
    TrialThinkPlannerV1,
)
from fyralis.app.source_trial_jira import JiraTrialSourceImporterV3
from tests.support.app_jira_trial_import_postgres import _observation, _replace, _spool


def _history(connect, instant, tmp_path):
    base = _observation("jira_issue.json")
    latest = _replace(base, updated_at=base.source_updated_at + timedelta(days=2))
    importer = JiraTrialSourceImporterV3(connect)
    current_spool = _spool(tmp_path / "current", (latest,))
    current = importer.run(current_spool, tmp_path / "current.json")
    late_spool = _spool(tmp_path / "late", (base,))
    return importer, base, latest, current, late_spool


def test_late_jira_history_has_bindings_no_route_and_normal_no_work(
    connection_factory, instant, tmp_path
):
    importer, base, latest, _current, late = _history(connection_factory, instant, tmp_path)
    receipt = importer.run(late, tmp_path / "late.json")
    assert receipt.evidence_count == receipt.historical_evidence_count == 1
    assert (
        receipt.pending_routes == receipt.planned_batches == receipt.published_evidence_count == 0
    )
    assert receipt.issue_binding_count == receipt.container_binding_count == 1
    with connection_factory() as c:
        rows = c.execute(
            "SELECT content,revision_key,historical_no_semantic_route FROM evidence.items ORDER BY evidence_sequence"
        ).fetchall()
        head = c.execute("SELECT current_head_revision_key FROM evidence.source_items").fetchone()[
            0
        ]
        routes = c.execute("SELECT count(*) FROM evidence.route_outbox").fetchone()[0]
    assert len(rows) == 2 and routes == 1 and head == latest.provider_revision_id
    assert rows[1][2] and rows[1][1] == base.provider_revision_id
    snapshot = (rows, head, routes)
    old = (tmp_path / "late.json").read_bytes()
    assert importer.run(late, tmp_path / "late.json") == receipt
    assert (tmp_path / "late.json").read_bytes() == old
    plan = TrialThinkPlannerV1(connection_factory).freeze(
        tmp_path / "late.json",
        hashlib.sha256(old).hexdigest(),
        TrialThinkControlsV1(assimilation_batch_size=receipt.assimilation_batch_size),
        tmp_path / "none.json",
    )
    assert isinstance(plan, TrialThinkNoWorkReceiptV1)
    assert plan.reason == "historical_evidence_only" and plan.physical_call_ceiling == 0
    with connection_factory() as c:
        assert (
            c.execute(
                "SELECT content,revision_key,historical_no_semantic_route FROM evidence.items ORDER BY evidence_sequence"
            ).fetchall()
            == snapshot[0]
        )


@pytest.mark.parametrize("fault", ["evidence_appended", "evidence_binding_started"])
def test_late_partial_import_resumes_with_exact_body_and_no_duplicate_route(
    connection_factory, instant, tmp_path, fault
):
    importer, _base, latest, _current, late = _history(connection_factory, instant, tmp_path)

    def fail(stage):
        if stage == fault:
            raise RuntimeError("controlled import interruption")

    with pytest.raises(RuntimeError, match="controlled import interruption"):
        JiraTrialSourceImporterV3(connection_factory, after_stage=fail).run(
            late, tmp_path / "partial.json"
        )
    assert not (tmp_path / "partial.json").exists()
    result = importer.run(late, tmp_path / "partial.json")
    assert result.historical_evidence_count == 1 and result.pending_routes == 0
    with connection_factory() as c:
        assert c.execute("SELECT count(*) FROM evidence.items").fetchone()[0] == 2
        assert c.execute("SELECT count(*) FROM evidence.route_outbox").fetchone()[0] == 1
        assert (
            c.execute("SELECT current_head_revision_key FROM evidence.source_items").fetchone()[0]
            == latest.provider_revision_id
        )


def test_missing_current_jira_route_is_not_mislabeled_historical(
    connection_factory, instant, tmp_path
):
    importer, _base, latest, _current, _late = _history(connection_factory, instant, tmp_path)
    with connection_factory() as c:
        c.execute("DELETE FROM evidence.route_outbox")
    with pytest.raises(TrialSourceImportError):
        importer.run(_spool(tmp_path / "same-current", (latest,)), tmp_path / "missing.json")
    assert not (tmp_path / "missing.json").exists()


def test_mixed_jira_import_preflight_selects_only_exact_routable_members(
    connection_factory, instant, tmp_path
):
    importer, base, _latest, current, _late = _history(connection_factory, instant, tmp_path)
    other = _observation("jira_comment.json")
    mixed = importer.run(_spool(tmp_path / "mixed", (base, other)), tmp_path / "mixed.json")
    assert (
        mixed.evidence_count == 2 and mixed.pending_routes == mixed.historical_evidence_count == 1
    )
    raw = (tmp_path / "mixed.json").read_bytes()
    plan = TrialThinkPlannerV1(connection_factory).freeze(
        tmp_path / "mixed.json",
        hashlib.sha256(raw).hexdigest(),
        TrialThinkControlsV1(assimilation_batch_size=mixed.assimilation_batch_size),
        tmp_path / "mixed-plan.json",
    )
    assert not isinstance(plan, TrialThinkNoWorkReceiptV1)
    members = {e for batch in plan.batches for e in batch.evidence_ids}
    assert len(members) == 1 and members <= set(mixed.evidence_ids)
    assert not members & set(current.evidence_ids)
    # Legacy ordinary receipts remain readable; missing exact IDs cannot hide a changed inventory.
    legacy = current.model_dump_json(exclude={"evidence_ids"})
    assert TrialCanonicalImportReceiptV3.model_validate_json(legacy).historical_evidence_count == 0
