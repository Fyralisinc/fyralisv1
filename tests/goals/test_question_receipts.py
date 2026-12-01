"""A cached answer retains the authority requirements of every input, not just citations."""

import pytest

from fyralis.answering import QuestionNotAnswered, QuestionRequest
from fyralis.app import compose_runtime
from fyralis.foundation import PrincipalContext
from fyralis.retrieval import BootstrapMode, BootstrapRequest
from fyralis_evaluation.goals.discovery import DISCOVERY_QUESTION, discovery_config, seed_discovery
from tests.goals.test_goal_discovery import DiscoveryProvider
from tests.retrieval.conftest import principal


def prepared(connection_factory):
    provider = DiscoveryProvider()
    app = compose_runtime(connection_factory, provider)
    goal, _, run_id = seed_discovery(app)
    request = QuestionRequest(
        tenant_id=goal.tenant_id,
        principal=principal(goal.tenant_id),
        question_run_id=run_id,
        question=DISCOVERY_QUESTION,
        config=discovery_config(),
    )
    return app, provider, request


def test_release_receipt_search_closure_and_zero_provider_cache_read(
    connection_factory, monkeypatch
):
    app, provider, request = prepared(connection_factory)
    released = app.answering.ask_with_receipt(request)
    assert released.receipt.state_entry_ids
    all_turn_state_ids = {
        entry.entry_version_id
        for turn in provider.requests
        for state in turn.object_local_states
        for entry in state.entries
        if entry.entry_version_id is not None
    }
    assert all_turn_state_ids <= set(released.receipt.state_entry_ids)
    assert set(c.evidence_id for s in released.answer.segments for c in s.citations) < set(
        released.receipt.evidence_ids
    )
    assert len(released.receipt.inputs.contexts) > 1
    calls = len(provider.requests)

    def no_read_acquisition(*args, **kwargs):
        raise AssertionError("Saved answer reauthorization must not select new search results")

    with monkeypatch.context() as patch:
        patch.setattr(app.retrieval, "_bounded_bootstrap", no_read_acquisition)
        app.answering.reauthorize(request.principal, released)
    assert len(provider.requests) == calls
    replay = app.answering.ask_with_receipt(released.receipt.request)
    assert replay.answer.replayed
    assert len(provider.requests) == calls


def test_uncited_input_revocation_blocks_cached_answer(connection_factory):
    app, provider, request = prepared(connection_factory)
    released = app.answering.ask_with_receipt(request)
    cited = {c.evidence_id for s in released.answer.segments for c in s.citations}
    uncited = next(item for item in released.receipt.evidence_ids if item not in cited)
    with connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['private'] "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (str(request.tenant_id), str(uncited)),
        )
    calls = len(provider.requests)
    with pytest.raises(
        Exception, match=r"inaccessible|visible|authorized|authorization|changed|cannot"
    ):
        app.answering.reauthorize(request.principal, released)
    assert len(provider.requests) == calls


def test_receipt_answer_and_view_binding(connection_factory):
    app, _, request = prepared(connection_factory)
    released = app.answering.ask_with_receipt(request)
    forged = released.model_copy(
        update={"answer": released.answer.model_copy(update={"rendered_text": "forged"})}
    )
    with pytest.raises(QuestionNotAnswered, match="does not match"):
        app.answering.reauthorize(request.principal, forged)
    other = PrincipalContext(
        tenant_id=request.tenant_id,
        principal_id="other",
        compartments=frozenset(),
        policy_version=1,
    )
    with pytest.raises(QuestionNotAnswered, match="does not match"):
        app.answering.reauthorize(other, released)
    unknown_version = released.model_copy(
        update={"receipt": released.receipt.model_copy(update={"version": 4})}
    )
    with pytest.raises(QuestionNotAnswered, match="does not match"):
        app.answering.reauthorize(request.principal, unknown_version)

    source_index, context = next(
        (index, context)
        for index, context in enumerate(released.receipt.inputs.contexts)
        if context.source_context
    )
    changed_source = context.source_context[0].model_copy(
        update={"authority_notes": "Forged source authority"}
    )
    changed_context = context.model_copy(
        update={"source_context": (changed_source, *context.source_context[1:])}
    )
    contexts = list(released.receipt.inputs.contexts)
    contexts[source_index] = changed_context
    changed_inputs = released.receipt.inputs.model_copy(update={"contexts": tuple(contexts)})
    forged_source = released.model_copy(
        update={"receipt": released.receipt.model_copy(update={"inputs": changed_inputs})}
    )
    with pytest.raises(QuestionNotAnswered, match="source descriptor changed"):
        app.answering.reauthorize(request.principal, forged_source)


