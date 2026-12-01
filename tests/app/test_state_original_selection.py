"""Issued-belief selection, bounded original acquisition and rollback laws (no SQL)."""

from contextlib import contextmanager
from types import SimpleNamespace

import pytest

from fyralis.app import shared_identity_batch as batch
from fyralis.foundation import EvidenceId, PrincipalContext, RunHandle, TenantId


def _world(monkeypatch, count=9):
    session = batch._BatchSession.__new__(batch._BatchSession)
    session.tenant = TenantId("basis-read")
    session.batch_id = "batch"
    session.principal = PrincipalContext(
        tenant_id=session.tenant,
        principal_id="reader",
        policy_version=1,
    )
    session.snapshot = SimpleNamespace(model_dump=lambda **_: {"snapshot": "frozen"})
    session.document_read_evidence_ids = set()
    session.issued_evidence = set()
    session._issued_source_references = set()
    session.retained_state_entry_handles = ["belief"]
    session._prepared_request_inputs = {"original": True}
    session._document_preparation = None
    control = dict(
        version="v1",
        support=tuple(EvidenceId(f"source_record_{i}") for i in range(count)),
        authorized=True,
        available=True,
        acquisition_failure=False,
    )
    work = dict(turns=0, saves=0, transactions=0)

    @contextmanager
    def publication(**kwargs):
        assert kwargs == {"repeatable_read": True}
        work["transactions"] += 1
        yield

    session.app = SimpleNamespace(database_scope=SimpleNamespace(publication=publication))
    session.fence = lambda: None

    def turn():
        work["turns"] += 1
        if not control["authorized"]:
            raise ValueError("complete State support is no longer visible")
        displayed = SimpleNamespace(
            entry=SimpleNamespace(token="belief"),
            entry_version_id=control["version"],
        )
        current = SimpleNamespace(
            object_local_states=(
                SimpleNamespace(
                    entries=(displayed,) if control["available"] else (),
                ),
            )
        )
        record = SimpleNamespace(
            handle=displayed.entry,
            entry_version_id=control["version"],
            statement="The exact current source-backed answer.",
            full_support_evidence_ids=control["support"],
            corroborating_evidence_ids=(EvidenceId("corroboration-only"),),
        )
        state = SimpleNamespace(
            object_state_snapshot=SimpleNamespace(
                targets=(
                    SimpleNamespace(
                        current=SimpleNamespace(active_entries=(record,)),
                    ),
                )
            )
        )
        session._context_preparation = ("fresh", SimpleNamespace(state=state))
        session._delivered_turn = current
        return current

    def save():
        work["saves"] += 1
        if control["acquisition_failure"]:
            # Fault after the acquisition has mutated both additive ledgers.
            assert session.document_read_evidence_ids and session.issued_evidence
            raise RuntimeError("acquisition failed")

    session.turn = turn
    session.save_recovery = save
    turn()
    monkeypatch.setattr(
        batch,
        "make_run_handle",
        lambda _t, _s, kind, value: RunHandle(
            kind=kind,
            token="evidence:" + value,
        ),
    )
    return session, control, work


def _state(session):
    return (
        session.document_read_evidence_ids.copy(),
        session.issued_evidence.copy(),
        session._context_preparation,
        session._delivered_turn,
        session._issued_source_references.copy(),
        session.retained_state_entry_handles.copy(),
        session._prepared_request_inputs,
        session._document_preparation,
    )


@pytest.mark.parametrize("count", [1, 8, 9, 64, 2048])
def test_selective_pages_exhaust_exact_full_basis_without_corroboration(monkeypatch, count):
    session, control, _ = _world(monkeypatch, count)
    handles = []
    continuation = None
    while True:
        result = session.read_state_originals("belief", continuation)
        assert result["belief"] == "belief"
        assert result["current_answer"] == "The exact current source-backed answer."
        assert result["support_evidence_count"] == count
        assert 1 <= len(result["evidence"]) <= 8
        assert set(result["evidence"]).isdisjoint({"evidence:corroboration-only"})
        assert session.read_state_originals("belief", continuation) == result
        handles.extend(result["evidence"])
        continuation = result["continuation"]
        if result["complete"]:
            assert continuation is None
            break
        assert continuation.startswith("state-originals:")
        assert not any(str(eid) in continuation for eid in control["support"])
    assert handles == ["evidence:" + str(eid) for eid in control["support"]]
    assert len(handles) == len(set(handles))
    assert session.document_read_evidence_ids == set(map(str, control["support"]))


