"""Selected Goal orientation shares trusted question Search and citation release."""

from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from fyralis.answering import QuestionAnsweringService, QuestionNotAnswered, QuestionRequest
from fyralis.app import compose_runtime
from fyralis.foundation import RunId
from fyralis_evaluation.goals.discovery import (
    DISCOVERY_QUESTION,
    discovery_config,
    seed_discovery,
)
from tests.goals.test_goal_discovery import DiscoveryProvider
from tests.retrieval.conftest import principal


class SelectedGoalStore:
    """Test the orchestration seam; PostgreSQL publication/access checks have separate tests."""

    def __init__(self, declared, *, close_reason=None):
        self.goal = SimpleNamespace(
            **declared.model_dump(),
            version_id="goal-version-1",
            version=1,
            operation="add",
            created_at=datetime(2026, 9, 16, tzinfo=UTC),
            effective_at=None,
            status="closed" if close_reason else "active",
            close_reason=close_reason,
        )
        self.loads = []
        self.revoked = False
        self.warnings = ()
        self.versions = (self.goal,)

    def history(self, tenant, principal, snapshot, **kwargs):
        return self.versions[: kwargs["limit"]]

    def processing_warnings(self, tenant, principal, snapshot, goal):
        return self.warnings

    def load(self, tenant, principal, snapshot, **kwargs):
        self.loads.append((tenant, principal, snapshot, kwargs))
        assert kwargs["goal_ids"] == (self.goal.goal_id,)
        return SimpleNamespace(
            goals=() if self.revoked else (self.goal,),
            publication_sequence=7,
        )


class EmptyCoverage:
    def coverage(self, tenant, principal):
        return ()


def selected_service(app, store):
    return QuestionAnsweringService(
        app.retrieval,
        app.semantic_loop,
        EmptyCoverage(),
        app.evidence,
        app.evidence,
        goal_store=store,
        object_reader=app.objects,
    )


def goal_request(goal, run_id):
    return QuestionRequest(
        tenant_id=goal.tenant_id,
        principal=principal(goal.tenant_id),
        question_run_id=run_id,
        question=DISCOVERY_QUESTION,
        config=discovery_config(),
        goal_id=goal.goal_id,
    )


def test_selected_goal_searches_and_pins_read_provenance_without_write_capability(
    connection_factory,
):
    provider = DiscoveryProvider()
    app = compose_runtime(connection_factory, provider)
    goal, omitted, run_id = seed_discovery(app)
    store = SelectedGoalStore(goal)
    request = goal_request(goal, run_id)
    service = selected_service(app, store)
    answer = service.ask(request)
    assert answer.goal_id == goal.goal_id
    assert answer.goal_version_id == "goal-version-1"
    assert answer.goal_publication_sequence == 7
    assert "goal_processing_warnings" not in answer.model_dump(mode="json")
    assert answer.question == request.question
    assert answer.segments[0].citations[0].evidence_id == omitted
    assert {item.value for item in provider.requests[0].capabilities} == {"search", "answer"}
    packet = provider.requests[0].context.trigger.question
    assert '"owner": "Rook"' in packet
    assert '"status": "active"' in packet
    assert "orientation, not independent Evidence" in packet
    assert len(store.loads) == 2
    assert store.loads[-1][3]["publication_sequence"] == 7
    replay = service.ask(
        request.model_copy(
            update={
                "snapshot": answer.snapshot,
                "goal_publication_sequence": 7,
            }
        )
    )
    assert replay.replayed
    assert len(provider.requests) == 2


def test_selected_goal_missing_support_fails_before_provider(connection_factory):
    provider = DiscoveryProvider()
    app = compose_runtime(connection_factory, provider)
    goal, _, run_id = seed_discovery(app)
    store = SelectedGoalStore(goal)
    store.revoked = True
    with pytest.raises(QuestionNotAnswered, match="inaccessible"):
        selected_service(app, store).ask(goal_request(goal, run_id))
    assert not provider.requests