def test_old_terminal_without_closure_remains_ordinary_qa_only(connection_factory):
    app, provider, request = prepared(connection_factory)
    answer = app.answering.ask(request)
    with connection_factory() as connection:
        connection.execute(
            "UPDATE semantic_runs.runs SET terminal_outcome=terminal_outcome - 'question_inputs' "
            "WHERE tenant_id=%s AND semantic_run_id=%s",
            (str(request.tenant_id), str(request.question_run_id)),
        )
    # Use saved frozen snapshot rather than asking for a fresh view with the same run ID.
    frozen = request.model_copy(update={"snapshot": answer.snapshot})
    assert app.answering.ask(frozen).replayed
    with pytest.raises(QuestionNotAnswered, match="no complete input"):
        app.answering.ask_with_receipt(frozen)
    assert len(provider.requests) == 2


def test_uncited_inquiry_support_and_revision_are_part_of_release(connection_factory):
    from fyralis.foundation import RunId
    from fyralis.semantic_loop import PostgresInvestigationStore, PostgresRunJournal
    from tests.retrieval.conftest import bind_objects, commit_evidence
    from tests.semantic_loop.test_investigations import _open_effect, _run

    app, provider, request = prepared(connection_factory)
    goal_context = app.retrieval.bootstrap(
        request.tenant_id,
        request.principal,
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=RunId("inquiry-object-selection"),
            question=DISCOVERY_QUESTION,
        ),
    )
    exposure = app.retrieval.expose(request.tenant_id, request.principal, goal_context)
    obj = next(
        app.objects.get(request.tenant_id, item.object_id, request.principal)
        for item in exposure.objects
        if app.objects.get(request.tenant_id, item.object_id, request.principal).canonical_name
        == "Atlas"
    )
    assert obj is not None
    seed = commit_evidence(
        app.evidence,
        request.tenant_id,
        source="gap-inquiry",
        item="seed",
        content="Atlas acceptance criterion awaits legal confirmation.",
    )
    bind_objects(app.objects, seed, (obj,), request.principal)
    journal = PostgresRunJournal(connection_factory)
    _run(app.retrieval, journal, request.tenant_id, request.principal, seed, "gap-inquiry-open")
    store = PostgresInvestigationStore(connection_factory)
    result = store.apply_effects(
        request.tenant_id,
        RunId("gap-inquiry-open"),
        (
            _open_effect(
                question="Does Atlas release require legal confirmation?",
                resolution_need="An explicit Atlas acceptance decision.",
                focus_object_ids=(obj.object_id,),
                seed_evidence_ids=(seed.evidence_id,),
            ),
        ),
        (),
        max_open=100,
        inactivity_window=100,
    )
    released = app.answering.ask_with_receipt(
        request.model_copy(update={"config": request.config.model_copy(update={"goal_gap": True})})
    )
    assert released.receipt.investigation_ids == result.opened_investigation_ids
    assert seed.evidence_id in released.receipt.evidence_ids
    assert any(q.investigation_id for q in provider.requests[0].question_uncertainties)
    with connection_factory() as connection:
        connection.execute(
            "UPDATE semantic_runs.investigations SET next_needed=%s WHERE investigation_id=%s",
            ("An updated resolution need", result.opened_investigation_ids[0]),
        )
    calls = len(provider.requests)
    with pytest.raises(Exception, match="inquiry input changed"):
        app.answering.reauthorize(request.principal, released)
    assert len(provider.requests) == calls


