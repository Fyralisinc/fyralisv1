"""Bounded Goal reads remain scoped, replayable, and separate from write admission."""

from dataclasses import replace

import pytest

from fyralis.foundation import RunId
from fyralis.retrieval import BootstrapMode, BootstrapRequest
from fyralis.semantic_loop import NoChangeCall, SemanticDisposition, SemanticTurnResponse
from fyralis.semantic_loop.goal_lookup import lookup_goal_page, verify_goal_lookup
from fyralis.semantic_loop.goals import (
    GoalLookupCall,
    GoalOperation,
    GoalStoreConflict,
    GoalUpdateCall,
)
from tests.goals.test_goal_runtime import prepare, request_for
from tests.retrieval.conftest import bind_objects, commit_evidence, register_object


def seeded(connection_factory, provider):
    app, tenant, viewer, owner, atlas = prepare(connection_factory, provider)
    seed_request = request_for(app, tenant, viewer, owner, atlas, "seed")
    app.journal.begin_or_load(seed_request)
    source = app.retrieval.expose(tenant, viewer, seed_request.context).evidence[0].evidence_id
    app.goals.apply(
        tenant,
        seed_request.semantic_run_id,
        viewer,
        tuple(
            GoalOperation(
                goal_id=f"lookup-goal-{index:02}",
                operation="add",
                ordinal=index + 1,
                expected_version=0,
                owner_object_id=owner.object_id,
                desired_state=f"Rook pursues Atlas milestone {index:02}.",
                grounded_object_ids=(owner.object_id, atlas.object_id),
                operation_evidence_ids=(source,),
                supporting_evidence_ids=(source,),
                reason="Fixture declares independently identified pursuits.",
                access_scope_digest=seed_request.context.snapshot.access_scope_digest,
            )
            for index in range(35)
        ),
        expected_publication_sequence=0,
    )
    request = request_for(app, tenant, viewer, owner, atlas, "lookup")
    return app, request


class PagesThenWrite:
    def __init__(self, *, operation="revise", lookup=True, add_owner="Rook"):
        self.requests = []
        self.operation = operation
        self.lookup = lookup
        self.add_owner = add_owner

    def deliberate(self, request):
        self.requests.append(request)
        owners = {item.canonical_name: item.handle for item in request.context.resolved_objects}
        if len(self.requests) == 1:
            assert len(request.goals) == 32
            assert not request.goal_catalog_complete
            assert all("milestone 34" not in item.desired_state for item in request.goals)
        results = request.goal_lookup_results
        if self.lookup and (not results or results[-1]["next_cursor"] is not None):
            return SemanticTurnResponse(
                calls=(
                    GoalLookupCall(
                        owner=owners["Rook"],
                        limit=20,
                        cursor=None if not results else results[-1]["next_cursor"],
                    ),
                )
            )
        if self.lookup and self.operation == "revise" and not results[-1]["history"]:
            assert results[-1]["complete"]
            target = next(item for item in request.goals if "milestone 34" in item.desired_state)
            return SemanticTurnResponse(calls=(GoalLookupCall(goal=target.handle, limit=2),))
        if self.operation == "none":
            return SemanticTurnResponse(calls=(NoChangeCall(reason="Read comparison only."),))
        target = next(
            (item for item in request.goals if "milestone 34" in item.desired_state), None
        )
        return SemanticTurnResponse(
            calls=(
                GoalUpdateCall(
                    operation=self.operation,
                    owner=owners[self.add_owner] if self.operation == "add" else None,
                    goal=None if self.operation == "add" else target.handle,
                    desired_state="Rook pursues a newly declared Atlas milestone.",
                    grounded_objects=(owners["Rook"], owners["Atlas"]),
                    basis_evidence=request.context.trigger.evidence_handles,
                    inherit_prior_support=self.operation == "revise",
                    reason="New source explicitly declares this target.",
                ),
            )
        )


