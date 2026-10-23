"""Snapshot-only capture has bootstrap cutoffs without acquiring company material."""

from unittest.mock import patch

import pytest

from fyralis.foundation import FrozenClock, RunId, TenantId
from fyralis.retrieval import (
    BootstrapMode,
    BootstrapRequest,
    RetrievalNotFound,
    RetrievalStaleSnapshot,
)
from tests.retrieval.conftest import commit_evidence, principal


def test_snapshot_capture_matches_bootstrap_and_does_not_acquire_material(
    evidence_ledger, retrieval, tenant, instant
):
    retrieval._clock = FrozenClock(instant)
    commit_evidence(evidence_ledger, tenant, source="freeze", item="first", content="First record.")
    scope = RunId("snapshot-only")
    viewer = principal(tenant)
    expected = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(mode=BootstrapMode.ANSWER, scope_id=scope, question="First record"),
    ).snapshot
    with patch.object(retrieval, "_bounded_bootstrap", side_effect=AssertionError("acquisition")):
        assert retrieval.freeze_snapshot(tenant, viewer, scope) == expected
        with pytest.raises(RetrievalNotFound, match="cross tenants"):
            retrieval.freeze_snapshot(TenantId("different"), viewer, scope)
    commit_evidence(
        evidence_ledger, tenant, source="freeze", item="second", content="Later record."
    )
    current = retrieval.freeze_snapshot(tenant, viewer, scope)
    assert current.evidence_cutoff_sequence > expected.evidence_cutoff_sequence
    assert current.access_scope_digest == expected.access_scope_digest
    other = retrieval.freeze_snapshot(tenant, principal(tenant, "private"), scope)
    assert other.access_scope_digest != current.access_scope_digest


def test_snapshot_capture_retains_bootstrap_backend_omission(
    evidence_ledger, retrieval, tenant, instant
):
    retrieval._clock = FrozenClock(instant)

    class Unavailable:
        def freeze_generation(self, *_):
            raise RuntimeError("backend unavailable")

    retrieval._candidate_backend = Unavailable()
    scope = RunId("snapshot-backend")
    viewer = principal(tenant)
    expected = retrieval.bootstrap(
        tenant, viewer, BootstrapRequest(mode=BootstrapMode.ANSWER, scope_id=scope, question="Read")
    ).snapshot
    assert expected.candidate_backend_omission
    assert retrieval.freeze_snapshot(tenant, viewer, scope) == expected


def test_frozen_cursor_is_validated_without_acquiring_material(evidence_ledger, retrieval, tenant):
    viewer = principal(tenant)
    scope = RunId("saved-goal-cursor")
    saved = retrieval.freeze_snapshot(tenant, viewer, scope)
    commit_evidence(evidence_ledger, tenant, source="cursor", item="new", content="Later record.")
    with patch.object(retrieval, "_bounded_bootstrap", side_effect=AssertionError("acquisition")):
        assert retrieval.freeze_snapshot(tenant, viewer, scope, snapshot=saved) == saved
        for update in (
            {"evidence_cutoff_sequence": saved.evidence_cutoff_sequence + 1000},
            {"access_policy_version": saved.access_policy_version + 1},
            {"access_scope_digest": "another-reader"},
            {"document_entitlement_version": saved.document_entitlement_version + 1},
            {"compiler_version": "unavailable-compiler"},
        ):
            with pytest.raises(RetrievalStaleSnapshot):
                retrieval.freeze_snapshot(
                    tenant, viewer, scope, snapshot=saved.model_copy(update=update)
                )
        # The original authorized cursor still completes after a rejected mistaken cursor.
        assert retrieval.freeze_snapshot(tenant, viewer, scope, snapshot=saved) == saved
