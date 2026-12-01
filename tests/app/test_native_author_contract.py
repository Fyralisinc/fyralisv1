"""Native author semantics are frozen separately from reviewer semantics; no model calls."""

import copy

import pytest
from psycopg.types.json import Jsonb

from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.native_joint_policy import VERSION
from fyralis.semantic_loop import RunCapability, SemanticModelPreflightError
from tests.app.test_atomic_joint_validator import SOURCE, AtomicProposalModel
from tests.app.test_participation_scope import held_rows
from tests.support.app_shared_identity_batch import CONFIG, staged

OLD_REVIEW = "core-goal-participation-v12-source-complete-pursuit-context"
REVIEW_VERSIONS = (
    "current",
    OLD_REVIEW,
    "core-goal-participation-v11-actionable-source-scope",
    None,
)


class NativeAuthor(AtomicProposalModel):
    model_version = "controlled-native-author-contract"
    supports_atomic_joint_staging = True
    requires_core_goal_participation_review = True

    def review_core_goal_participation(self, inputs):
        raise AssertionError("retired core reviewer must not dispatch during contract recovery")


def _case(connect, tenant, *, fault=None, model=None):
    app, ids, viewer = staged(
        connect,
        tenant,
        (SOURCE,),
        write_capabilities=frozenset({RunCapability.OBJECT_STATE, RunCapability.GOAL}),
    )
    model = model or NativeAuthor()
    return app, ids, viewer, SharedIdentityBatchRunner(app, model, CONFIG, fault=fault)


def _legacy_spec(connect, *, old_author=True, review="current"):
    """Represent a historical command in an owned synthetic fixture only."""
    with connect() as connection:
        batch_id, spec = connection.execute(
            "SELECT batch_id,request_json FROM workflow_assimilation.shared_identity_sessions"
        ).fetchone()
        assert spec["native_author_contract"] == VERSION
        spec["contract"] = "shared-identity-batch-v33-acquisition-continuation"
        if old_author:
            spec.pop("native_author_contract")
        else:
            spec["native_author_contract"] = "native-subject-state-v1"
        if review is not None:
            spec["core_goal_participation_contract"] = (
                "core-goal-participation-v13-issued-identity-navigation"
                if review == "current"
                else review
            )
        connection.execute(
            "UPDATE workflow_assimilation.shared_identity_sessions SET request_json=%s "
            "WHERE batch_id=%s",
            (Jsonb(spec), batch_id),
        )


def _unchanged_rows(connect):
    result = held_rows(connect)
    with connect() as connection:
        for table in (
            "objects.objects",
            "objects.evidence_binding_decisions",
            "semantic_runs.object_local_state_effects",
            "semantic_runs.object_local_state_entry_versions",
            "semantic_runs.goal_versions",
        ):
            result[table] = connection.execute(
                f"SELECT to_jsonb(t) FROM {table} t ORDER BY to_jsonb(t)::text"
            ).fetchall()
    return result


def _cold(app):
    calls = []

    def forbidden(*args, **kwargs):
        calls.append(args)
        raise AssertionError("historical receipt/reassessment must not dispatch a model")

    return SharedIdentityBatchRunner(
        app,
        CodexCliProvider(CodexCliConfig(), runner=forbidden, tool_runner=forbidden),
        CONFIG,
    ), calls


@pytest.mark.parametrize("native_staging", (False, True))
def test_author_contract_is_frozen_only_for_native_atomic_staging(
    connection_factory, tenant, native_staging
):
    model = NativeAuthor()
    model.supports_atomic_joint_staging = native_staging
    _app, ids, viewer, runner = _case(connection_factory, tenant, model=model)
    receipt = runner.run(viewer, ids)
    assert receipt.acknowledged
    spec = runner.sessions.load(tenant, receipt.batch.batch_id)["request"]
    assert ("native_author_contract" in spec) == native_staging
    if native_staging:
        assert VERSION == "native-subject-state-v14-state-normalization"
        assert spec["native_author_contract"] == VERSION
        assert spec["contract"] == "shared-identity-batch-v35-single-admission"


