"""Native leased SAP history, with ordinary reads and authority changes kept separate."""

from decimal import Decimal

import pytest

from fyralis.evidence import SemanticRoute
from tests.e2e import test_gateway_core_journey as j
from tests.e2e.test_sap_b1_ceo_company import CompanyAuthor, CompanyIdentity, CompanySource


@pytest.fixture
def revision(connection_factory, monkeypatch):
    company = CompanySource(connection_factory, monkeypatch)
    company.records["Invoices"] = company.records["Invoices"][:2]
    company.capture("BusinessPartners")
    company.capture("Invoices")
    actor = company.principal
    model = CompanyAuthor()
    app = j.compose_runtime(
        connection_factory, model, clock=company.clock, identity_model=CompanyIdentity()
    )
    before = company.originals("Invoices")
    for old in (*company.originals("BusinessPartners"), *before):
        app.identities.resolve(
            actor.tenant_id, actor, old.evidence_id, "scope-identity:" + str(old.evidence_id)
        )
    initial = app.assimilation.run_once(actor.tenant_id, actor, "scope-initial", limit=10)
    assert len(initial) == 4 and all(r.acknowledged for r in initial)
    company.records["Invoices"][0]["PaidToDate"] = Decimal("5000.12")
    company.capture("Invoices")
    return company, app, before


def test_leased_history_is_private_and_revocation_is_fresh(revision):
    company, app, before = revision
    actor = company.principal
    events = app.evidence.claim_outbox(
        actor.tenant_id,
        "private-route",
        1,
        company.clock.now() + j.timedelta(minutes=10),
        semantic_route=SemanticRoute.RECONCILE,
    )
    assert len(events) == 1
    event = events[0]
    old, new = event.old_head_evidence_id, event.new_head_evidence_id
    assert app.evidence.get(actor.tenant_id, old, actor) is None
    assert app.evidence.get(actor.tenant_id, new, actor) is not None
    with app.database_scope.reconciliation_revision(
        actor, old, new, {"kind": "route", "id": event.event_id, "owner": "private-route"}
    ):
        assert app.evidence.get(actor.tenant_id, old, actor) is not None
        foreign = actor.model_copy(update={"principal_id": j.PrincipalId("someone-else")})
        assert app.evidence.get(actor.tenant_id, old, foreign) is None
        for item in before:
            if item.evidence_id != old:
                assert app.evidence.get(actor.tenant_id, item.evidence_id, actor) is None
        company.state.set_paused(
            company.current,
            paused=True,
            operator_id="scope-test",
            reason="withdraw",
            now=company.clock.now(),
        )
        assert app.evidence.get(actor.tenant_id, old, actor) is None
        company.state.set_paused(
            company.current,
            paused=False,
            operator_id="scope-test",
            reason="explicit restore",
            now=company.clock.now(),
        )
        assert app.evidence.get(actor.tenant_id, old, actor) is not None
    assert app.evidence.get(actor.tenant_id, old, actor) is None


def test_native_revision_updates_state(revision):
    company, app, _ = revision
    actor = company.principal
    for item in company.originals("Invoices"):
        app.identities.resolve(
            actor.tenant_id, actor, item.evidence_id, "scope-new-identity:" + str(item.evidence_id)
        )
    for _ in range(2):
        assert app.reconciliation.route_evidence_once(actor.tenant_id, actor, "scope-route")
    results = app.reconciliation.work_once(actor.tenant_id, actor, "scope-repair", limit=10)
    assert len(results) == 2 and all(r.scope.status.value == "complete" for r in results)


def _claim_route(company, app):
    actor = company.principal
    events = app.evidence.claim_outbox(
        actor.tenant_id,
        "scope-owner",
        1,
        company.clock.now() + j.timedelta(minutes=10),
        semantic_route=SemanticRoute.RECONCILE,
    )
    assert len(events) == 1
    event = events[0]
    return event, {"kind": "route", "id": event.event_id, "owner": "scope-owner"}