def test_selected_goal_revoked_during_answer_blocks_release(connection_factory):
    provider = DiscoveryProvider()
    app = compose_runtime(connection_factory, provider)
    goal, _, run_id = seed_discovery(app)
    store = SelectedGoalStore(goal)
    original = app.semantic_loop

    class RevokeAfterRun:
        def run(self, request):
            result = original.run(request)
            store.revoked = True
            return result

    service = QuestionAnsweringService(
        app.retrieval,
        RevokeAfterRun(),
        EmptyCoverage(),
        app.evidence,
        goal_store=store,
        object_reader=app.objects,
    )
    with pytest.raises(QuestionNotAnswered, match="inaccessible"):
        service.ask(goal_request(goal, run_id))
    assert len(provider.requests) == 2


def test_closed_goal_is_labeled_as_ended_pursuit(connection_factory):
    provider = DiscoveryProvider()
    app = compose_runtime(connection_factory, provider)
    goal, _, run_id = seed_discovery(app)
    answer = selected_service(app, SelectedGoalStore(goal, close_reason="abandoned")).ask(
        goal_request(goal, run_id),
    )
    assert answer.goal_id == goal.goal_id
    packet = provider.requests[0].context.trigger.question
    assert '"status": "closed"' in packet
    assert '"close_reason": "abandoned"' in packet
    assert "ended pursuit" in packet


def test_goal_pin_requires_goal_selection():
    with pytest.raises(ValidationError, match="requires a selected Goal"):
        QuestionRequest(
            tenant_id="tenant",
            principal=principal("tenant"),
            question_run_id=RunId("question"),
            question="What changed?",
            goal_publication_sequence=2,
        )


def test_persisted_goal_drives_search_and_replays_at_pinned_version(connection_factory):
    from fyralis.retrieval import BootstrapMode, BootstrapRequest
    from fyralis.semantic_loop.goal_store import PostgresGoalStore
    from fyralis.semantic_loop.goals import GoalOperation

    provider = DiscoveryProvider()
    app = compose_runtime(connection_factory, provider)
    goal, omitted, run_id = seed_discovery(app)
    viewer = principal(goal.tenant_id)
    snapshot = app.retrieval.bootstrap(
        goal.tenant_id,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=run_id,
            question=DISCOVERY_QUESTION,
        ),
    ).snapshot
    store = PostgresGoalStore(connection_factory)
    operation = GoalOperation(
        goal_id=goal.goal_id,
        operation="add",
        ordinal=1,
        expected_version=0,
        owner_object_id=goal.owner_object_id,
        desired_state=goal.desired_state,
        grounded_object_ids=(goal.owner_object_id, *goal.grounded_object_ids),
        operation_evidence_ids=goal.supporting_evidence_ids,
        supporting_evidence_ids=goal.supporting_evidence_ids,
        reason="Frozen declared pursuit for read integration qualification",
        access_scope_digest=snapshot.access_scope_digest,
    )
    receipt = store.apply(
        goal.tenant_id,
        RunId("g0-guided-state"),
        viewer,
        (operation,),
        expected_publication_sequence=0,
    )
    from fyralis.semantic_loop import RunCapability, RunMode, SemanticRunRequest
    from tests.retrieval.conftest import bind_objects, commit_evidence

    revision_source = commit_evidence(
        app.evidence,
        goal.tenant_id,
        source="goal-revision",
        item="november-target",
        content="Rook CEO revises the Atlas launch target to November 1, 2026. "
        "This is a target change, with no new readiness result.",
    )
    bind_objects(
        app.objects,
        revision_source,
        tuple(
            app.objects.get(goal.tenant_id, item, viewer) for item in operation.grounded_object_ids
        ),
        viewer,
    )
    revision_context = app.retrieval.bootstrap(
        goal.tenant_id,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId("goal-target-revision"),
            trigger_evidence_id=revision_source.evidence_id,
        ),
    )
    app.journal.begin_or_load(
        SemanticRunRequest(
            tenant_id=goal.tenant_id,
            semantic_run_id=revision_context.snapshot.scope_id,
            capabilities=frozenset({RunCapability.OBJECT_STATE}),
            principal=viewer,
            mode=RunMode.ASSIMILATE,
            context=revision_context,
        )
    )
    prior = receipt.versions[0]
    receipt = store.apply(
        goal.tenant_id,
        revision_context.snapshot.scope_id,
        viewer,
        (
            operation.model_copy(
                update={
                    "operation": "revise",
                    "expected_version": 1,
                    "desired_state": "Launch Atlas by November 1, 2026.",
                    "operation_evidence_ids": (revision_source.evidence_id,),
                    "supporting_evidence_ids": (revision_source.evidence_id,),
                }
            ),
        ),
        expected_publication_sequence=prior.publication_sequence,
    )
    service = selected_service(app, store)
    request = goal_request(goal, run_id)
    answer = service.ask(request)
    packet = provider.requests[0].context.trigger.question
    assert prior.desired_state in packet
    assert receipt.versions[0].desired_state in packet
    assert answer.goal_history_version_ids == (receipt.versions[0].version_id, prior.version_id)
    assert answer.goal_history_complete is True
    assert answer.goal_version_id == receipt.versions[0].version_id
    assert answer.goal_publication_sequence == receipt.versions[0].publication_sequence
    assert answer.segments[0].citations[0].evidence_id == omitted
    replay = service.ask(
        request.model_copy(
            update={
                "snapshot": answer.snapshot,
                "goal_publication_sequence": answer.goal_publication_sequence,
            }
        )
    )
    assert replay.replayed
    assert len(provider.requests) == 2


