"""Saved v35/v4-v5 receipts remain readable; unfinished old wire requires reassessment."""

import pytest
from psycopg.types.json import Jsonb

from fyralis.providers.native_joint_policy import SEMANTIC_POLICY, VERSION
from fyralis.semantic_loop import SemanticModelPreflightError
from tests.app.test_native_author_contract import _case, _cold, _unchanged_rows


@pytest.mark.parametrize("pending", (False, True))
@pytest.mark.parametrize(
    "author",
    (
        "native-subject-state-v4-single-admission",
        "native-subject-state-v5-host-owned-selections",
        "native-subject-state-v6-source-claim-precision",
        "native-subject-state-v7-source-support-assessment",
        "native-subject-state-v8-media-clarification",
        "native-subject-state-v9-unit-precision",
        "native-subject-state-v10-unit-equivalence",
    ),
)
def test_previous_v35_native_v4_replays_complete_but_preserves_pending_old_wire(
    connection_factory,
    tenant,
    pending,
    author,
):
    def hold(stage):
        if pending and stage == "after_state_commit":
            raise RuntimeError("controlled previous wire checkpoint")

    app, ids, viewer, runner = _case(connection_factory, tenant, fault=hold)
    if pending:
        with pytest.raises(RuntimeError, match="previous wire checkpoint"):
            runner.run(viewer, ids)
    else:
        assert runner.run(viewer, ids).acknowledged
    with connection_factory() as connection:
        batch_id, spec = connection.execute(
            "SELECT batch_id,request_json FROM workflow_assimilation.shared_identity_sessions"
        ).fetchone()
        assert spec["contract"] == "shared-identity-batch-v35-single-admission"
        assert spec["native_author_contract"] == VERSION
        spec["native_author_contract"] = author
        connection.execute(
            "UPDATE workflow_assimilation.shared_identity_sessions SET request_json=%s "
            "WHERE batch_id=%s",
            (Jsonb(spec), batch_id),
        )
    before = _unchanged_rows(connection_factory)
    cold, calls = _cold(app)
    if pending:
        with pytest.raises(SemanticModelPreflightError) as refused:
            cold.run(viewer, ids)
        assert refused.value.error_code == "author_only_contract_requires_reassessment"
    else:
        for _ in range(2):
            replay = cold.run(viewer, ids)
            assert replay.acknowledged and replay.replayed
            assert replay.batch.batch_id == batch_id
        with connection_factory() as connection:
            connection.execute(
                "UPDATE evidence.items SET access_compartments=ARRAY['revoked'] "
                "WHERE tenant_id=%s AND evidence_id=%s",
                (str(tenant), str(ids[0])),
            )
        with pytest.raises(ValueError, match="shared source no longer visible"):
            cold.run(viewer, ids)
        with connection_factory() as connection:
            connection.execute(
                "UPDATE evidence.items SET access_compartments=ARRAY[]::text[] "
                "WHERE tenant_id=%s AND evidence_id=%s",
                (str(tenant), str(ids[0])),
            )
        restored = cold.run(viewer, ids)
        assert restored.acknowledged and restored.replayed
        assert restored.batch.batch_id == batch_id
    assert calls == []
    assert _unchanged_rows(connection_factory) == before


def test_current_author_policy_names_the_host_owned_wire_boundary():
    assert VERSION == "native-subject-state-v14-state-normalization"
    assert "retains unchanged draft siblings" in SEMANTIC_POLICY
    assert "Do not reconstruct sibling lists" in SEMANTIC_POLICY
    assert "draft digests" in SEMANTIC_POLICY