@pytest.mark.parametrize("case", ["foreign-belief", "changed-version", "hidden-support", "gone"])
def test_unknown_stale_and_unauthorized_belief_cannot_acquire(monkeypatch, case):
    session, control, work = _world(monkeypatch)
    belief = "foreign" if case == "foreign-belief" else "belief"
    if case == "changed-version":
        control["version"] = "v2"
    elif case == "hidden-support":
        control["authorized"] = False
    elif case == "gone":
        control["available"] = False
    before = _state(session)
    with pytest.raises(ValueError):
        session.read_state_originals(belief)
    assert _state(session) == before
    assert work["saves"] == 0
    if case == "foreign-belief":
        assert work["turns"] == 1


def test_changed_support_or_scope_rejects_old_continuation_and_current_can_restart(monkeypatch):
    session, control, _ = _world(monkeypatch)
    original = session.read_state_originals("belief")
    continuation = original["continuation"]
    control["support"] = (*control["support"][:-1], EvidenceId("replacement"))
    before = _state(session)
    with pytest.raises(ValueError, match="continuation"):
        session.read_state_originals("belief", continuation)
    assert _state(session) == before
    fresh = session.read_state_originals("belief")
    assert fresh["continuation"] != continuation
    # An opaque choice does not transfer to another batch/principal/snapshot.
    session.batch_id = "other-batch"
    with pytest.raises(ValueError, match="continuation"):
        session.read_state_originals("belief", fresh["continuation"])
    restarted = session.read_state_originals("belief")
    assert restarted["evidence"] == fresh["evidence"]


def test_failed_acquisition_rolls_back_all_session_fields_then_retry_succeeds(monkeypatch):
    session, control, work = _world(monkeypatch)
    before = _state(session)
    control["acquisition_failure"] = True
    with pytest.raises(RuntimeError, match="acquisition failed"):
        session.read_state_originals("belief")
    assert _state(session) == before
    control["acquisition_failure"] = False
    result = session.read_state_originals("belief")
    assert len(result["evidence"]) == 8 and not result["complete"]
    assert work["saves"] == 2


def test_revocation_denies_even_an_already_read_page_then_restoration_recovers(monkeypatch):
    session, control, _ = _world(monkeypatch)
    original = session.read_state_originals("belief")
    control["authorized"] = False
    before = _state(session)
    with pytest.raises(ValueError, match="complete State support"):
        session.read_state_originals("belief")
    assert _state(session) == before
    control["authorized"] = True
    assert session.read_state_originals("belief") == original


def test_cold_reconstructed_session_has_same_opaque_continuation_and_exact_sources(monkeypatch):
    session, _, _ = _world(monkeypatch)
    page = session.read_state_originals("belief")
    cold, _, _ = _world(monkeypatch)
    assert cold.read_state_originals("belief") == page
    assert cold.read_state_originals("belief", page["continuation"]) == (
        session.read_state_originals("belief", page["continuation"])
    )


def test_hashes_whole_support_once_per_read_not_once_per_page(monkeypatch):
    session, _, _ = _world(monkeypatch, 2048)
    calls = []
    digest = batch._digest

    def counted(value):
        calls.append(value)
        return digest(value)

    monkeypatch.setattr(batch, "_digest", counted)
    session.read_state_originals("belief")
    assert sum("support" in value for value in calls) == 1
    assert all(set(value) == {"basis", "offset"} for value in calls[1:])
    assert len(calls) == 257