def test_rejected_goal_warning_is_orientation_and_trusted_answer_coverage(connection_factory):
    provider = DiscoveryProvider()
    app = compose_runtime(connection_factory, provider)
    goal, _, run_id = seed_discovery(app)
    store = SelectedGoalStore(goal)
    store.warnings = ("A relevant Goal update was rejected; stored intent may be outdated.",)
    answer = selected_service(app, store).ask(goal_request(goal, run_id))
    assert answer.goal_processing_warnings == store.warnings
    assert "Goal processing is incomplete" in answer.coverage_statement
    assert "No known unsettled semantic processing" not in answer.coverage_statement
    assert store.warnings[0] in answer.rendered_text
    assert store.warnings[0] in provider.requests[0].context.trigger.question
    assert "Evidence watermark" in answer.coverage_statement


def test_goal_warning_change_before_release_fails_closed(connection_factory):
    from fyralis.answering import QuestionCoverageChanged

    provider = DiscoveryProvider()
    app = compose_runtime(connection_factory, provider)
    goal, _, run_id = seed_discovery(app)
    store = SelectedGoalStore(goal)
    original = app.semantic_loop

    class RejectAfterRun:
        def run(self, request):
            result = original.run(request)
            store.warnings = ("A relevant Goal update was rejected.",)
            return result

    service = QuestionAnsweringService(
        app.retrieval,
        RejectAfterRun(),
        EmptyCoverage(),
        app.evidence,
        goal_store=store,
        object_reader=app.objects,
    )
    with pytest.raises(QuestionCoverageChanged, match="Goal processing changed"):
        service.ask(goal_request(goal, run_id))


