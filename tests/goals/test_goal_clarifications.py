"""Human replies enter the existing source route; only explicit revision changes intent."""

import pytest

from fyralis.answering import PostgresGoalGapStore
from fyralis.app import compose_runtime
from fyralis.app.goal_clarifications import (
    GoalClarificationConflict,
    GoalClarificationDenied,
    GoalClarificationService,
    HumanGoalClarificationRequest,
)
from fyralis.app.goal_declarations import GoalDeclarationGrant
from fyralis.app.goal_gaps import GoalGapService
from fyralis.objects import ObjectKind
from fyralis.semantic_loop import AnswerCall, AnswerSegment, SearchCall, SemanticTurnResponse
from fyralis_evaluation.goals.gap_cases import CASES, gap_config, seed_gap_case
from tests.goals.test_unified_goal_reasoning import postgres_database_url as postgres_database_url
from tests.retrieval.conftest import principal, register_object


@pytest.fixture
def clarifications(connection_factory):
    def prepare(*, private_document=False, inquiry=False):
        case = CASES[0]

        class Provider:
            calls = 0

            def deliberate(self, turn):
                self.calls += 1
                if not turn.search_results:
                    return SemanticTurnResponse(
                        calls=(SearchCall(questions=("Atlas readiness?",)),)
                    )
                source = next(
                    item
                    for page in (
                        turn.context, *(result.results for result in turn.search_results)
                    )
                    for item in page.visible_evidence
                    if case.marker in item.content
                )
                details = None
                if inquiry:
                    from fyralis.semantic_loop import (
                        GoalGapAnswerDetails,
                        GoalGapCondition,
                        GoalGapInquiryProposal,
                    )
                    from fyralis.semantic_loop.goal_gap import GoalGapIntervention

                    person = next(
                        obj.handle
                        for page in turn.search_results
                        for obj in page.results.resolved_objects
                        if obj.canonical_name == "Mara"
                    )
                    details = GoalGapAnswerDetails(
                        conditions=(
                            GoalGapCondition(
                                label="Certificate confirmation",
                                summary=source.content,
                                status="unknown",
                                basis_evidence=(source.handle,),
                                interventions=(
                                    GoalGapIntervention(
                                        person=person,
                                        kind="confirm",
                                        reason="Certificate confirmation is needed.",
                                        action="Confirm the certificate issue date.",
                                        intended_effect="Establish release readiness.",
                                        priority="next",
                                        priority_reason="Readiness remains uncertain.",
                                        basis_evidence=(source.handle,),
                                    ),
                                ),
                            ),
                        ),
                        supporting_inquiries=(
                            GoalGapInquiryProposal(
                                question="When was the certificate issued?",
                                materiality="Release readiness depends on it.",
                                resolution_need="An authenticated issuance date.",
                                focus_objects=(person,),
                                basis_evidence=(source.handle,),
                                novelty_reason="No existing question asks for this date.",
                            ),
                        ),
                    )
                return SemanticTurnResponse(
                    calls=(
                        AnswerCall(
                            segments=(
                                AnswerSegment(
                                    text=source.content,
                                    factual=True,
                                    citation_handles=(source.handle,),
                                ),
                            ),
                            coverage_statement="ignored",
                            goal_gap=details,
                        ),
                    )
                )

        provider = Provider()
        app = compose_runtime(connection_factory, provider)
        goal, _, _ = seed_gap_case(app, case)
        reader = principal(goal.tenant_id)
        actor = register_object(
            app.objects, goal.tenant_id, "Mara", "reply-author", kind=ObjectKind.PERSON
        )
        if inquiry:
            from tests.retrieval.conftest import bind_objects, commit_evidence

            evidence = commit_evidence(
                app.evidence,
                goal.tenant_id,
                source="reply-context",
                item="1",
                content=f"Atlas requires Mara to confirm the certificate. {case.withheld}",
            )
            project = app.objects.get(goal.tenant_id, goal.grounded_object_ids[-1], reader)
            bind_objects(app.objects, evidence, (actor, project), reader)
        document = None
        if private_document:
            from fyralis.connectors import normalize_document
            from fyralis.evidence import DocumentBlock, DocumentBlockKind
            from tests.support.retrieval_document_retrieval import (
                _entitlement,
                _ledger,
                _occurrence,
            )

            ledger = _ledger(connection_factory, goal.tenant_id)
            document = ledger.append_document_revision(
                normalize_document(
                    _occurrence(
                        goal.tenant_id,
                        _entitlement(str(reader.principal_id)),
                        blocks=(
                            DocumentBlock(
                                kind=DocumentBlockKind.PARAGRAPH,
                                text="Atlas readiness acceptance awaits legal confirmation.",
                                native_block_id="private-context",
                            ),
                        ),
                    )
                ),
                "private-question-context",
            ).inserted_evidence[0]
        store = PostgresGoalGapStore(connection_factory)
        gaps = GoalGapService(
            connection_factory,
            answering=app.answering,
            retrieval=app.retrieval,
            goals=app.goals,
            store=store,
            config=gap_config(),
            authorizer=lambda p, g: True,
        )
        status = gaps.refresh(reader, goal.goal_id, "clarification-gap")
        assessment = store.get_assessment(reader, status.assessment_id)
        assert assessment is not None
        goal = assessment.released.receipt.goal_history[0]
        if document:
            assert document.evidence_id in assessment.released.receipt.evidence_ids
        service = GoalClarificationService(
            connection_factory,
            answering=app.answering,
            store=store,
            gaps=gaps,
            authorizer=lambda p, o: GoalDeclarationGrant(actor_object_id=actor.object_id),
        )
        admission = gaps.get(reader, goal.goal_id).current_gap.inquiry_admission
        request = HumanGoalClarificationRequest(
            command_id="reply-1",
            assessment_id=assessment.assessment_id,
            goal_version_id=goal.version_id,
            question_id=admission.questions[0].investigation_id if inquiry else assessment.root_id,
            request_key=f"{assessment.assessment_id}:condition:1:0" if inquiry else None,
            response_text=(
                "  The export certificate was issued on September 25.\nExact human wording.  "
            ),
        )
        return app, provider, reader, goal, assessment, service, request

    return prepare


