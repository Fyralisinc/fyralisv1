"""Cross-boundary failures use real PostgreSQL; no live provider calls."""

import subprocess
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import pytest

from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.app.source_trial import _reserve_company_call
from fyralis.providers import CodexCliConfig, CompanyTrialProvider, PhysicalCallLimitExceeded
from fyralis.semantic_loop import SemanticHostDefect, SemanticRunLeaseLost
from tests.goals.test_goal_runtime import GoalProvider, prepare, request_for
from tests.support.app_shared_identity_batch import CONFIG, TwoSources, staged
from tests.support.providers_codex_cli import _request


@pytest.mark.parametrize("point", ["goal", "terminal"])
def test_publication_failure_rolls_back_state_and_goal_then_replays(connection_factory, point):
    provider = GoalProvider(sibling_state=True)
    app, tenant, viewer, owner, atlas = prepare(connection_factory, provider)
    request = request_for(app, tenant, viewer, owner, atlas, 1)
    delegate = app.semantic_loop._goal_store if point == "goal" else app.semantic_loop._journal

    class Fault:
        fired = False

        def __getattr__(self, name):
            return getattr(delegate, name)

        def apply(self, *args, **kwargs):
            receipt = delegate.apply(*args, **kwargs)
            if not self.fired:
                self.fired = True
                raise RuntimeError("publication seam")
            return receipt

        def mark_terminal(self, *args, **kwargs):
            delegate.mark_terminal(*args, **kwargs)
            if not self.fired:
                self.fired = True
                raise RuntimeError("publication seam")

    if point == "goal":
        app.semantic_loop._goal_store = Fault()
    else:
        app.semantic_loop._journal = Fault()
    with pytest.raises(RuntimeError, match="publication seam"):
        app.semantic_loop.run(request)
    with connection_factory() as connection:
        assert (
            connection.execute(
                "SELECT count(*) FROM semantic_runs.object_local_state_entry_versions"
            ).fetchone()[0]
            == 0
        )
        assert (
            connection.execute("SELECT count(*) FROM semantic_runs.goal_versions").fetchone()[0]
            == 0
        )
    result = app.semantic_loop.run(request)
    assert result.object_state_receipt and result.goal_receipt
    assert len(provider.requests) == 1
    assert app.semantic_loop.run(request).replayed


def test_expired_shared_owner_cannot_write_or_release_new_owner(connection_factory, tenant):
    app, _ids, _viewer = staged(connection_factory, tenant, ("Start Project Lantern.",))
    until = datetime.now(UTC) + timedelta(minutes=5)
    assert app.assimilation_batches.claim_tenant(tenant, "old", until)
    with connection_factory() as connection:
        connection.execute(
            "UPDATE workflow_assimilation.tenant_leases "
            "SET lease_until=clock_timestamp()-interval '1 second' WHERE tenant_id=%s",
            (str(tenant),),
        )
    assert app.assimilation_batches.claim_tenant(tenant, "new", until)
    with (
        app.database_scope.owned(str(tenant), "old"),
        pytest.raises(SemanticRunLeaseLost),
        app.connect() as connection,
    ):
        connection.execute("DELETE FROM evidence.route_outbox")
    app.assimilation_batches.release_tenant(tenant, "old")
    with connection_factory() as connection:
        assert (
            connection.execute(
                "SELECT lease_owner FROM workflow_assimilation.tenant_leases WHERE tenant_id=%s",
                (str(tenant),),
            ).fetchone()[0]
            == "new"
        )
        assert connection.execute("SELECT count(*) FROM evidence.route_outbox").fetchone()[0] == 1


def test_expired_shared_owner_renews_only_when_not_replaced(connection_factory, tenant):
    app, _ids, _viewer = staged(connection_factory, tenant, ("Start Project Lantern.",))
    until = datetime.now(UTC) + timedelta(minutes=5)
    assert app.assimilation_batches.claim_tenant(tenant, "old", until)
    with app.database_scope.owned(str(tenant), "old"):
        with connection_factory() as connection:
            connection.execute(
                "UPDATE workflow_assimilation.tenant_leases "
                "SET lease_until=clock_timestamp()-interval '1 second' WHERE tenant_id=%s",
                (str(tenant),),
            )
        app.database_scope.renew_owned(timedelta(minutes=5))
        with app.connect() as connection:
            assert connection.execute("SELECT 1").fetchone() == (1,)

        with connection_factory() as connection:
            connection.execute(
                "UPDATE workflow_assimilation.tenant_leases SET lease_owner=%s, "
                "lease_until=clock_timestamp()+interval '5 minutes' WHERE tenant_id=%s",
                ("new", str(tenant)),
            )
        with pytest.raises(SemanticRunLeaseLost):
            app.database_scope.renew_owned(timedelta(minutes=5))


