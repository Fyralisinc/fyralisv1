"""Read projection constructs issued identity context once per unchanged working view."""

import pytest

from fyralis.semantic_loop import runtime
from tests.goals.test_goal_lookup_runtime import PagesThenWrite, seeded


def test_goal_lookup_pages_share_one_issued_context_projection(connection_factory, monkeypatch):
    app, request = seeded(connection_factory, PagesThenWrite(operation="none"))
    loop = app.semantic_loop
    with app.database_scope.publication(repeatable_read=True):
        prepared = loop.prepare_identity_context(request)
        owner = next(
            item.handle
            for item in prepared.turn.context.resolved_objects
            if item.canonical_name == "Rook"
        )
        prepared, first, _ = loop.prepare_goal_lookup(
            prepared,
            {"owner": owner.model_dump(mode="json"), "limit": 20},
        )
        assert first.next_cursor is not None
        prepared, _, _ = loop.prepare_goal_lookup(prepared, {"cursor": first.next_cursor})
        assert len(prepared.state.goal_lookups) == 2
        admission, calls = runtime._admission_context, []

        def counted(*args, **kwargs):
            calls.append(True)
            return admission(*args, **kwargs)

        monkeypatch.setattr(runtime, "_admission_context", counted)
        actual = loop._identity_turn(prepared.request, prepared.state)
        assert actual == (prepared.request, prepared.turn)
        assert calls == [True]
        calls.clear()
        goal = prepared.turn.goals[-1].handle
        receipt, result = loop._read_goal_lookup(
            prepared.request,
            prepared.state,
            {"goal": goal.model_dump(mode="json")},
        )
        assert receipt.history and result["history"]
        assert calls == [True]


@pytest.mark.parametrize("use_acquisition", [False, True], ids=["id-hint", "same-operation-read"])
def test_new_original_advances_need_once_without_new_owner_root(
    connection_factory,
    tenant,
    monkeypatch,
    use_acquisition,
):
    from fyralis.foundation import EvidenceId
    from tests.app.test_catalog_state_lookup_flow import _seed_state
    from tests.app.test_created_identity_context import _creation_scenario
    from tests.retrieval.conftest import bind_objects, commit_evidence, register_object

    app, request, bootstrap, atlas, _, _ = _creation_scenario(connection_factory, tenant)
    boreal = register_object(app.objects, tenant, "Boreal", "original-need-boreal")
    support = commit_evidence(
        app.evidence,
        tenant,
        source="boreal-controls",
        item="baseline",
        content="Boreal retains baseline controls.",
    )
    bind_objects(app.objects, support, (boreal,), request.principal)
    _seed_state(app, tenant, request.principal, boreal, support, 2)
    trigger = commit_evidence(
        app.evidence,
        tenant,
        source="atlas-incident",
        item="status",
        content="Atlas incident recovery requires action.",
    )
    bind_objects(app.objects, trigger, (atlas,), request.principal)
    original = commit_evidence(
        app.evidence,
        tenant,
        source="atlas-original",
        item="inspection",
        content="Atlas reports baseline controls requiring inspection.",
    )
    bind_objects(app.objects, original, (atlas,), request.principal)
    bootstrap = bootstrap.model_copy(update={"trigger_evidence_id": trigger.evidence_id})
    request = request.model_copy(
        update={
            "context": app.retrieval.bootstrap(tenant, request.principal, bootstrap),
        }
    )
    from fyralis.foundation import HandleKind
    from fyralis.retrieval import ContextBundle, make_run_handle

    original_handle = make_run_handle(
        tenant,
        request.context.snapshot,
        HandleKind.EVIDENCE,
        str(original.evidence_id),
    )
    # This original is acquired later, outside the initial delivered packet.
    initial = request.context.model_copy(
        update={
            "visible_evidence": tuple(
                e for e in request.context.visible_evidence if e.handle != original_handle
            ),
            "evidence_candidates": tuple(
                h for h in request.context.evidence_candidates if h != original_handle
            ),
            "counterevidence_candidates": tuple(
                h for h in request.context.counterevidence_candidates if h != original_handle
            ),
            "why_retrieved": tuple(
                w for w in request.context.why_retrieved if w.handle != original_handle
            ),
        }
    )
    request = request.model_copy(update={"context": ContextBundle.model_validate(dict(initial))})
    prepare, recalls = app.object_states.prepare_assimilation_state, []

    def counted(*args, **kwargs):
        recalls.append(True)
        return prepare(*args, **kwargs)

    monkeypatch.setattr(app.object_states, "prepare_assimilation_state", counted)
    with app.database_scope.publication(repeatable_read=True):
        before = app.semantic_loop.prepare_identity_context(request)
        assert boreal.object_id not in {
            target.object_id for target in before.state.object_state_snapshot.targets
        }
        hydration, prepared_documents = app.retrieval._prepare_evidence_hydration(
            tenant,
            request.principal,
            request.context.snapshot,
            (original.evidence_id,),
        )
        context = runtime._merge_evidence_hydration(request.context, hydration)
        added = hydration.evidence[0].handle
        request = before.request.model_copy(
            update={
                "context": context,
                "document_read_evidence_handles": (added,),
            }
        )
        previous_roots = runtime._object_state_target_ids(before.request, before.state.exposure)
        expose, packets = app.semantic_loop._expose_prepared_context, []

        def expose_added(run_request, context, known=None):
            packets.append(tuple(e.handle for e in context.visible_evidence))
            return expose(run_request, context, known)

        monkeypatch.setattr(app.semantic_loop, "_expose_prepared_context", expose_added)
        after = app.semantic_loop.advance_identity_context(
            request,
            before,
            known_exposure=prepared_documents.exposure_hint(),
            acquired_exposure=prepared_documents.exposure_hint() if use_acquisition else None,
        )
        assert after is not None
        assert packets == ([] if use_acquisition else [(original_handle,)])
        assert (
            runtime._object_state_target_ids(
                after.request,
                after.state.exposure,
            )
            == previous_roots
        )
        assert len(recalls) == 2  # Cold preparation, then this original's new need.
        assert boreal.object_id in {
            target.object_id for target in after.state.object_state_snapshot.targets
        }
        signals = runtime._state_routing_signals(after.request, after.state)[1]
        assert any(
            signal.evidence_ids == (EvidenceId(original.evidence_id),)
            and signal.text == hydration.evidence[0].content
            for signal in signals
        )
        assert app.semantic_loop.advance_identity_context(after.request, after).turn == after.turn
        assert len(recalls) == 2
        assert packets == ([] if use_acquisition else [(original_handle,)])
        fresh = app.semantic_loop.prepare_identity_context(after.request)
        assert after.turn == fresh.turn
        assert after.state.exposure == fresh.state.exposure