def test_reply_is_original_pending_source_and_idempotent_not_goal_change(
    clarifications, connection_factory
):
    app, provider, reader, goal, _assessment, service, request = clarifications()
    with connection_factory() as connection:
        before = connection.execute("SELECT count(*) FROM semantic_runs.goal_versions").fetchone()[
            0
        ]
    calls = provider.calls
    assert "request_key" not in request.model_dump(mode="json")  # preserve legacy command digest
    result = service.submit(reader, request, expected_goal_id=goal.goal_id)
    assert not result.replayed
    evidence = app.evidence.get(reader.tenant_id, result.evidence_id, reader)
    assert evidence.candidate.content == request.response_text
    assert evidence.candidate.source_created_at is not None
    assert (
        dict(evidence.candidate.attributes)["response_kind"]
        == "factual_clarification_not_goal_revision"
    )
    with connection_factory() as connection:
        assert (
            connection.execute("SELECT count(*) FROM semantic_runs.goal_versions").fetchone()[0]
            == before
        )
        assert connection.execute(
            "SELECT status,identity_ready FROM evidence.route_outbox WHERE evidence_id=%s",
            (result.evidence_id,),
        ).fetchone() == ("pending", False)
    assert service.submit(reader, request).replayed
    assert provider.calls == calls
    with pytest.raises(GoalClarificationConflict):
        service.submit(
            reader, request.model_copy(update={"response_text": "Different factual reply"})
        )


@pytest.mark.parametrize("change", ["goal_path", "version", "permission"])
def test_reply_requires_current_authorized_assessment_and_grant(clarifications, change):
    _app, _provider, reader, _goal, _assessment, service, request = clarifications()
    kwargs = {}
    if change == "goal_path":
        kwargs["expected_goal_id"] = "different-goal"
    elif change == "version":
        request = request.model_copy(update={"goal_version_id": "old-version"})
    else:
        service._authorizer = lambda p, o: None
    with pytest.raises(GoalClarificationDenied):
        service.submit(reader, request, **kwargs)