def test_history_requires_live_lease_accepted_custody_and_isolated_context(revision):
    import json
    from concurrent.futures import ThreadPoolExecutor

    company, app, _ = revision
    actor = company.principal
    event, lease = _claim_route(company, app)
    old, new = event.old_head_evidence_id, event.new_head_evidence_id

    def visible():
        return app.evidence.get(actor.tenant_id, old, actor) is not None

    for invalid in (
        {**lease, "owner": "forged"},
        {**lease, "id": "absent"},
        {**lease, "kind": "target", "target": "absent", "generation": 1, "attempt": 1},
    ):
        with app.database_scope.reconciliation_revision(actor, old, new, invalid):
            assert not visible()
    with app.database_scope._revision_purpose("malformed-json"):
        assert not visible()
    with app.database_scope._revision_purpose(json.dumps({"tenant": str(actor.tenant_id)})):
        assert not visible()
    with app.database_scope.reconciliation_revision(actor, old, new, lease):
        assert visible()
        ids = (old, new)
        assert app.evidence.visible_ids(actor.tenant_id, ids, actor) == frozenset(ids)
        assert {e.evidence_id for e in app.evidence.get_many(actor.tenant_id, ids, actor)} == set(
            ids
        )
        # A separate worker thread and a separate runtime do not inherit this purpose.
        with ThreadPoolExecutor(max_workers=1) as pool:
            assert pool.submit(visible).result() is False
        cold = j.compose_runtime(
            company.connect, CompanyAuthor(), clock=company.clock, identity_model=CompanyIdentity()
        )
        assert cold.evidence.get(actor.tenant_id, old, actor) is None
        with (
            pytest.raises(RuntimeError, match="restore historical labels"),
            app.database_scope.publication(),
            app.connect() as db,
        ):
            db.execute(
                "UPDATE evidence.route_authorization_decisions SET authority_snapshot="
                "jsonb_set(authority_snapshot,'{required_compartments}',%s::jsonb) "
                "WHERE tenant_id=%s AND decision='READY_FOR_THINK' "
                "AND authority_snapshot->>'current_head_evidence_id'=%s",
                (json.dumps(["historical-private"]), str(actor.tenant_id), str(old)),
            )
            assert not visible()  # Current successor permission cannot erase old scope labels.
            raise RuntimeError("restore historical labels")
        assert visible()
        with app.database_scope.publication():
            stamp = app.database_scope.publication_token
            with (
                pytest.raises(RuntimeError, match="nested abort"),
                app.database_scope.reconciliation_revision(actor, None, None, lease),
            ):
                assert not visible()
                raise RuntimeError("nested abort")
            assert app.database_scope.publication_token is not stamp
            assert visible()
        # Accepted receipt and the formerly-ready decision are both mandatory.
        for table, column, value in (
            ("ingestion.normalized_delivery_receipts", "evidence_id", str(old)),
            ("evidence.route_authorization_decisions", "grounding_work_id", None),
        ):
            with (
                pytest.raises(RuntimeError, match="restore proof"),
                app.database_scope.publication(),
                app.connect() as db,
            ):
                if value is None:
                    value = db.execute(
                        "SELECT grounding_work_id FROM ingestion.grounding_readiness_work "
                        "WHERE tenant_id=%s AND evidence_id=%s",
                        (str(actor.tenant_id), str(old)),
                    ).fetchone()[0]
                    db.execute(
                        "DELETE FROM evidence.route_authorization_heads WHERE tenant_id=%s "
                        "AND authorization_decision_id IN (SELECT authorization_decision_id "
                        "FROM evidence.route_authorization_decisions WHERE tenant_id=%s "
                        "AND grounding_work_id=%s)",
                        (str(actor.tenant_id), str(actor.tenant_id), value),
                    )
                db.execute(
                    f"DELETE FROM {table} WHERE tenant_id=%s AND {column}=%s",
                    (str(actor.tenant_id), value),
                )
                assert not visible()
                raise RuntimeError("restore proof")
            assert visible()
        with company.connect() as db:
            db.execute(
                "UPDATE evidence.route_outbox SET lease_until=statement_timestamp()-interval '1 second' "
                "WHERE tenant_id=%s AND event_id=%s",
                (str(actor.tenant_id), event.event_id),
            )
        assert not visible()
    assert not visible()
    assert app.evidence.visible_ids(actor.tenant_id, (old, new), actor) == frozenset({new})


def _resolve_new(company, app):
    actor = company.principal
    for item in company.originals("Invoices"):
        app.identities.resolve(
            actor.tenant_id, actor, item.evidence_id, "scope-new-identity:" + str(item.evidence_id)
        )


def _entries(company, app):
    from fyralis.foundation import ObjectId

    actor = company.principal
    owner = ObjectId(
        app.objects.resolve(actor.tenant_id, "C-LAB-01", actor).object_handles[0].token
    )
    with company.connect() as db:
        version = db.execute(
            "SELECT max(state_version) FROM semantic_runs.object_local_state_effects "
            "WHERE tenant_id=%s AND object_id=%s",
            (str(actor.tenant_id), str(owner)),
        ).fetchone()[0]
    state = app.object_states.load_version(actor.tenant_id, actor, owner, version)
    return () if state is None else state.active_entries