@pytest.mark.parametrize(
    "author",
    (
        "native-subject-state-v3-scoped-goal-context",
        "native-subject-state-v2-author-only",
        None,
    ),
)
@pytest.mark.parametrize("pending", (False, True))
def test_previous_v34_native_and_scripted_shapes_replay_or_require_reassessment(
    connection_factory,
    tenant,
    author,
    pending,
):
    def hold(stage):
        if pending and stage == "after_state_commit":
            raise RuntimeError("pending previous v34 command")

    model = NativeAuthor()
    model.supports_atomic_joint_staging = author is not None
    app, ids, viewer, runner = _case(connection_factory, tenant, model=model, fault=hold)
    if pending:
        with pytest.raises(RuntimeError, match="pending previous v34 command"):
            runner.run(viewer, ids)
    else:
        assert runner.run(viewer, ids).acknowledged
    with connection_factory() as connection:
        batch_id, spec = connection.execute(
            "SELECT batch_id,request_json FROM workflow_assimilation.shared_identity_sessions"
        ).fetchone()
        assert spec["contract"] == "shared-identity-batch-v35-single-admission"
        spec["contract"] = "shared-identity-batch-v34-author-only"
        if author is None:
            spec.pop("native_author_contract", None)
        else:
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
    assert calls == []
    assert _unchanged_rows(connection_factory) == before


@pytest.mark.parametrize("review_version", REVIEW_VERSIONS)
def test_completed_pre_author_contract_replays_exact_receipt_with_current_authority(
    connection_factory, tenant, review_version
):
    app, ids, viewer, runner = _case(connection_factory, tenant)
    published = runner.run(viewer, ids)
    assert published.acknowledged and published.batch.status.value == "complete"
    _legacy_spec(connection_factory, review=review_version)
    before = _unchanged_rows(connection_factory)
    cold, calls = _cold(app)
    for _ in range(2):
        replay = cold.run(viewer, ids)
        assert replay.acknowledged and replay.replayed
        assert replay.batch.batch_id == published.batch.batch_id
    assert not calls
    assert _unchanged_rows(connection_factory) == before


@pytest.mark.parametrize(
    "old_author,review_version",
    [(True, value) for value in REVIEW_VERSIONS] + [(False, OLD_REVIEW)],
)
def test_pending_old_semantics_stop_before_claim_or_provider_and_preserve_draft(
    connection_factory, tenant, old_author, review_version
):
    def hold(stage):
        if stage == "after_state_commit":
            raise RuntimeError("controlled pending author checkpoint")

    app, ids, viewer, runner = _case(connection_factory, tenant, fault=hold)
    with pytest.raises(RuntimeError, match="controlled pending author checkpoint"):
        runner.run(viewer, ids)
    _legacy_spec(connection_factory, old_author=old_author, review=review_version)
    before = _unchanged_rows(connection_factory)
    cold, calls = _cold(app)
    with pytest.raises(SemanticModelPreflightError) as rejected:
        cold.run(viewer, ids)
    assert rejected.value.error_code == "author_only_contract_requires_reassessment"
    assert not calls
    assert _unchanged_rows(connection_factory) == before


def test_pre_author_contract_replay_does_not_bypass_revoked_trigger(connection_factory, tenant):
    app, ids, viewer, runner = _case(connection_factory, tenant)
    assert runner.run(viewer, ids).acknowledged
    _legacy_spec(connection_factory)
    with connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['revoked'] "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (str(tenant), str(ids[0])),
        )
    before = _unchanged_rows(connection_factory)
    cold, calls = _cold(app)
    with pytest.raises(ValueError, match="shared source no longer visible"):
        cold.run(viewer, ids)
    assert not calls
    assert _unchanged_rows(connection_factory) == before


def test_native_correction_receives_actual_lookup_source_refs(connection_factory, tenant):
    class CorrectedAuthor(NativeAuthor):
        def propose_atomic_joint_batch(self, *args, **kwargs):
            proposal = super().propose_atomic_joint_batch(*args, **kwargs)
            self.good = copy.deepcopy(proposal)
            proposal["response"]["objects"][0]["object"] = "unissued_owner"
            return proposal

        def review_atomic_joint_proposal(self, request, previous, feedback, **kwargs):
            assert kwargs["lookup_source_refs"] == ("S1",)
            assert callable(kwargs["lookup_batch"])
            self.corrected = True
            return self.good

    model = CorrectedAuthor()
    _app, ids, viewer, runner = _case(connection_factory, tenant, model=model)
    assert runner.run(viewer, ids).acknowledged
    assert model.corrected
