"""Explicit State read recipes belong to native sparse request issuance."""

from types import SimpleNamespace

import pytest

from fyralis.app.shared_identity_batch import _BatchSession
from fyralis.foundation import EvidenceId, HandleKind, ObjectId
from fyralis.retrieval import make_run_handle
from tests.support.app_shared_identity_batch import CONFIG
from tests.support.objects_postgres_registry import _principal
from tests.support.providers_native_belief_search import native_turn


@pytest.mark.parametrize(
    ("mode", "selectors", "explicit"),
    [
        ("native", True, True),
        ("rebased", True, False),
        ("native", False, False),
    ],
)
def test_state_read_pairs_follow_the_same_mode_as_direct_owner_seeds(mode, selectors, explicit):
    turn = native_turn()
    context = turn.context
    tenant, snapshot = context.tenant_id, context.snapshot
    source, owner = EvidenceId("ev-source"), ObjectId("o-project-lantern")
    evidence = make_run_handle(tenant, snapshot, HandleKind.EVIDENCE, str(source))
    object_handle = make_run_handle(tenant, snapshot, HandleKind.OBJECT, str(owner))
    context = context.model_copy(
        update={
            "trigger": context.trigger.model_copy(
                update={
                    "evidence_handle": evidence,
                    "evidence_handles": (evidence,),
                }
            ),
            "visible_evidence": (
                context.visible_evidence[0].model_copy(
                    update={
                        "handle": evidence,
                        "bound_object_handles": (object_handle,),
                    }
                ),
            ),
            "resolved_objects": (
                context.resolved_objects[0].model_copy(
                    update={
                        "handle": object_handle,
                    }
                ),
            ),
        }
    )
    expose = []
    recipe = [(source, owner)]
    session = SimpleNamespace(
        _bootstrap_context=context,
        snapshot=snapshot,
        _context_preparation=None,
        _prepared_request_inputs=None,
        app=SimpleNamespace(
            retrieval=SimpleNamespace(expose=lambda *args: expose.append(args)),
            normal_write_capabilities=turn.capabilities,
        ),
        tenant=tenant,
        principal=_principal(tenant),
        bootstrap=SimpleNamespace(object_ids=(owner,)),
        document_read_evidence_ids=set(),
        searches=[],
        _lookup_state_reads=recipe.copy(),
        runner=SimpleNamespace(identity_selectors=selectors, execution_mode=mode, config=CONFIG),
        _state_context_object_ids=(owner,),
        lookups={},
        refs={},
        candidate_selectors={},
        goal_lookups=(),
        inquiry_lookup_ids=set(),
        investigation_selections=(),
        retained_state_entry_handles=[],
    )
    request = _BatchSession.request(session)
    assert request.state_read_selections == (tuple(recipe) if explicit else ())
    assert request.direct_state_object_ids == ((owner,) if explicit else ())
    assert session._lookup_state_reads == recipe  # Saved read intent remains available to recovery.
    assert len(expose) == 1 and expose[0] == (tenant, session.principal, context)
    assert request.context == context and request.principal == session.principal
