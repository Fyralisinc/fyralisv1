"""Adversarial checks for boundaries shared by native and direct provider surfaces."""

from fyralis.foundation import HandleKind, RunHandle
from fyralis.semantic_loop.admission import IssuedEvidence
from fyralis.semantic_loop.goal_admission import admit_goal_group
from tests.goals.test_goal_admission import issued  # noqa: F401


def test_direct_goal_admission_accepts_issued_nontrigger_support_only(issued):  # noqa: F811
    context, snapshot, call = issued
    historical = RunHandle(kind=HandleKind.EVIDENCE, token="historical")
    context = context.model_copy(
        update={
            "trigger_evidence_handles": call.basis_evidence,
            "evidence": (
                *context.evidence,
                IssuedEvidence(
                    handle=historical,
                    evidence_id="old-source",
                    bound_object_ids=("org", "atlas"),
                ),
            ),
        }
    )
    disposition = admit_goal_group(
        (call.model_copy(update={"basis_evidence": (historical,)}),),
        context,
        snapshot,
        (),
    )
    assert disposition.rejection is None
    assert disposition.operations[0].operation_evidence_ids == ("old-source",)
    unissued = call.model_copy(
        update={
            "basis_evidence": (RunHandle(kind=HandleKind.EVIDENCE, token="unissued"),)
        }
    )
    assert admit_goal_group((unissued,), context, snapshot, ()).rejection is not None


