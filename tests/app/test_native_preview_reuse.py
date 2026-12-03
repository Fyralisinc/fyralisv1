"""Actual native phase census: owned PostgreSQL data, injected transport, no model calls."""

import json
import time
from collections import Counter
from contextlib import contextmanager
from functools import wraps
from pathlib import Path

import pytest

from fyralis.app.shared_identity import SharedIdentitySource
from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner, _BatchSession
from fyralis.objects import IdentityService
from fyralis.providers import CodexCliProvider
from fyralis.semantic_loop.runtime import SemanticLoop
from fyralis.workflows.shared_identity import SharedIdentitySessions
from tests.app.test_native_staging_full_flow import (
    test_native_stage_amend_publication_and_cold_replay_bound_total_work as full_flow,
)


@pytest.mark.parametrize("reintroduce_reload", (False, True), ids=("scale", "reload_mutation"))
def test_native_drafts_have_no_writers_and_publication_reuses_applied_identity(
    connection_factory,
    tenant,
    monkeypatch,
    record_property,
    reintroduce_reload,
):
    phases, stack = [], []
    calls = Counter()
    tracking = [False]
    if reintroduce_reload:
        advance = _BatchSession.advance

        def reload_applied_source(self, ref, source):
            source = SharedIdentitySource(
                self.app.identities,
                self.principal,
                self.refs[ref],
                source.command,
                as_of_sequence=self.snapshot.evidence_cutoff_sequence,
                on_demand_candidates=self.runner.identity_selectors,
            )
            return advance(self, ref, source)

        monkeypatch.setattr(_BatchSession, "advance", reload_applied_source)

    @contextmanager
    def span(name):
        parent = stack[-1] if stack else None
        stack.append(name)
        before = calls.copy()
        calls[name] += 1
        started = time.perf_counter()
        try:
            yield
        finally:
            phases.append(
                {
                    "phase": name,
                    "parent": parent,
                    "seconds": time.perf_counter() - started,
                    "work": dict(calls - before),
                }
            )
            stack.pop()

    def instrument(cls, name):
        original = getattr(cls, name)

        @wraps(original)
        def timed(*args, **kwargs):
            if (
                cls is SharedIdentityBatchRunner
                and name == "_run_atomic_native"
                and isinstance(args[0].model, CodexCliProvider)
            ):
                # The fixture publishes baseline knowledge before its native author.
                # Count the operation under qualification, not that separate seed.
                tracking[0] = True
            if not tracking[0]:
                return original(*args, **kwargs)
            with span(f"{cls.__name__}.{name}"):
                return original(*args, **kwargs)

        monkeypatch.setattr(cls, name, timed)

    for cls, method in (
        (SharedIdentityBatchRunner, "_run_atomic_native"),
        (SharedIdentityBatchRunner, "_check_atomic_native"),
        (SharedIdentityBatchRunner, "_admit_atomic_native"),
        (_BatchSession, "apply"),
        (_BatchSession, "prepare_turn"),
        (_BatchSession, "restore_prefix"),
        (_BatchSession, "save_recovery"),
        (SemanticLoop, "validate_prepared_identity_proposal"),
        (IdentityService, "prepare"),
        (IdentityService, "apply_prepared"),
    ):
        instrument(cls, method)
    original_conversation = SemanticLoop.conversation

    @contextmanager
    def conversation(*args, **kwargs):
        if not tracking[0]:
            with original_conversation(*args, **kwargs) as current:
                yield current
            return
        with (
            span("SemanticLoop.conversation_and_writers"),
            original_conversation(*args, **kwargs) as current,
        ):
            yield current

    monkeypatch.setattr(SemanticLoop, "conversation", conversation)
    original_recovery = SharedIdentitySessions.record_recovery

    @wraps(original_recovery)
    def recovery(self, tenant, batch_id, value):
        if not tracking[0]:
            return original_recovery(self, tenant, batch_id, value)
        with span("SharedIdentitySessions.record_recovery"):
            calls["recovery_json_bytes"] += len(json.dumps(value).encode())
            return original_recovery(self, tenant, batch_id, value)

    monkeypatch.setattr(SharedIdentitySessions, "record_recovery", recovery)
    try:
        # Actual rejected/accepted drafts and Goal-only amendment run no writer;
        # one acknowledged proposal publishes, then cold replay performs no work.
        full_flow(
            connection_factory,
            tenant,
            monkeypatch,
            "create_reads" if reintroduce_reload else "scale_search",
            record_property,
        )
    finally:
        result = {
            "phases": phases,
            "counts": dict(calls),
            "scope": "Primary native operation; fixture seeding excluded; no live provider.",
        }
        directory = Path("artifacts/assimilation-core-simplification-20261028/native")
        directory.mkdir(parents=True, exist_ok=True)
        stem = "reload-mutation-phases" if reintroduce_reload else "native-scale-phases"
        filename = f"{stem}-{time.time_ns()}.json"
        (directory / filename).write_text(json.dumps(result, indent=2))
        record_property("native_preview_phase_receipt", str(directory / filename))
        record_property("native_preview_phase_census", json.dumps(result))
    applications = [phase for phase in phases if phase["phase"] == "_BatchSession.apply"]
    assert len(applications) == 1
    assert calls["SharedIdentityBatchRunner._admit_atomic_native"] == 1
    assert calls["SemanticLoop.conversation_and_writers"] == 1
    checks = [
        phase
        for phase in phases
        if phase["phase"] == "SharedIdentityBatchRunner._check_atomic_native"
    ]
    assert len(checks) == (2 if reintroduce_reload else 3)
    for phase in checks:
        for forbidden in (
            "_BatchSession.apply",
            "_BatchSession.restore_prefix",
            "IdentityService.prepare",
            "IdentityService.apply_prepared",
            "SemanticLoop.conversation_and_writers",
        ):
            assert not phase["work"].get(forbidden, 0), phase

    def assert_no_duplicate_receipt_read():
        for phase in applications:
            work = phase["work"]
            assert (
                work.get("IdentityService.prepare", 0) <= work["IdentityService.apply_prepared"]
            ), ("applied identity was reloaded", phase)

    if reintroduce_reload:
        # The deliberately restored redundant read still produces the same canonical
        # publication/replay above. Only the primitive-work assertion catches it.
        with pytest.raises(AssertionError, match="applied identity was reloaded"):
            assert_no_duplicate_receipt_read()
    else:
        assert_no_duplicate_receipt_read()
        assert calls["IdentityService.apply_prepared"] == 30
    # Canonical identity acceptance and unpublished draft custody still persist recovery.
    assert calls["SharedIdentitySessions.record_recovery"] > 0