def test_receipt_json_roundtrip_and_exact_source_descriptor_recheck(connection_factory):
    from fyralis.answering import ReleasedQuestionAnswer

    app, provider, request = prepared(connection_factory)
    released = app.answering.ask_with_receipt(request)
    replay = ReleasedQuestionAnswer.model_validate_json(released.model_dump_json())
    assert replay == released
    app.answering.reauthorize(request.principal, replay)
    with connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.source_descriptors SET authority_notes='changed authority' "
            "WHERE tenant_id=%s",
            (str(request.tenant_id),),
        )
    with pytest.raises(QuestionNotAnswered, match="source descriptor"):
        app.answering.reauthorize(request.principal, replay)
    assert len(provider.requests) == 2


def test_recovered_coverage_reads_both_legacy_receipts_and_keeps_v2_strict(
    connection_factory, instant, monkeypatch
):
    from datetime import timedelta

    from fyralis.answering import QuestionCoverageChanged
    from fyralis.app.source_reassessment import stage_source_reassessment
    from fyralis.foundation import RunId
    from tests.retrieval.conftest import commit_evidence
    from tests.workflows.test_recovered_processing_coverage import (
        begin_processing,
        complete_processing,
    )

    app, provider, request = prepared(connection_factory)
    coverage = app.reconciliation_store

    def old_coverage(req):
        return app.answering._combine_coverage(
            coverage.legacy_coverage(req.tenant_id, req.principal)
        )

    def issue_legacy(run):
        # Execute the real Question path under the exact pre-v2 accounting contract.
        with monkeypatch.context() as patch:
            patch.setattr(app.answering, "_coverage", old_coverage)
            issued = app.answering.ask_with_receipt(
                request.model_copy(update={"question_run_id": RunId(run)})
            )
            return issued.model_copy(
                update={"receipt": issued.receipt.model_copy(update={"version": 1})}
            )

    before_failure = issue_legacy("before-failure")
    calls_before_replay = len(provider.requests)
    replay = app.answering.ask_with_receipt(before_failure.receipt.request)
    assert replay.answer.replayed
    assert len(provider.requests) == calls_before_replay
    added = commit_evidence(
        app.evidence,
        request.tenant_id,
        source="receipt-recovery",
        item="original",
        content="A retained unrelated processing failure needs explicit recovery.",
    )
    # Claim this exact route rather than the fixture's other unsettled inputs.
    with connection_factory() as conn:
        (event_id,) = conn.execute(
            "SELECT event_id FROM evidence.route_outbox WHERE tenant_id=%s AND evidence_id=%s",
            (str(request.tenant_id), str(added.evidence_id)),
        ).fetchone()
    (original,) = app.evidence.claim_outbox_events(
        request.tenant_id, (event_id,), "original", instant + timedelta(days=3650)
    )
    job = begin_processing(
        app.assimilation_jobs, original, request.principal, request.config, "job"
    )
    app.assimilation_jobs.record_exhausted(
        request.tenant_id, job.event_id, job.current_attempt.semantic_run_id, "original_failed"
    )
    app.evidence.acknowledge_outbox(request.tenant_id, event_id, "original")
    routes = stage_source_reassessment(
        connection_factory, request.principal, original_event_ids=(event_id,), command_id="repair"
    )
    with pytest.raises(QuestionCoverageChanged):
        app.answering.reauthorize(request.principal, before_failure)
    (replacement,) = app.evidence.claim_outbox_events(
        request.tenant_id, routes, "repair", instant + timedelta(days=3650)
    )
    batch = begin_processing(
        app.assimilation_batches, replacement, request.principal, request.config, "batch"
    )
    complete_processing(app.assimilation_batches, batch, "batch")
    app.evidence.acknowledge_outbox(request.tenant_id, replacement.event_id, "repair")
    # This is the insurance case: an old receipt includes the now-recovered failure.
    after_failure = issue_legacy("after-failure")
    assert before_failure.receipt.coverage != after_failure.receipt.coverage
    current = app.answering.ask_with_receipt(
        request.model_copy(update={"question_run_id": RunId("new-v2")})
    )
    assert current.receipt.version == 2
    calls = len(provider.requests)
    for saved in (before_failure, after_failure, current):
        app.answering.reauthorize(request.principal, saved)

    # A v2 receipt cannot opt into original accounting.
    forged = current.model_copy(
        update={
            "receipt": current.receipt.model_copy(
                update={"coverage": after_failure.receipt.coverage}
            )
        }
    )
    with pytest.raises(QuestionCoverageChanged):
        app.answering.reauthorize(request.principal, forged)

    # The compatibility read still authorizes every uncited input; restore completes it.
    cited = {c.evidence_id for s in after_failure.answer.segments for c in s.citations}
    uncited = next(e for e in after_failure.receipt.evidence_ids if e not in cited)
    with connection_factory() as conn:
        (access,) = conn.execute(
            "SELECT access_compartments FROM evidence.items WHERE tenant_id=%s AND evidence_id=%s",
            (str(request.tenant_id), str(uncited)),
        ).fetchone()
        conn.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['private'] "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (str(request.tenant_id), str(uncited)),
        )
    with pytest.raises(Exception, match=r"inaccessible|visible|authorized|authorization|changed"):
        app.answering.reauthorize(request.principal, after_failure)
    with connection_factory() as conn:
        conn.execute(
            "UPDATE evidence.items SET access_compartments=%s "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (access, str(request.tenant_id), str(uncited)),
        )
    app.answering.reauthorize(request.principal, after_failure)

    # An unrelated source arriving during authorization must fail at the second fence.
    verifier = app.semantic_loop.reauthorize_question_inputs

    def concurrent_change(*args, **kwargs):
        verifier(*args, **kwargs)
        commit_evidence(
            app.evidence,
            request.tenant_id,
            source="new-pending",
            item="unrelated",
            content="A genuinely unfinished source arrived during the saved read.",
        )

    with monkeypatch.context() as patch:
        patch.setattr(app.semantic_loop, "reauthorize_question_inputs", concurrent_change)
        with pytest.raises(QuestionCoverageChanged, match="during cache authorization"):
            app.answering.reauthorize(request.principal, after_failure)
    for saved in (before_failure, after_failure, current):
        with pytest.raises(QuestionCoverageChanged):
            app.answering.reauthorize(request.principal, saved)
    assert len(provider.requests) == calls