def test_search_expands_goal_scope_and_recovery_pins_catalog_before_later_publication(
    connection_factory,
):
    import pytest

    from fyralis.foundation import RunId
    from fyralis.objects import ObjectKind
    from fyralis.retrieval import BootstrapMode, BootstrapRequest, RetrievalBudget
    from fyralis.semantic_loop import SearchCall, SemanticDisposition, SemanticTurnResponse
    from fyralis.semantic_loop.goals import GoalOperation, GoalUpdateCall
    from tests.goals.test_goal_runtime import prepare, request_for
    from tests.retrieval.conftest import bind_objects, commit_evidence, register_object
    from tests.support.semantic_loop_object_states import _start_run

    class SearchGoalProvider:
        def __init__(self):
            self.requests = []

        def deliberate(self, turn):
            self.requests.append(turn)
            if not turn.search_results:
                assert not turn.goals
                assert "Beacon" not in {
                    item.canonical_name for item in turn.context.resolved_objects
                }
                return SemanticTurnResponse(
                    calls=(SearchCall(questions=("What launch goal does Beacon have for Nova?",)),)
                )
            assert len(turn.goals) == 1
            assert turn.goals[0].desired_state == "Beacon will launch Nova in September."
            return SemanticTurnResponse(
                calls=(
                    GoalUpdateCall(
                        operation="revise",
                        goal=turn.goals[0].handle,
                        desired_state="Beacon will launch Nova in October.",
                        basis_evidence=turn.context.trigger.evidence_handles,
                        inherit_prior_support=True,
                        reason="Partner deadline update after discovery",
                    ),
                )
            )

    provider = SearchGoalProvider()
    app, tenant, viewer, owner, atlas = prepare(connection_factory, provider)
    beacon = register_object(app.objects, tenant, "Beacon", "beacon", kind=ObjectKind.ORGANIZATION)
    nova = register_object(app.objects, tenant, "Nova", "nova")
    source = commit_evidence(
        app.evidence,
        tenant,
        source="goal-search-source",
        item="beacon",
        content="Beacon will launch Nova in September.",
    )
    bind_objects(app.objects, source, (beacon, nova), viewer)
    initial = _start_run(app.retrieval, app.journal, tenant, viewer, source, "beacon-goal")
    store = app.goals
    operation = GoalOperation(
        goal_id="beacon-goal",
        operation="add",
        ordinal=1,
        expected_version=0,
        owner_object_id=beacon.object_id,
        desired_state=source.candidate.content,
        grounded_object_ids=(beacon.object_id, nova.object_id),
        operation_evidence_ids=(source.evidence_id,),
        supporting_evidence_ids=(source.evidence_id,),
        reason="Declaration",
        access_scope_digest=initial.snapshot.access_scope_digest,
    )
    first = store.apply(
        tenant, RunId("beacon-goal"), viewer, (operation,), expected_publication_sequence=0
    )
    request = request_for(
        app,
        tenant,
        viewer,
        owner,
        atlas,
        1,
        "Rook tells Atlas its partner has moved the launch target to October.",
    )

    narrow = app.retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=request.semantic_run_id,
            trigger_evidence_id=next(
                item.evidence_id
                for item in app.retrieval.expose(tenant, viewer, request.context).evidence
                if item.handle == request.context.trigger.evidence_handle
            ),
            budget=RetrievalBudget(max_results=1, max_characters=2000),
        ),
    )
    # Bootstrap's small-company identity catalog may include unrelated Objects. Narrow
    # the initial issued packet to its actual trigger, then exercise real Search expansion.
    packet = narrow.model_dump()
    packet["visible_evidence"] = tuple(
        item for item in narrow.visible_evidence if item.handle in narrow.trigger.evidence_handles
    )
    packet["resolved_objects"] = tuple(
        item for item in narrow.resolved_objects if item.canonical_name in {"Rook", "Atlas"}
    )
    evidence_handles = {item.handle for item in packet["visible_evidence"]}
    object_handles = {item.handle for item in packet["resolved_objects"]}
    for name in ("counterevidence_candidates", "evidence_candidates"):
        packet[name] = tuple(item for item in getattr(narrow, name) if item in evidence_handles)
    packet["why_retrieved"] = tuple(
        item
        for item in narrow.why_retrieved
        if item.handle
        in evidence_handles | object_handles | {source.handle for source in narrow.source_context}
    )
    narrow = type(narrow).model_validate(packet)
    request = request.model_copy(update={"context": narrow})
    assert "Beacon" not in {item.canonical_name for item in narrow.resolved_objects}

    class FailOnce:
        failed = False

        def __getattr__(self, name):
            return getattr(store, name)

        def apply(self, *args, **kwargs):
            if not self.failed:
                self.failed = True
                raise RuntimeError("injected post-search interruption")
            return store.apply(*args, **kwargs)

    app.semantic_loop._goal_store = FailOnce()
    with pytest.raises(RuntimeError, match="post-search interruption"):
        unexpected = app.semantic_loop.run(request)
        pytest.fail(unexpected.model_dump_json() + "\n" + provider.requests[-1].model_dump_json())
    assert len(provider.requests) == 2
    _start_run(app.retrieval, app.journal, tenant, viewer, source, "later-goal")
    store.apply(
        tenant,
        RunId("later-goal"),
        viewer,
        (operation.model_copy(update={"goal_id": "later-goal"}),),
        expected_publication_sequence=first.versions[0].publication_sequence,
    )
    result = app.semantic_loop.run(request)
    assert result.disposition == SemanticDisposition.COMPLETED_WITH_WRITES
    assert result.goal_receipt.versions[0].goal_id == "beacon-goal"
    assert result.goal_receipt.versions[0].version == 2
    assert len(provider.requests) == 2
    assert result.searches == 1


def test_rejected_goal_with_no_change_does_not_claim_successful_processing(connection_factory):
    from fyralis.semantic_loop import NoChangeCall, SemanticDisposition, SemanticTurnResponse
    from fyralis.semantic_loop.goals import GoalRejection
    from tests.goals.test_goal_runtime import prepare, request_for

    class RejectedGoalProvider:
        calls = 0

        def deliberate(self, request):
            self.calls += 1
            return SemanticTurnResponse(
                calls=(NoChangeCall(reason="No independent State change"),),
                goal_rejection=GoalRejection(
                    error_code="goal_proposal_invalid", proposal_digest="a" * 64
                ),
            )

    provider = RejectedGoalProvider()
    app, tenant, viewer, owner, atlas = prepare(connection_factory, provider)
    request = request_for(app, tenant, viewer, owner, atlas, 1)
    outcome = app.semantic_loop.run(request)
    assert outcome.disposition == SemanticDisposition.UNRESOLVED_NO_WRITE
    assert outcome.goal_rejection is not None
    assert outcome.no_change is None
    assert all(item.disposition.value == "unresolved" for item in outcome.trigger_accounting)
    replay = app.semantic_loop.run(request)
    assert replay.replayed
    assert replay.goal_rejection == outcome.goal_rejection
    assert provider.calls == 1