@pytest.mark.parametrize("invalidated", ("support", "prefix", "rollback"))
def test_reused_identity_output_still_requires_current_visible_durable_checkpoint(
    connection_factory,
    tenant,
    monkeypatch,
    invalidated,
):
    from types import SimpleNamespace

    from fyralis.foundation import RunId
    from fyralis.objects import IdentityModelOutput, IdentityValidationError
    from tests.app.test_atomic_joint_validator import SOURCE
    from tests.support.app_shared_identity_batch import decision, staged

    app, ids, viewer = staged(connection_factory, tenant, (SOURCE,))
    snapshot = app.retrieval.freeze_snapshot(tenant, viewer, RunId("checkpoint-proof"))

    def source():
        return SharedIdentitySource(
            app.identities,
            viewer,
            ids[0],
            "reused-output",
            as_of_sequence=snapshot.evidence_cutoff_sequence,
            on_demand_candidates=True,
        )

    prepared = source()
    prepared.lookup(("Project Lantern",))
    decisions = IdentityModelOutput.model_validate_json(
        json.dumps(
            {
                "proposals": [decision("create", "Project Lantern", SOURCE)],
            }
        )
    )
    if invalidated == "rollback":
        with (
            pytest.raises(RuntimeError, match="preview interruption"),
            app.database_scope.publication(repeatable_read=True),
        ):
            prepared.apply(decisions)
            raise RuntimeError("preview interruption")
    else:
        prepared.apply(decisions)
    assert prepared.accepted_output is not None
    # This is deliberately the real accepted object retained in Python after apply.
    # The removed extra source construction must never turn it into durable authority.
    session = SimpleNamespace(
        app=app,
        tenant=tenant,
        principal=viewer,
        snapshot=snapshot,
        accepted={},
        mappings={},
        pending={},
        issues={},
        issued=set(),
    )
    if invalidated == "support":
        read = app.evidence.get
        monkeypatch.setattr(
            app.evidence,
            "get",
            lambda tenant, evidence, principal: (
                None if evidence == ids[0] else read(tenant, evidence, principal)
            ),
        )
    elif invalidated == "prefix":
        session.snapshot = snapshot.model_copy(
            update={
                "object_cutoff_version": snapshot.object_cutoff_version + 1,
            }
        )
    before = session.snapshot
    with pytest.raises(IdentityValidationError, match="checkpoint"):
        _BatchSession.advance(session, "S1", prepared)
    assert session.snapshot == before and session.accepted == {} and session.mappings == {}
    if invalidated == "rollback":
        stale_ids = prepared.result.created_object_ids
        assert app.objects.get(tenant, stale_ids[0], viewer) is None
        recovered = source()
        assert recovered.result is None and recovered.accepted_output is None
        recovered.apply(decisions)
        # Identity command IDs are deterministic. The same UUID becomes valid only
        # after the fresh writer creates its row and durable authorized checkpoint.
        assert recovered.result.created_object_ids == stale_ids
        _BatchSession.advance(session, "S1", recovered)
        assert session.mappings["S1"]["N1"] == recovered.result.created_object_ids[0]