@pytest.mark.parametrize("fault", [False, True], ids=["ordinary", "saved-finalization-recovery"])
def test_pages_recover_omitted_goal_identity_history_and_exact_replay(connection_factory, fault):
    provider = PagesThenWrite()
    app, request = seeded(connection_factory, provider)
    if fault:
        original = app.goals

        class FailPublicationOnce:
            failed = False

            def __getattr__(self, name):
                return getattr(original, name)

            def apply(self, *args, **kwargs):
                if not self.failed:
                    self.failed = True
                    raise RuntimeError("post-lookup publication fault")
                return original.apply(*args, **kwargs)

        app.semantic_loop._goal_store = FailPublicationOnce()
        with pytest.raises(RuntimeError, match="post-lookup publication fault"):
            app.semantic_loop.run(request)
        assert len(provider.requests) == 4
    result = app.semantic_loop.run(request)
    assert result.disposition == SemanticDisposition.COMPLETED_WITH_WRITES, (
        result.error_code,
        result.goal_rejection,
        provider.requests,
    )
    assert result.goal_receipt.versions[0].goal_id == "lookup-goal-34"
    assert result.goal_receipt.versions[0].version == 2
    assert len(provider.requests) == 4
    assert len(provider.requests[-1].goal_lookup_results[-1]["history"]) == 1
    replay = app.semantic_loop.run(request)
    assert replay.replayed and replay.goal_receipt == result.goal_receipt
    assert len(provider.requests) == 4


@pytest.mark.parametrize(
    "lookup,owner",
    [
        (False, "Rook"),
        (True, "Rook"),
        (True, "Atlas"),
    ],
)
def test_add_can_use_frozen_issued_owner_scope_without_full_catalog(
    connection_factory, lookup, owner
):
    provider = PagesThenWrite(operation="add", lookup=lookup, add_owner=owner)
    app, request = seeded(connection_factory, provider)
    result = app.semantic_loop.run(request)
    assert result.goal_receipt is not None, result.goal_rejection
    assert result.disposition == SemanticDisposition.COMPLETED_WITH_WRITES


def test_cursor_is_scoped_and_lookup_recheck_denies_changed_access(connection_factory):
    app, request = seeded(connection_factory, PagesThenWrite())
    exposure = app.retrieval.expose(request.tenant_id, request.principal, request.context)
    catalog = app.goals.load(
        request.tenant_id,
        request.principal,
        request.context.snapshot,
        object_ids=tuple(item.object_id for item in exposure.objects),
    )
    handles = {item.canonical_name: item.handle for item in request.context.resolved_objects}
    call = GoalLookupCall(owner=handles["Rook"], limit=20)
    with pytest.raises(ValueError, match="scope_not_issued"):
        lookup_goal_page(
            app.goals,
            request,
            exposure,
            catalog,
            (),
            call.model_copy(
                update={"owner": handles["Rook"].model_copy(update={"token": "never-issued"})}
            ),
            1,
        )
    first = lookup_goal_page(app.goals, request, exposure, catalog, (), call, 1)
    assert first.next_cursor and not first.complete
    with pytest.raises(ValueError, match="cursor_not_issued"):
        lookup_goal_page(
            app.goals,
            request,
            exposure,
            catalog,
            (first,),
            call.model_copy(update={"cursor": "invented"}),
            2,
        )
    for redundant in (
        call.model_copy(update={"cursor": first.next_cursor, "owner": handles["Atlas"]}),
        call.model_copy(update={"cursor": first.next_cursor, "limit": 10}),
    ):
        continued = lookup_goal_page(app.goals, request, exposure, catalog, (first,), redundant, 2)
        assert continued.call.owner == first.call.owner and continued.call.limit == 20
        assert len(continued.snapshot.goals) == 15

    class RevokedPage:
        def load_page(self, *args, **kwargs):
            page = app.goals.load_page(*args, **kwargs)
            return replace(
                page,
                snapshot=page.snapshot.model_copy(update={"goals": (), "complete": False}),
                access_complete=False,
            )

    with pytest.raises(GoalStoreConflict, match="access_changed"):
        verify_goal_lookup(RevokedPage(), request, first)