def test_cold_recovery_after_committed_state_refresh_has_one_effect(revision):
    company, app, _ = revision
    actor = company.principal
    _resolve_new(company, app)
    for _ in range(2):
        assert app.reconciliation.route_evidence_once(actor.tenant_id, actor, "scope-route")
    coverage = app.reconciliation_store.coverage(actor.tenant_id, actor)
    assert coverage and all(not item.complete for item in coverage)
    foreign = actor.model_copy(update={"compartments": frozenset()})
    assert app.reconciliation_store.coverage(actor.tenant_id, foreign) == ()

    class Crash(RuntimeError):
        pass

    class Fault:
        def hit(self, point):
            if point == "after_semantic_outcome":
                raise Crash("committed before acknowledgement")

    app.reconciliation._fault_injector = Fault()
    with pytest.raises(Crash, match="before acknowledgement"):
        app.reconciliation.work_once(actor.tenant_id, actor, "scope-crash", limit=1)
    before = [(e.entry_id, e.entry_version, e.statement) for e in _entries(company, app)]
    calls = len(app.semantic_loop._model.assimilation_turns)
    assert app.reconciliation_store.coverage(actor.tenant_id, actor)
    with company.connect() as db:
        db.execute(
            "UPDATE workflow_reconciliation.admissions "
            "SET lease_until=statement_timestamp()-interval '1 second' WHERE tenant_id=%s "
            "AND status='running'",
            (str(actor.tenant_id),),
        )
    model = CompanyAuthor()
    cold = j.compose_runtime(
        company.connect, model, clock=company.clock, identity_model=CompanyIdentity()
    )
    results = cold.reconciliation.work_once(actor.tenant_id, actor, "cold-revision", limit=10)
    assert len(results) == 2 and all(r.scope.status.value == "complete" for r in results)
    assert sum(r.replayed for r in results) == 1
    assert len(model.assimilation_turns) == 1  # only the other invoice; committed run replays
    entries = _entries(company, cold)
    changed = next(e for e in entries if "invoice 7101" in e.dimension)
    unchanged = next(e for e in entries if "invoice 7102" in e.dimension)
    assert "NPR 6300.25" in changed.statement
    assert "NPR 2000.00" in unchanged.statement
    assert (changed.entry_id, changed.entry_version, changed.statement) in before
    assert len({e.entry_id for e in entries}) == len(entries)
    assert cold.reconciliation_store.coverage(actor.tenant_id, actor) == ()
    assert cold.reconciliation.work_once(actor.tenant_id, actor, "idle-revision") == ()
    assert len(app.semantic_loop._model.assimilation_turns) == calls


def test_history_migration_preserves_policy_oids_and_reapplies(empty_postgres_database_url):
    from dataclasses import replace
    from pathlib import Path

    import psycopg

    from fyralis.app.migrations import apply_migrations, load_migration_bundle

    root = Path(__file__).parents[2] / "migrations"
    bundle = load_migration_bundle(root)
    relative = "security/033_sap_reconciliation_history.sql"
    previous = replace(
        bundle,
        components=tuple(
            replace(c, migrations=tuple(m for m in c.migrations if m != relative))
            for c in bundle.components
        ),
    )
    query = """SELECT oid,proname,prosecdef,prosrc FROM pg_proc WHERE oid=ANY(ARRAY[
        'evidence.current_document_evidence_visible(text,text,text,text[])'::regprocedure,
        'evidence.document_evidence_visible_at(text,text,text,text[],bigint,bigint)'::regprocedure,
        'evidence.current_native_source_authority_valid(text,text)'::regprocedure]) ORDER BY proname"""
    with psycopg.connect(empty_postgres_database_url) as db:
        apply_migrations(db, previous)
        before = db.execute(query).fetchall()
        apply_migrations(db, bundle)
        after = db.execute(query).fetchall()
        assert [r[:3] for r in before] == [r[:3] for r in after]
        assert all(not r[2] for r in after)
        assert next(r for r in before if r[1] == "current_native_source_authority_valid") == next(
            r for r in after if r[1] == "current_native_source_authority_valid"
        )
        for _ in range(2):
            db.execute((root / relative).read_text())
            assert db.execute(query).fetchall() == after