def test_completed_source_with_malformed_goal_and_valid_state_warns_selected_view(
    connection_factory,
):
    import json

    from fyralis.connectors import normalize_synthetic
    from fyralis.providers import IdentityBatchDecisions, IdentityBatchLookup
    from fyralis.providers.goal_wire import parse as parse_goals
    from fyralis.semantic_loop import (
        BeliefReconciliationOutput,
        ReconciledBelief,
        ReconciledObject,
        SemanticExecutionConfig,
        reconciliation_request,
    )
    from scripts.qualify_goal_source_pilot import (
        PILOT_CAPABILITIES,
        pilot_config,
        run_source,
        stage_source,
    )
    from tests.goals.test_goal_source_pilot import SourceIdentityGoalModel
    from tests.support.app_identity_ingestion import NoModel

    class MalformedRevisionModel(SourceIdentityGoalModel):
        def reconcile_identity_batch(
            self,
            request,
            sources,
            execute_search,
            apply_batch,
            lookup_batch,
            current_turn,
            **kwargs,
        ):
            if not self.shared_calls:
                return super().reconcile_identity_batch(
                    request,
                    sources,
                    execute_search,
                    apply_batch,
                    lookup_batch,
                    current_turn,
                    **kwargs,
                )
            self.shared_calls += 1
            lookup = lookup_batch(
                IdentityBatchLookup.model_validate_json(
                    json.dumps(
                        {
                            "sources": [
                                {"source": "S1", "names": ["Rook Systems", "Project Atlas"]}
                            ],
                        }
                    )
                )
            )
            by_name = {
                item["name"]: item["object_id"] for item in lookup["sources"][0]["candidates"]
            }
            proposals = [
                {
                    "action": "match",
                    "mention": {"text": name, "quote": quote},
                    "targets": [by_name[name]],
                    "support": [],
                    "reason": "Exact existing owner/project.",
                }
                for name, quote in (
                    ("Rook Systems", "Rook Systems CEO revises"),
                    ("Project Atlas", "Project Atlas launch target"),
                )
            ]
            applied = apply_batch(
                IdentityBatchDecisions.model_validate_json(
                    json.dumps(
                        {
                            "sources": [{"source": "S1", "decisions": {"proposals": proposals}}],
                            "finish": True,
                        }
                    )
                )
            )
            assert applied["state_ready"], applied
            turn = reconciliation_request(current_turn())
            atlas = next(item for item in turn.objects if item.canonical_name == "Project Atlas")
            belief = atlas.beliefs[0]
            calls, rejection = parse_goals(turn, [{"operation": "revise", "missing": "fields"}])
            assert not calls and rejection is not None
            return BeliefReconciliationOutput(
                objects=(
                    ReconciledObject(
                        object=atlas.object,
                        beliefs=(
                            ReconciledBelief(
                                belief=belief.belief,
                                topic=belief.topic,
                                statement=(
                                    "Project Atlas legal approval is complete; "
                                    "rollback readiness is unresolved."
                                ),
                                admission_path="direct_durable",
                                consequence="Retains independently supported readiness.",
                                basis_evidence_handles=turn.trigger_evidence_handles,
                            ),
                        ),
                    ),
                ),
                goal_rejection=rejection,
            )

    model = MalformedRevisionModel()
    app = compose_runtime(
        connection_factory,
        model,
        identity_model=NoModel(),
        normal_write_capabilities=PILOT_CAPABILITIES,
        semantic_config=pilot_config(),
    )
    viewer, initial_ids, raw, _ = stage_source(app)
    initial = run_source(app, connection_factory, model, viewer, initial_ids)
    goal = initial.batch.terminal_outcome.goal_receipt.versions[0]
    revised = raw.model_copy(
        update={
            "item_key": "revised-target",
            "text": "Rook Systems CEO revises the Project Atlas launch target to October 15. "
            "Legal approval remains complete; rollback readiness remains unresolved.",
            "locator": "synthetic://rook/decisions/revised-target",
        }
    )
    source = app.evidence.append_for_identity(
        normalize_synthetic(revised), "revised-target"
    ).evidence
    rejected = run_source(app, connection_factory, model, viewer, (source.evidence_id,))
    assert rejected.acknowledged and rejected.batch.status.value == "complete"
    assert rejected.batch.terminal_outcome.object_state_receipt is not None
    assert rejected.batch.terminal_outcome.goal_rejection is not None
    answer = app.answering.ask(
        QuestionRequest(
            tenant_id=viewer.tenant_id,
            principal=viewer,
            question_run_id=RunId("pending-goal-view"),
            question=(
                "What changed for Rook Systems' Project Atlas pursuit? Search original Evidence."
            ),
            goal_id=goal.goal_id,
            config=SemanticExecutionConfig(
                bootstrap_max_characters=256,
                max_search_rounds=1,
                max_protocol_corrections=0,
                max_semantic_repairs=0,
            ),
        )
    )
    assert answer.goal_version_id == goal.version_id
    assert answer.goal_processing_warnings
    assert "Goal processing is incomplete" in answer.coverage_statement
    assert "No known unsettled semantic processing" not in answer.coverage_statement
    assert answer.goal_processing_warnings[0] in answer.rendered_text