def test_shared_tool_resumes_after_host_sleep_without_owner_replacement(connection_factory, tenant):
    app, ids, viewer = staged(
        connection_factory,
        tenant,
        ("Start Project Lantern, our recovery engine.", "Project Lantern's milestone is August 7."),
    )

    class Slept(TwoSources):
        def reconcile_identity_batch(self, *args, **kwargs):
            with connection_factory() as connection:
                connection.execute(
                    "UPDATE workflow_assimilation.tenant_leases "
                    "SET lease_until=clock_timestamp()-interval '1 second' WHERE tenant_id=%s",
                    (str(tenant),),
                )
            return super().reconcile_identity_batch(*args, **kwargs)

    result = SharedIdentityBatchRunner(app, Slept(), CONFIG).run(viewer, ids)
    assert result.batch.status.value == "complete"


def test_shared_tools_restore_ownership_inside_provider_worker_thread(connection_factory, tenant):
    app, ids, viewer = staged(
        connection_factory,
        tenant,
        ("Start Project Lantern, our recovery engine.", "Project Lantern's milestone is August 7."),
    )

    class Threaded(TwoSources):
        def reconcile_identity_batch(self, *args, **kwargs):
            with ThreadPoolExecutor(max_workers=1) as workers:
                return workers.submit(super().reconcile_identity_batch, *args, **kwargs).result()

    result = SharedIdentityBatchRunner(app, Threaded(), CONFIG).run(viewer, ids)
    assert result.batch.status.value == "complete"


def test_expired_shared_owner_records_retryable_host_interruption(connection_factory, tenant):
    app, ids, viewer = staged(
        connection_factory,
        tenant,
        ("Start Project Lantern, our recovery engine.", "Project Lantern's milestone is August 7."),
    )

    class Interrupted(TwoSources):
        def reconcile_identity_batch(self, *args, **kwargs):
            with connection_factory() as connection:
                connection.execute(
                    "UPDATE workflow_assimilation.tenant_leases "
                    "SET lease_until=clock_timestamp()-interval '1 second' WHERE tenant_id=%s",
                    (str(tenant),),
                )
            raise SemanticHostDefect("shared_worker_ownership_lost")

    with pytest.raises(SemanticHostDefect, match="shared_worker_ownership_lost"):
        SharedIdentityBatchRunner(app, Interrupted(), CONFIG).run(viewer, ids)
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT status,last_error_code FROM workflow_assimilation.batches"
        ).fetchone() == ("retryable", "shared_worker_ownership_lost")


def test_interrupted_shared_attempt_is_archived_and_resumes_same_run(connection_factory, tenant):
    app, ids, viewer = staged(
        connection_factory,
        tenant,
        ("Start Project Lantern, our recovery engine.", "Project Lantern's milestone is August 7."),
    )

    class Interrupted(TwoSources):
        interrupted = False

        def reconcile_identity_batch(self, *args, **kwargs):
            if not self.interrupted:
                self.interrupted = True
                raise TimeoutError("injected transport timeout")
            return super().reconcile_identity_batch(*args, **kwargs)

    runner = SharedIdentityBatchRunner(app, Interrupted(), CONFIG)
    with pytest.raises(TimeoutError):
        runner.run(viewer, ids)
    with connection_factory() as connection:
        before = connection.execute(
            "SELECT status,semantic_run_id FROM workflow_assimilation.batches"
        ).fetchone()
        assert before[0] == "retryable"
    result = runner.run(viewer, ids)
    assert result.batch.status.value == "complete"
    assert result.batch.current_attempt.semantic_run_id == before[1]
    with connection_factory() as connection:
        saved = connection.execute(
            "SELECT attempt_record->>'status',attempt_record->>'error_code' "
            "FROM workflow_assimilation.batch_interruptions"
        ).fetchall()
        assert saved == [("retryable", "TimeoutError")]


def test_preflight_budget_survives_provider_restart_and_unknown_usage(connection_factory, tmp_path):
    schema = tmp_path / "schema.json"
    schema.write_text("{}")
    response = tmp_path / "response.json"
    command = ("codex", "--output-schema", str(schema), "--output-last-message", str(response))
    from fyralis.foundation import TenantId

    def reserve():
        _reserve_company_call(connection_factory, TenantId("budget"), "a" * 64, 2)

    transports = []

    def transport(*args, **kwargs):
        transports.append(1)
        if len(transports) == 1:
            raise TimeoutError("usage unknown")
        return subprocess.CompletedProcess(command, 0)

    for ordinal in range(3):
        model = CompanyTrialProvider(
            CodexCliConfig(),
            call_limit=2,
            character_limit=100,
            runner=transport,
            reserve_call=reserve,
        )
        model._request = _request()
        if ordinal == 0:
            with pytest.raises(TimeoutError):
                model._call(command, "p", tmp_path, 1)
        elif ordinal == 1:
            model._call(command, "p", tmp_path, 1)
        else:
            with pytest.raises(PhysicalCallLimitExceeded, match="cumulative"):
                model._call(command, "p", tmp_path, 1)
    assert len(transports) == 2