def test_exact_state_root_issues_goal_comparison_without_rebuilding_base_namespace(
    connection_factory,
    monkeypatch,
):
    from fyralis.foundation import HandleKind
    from fyralis.retrieval import ContextBundle, make_run_handle
    from fyralis.semantic_loop.goals import GoalOperation
    from tests.goals.test_goal_runtime import prepare, request_for
    from tests.retrieval.conftest import register_object

    app, tenant, viewer, company, atlas = prepare(connection_factory, PagesThenWrite())
    boreal = register_object(app.objects, tenant, "Boreal", "state-root-boreal")
    seed = request_for(
        app,
        tenant,
        viewer,
        company,
        boreal,
        "boreal-goal",
        content="Rook declares Boreal operational readiness.",
    )
    app.journal.begin_or_load(seed)
    basis = app.retrieval.expose(tenant, viewer, seed.context).evidence[0].evidence_id
    app.goals.apply(
        tenant,
        seed.semantic_run_id,
        viewer,
        (
            GoalOperation(
                goal_id="boreal-readiness",
                operation="add",
                ordinal=1,
                expected_version=0,
                owner_object_id=boreal.object_id,
                desired_state="Boreal delivers operational readiness.",
                grounded_object_ids=(boreal.object_id,),
                operation_evidence_ids=(basis,),
                supporting_evidence_ids=(basis,),
                reason="Explicit fixture pursuit.",
                access_scope_digest=seed.context.snapshot.access_scope_digest,
            ),
        ),
        expected_publication_sequence=0,
    )
    request = request_for(app, tenant, viewer, company, atlas, "main")
    packet = runtime._exposure_read_context(
        request.context,
        tuple(
            e
            for e in request.context.visible_evidence
            if e.handle in request.context.trigger.evidence_handles
        ),
    )
    handle = make_run_handle(
        tenant,
        request.context.snapshot,
        HandleKind.OBJECT,
        str(boreal.object_id),
    )
    packet = packet.model_copy(
        update={
            "resolved_objects": tuple(o for o in packet.resolved_objects if o.handle != handle),
            "why_retrieved": tuple(w for w in packet.why_retrieved if w.handle != handle),
        }
    )
    request = request.model_copy(update={"context": ContextBundle.model_validate(dict(packet))})
    with app.database_scope.publication(repeatable_read=True):
        before = app.semantic_loop.prepare_identity_context(request)
        assert not before.turn.goals
        trigger = before.state.exposure.evidence[0].evidence_id
        # Exercise request decoding, not model_copy's validation bypass.
        changed = type(before.request).model_validate(
            {
                **dict(before.request),
                "direct_state_object_ids": (boreal.object_id,),
                "state_read_selections": ((trigger, boreal.object_id),),
            }
        )
        after = app.semantic_loop.advance_identity_context(changed, before)
        assert after is not None
        assert after.request.context == before.request.context
        assert boreal.object_id not in {o.object_id for o in after.state.exposure.objects}
        assert {g.goal_id for g in after.state.goal_snapshot.goals} == {"boreal-readiness"}
        assert [g.owner for g in after.turn.goals] == [handle]
        assert handle in {o.handle for o in after.turn.context.resolved_objects}
        assert handle in {o.object_handle for o in after.turn.object_local_states}
        admission = runtime._admission_context(
            changed,
            after.state,
            after.turn.model_evidence_handles,
        )
        assert boreal.object_id in {o.object_id for o in admission.objects}
        assert all(boreal.object_id not in e.bound_object_ids for e in admission.evidence)
        read_labels, label_reads = app.object_states.load_selected, []

        def labels_only(*args, **kwargs):
            label_reads.append((args[3], kwargs))
            return read_labels(*args, **kwargs)

        monkeypatch.setattr(app.object_states, "load_selected", labels_only)
        page = app.semantic_loop.lookup_investigations(
            after.request,
            {
                "question": "What remains unknown for Boreal readiness?",
                "focus_objects": [handle.token],
            },
            turn=after.turn,
        )
        assert page["items"] == []
        assert label_reads == [
            (
                (),
                {
                    "entry_version_ids": (),
                    "context_object_ids": (boreal.object_id,),
                },
            )
        ]
        with pytest.raises(ValueError, match="issued Object handles"):
            app.semantic_loop.lookup_investigations(
                after.request,
                {
                    "question": "Which inquiry is visible?",
                    "focus_objects": ["h_forged"],
                },
                turn=after.turn,
            )
        from pydantic import ValidationError

        from fyralis.foundation import EvidenceId
        from fyralis.retrieval import RetrievalHandleError

        with pytest.raises(ValidationError, match="issued source/owner"):
            type(changed).model_validate(
                {
                    **dict(changed),
                    "state_read_selections": (
                        (EvidenceId("never-issued-source"), boreal.object_id),
                    ),
                }
            )
        with pytest.raises(ValidationError, match="issued assimilation Objects"):
            type(changed).model_validate({**dict(changed), "state_read_selections": ()})
        # A structurally valid pair remains a read intention, not permission.
        with app.database_scope.connect() as connection:
            connection.execute(
                "INSERT INTO objects.identity_definition_support(tenant_id,object_id,evidence_ids) "
                "VALUES (%s,%s,%s)",
                (str(tenant), str(boreal.object_id), [str(basis)]),
            )
            connection.execute(
                "UPDATE evidence.items SET access_compartments=ARRAY['withdrawn'] "
                "WHERE tenant_id=%s AND evidence_id=%s",
                (str(tenant), str(basis)),
            )
        with pytest.raises(RetrievalHandleError, match="no longer readable"):
            app.semantic_loop.lookup_investigations(
                changed,
                {
                    "question": "Is the old owner still readable?",
                    "focus_objects": [handle.token],
                },
                turn=after.turn,
            )
        with app.database_scope.connect() as connection:
            connection.execute(
                "UPDATE evidence.items SET access_compartments=ARRAY[]::text[] "
                "WHERE tenant_id=%s AND evidence_id=%s",
                (str(tenant), str(basis)),
            )
        restored = app.semantic_loop.prepare_identity_context(changed)
        assert [g.owner for g in restored.turn.goals] == [handle]