@pytest.mark.parametrize("history_kind", ["complete", "hidden", "bounded", "characters"])
def test_goal_target_history_is_authorized_bounded_and_distinct_from_progress(
    connection_factory, history_kind
):
    provider = DiscoveryProvider()
    app = compose_runtime(connection_factory, provider)
    goal, omitted, run_id = seed_discovery(app)
    store = SelectedGoalStore(goal)
    count = 10 if history_kind == "bounded" else 3
    versions = tuple(
        SimpleNamespace(
            **{
                **vars(store.goal),
                "version": version,
                "version_id": f"goal-version-{version}",
                "operation": "add" if version == 1 else "revise",
                "desired_state": (
                    "x" * 4_000
                    if history_kind == "characters"
                    else f"Launch Atlas by September {version}, 2026."
                ),
            }
        )
        for version in range(count, 0, -1)
        if not (history_kind == "hidden" and version == 2)
    )
    store.goal = versions[0]
    store.versions = versions
    answer = selected_service(app, store).ask(goal_request(goal, run_id))
    packet = provider.requests[0].context.trigger.question
    import json

    orientation = json.JSONDecoder().raw_decode(packet.split("Evidence):\n", 1)[1])[0]
    history = orientation["target_history_newest_first"]
    assert len(history) <= 8
    assert sum(len(item["desired_state"]) for item in history) <= 8_000
    assert orientation["target_history_complete"] == (history_kind == "complete")
    assert answer.goal_history_complete == (history_kind == "complete")
    assert answer.goal_history_version_ids == tuple(item["version_id"] for item in history)
    assert "changes in intent, never as execution progress" in packet
    assert "State history and its original source pointers" in packet
    if history_kind == "hidden":
        assert "goal-version-2" not in packet
    if history_kind != "complete":
        assert "Goal target history is partial" in answer.rendered_text
    # Existing authorized State orientation and actual Search remain the comparison path.
    assert provider.requests[0].object_local_states
    assert answer.searches == 1
    assert answer.segments[0].citations[0].evidence_id == omitted


def test_goal_prior_history_revoked_during_answer_blocks_release(connection_factory):
    provider = DiscoveryProvider()
    app = compose_runtime(connection_factory, provider)
    goal, _, run_id = seed_discovery(app)
    store = SelectedGoalStore(goal)
    prior = store.goal
    store.goal = SimpleNamespace(**{**vars(prior), "version": 2, "version_id": "goal-version-2"})
    store.versions = (store.goal, prior)
    original = app.semantic_loop

    class RevokePriorAfterRun:
        def run(self, request):
            result = original.run(request)
            store.versions = (store.goal,)
            return result

    service = QuestionAnsweringService(
        app.retrieval,
        RevokePriorAfterRun(),
        EmptyCoverage(),
        app.evidence,
        goal_store=store,
        object_reader=app.objects,
    )
    with pytest.raises(QuestionNotAnswered, match="history changed"):
        service.ask(goal_request(goal, run_id))