def test_canonical_preview_rejects_unissued_state_without_writes(connection_factory):
    from fyralis.foundation import HandleKind, RunHandle

    provider = GoalProvider(sibling_state=True)
    app, tenant, viewer, owner, atlas = prepare(connection_factory, provider)
    request = request_for(app, tenant, viewer, owner, atlas, 1)
    turn = app.semantic_loop.preview_identity_turn(request)
    response = provider.deliberate(turn)
    state = next(call for call in response.calls if call.tool == "update_object_state")
    bad = state.model_copy(update={"object": RunHandle(kind=HandleKind.OBJECT, token="unissued")})
    errors = app.semantic_loop.validate_identity_proposal(
        request, response.model_copy(update={"calls": (bad,)})
    )
    assert errors
    assert app.semantic_loop.validate_identity_proposal(request, response) == ()
    with connection_factory() as connection:
        assert connection.execute("SELECT count(*) FROM semantic_runs.runs").fetchone()[0] == 0
        assert (
            connection.execute(
                "SELECT count(*) FROM semantic_runs.object_local_state_entry_versions"
            ).fetchone()[0]
            == 0
        )


def test_investigation_is_rolled_back_when_following_state_conflicts(connection_factory):
    from types import SimpleNamespace

    from fyralis.semantic_loop import ObjectLocalStateConflict
    from fyralis.semantic_loop.investigations import (
        InvestigationOpenEffect,
        normalize_investigation_question,
    )
    from fyralis.semantic_loop.runtime import _AdmittedFinalization, _RetryableResponse

    provider = GoalProvider(sibling_state=True)
    app, tenant, viewer, owner, atlas = prepare(connection_factory, provider)
    request = request_for(app, tenant, viewer, owner, atlas, 1)
    app.journal.begin_or_load(request)
    source = app.retrieval.expose(tenant, viewer, request.context).evidence[0].evidence_id
    question = "What remains before Atlas launches?"
    opening = InvestigationOpenEffect(
        effect_ordinal=1,
        question=question,
        normalized_question=normalize_investigation_question(question),
        materiality="Launch readiness remains uncertain.",
        resolution_need="Read the launch checklist.",
        focus_object_ids=(atlas.object_id,),
        seed_evidence_ids=(source,),
    )

    class ConflictingState:
        def apply_effects(self, *args, **kwargs):
            raise ObjectLocalStateConflict("injected after inquiry publication")

    app.semantic_loop._object_state_store = ConflictingState()
    plan = _AdmittedFinalization(
        None, (SimpleNamespace(),), (), (opening,), (), True, frozenset({source}), False
    )
    state = SimpleNamespace(investigation_activation=SimpleNamespace(expired_investigation_ids=()))
    with (
        pytest.raises(_RetryableResponse, match="object_state_changed"),
        app.database_scope.publication(),
    ):
        app.semantic_loop._apply_finalization(request, state, plan)
    with connection_factory() as connection:
        assert (
            connection.execute("SELECT count(*) FROM semantic_runs.investigations").fetchone()[0]
            == 0
        )
        assert (
            connection.execute(
                "SELECT count(*) FROM semantic_runs.investigation_opening_admissions"
            ).fetchone()[0]
            == 0
        )


def test_shared_model_receives_canonical_validation_on_accepted_identity(
    connection_factory, tenant
):
    from fyralis.semantic_loop import compile_reconciliation, reconciliation_request

    app, ids, viewer = staged(
        connection_factory,
        tenant,
        ("Start Project Lantern, our recovery engine.", "Project Lantern's milestone is August 7."),
    )

    class Checked(TwoSources):
        supports_proposal_validation = True
        checked = False

        def reconcile_identity_batch(
            self, request, sources, search, apply, lookup, current, validate_proposal=None
        ):
            output = super().reconcile_identity_batch(
                request, sources, search, apply, lookup, current
            )
            response = compile_reconciliation(reconciliation_request(current()), output)
            assert validate_proposal is not None
            assert validate_proposal(response) == ()
            self.checked = True
            return output

    model = Checked()
    result = SharedIdentityBatchRunner(app, model, CONFIG).run(viewer, ids)
    assert model.checked and result.batch.status.value == "complete"


def test_shared_mandatory_overflow_is_terminal_before_provider(
    connection_factory, tenant, monkeypatch
):
    from fyralis.retrieval import RetrievalBudgetExceeded

    app, ids, viewer = staged(connection_factory, tenant, ("Start Project Lantern.",))
    model = TwoSources()

    def overflow(*args, **kwargs):
        raise RetrievalBudgetExceeded("mandatory trigger cannot fit")

    monkeypatch.setattr(app.retrieval, "bootstrap", overflow)
    runner = SharedIdentityBatchRunner(app, model, CONFIG)
    with pytest.raises(RetrievalBudgetExceeded):
        runner.run(viewer, ids)
    assert model.calls == 0
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT status,last_error_code FROM workflow_assimilation.batches"
        ).fetchone() == ("failed", "RetrievalBudgetExceeded")
        assert (
            connection.execute(
                "SELECT lease_owner FROM workflow_assimilation.tenant_leases WHERE tenant_id=%s",
                (str(tenant),),
            ).fetchone()[0]
            is None
        )