def revocable_support(app, request):
    from datetime import UTC, datetime

    from fyralis.connectors import normalize_document
    from fyralis.evidence import DocumentBlock, DocumentBlockKind
    from fyralis.foundation import SourceInstanceId
    from tests.retrieval.conftest import bind_objects
    from tests.support.retrieval_document_retrieval import _entitlement, _ledger, _occurrence

    tenant, viewer = request.tenant_id, request.principal
    prior = app.goals.load(
        tenant, viewer, request.context.snapshot, goal_ids=("lookup-goal-00",)
    ).goals[0]
    owner, atlas = tuple(app.objects.get(tenant, oid, viewer) for oid in prior.grounded_object_ids)
    if owner.canonical_name != "Rook":
        owner, atlas = atlas, owner
    documents = _ledger(app.goals._connect, tenant)
    support = documents.append_document_revision(
        normalize_document(
            _occurrence(
                tenant,
                _entitlement(str(viewer.principal_id)),
                blocks=(
                    DocumentBlock(
                        kind=DocumentBlockKind.PARAGRAPH,
                        text="Rook declares Atlas milestone 00 remains a desired pursuit.",
                        native_block_id="lookup-goal",
                    ),
                ),
            )
        ),
        "lookup-document-support",
    ).inserted_evidence[0]
    bind_objects(app.objects, support, (owner, atlas), viewer)
    revision = request_for(app, tenant, viewer, owner, atlas, "private-support")
    app.journal.begin_or_load(revision)
    app.goals.apply(
        tenant,
        revision.semantic_run_id,
        viewer,
        (
            GoalOperation(
                goal_id=prior.goal_id,
                operation="revise",
                ordinal=1,
                expected_version=1,
                owner_object_id=prior.owner_object_id,
                desired_state=prior.desired_state,
                grounded_object_ids=prior.grounded_object_ids,
                operation_evidence_ids=(support.evidence_id,),
                supporting_evidence_ids=(support.evidence_id,),
                reason="Updated independent declaration support.",
                access_scope_digest=revision.context.snapshot.access_scope_digest,
            ),
        ),
        expected_publication_sequence=35,
    )

    def revoke():
        documents.append_document_entitlement(
            tenant,
            SourceInstanceId("knowledge-docs"),
            "annual-plan",
            _entitlement("different-reader", observed_at=datetime(2026, 9, 17, tzinfo=UTC)),
            "lookup-support-revocation",
        )

    return request_for(app, tenant, viewer, owner, atlas, "revocation-read"), revoke


@pytest.mark.parametrize("phase", ["finalize", "terminal-replay"])
def test_lookup_document_revocation_blocks_finalization_and_read_only_replay(
    connection_factory, phase
):
    provider = PagesThenWrite(operation="none")
    app, request = seeded(connection_factory, provider)
    request, revoke = revocable_support(app, request)
    original = provider.deliberate

    def after_pages(turn):
        response = original(turn)
        if phase == "finalize" and isinstance(response.calls[0], NoChangeCall):
            revoke()
        return response

    provider.deliberate = after_pages
    if phase == "terminal-replay":
        result = app.semantic_loop.run(request)
        assert result.disposition == SemanticDisposition.COMPLETED_NO_CHANGE
        revoke()
    with pytest.raises(GoalStoreConflict, match="access_changed"):
        app.semantic_loop.run(request)
    assert len(provider.requests) == 3