def test_goal_history_comparison_uses_existing_closed_state_source_discovery(
    connection_factory, tenant
):
    from fyralis.semantic_loop import AnswerCall, AnswerSegment, SearchCall, SemanticTurnResponse
    from fyralis_evaluation.goals.core import DeclaredGoal
    from tests.retrieval.conftest import register_object
    from tests.support.semantic_loop_state_discovery import MeaningVectors, seed

    seeded_app = compose_runtime(connection_factory, DiscoveryProvider())
    evidence_ledger, object_registry = seeded_app.evidence, seeded_app.objects
    owner = register_object(object_registry, tenant, "Harbor", "goal-history-harbor")
    old_source = seed(
        connection_factory,
        evidence_ledger,
        object_registry,
        tenant,
        owner,
        "Waiting for the receiving reviewer.",
    )
    seed(
        connection_factory,
        evidence_ledger,
        object_registry,
        tenant,
        owner,
        "Assignment ended.",
        version=2,
        close=True,
    )
    declared = DeclaredGoal(
        tenant_id=tenant,
        goal_id="harbor-goal",
        owner_object_id=owner.object_id,
        grounded_object_ids=(owner.object_id,),
        desired_state="Complete Harbor handoff by September 30.",
        supporting_evidence_ids=(old_source.evidence_id,),
    )
    store = SelectedGoalStore(declared)
    old_goal = store.goal
    store.goal = SimpleNamespace(
        **{
            **vars(old_goal),
            "version": 2,
            "version_id": "harbor-goal-v2",
            "operation": "revise",
            "desired_state": "Complete Harbor handoff by October 15.",
        }
    )
    store.versions = (store.goal, old_goal)

    class CompareFromSources:
        def __init__(self):
            self.requests = []

        def deliberate(self, request):
            self.requests.append(request)
            if not request.search_results:
                return SemanticTurnResponse(calls=(SearchCall(questions=("handoff bottleneck",)),))
            assert old_goal.desired_state in request.context.trigger.question
            assert store.goal.desired_state in request.context.trigger.question
            # Existing State discovery hydrates original historical support, not removed State text.
            sources = request.context.visible_evidence
            before = next(item for item in sources if "receiving reviewer" in item.content)
            ended = next(item for item in sources if "Assignment ended" in item.content)
            assert all(not state.historical_states for state in request.object_local_states)
            return SemanticTurnResponse(
                calls=(
                    AnswerCall(
                        segments=(
                            AnswerSegment(
                                text=(
                                    "Harbor previously awaited a reviewer; "
                                    "the assignment later ended. A changed target alone "
                                    "does not establish handoff completion."
                                ),
                                factual=True,
                                citation_handles=(before.handle, ended.handle),
                            ),
                        ),
                        coverage_statement="ignored",
                    ),
                )
            )

    provider = CompareFromSources()
    app = compose_runtime(connection_factory, provider, state_embedding_transport=MeaningVectors())
    answer = selected_service(app, store).ask(
        QuestionRequest(
            tenant_id=tenant,
            principal=principal(tenant),
            question_run_id=RunId("goal-state-history-comparison"),
            question=(
                "What changed for Harbor's handoff pursuit? Search original historical sources."
            ),
            goal_id=declared.goal_id,
        )
    )
    assert answer.goal_history_version_ids == (store.goal.version_id, old_goal.version_id)
    assert answer.searches == 1
    assert old_source.evidence_id in {item.evidence_id for item in answer.segments[0].citations}


