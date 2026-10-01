"""Object lookups refresh only when they add roots beyond the issued State view."""

from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from fyralis.app.shared_identity_batch import _BatchSession
from fyralis.foundation import EvidenceId, ObjectId
from fyralis.objects import IdentityValidationError, ObjectKind
from fyralis.providers import IdentityBatchLookup
from fyralis.retrieval import BootstrapMode, BootstrapRequest
from tests.support.providers_native_belief_search import native_turn


def session_fixture(*, prepared=True, new_root=False):
    turn = native_turn()
    snapshot = turn.context.snapshot
    root = ObjectId("obj_" + "1" * 32)
    candidate_id = ObjectId("obj_" + ("2" if new_root else "1") * 32)
    preview = Mock(
        return_value=SimpleNamespace(
            candidates=(
                SimpleNamespace(
                    object_id=candidate_id, name="Lantern", aliases=(), kind=ObjectKind.PROJECT
                ),
            ),
            checked_candidate_names=("lantern",),
        )
    )
    app = SimpleNamespace(
        database_scope=SimpleNamespace(
            publication=lambda **_: nullcontext(),
            canonical_read_stamp=lambda _: object(),
        ),
        identities=SimpleNamespace(preview_compact=preview),
        objects=SimpleNamespace(object_registry_version=lambda _: snapshot.object_cutoff_version),
        semantic_loop=SimpleNamespace(
            prepare_identity_context=Mock(
                return_value=SimpleNamespace(
                    request=SimpleNamespace(retained_state_entry_handles=()), turn=turn
                )
            )
        ),
    )
    runner = SimpleNamespace(
        app=app,
        identity_selectors=True,
        measure=lambda _: nullcontext(),
        sessions=SimpleNamespace(record_lookup=Mock(), record_recovery=Mock()),
    )
    session = _BatchSession(
        runner,
        SimpleNamespace(tenant_id=turn.context.tenant_id),
        (EvidenceId("source"),),
        "lookup-test",
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=snapshot.scope_id,
            trigger_evidence_ids=(EvidenceId("source"),),
            object_ids=(root,),
        ),
        snapshot,
        {"lookups": {}, "searches": []},
    )
    session.request = Mock(return_value=object())
    if prepared:
        session.turn()
    session.request.reset_mock()
    return session, preview


LOOKUP = IdentityBatchLookup.model_validate_json(
    '{"sources": [{"source": "S1", "names": ["Lantern"]}]}'
)


@pytest.mark.parametrize(
    "case", ["unprepared", "new_root", "new_snapshot", "new_search", "covered"]
)
def test_skip_requires_issued_root_coverage_at_the_same_snapshot(case):
    session, preview = session_fixture(prepared=case != "unprepared", new_root=case == "new_root")
    if case == "new_snapshot":
        session.snapshot = session.snapshot.model_copy(update={"scope_id": "changed-scope"})
    if case == "new_search":
        session.searches.append(object())
    result = session.lookup(LOOKUP)
    assert ("context_delta" in result) is (case == "covered")
    assert preview.call_count == 1
    assert session.request.call_count == (1 if case == "covered" else 0)
    assert result["sources"][0]["candidates"][0]["selector"] == "S1/C1"
    if case == "new_root":
        # Recording a root is not proof the model received its State. Retry must refresh.
        assert "context_delta" not in session.lookup(LOOKUP)
        session.turn()
        assert session.lookup(LOOKUP)["context_delta"] == {}


def test_covered_lookup_checks_candidates_and_frozen_access_every_time():
    session, preview = session_fixture()
    assert session.lookup(LOOKUP)["context_delta"] == {}
    assert session.lookup(LOOKUP)["context_delta"] == {}
    assert preview.call_count == session.request.call_count == 2
    preview.side_effect = IdentityValidationError("trigger not visible")
    with pytest.raises(IdentityValidationError, match="trigger not visible"):
        session.lookup(LOOKUP)
    preview.side_effect = None
    session.request.side_effect = IdentityValidationError("frozen source no longer visible")
    with pytest.raises(IdentityValidationError, match="frozen source no longer visible"):
        session.lookup(LOOKUP)


def test_failed_preparation_never_marks_lookup_coverage():
    session, _ = session_fixture(prepared=False)
    session.app.semantic_loop.prepare_identity_context.side_effect = RuntimeError(
        "preparation failed"
    )
    with pytest.raises(RuntimeError, match="preparation failed"):
        session.turn()
    assert "context_delta" not in session.lookup(LOOKUP)