def test_background_company_goal_reads_catalog_and_publishes_without_person(connection_factory):
    class Background:
        requests = 0

        def deliberate(self, turn):
            self.requests += 1
            owner = turn.company_state_fallback_handle
            assert owner is not None
            assert turn.goals  # Related participant omission must not hide the Goals.
            assert all(g.owner == owner for g in turn.goals)
            pages = turn.goal_lookup_results
            if not pages or pages[-1]["next_cursor"] is not None:
                return SemanticTurnResponse(
                    calls=(
                        GoalLookupCall(
                            owner=owner,
                            cursor=None if not pages else pages[-1]["next_cursor"],
                            limit=20,
                        ),
                    )
                )
            assert pages[-1]["complete"]
            return SemanticTurnResponse(
                calls=(
                    GoalUpdateCall(
                        operation="add",
                        owner=owner,
                        desired_state="Keep operator performance comparable across environments.",
                        standing="inferred",
                        basis_evidence=turn.context.trigger.evidence_handles,
                        reason="Source-supported company intent without an individual assignee.",
                    ),
                )
            )

    provider = Background()
    app, seed = seeded(connection_factory, provider)
    # Obtain the configured company from the seed's actual issued identity.
    exposure = app.retrieval.expose(seed.tenant_id, seed.principal, seed.context)
    company_handle = next(
        o.handle for o in seed.context.resolved_objects if o.canonical_name == "Rook"
    )
    company_id = next(o.object_id for o in exposure.objects if o.handle == company_handle)
    from fyralis.objects import ObjectKind
    from fyralis.semantic_loop.admission import IssuedObject
    from fyralis.semantic_loop.goal_lookup import goal_lookup_result

    catalog = app.goals.load(
        seed.tenant_id, seed.principal, seed.context.snapshot, object_ids=(company_id,)
    )
    # The State-issued company can page Goals even outside canonical source bindings.
    narrow = exposure.model_copy(update={"objects": ()})
    company = IssuedObject(
        handle=company_handle, object_id=company_id, kind=ObjectKind.ORGANIZATION
    )
    page = lookup_goal_page(
        app.goals,
        seed,
        narrow,
        catalog,
        (),
        GoalLookupCall(owner=company_handle, limit=32),
        0,
        issued_state_objects=(company,),
    )
    orientation = goal_lookup_result(page, seed, narrow, issued_state_objects=(company,))
    assert len(orientation["goals"]) == 32
    assert all(
        g["grounded_objects"] == [company_handle.model_dump(mode="json")]
        for g in orientation["goals"]
    )
    issue = register_object(app.objects, seed.tenant_id, "Telemetry issue", "telemetry-issue")
    record = commit_evidence(
        app.evidence,
        seed.tenant_id,
        source="background-goal",
        item="background-intent",
        content=(
            "Telemetry issue: We want comparable operator performance. "
            "No individual delivery owner is assigned."
        ),
        attributes=(("native_signal_type", "architecture_decisions.adr.decision"),),
    )
    bind_objects(app.objects, record, (issue,), seed.principal)
    context = app.retrieval.bootstrap(
        seed.tenant_id,
        seed.principal,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId("background-goal-run"),
            trigger_evidence_id=record.evidence_id,
        ),
    )
    request = seed.model_copy(
        update={
            "semantic_run_id": context.snapshot.scope_id,
            "context": context,
            "config": seed.config.model_copy(update={"company_state_owner_object_id": company_id}),
        }
    )
    result = app.semantic_loop.run(request)
    assert result.disposition == SemanticDisposition.COMPLETED_WITH_WRITES, (
        result.error_code,
        result.goal_rejection,
        provider.requests,
    )
    assert result.goal_receipt is not None and result.goal_rejection is None
    assert provider.requests == 3
    replay = app.semantic_loop.run(request)
    assert replay.replayed and provider.requests == 3
    # Reading an issued subset does not rewrite the persisted participant grounding.
    history = app.goals.history(
        seed.tenant_id,
        seed.principal,
        context.snapshot,
        goal_id="lookup-goal-00",
        publication_sequence=result.goal_receipt.versions[0].publication_sequence,
        limit=1,
    )
    assert len(history[0].grounded_object_ids) == 2


def test_revoked_lookup_rejects_goal_while_valid_state_still_commits(connection_factory):
    from fyralis.semantic_loop import StateEntryAdd, UpdateObjectStateCall

    provider = PagesThenWrite(operation="add")
    app, request = seeded(connection_factory, provider)
    request, revoke = revocable_support(app, request)
    original = provider.deliberate

    def after_pages(turn):
        response = original(turn)
        if isinstance(response.calls[0], GoalUpdateCall):
            atlas = next(
                item.handle
                for item in turn.context.resolved_objects
                if item.canonical_name == "Atlas"
            )
            state = UpdateObjectStateCall(
                object=atlas,
                add=(
                    StateEntryAdd(
                        dimension="legal readiness",
                        statement="Atlas legal approval is complete.",
                        basis_evidence_handles=turn.context.trigger.evidence_handles,
                    ),
                ),
            )
            revoke()
            return response.model_copy(update={"calls": (state, *response.calls)})
        return response

    provider.deliberate = after_pages
    outcome = app.semantic_loop.run(request)
    assert outcome.disposition == SemanticDisposition.COMPLETED_WITH_WRITES
    assert outcome.object_state_receipt is not None
    assert outcome.goal_receipt is None
    assert outcome.goal_rejection.error_code == "goal_lookup_access_changed"
    assert len(provider.requests) == 3