def test_rejected_no_op_is_corrected_by_later_source_revision(revision):
    from fyralis.semantic_loop import StateEntryRevision

    company, app, _ = revision
    actor = company.principal
    _resolve_new(company, app)
    author = app.semantic_loop._model
    propose = author.assimilate

    def repeat_obsolete_basis(turn):
        response = propose(turn)
        entries = {e.entry: e for state in turn.object_local_states for e in state.entries}
        calls = []
        for call in response.calls:
            if hasattr(call, "revise"):
                revisions = []
                for change in call.revise:
                    previous = entries[change.entry]
                    if "invoice 7101" in previous.dimension:
                        change = StateEntryRevision(
                            entry=previous.entry,
                            support_mode=change.support_mode,
                            statement=previous.statement,
                            basis_evidence_handles=previous.supporting_evidence_handles,
                        )
                    revisions.append(change)
                call = call.model_copy(update={"revise": tuple(revisions)})
            calls.append(call)
        return response.model_copy(update={"calls": tuple(calls)})

    author.assimilate = repeat_obsolete_basis
    for _ in range(2):
        assert app.reconciliation.route_evidence_once(actor.tenant_id, actor, "bad-source-proposal")
    failed = app.reconciliation.work_once(actor.tenant_id, actor, "repeat-source", limit=10)
    assert sum(r.scope.status.value == "failed" for r in failed) == 1
    assert any(
        t.repair_scope and any("changes neither" in issue.code for issue in t.repair_scope.issues)
        for t in author.assimilation_turns
    )
    assert app.reconciliation_store.coverage(actor.tenant_id, actor)
    assert not any("NPR 6300.25" in e.statement for e in _entries(company, app))

    # A fresh accepted successor reopens the existing scope at a new generation.
    # Its predecessor was accepted but never became the entry's State basis.
    company.records["Invoices"][0]["PaidToDate"] = Decimal("7000.12")
    company.capture("Invoices")
    cold = j.compose_runtime(
        company.connect, CompanyAuthor(), clock=company.clock, identity_model=CompanyIdentity()
    )
    _resolve_new(company, cold)
    for _ in range(2):
        assert cold.reconciliation.route_evidence_once(actor.tenant_id, actor, "corrected-source")
    repaired = cold.reconciliation.work_once(actor.tenant_id, actor, "corrected-state", limit=10)
    assert len(repaired) == 2 and all(r.scope.status.value == "complete" for r in repaired)
    entry = next(e for e in _entries(company, cold) if "invoice 7101" in e.dimension)
    assert entry.entry_version == 2 and "NPR 4300.25" in entry.statement
    current = next(
        e for e in company.originals("Invoices") if '"DocEntry":101' in e.candidate.content
    )
    assert entry.basis_evidence_ids == (current.evidence_id,)
    assert cold.reconciliation_store.coverage(actor.tenant_id, actor) == ()
    with company.connect() as db:
        statuses = db.execute(
            "SELECT status FROM workflow_reconciliation.admission_attempts WHERE tenant_id=%s",
            (str(actor.tenant_id),),
        ).fetchall()
    assert ("failed",) in statuses and ("settled",) in statuses


@pytest.mark.parametrize("change", ["pause", "advance"])
def test_authority_change_after_proposal_denies_stale_publication_and_recovers(revision, change):
    company, app, _ = revision
    actor = company.principal
    _resolve_new(company, app)
    for _ in range(2):
        assert app.reconciliation.route_evidence_once(actor.tenant_id, actor, "publication-route")
    author = app.semantic_loop._model
    propose = author.assimilate
    changed = False

    def withdraw_after_read(turn):
        nonlocal changed
        proposal = propose(turn)
        if not changed:
            changed = True
            if change == "pause":
                company.state.set_paused(
                    company.current,
                    paused=True,
                    operator_id="scope-test",
                    reason="authority changed after model read",
                    now=company.clock.now(),
                )
            else:
                company.records["Invoices"][0]["PaidToDate"] = Decimal("7000.12")
                company.capture("Invoices")
        return proposal

    author.assimilate = withdraw_after_read
    with company.connect() as db:
        before = db.execute(
            "SELECT count(*) FROM semantic_runs.object_local_state_effects"
        ).fetchone()[0]
    result = app.reconciliation.work_once(actor.tenant_id, actor, "stale-publication", limit=1)
    assert changed and len(result) == 1 and result[0].scope.status.value != "complete"
    with company.connect() as db:
        assert (
            db.execute("SELECT count(*) FROM semantic_runs.object_local_state_effects").fetchone()[
                0
            ]
            == before
        )
    if change == "pause":
        company.state.set_paused(
            company.current,
            paused=False,
            operator_id="scope-test",
            reason="explicit restore",
            now=company.clock.now(),
        )
        company.records["Invoices"][0]["PaidToDate"] = Decimal("7000.12")
        company.capture("Invoices")
    cold = j.compose_runtime(
        company.connect, CompanyAuthor(), clock=company.clock, identity_model=CompanyIdentity()
    )
    _resolve_new(company, cold)
    for _ in range(2):
        assert cold.reconciliation.route_evidence_once(actor.tenant_id, actor, "fresh-publication")
    repaired = cold.reconciliation.work_once(actor.tenant_id, actor, "fresh-source-state", limit=10)
    assert len(repaired) == 2 and all(r.scope.status.value == "complete" for r in repaired)
    entry = next(e for e in _entries(company, cold) if "invoice 7101" in e.dimension)
    assert entry.entry_version == 2 and "NPR 4300.25" in entry.statement
    assert cold.reconciliation_store.coverage(actor.tenant_id, actor) == ()