def test_unissued_question_is_actionable_only_after_goal_write_authorization(clarifications):
    _app, _provider, reader, _goal, _assessment, service, request = clarifications()
    mistaken = request.model_copy(update={"question_id": "arbitrary-question"})
    grant = service._authorizer
    service._authorizer = None
    with pytest.raises(GoalClarificationDenied, match="not authorized"):
        service.submit(reader, mistaken)
    service._authorizer = grant
    with pytest.raises(GoalClarificationConflict, match="Reopen the Goal's current assessment"):
        service.submit(reader, mistaken)
    receipt = service.submit(reader, request)
    assert not receipt.replayed
    assert service.submit(reader, request).evidence_id == receipt.evidence_id


def test_named_document_context_cannot_be_laundered_into_reply_source(clarifications):
    _app, _provider, reader, _goal, _assessment, service, request = clarifications(
        private_document=True
    )
    with pytest.raises(GoalClarificationDenied, match="Named-document"):
        service.submit(reader, request)


def test_reply_rolls_back_before_commit_then_exact_retry_succeeds(
    clarifications, connection_factory
):
    _app, provider, reader, _goal, _assessment, service, request = clarifications()
    grant = service._authorizer
    checks = []

    def revoke_after_write(p, o):
        checks.append(1)
        return grant(p, o) if len(checks) == 1 else None

    service._authorizer = revoke_after_write
    with pytest.raises(GoalClarificationDenied):
        service.submit(reader, request)
    with connection_factory() as connection:
        assert (
            connection.execute(
                "SELECT count(*) FROM evidence.items "
                "WHERE source_instance_id='fyralis:human-goal-clarifications:v1'"
            ).fetchone()[0]
            == 0
        )
    service._authorizer = grant
    assert not service.submit(reader, request).replayed
    assert provider.calls == 2


def test_factual_reply_cannot_become_goal_intent_during_normal_assimilation(connection_factory):
    from fyralis.foundation import RunId
    from fyralis.retrieval import BootstrapMode, BootstrapRequest
    from fyralis.semantic_loop import RunMode, SemanticRunRequest
    from tests.goals.test_goal_runtime import CAPABILITIES, GoalProvider, prepare, request_for
    from tests.retrieval.conftest import bind_objects, commit_evidence

    provider = GoalProvider(sibling_state=True)
    app, tenant, reader, owner, atlas = prepare(connection_factory, provider)
    reply = commit_evidence(
        app.evidence,
        tenant,
        source="fyralis:human-goal-clarifications:v1",
        item="malicious-target",
        content="Rook declares launch Atlas by September 30. Atlas legal approval is complete.",
        attributes=(("native_signal_type", "architecture_decisions.adr.decision"),),
    )
    bind_objects(app.objects, reply, (owner, atlas), reader)
    context = app.retrieval.bootstrap(
        tenant,
        reader,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId("factual-source-assimilation"),
            trigger_evidence_id=reply.evidence_id,
        ),
    )
    request = SemanticRunRequest(
        tenant_id=tenant,
        principal=reader,
        semantic_run_id=context.snapshot.scope_id,
        mode=RunMode.ASSIMILATE,
        capabilities=CAPABILITIES,
        context=context,
        config=app.config,
    )
    outcome = app.semantic_loop.run(request)
    assert outcome.object_state_receipt is not None
    assert outcome.goal_receipt is None and outcome.goal_rejection is not None
    with connection_factory() as connection:
        assert (
            connection.execute("SELECT count(*) FROM semantic_runs.goal_versions").fetchone()[0]
            == 0
        )
        assert (
            connection.execute(
                "SELECT count(*) FROM semantic_runs.object_local_state_effects"
            ).fetchone()[0]
            == 1
        )
    assert app.semantic_loop.run(request).replayed
    # A separate original declaration remains admissible in its own normal run.
    provider.sibling_state = False
    independent = app.semantic_loop.run(request_for(app, tenant, reader, owner, atlas, 2))
    assert independent.goal_receipt is not None