def test_wire_correction_rolls_back_recovery_with_writers_then_recovers_once(
    connection_factory,
    tenant,
    monkeypatch,
):
    from fyralis.objects import IdentityModelOutput, IdentityValidationError
    from tests.app.test_atomic_joint_validator import AtomicProposalModel
    from tests.app.test_identity_binding_corrections import proposal, wire
    from tests.support.app_shared_identity_batch import CONFIG, decision, staged

    text = (
        "Project Lantern and Project Beacon are continuing projects. "
        "our delivery milestone is August 7."
    )
    app, ids, viewer = staged(connection_factory, tenant, (text,))
    captured = []

    class CapturedSession(Exception):
        pass

    class CaptureRunner(SharedIdentityBatchRunner):
        def prepare_context(self, session):
            captured.append(session)
            raise CapturedSession

    runner = CaptureRunner(app, AtomicProposalModel(), CONFIG)
    with pytest.raises(CapturedSession):
        runner.run(viewer, ids)
    (session,) = captured
    initial = SharedIdentitySource(
        app.identities,
        viewer,
        ids[0],
        session.command("S1"),
        as_of_sequence=session.snapshot.evidence_cutoff_sequence,
        on_demand_candidates=True,
    )
    initial.lookup(("Project Lantern", "Project Beacon"))
    first = decision("create", "Project Lantern", text)
    second = {
        **decision("create", "Project Beacon", text),
        "local_id": "N2",
        "name": "Project Beacon",
    }
    initial.apply(
        IdentityModelOutput.model_validate_json(
            json.dumps(
                {
                    "proposals": [first, second, decision("match", "our", text, ("N1",))],
                }
            )
        )
    )
    session.advance("S1", initial)
    session.ready = True
    session.save_recovery()
    saved = runner.sessions.load(tenant, session.batch_id)
    writes = []
    record = runner.sessions.record_recovery

    def recovery(*args):
        writes.append(args[-1])
        return record(*args)

    monkeypatch.setattr(runner.sessions, "record_recovery", recovery)
    correction = wire([proposal("match", "our", target="S1/N2")])
    with (
        pytest.raises(RuntimeError, match="preview rolls back"),
        app.database_scope.publication(repeatable_read=True),
    ):
        assert session.apply(correction)["state_ready"]
        assert len(writes) >= 2
        raise RuntimeError("preview rolls back")
    assert runner.sessions.load(tenant, session.batch_id) == saved
    with pytest.raises(IdentityValidationError, match="checkpoint"):
        app.identities.checkpoint(tenant, viewer, session.corrections[0]["command"])
    # Reconstruct from durable original receipts, then perform the same correction.
    from fyralis.retrieval import RetrievalSnapshot

    restored = _BatchSession(
        runner,
        viewer,
        ids,
        session.batch_id,
        session.bootstrap,
        RetrievalSnapshot.model_validate_json(json.dumps(saved["snapshot"])),
        saved,
    )
    restored.restore_prefix()
    writes.clear()
    assert restored.apply(correction)["state_ready"]
    assert len(writes) >= 2
    assert restored.accepted["S1"].accepted_output is not None
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT count(*) FROM objects.identity_runs WHERE status='completed'"
        ).fetchone() == (2,)
        assert connection.execute(
            "SELECT o.canonical_name FROM objects.current_evidence_bindings c "
            "JOIN objects.evidence_binding_decisions b USING (tenant_id,binding_id) "
            "JOIN objects.evidence_binding_objects bo USING (tenant_id,binding_id) "
            "JOIN objects.objects o USING (tenant_id,object_id) WHERE b.mention_text='our'"
        ).fetchall() == [("Project Beacon",)]