@pytest.mark.parametrize("nominated", [False, True])
def test_product_goal_exact_support_answers_replays_and_reauthorizes_without_broad_search(
    connection_factory, monkeypatch, nominated
):
    from fyralis.retrieval import RetrievalHandleError
    from fyralis.semantic_loop import AnswerCall, AnswerSegment, SemanticTurnResponse
    from fyralis.semantic_loop.goal_store import PostgresGoalStore
    from fyralis.semantic_loop.goals import GoalOperation

    class ExactSources:
        calls = 0

        def deliberate(self, turn):
            self.calls += 1
            assert turn.search_results == ()
            assert {e.content for e in turn.context.visible_evidence} == expected_originals
            assert len(turn.context.visible_evidence) == len(support)
            # Uncited delivered support remains part of the protected input closure.
            original = turn.context.visible_evidence[0]
            return SemanticTurnResponse(
                calls=(
                    AnswerCall(
                        segments=(
                            AnswerSegment(
                                text=original.content,
                                factual=True,
                                citation_handles=(original.handle,),
                            ),
                        ),
                        coverage_statement="Only the Goal's exact authorized support.",
                    ),
                )
            )

    model = ExactSources()
    app = compose_runtime(connection_factory, model)
    goal, additional, run_id = seed_discovery(app)
    viewer = principal(goal.tenant_id)
    support = tuple(dict.fromkeys((*goal.supporting_evidence_ids, additional)))
    expected_originals = {
        app.evidence.get(goal.tenant_id, identifier, viewer).candidate.content
        for identifier in support
    }
    snapshot = app.retrieval.freeze_snapshot(goal.tenant_id, viewer, run_id)
    store = PostgresGoalStore(connection_factory)
    receipt = store.apply(
        goal.tenant_id,
        RunId("g0-guided-state"),
        viewer,
        (
            GoalOperation(
                goal_id=goal.goal_id,
                operation="add",
                ordinal=1,
                expected_version=0,
                owner_object_id=goal.owner_object_id,
                desired_state=goal.desired_state,
                grounded_object_ids=tuple(
                    dict.fromkeys((goal.owner_object_id, *goal.grounded_object_ids))
                ),
                operation_evidence_ids=support,
                supporting_evidence_ids=support,
                reason="Declared fixture pursuit with original intent and readiness support.",
                access_scope_digest=snapshot.access_scope_digest,
            ),
        ),
        expected_publication_sequence=0,
    )
    with connection_factory() as connection:
        candidates = (
            tuple(
                r[0]
                for r in connection.execute(
                    "SELECT entry_version_id FROM semantic_runs.object_local_state_entry_versions"
                ).fetchall()
            )
            if nominated
            else ()
        )
    if nominated:
        assert candidates
    request = goal_request(goal, run_id).model_copy(
        update={
            "question": "Distinguish reported completion, verified results and pending options.",
            "state_candidate_version_ids": candidates,
            "config": discovery_config().model_copy(
                update={
                    "product_question": True,
                    "bootstrap_max_characters": 36_000,
                    "max_search_rounds": 0,
                }
            ),
        }
    )

    def no_broad_bootstrap(*args, **kwargs):
        raise AssertionError("Goal source pointers must precede optional broad recall")

    monkeypatch.setattr(app.retrieval, "bootstrap", no_broad_bootstrap)
    service = selected_service(app, store)
    released = service.ask_with_receipt(request)
    assert released.answer.goal_version_id == receipt.versions[0].version_id
    assert set(released.receipt.evidence_ids) >= set(support)
    for citation in released.answer.segments[0].citations:
        original = app.evidence.get(goal.tenant_id, citation.evidence_id, viewer)
        assert original is not None and original.candidate.content in expected_originals
    pinned = request.model_copy(
        update={
            "snapshot": released.answer.snapshot,
            "goal_publication_sequence": receipt.versions[0].publication_sequence,
        }
    )
    assert service.ask_with_receipt(pinned).answer.replayed and model.calls == 1
    with connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['private'] "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (str(goal.tenant_id), str(support[-1])),
        )
    with pytest.raises((QuestionNotAnswered, RetrievalHandleError)):
        service.reauthorize(viewer, released)
    with connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY[]::text[] "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (str(goal.tenant_id), str(support[-1])),
        )
    service.reauthorize(viewer, released)
    assert model.calls == 1