def test_uncited_search_result_revoked_before_first_release_fails_closed(connection_factory):
    from fyralis.semantic_loop import AnswerCall, AnswerSegment, SemanticTurnResponse

    class UncitedSearchProvider(DiscoveryProvider):
        def deliberate(self, turn):
            response = super().deliberate(turn)
            if turn.search_results:
                with connection_factory() as connection:
                    connection.execute(
                        "UPDATE evidence.items SET access_compartments=ARRAY['private'] "
                        "WHERE evidence_id=%s",
                        (str(self.hidden),),
                    )
                return SemanticTurnResponse(
                    calls=(
                        AnswerCall(
                            segments=(
                                AnswerSegment(
                                    text="The available evidence is inconclusive.", factual=False
                                ),
                            ),
                            coverage_statement="ignored",
                        ),
                    )
                )
            return response

    provider = UncitedSearchProvider()
    app = compose_runtime(connection_factory, provider)
    goal, provider.hidden, run_id = seed_discovery(app)
    from tests.goals.test_goal_answering import selected_service

    service = selected_service(app, None)
    request = QuestionRequest(
        tenant_id=goal.tenant_id,
        principal=principal(goal.tenant_id),
        question_run_id=run_id,
        question=DISCOVERY_QUESTION,
        config=discovery_config(),
    )
    with pytest.raises(Exception, match=r"inaccessible|visible|authorized|unresolvable"):
        service.ask_with_receipt(request)
    assert len(provider.requests) == 2
