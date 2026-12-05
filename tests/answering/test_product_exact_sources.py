"""An explicit user source must survive nomination, native release and saved replay."""

import pytest

from fyralis.answering import QuestionCoverageChanged, QuestionNotAnswered, QuestionRequest
from fyralis.app import compose_runtime
from fyralis.evidence import (
    EvidenceCandidate,
    EvidenceKind,
    EvidenceLedger,
    RevisionCapability,
    SourceDescriptor,
)
from fyralis.foundation import AccessLabel, RunId, SourceInstanceId
from fyralis.retrieval import RetrievalHandleError
from fyralis.semantic_loop import (
    AnswerCall,
    AnswerSegment,
    MessageInterpretation,
    SemanticExecutionConfig,
    SemanticTurnResponse,
)
from tests.retrieval.conftest import commit_evidence, principal


@pytest.mark.parametrize(
    "case", ["ordinary", "missing", "ambiguous", "bounded", "invalid_reference"]
)
def test_explicit_product_source_corrects_reads_releases_replays_and_reauthorizes(
    connection_factory,
    tenant,
    monkeypatch,
    case,
):
    ledger = EvidenceLedger(connection_factory)
    root = "jira://offline/DEMO-112"
    originals = [
        commit_evidence(
            ledger,
            tenant,
            source="issues",
            item="root",
            locator=root,
            content="The change was proposed; measured savings remain unverified.",
        ),
        commit_evidence(
            ledger,
            tenant,
            source="issues",
            item="comment",
            locator=root + "/comment/one",
            content="Apply the prerequisite first.",
        ),
    ]
    commit_evidence(
        ledger,
        tenant,
        source="issues",
        item="noise",
        locator="jira://offline/DEMO-113",
        content="Done; staging cost savings cost reduction." * 50,
    )
    if case == "ambiguous":
        commit_evidence(
            ledger,
            tenant,
            source="other-instance",
            item="root",
            locator="jira://other/DEMO-112",
            content="Another instance's issue.",
        )
    if case == "bounded":
        for i in range(12):
            commit_evidence(
                ledger,
                tenant,
                source="issues",
                item=f"comment-{i}",
                locator=root + f"/comment/{i}",
                content="Later report " * 40,
            )

    class Provider:
        calls = 0

        def deliberate(self, turn):
            self.calls += 1
            assert turn.context.trigger.question == question
            sources = turn.context.visible_evidence
            assert sources and all(e.source_locator.startswith(root) for e in sources)
            assert originals[0].candidate.content in {e.content for e in sources}
            if case == "bounded":
                assert len(sources) <= 10
                assert turn.context.retrieval_coverage.truncated
            else:
                assert {e.content for e in sources} == {e.candidate.content for e in originals}
            original = next(e for e in sources if e.source_locator == root)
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
                        coverage_statement="The explicitly requested authorized source only.",
                    ),
                )
            )

    provider = Provider()
    app = compose_runtime(connection_factory, provider)
    viewer = principal(tenant)
    question = "For DEMO-112, are the proposed changes and measured savings verified?"
    request = QuestionRequest(
        tenant_id=tenant,
        principal=viewer,
        question_run_id=RunId("explicit-user-source"),
        question=question,
        config=SemanticExecutionConfig(
            product_question=True, max_search_rounds=0, bootstrap_max_characters=8_000
        ),
    )
    if case in {"missing", "ambiguous", "invalid_reference"}:
        mistaken = request.model_copy(
            update={
                "question_run_id": RunId("mistaken-user-source"),
                "question": (
                    "For DEMO-999, what was verified?"
                    if case == "missing"
                    else "For JIRA://offline/DEMO-112, what was verified?"
                    if case == "invalid_reference"
                    else question
                ),
            }
        )
        with pytest.raises(QuestionNotAnswered, match=r"available|ambiguous|exact locator"):
            app.answering.ask_with_receipt(mistaken)
        assert provider.calls == 0
        # An explicit corrected key/locator completes; a rejection alone is insufficient.
        if case == "ambiguous":
            question = f"For {root}, are changes and measured savings verified?"
            request = request.model_copy(update={"question": question})

    def no_topical_discovery(*args, **kwargs):
        raise AssertionError("An explicit user source must precede optional topical discovery")

    monkeypatch.setattr(app.retrieval, "bootstrap", no_topical_discovery)
    monkeypatch.setattr(app.retrieval, "_backend_candidates", no_topical_discovery)
    released = app.answering.ask_with_receipt(request)
    assert provider.calls == 1 and released.answer.searches == 0
    assert released.answer.segments[0].citations[0].evidence_id == originals[0].evidence_id
    app.answering.reauthorize(viewer, released)
    pinned = request.model_copy(update={"snapshot": released.answer.snapshot})
    replay = compose_runtime(connection_factory, provider).answering.ask_with_receipt(pinned)
    assert replay.answer.replayed and provider.calls == 1
    assert replay.answer.segments == released.answer.segments
    if case != "bounded":
        assert {e.evidence_id for e in originals} <= set(released.receipt.evidence_ids)
        with connection_factory() as connection:
            connection.execute(
                "UPDATE evidence.items SET access_compartments=ARRAY['private'] "
                "WHERE evidence_id=%s",
                (str(originals[1].evidence_id),),
            )
        with pytest.raises((QuestionCoverageChanged, QuestionNotAnswered, RetrievalHandleError)):
            app.answering.reauthorize(viewer, released)
        with connection_factory() as connection:
            connection.execute(
                "UPDATE evidence.items SET access_compartments=ARRAY[]::text[] "
                "WHERE evidence_id=%s",
                (str(originals[1].evidence_id),),
            )
        compose_runtime(connection_factory, provider).answering.reauthorize(viewer, released)
        assert provider.calls == 1


@pytest.mark.parametrize("wording", ["ordinary", "paraphrase", "url", "qualified", "batch"])
def test_product_ask_delivers_the_slack_original_linking_to_a_pull_request(
    connection_factory,
    tenant,
    monkeypatch,
    wording,
):
    ledger = EvidenceLedger(connection_factory)
    url = "https://github.com/alpenlabs/alpen/pull/2012"
    locator = "https://alpen.example.slack.com/archives/CORE/p12345"
    source = SourceInstanceId("slack-core")
    ledger.register_source(
        SourceDescriptor(
            tenant_id=tenant,
            source_instance_id=source,
            descriptor_version=1,
            source_type="slack",
            semantic_role="operational record",
            authority_notes="original message",
            freshness_notes="frozen Slack capture",
            revision_capability=RevisionCapability.IMMUTABLE_EVENT,
        )
    )
    original = ledger.append(
        EvidenceCandidate(
            tenant_id=tenant,
            source_instance_id=source,
            source_item_key="release-branch",
            revision_key="r1",
            kind=EvidenceKind.MESSAGE,
            source_locator=locator,
            author_locator="slack:core:author",
            content=f"Slack channel: core\n\nPR for release branch: {url}. Only the minimal sequencer update is included.",
            access=AccessLabel(tenant_id=tenant),
        ),
        "linked-slack-original",
    ).evidence
    commit_evidence(
        ledger,
        tenant,
        source="other-message",
        item="wrong-pr",
        locator=locator + "9",
        content="A different release-branch pull request has no scheduled merge.",
    )
    for item, channel, repository, compartments in (
        (
            "wrong-channel",
            "core" if wording == "qualified" else "other",
            "example/other",
            frozenset(),
        ),
        ("restricted", "core", "private/private", frozenset({"private"})),
    ):
        ledger.append(
            EvidenceCandidate(
                tenant_id=tenant,
                source_instance_id=source,
                source_item_key=item,
                revision_key="r1",
                kind=EvidenceKind.MESSAGE,
                source_locator=locator + item,
                content=f"Slack channel: {channel}\n\nDifferent PR: https://github.com/{repository}/pull/2012.",
                access=AccessLabel(tenant_id=tenant, required_compartments=compartments),
            ),
            item,
        )
    another_locator = locator + "-another"
    if wording == "batch":
        ledger.append(
            EvidenceCandidate(
                tenant_id=tenant,
                source_instance_id=source,
                source_item_key="another",
                revision_key="r1",
                kind=EvidenceKind.MESSAGE,
                source_locator=another_locator,
                content="Slack channel: core\n\nThe related https://github.com/alpenlabs/alpen/pull/2013 is ready.",
                access=AccessLabel(tenant_id=tenant),
            ),
            "second-linked-original",
        )

    class Provider:
        calls = 0

        def deliberate(self, turn):
            self.calls += 1
            matches = [
                row for row in turn.context.visible_evidence if row.source_locator == locator
            ]
            assert len(matches) == 1
            expected = {locator, another_locator} if wording == "batch" else {locator}
            assert {row.source_locator for row in turn.context.visible_evidence} == expected
            return SemanticTurnResponse(
                calls=(
                    AnswerCall(
                        segments=(
                            AnswerSegment(
                                text=matches[0].content,
                                factual=True,
                                citation_handles=(matches[0].handle,),
                            ),
                        ),
                        coverage_statement="Exact Slack original.",
                    ),
                )
            )

    model = Provider()
    app = compose_runtime(connection_factory, model)
    searches = []
    search = app.retrieval.search

    def record_search(*args, **kwargs):
        searches.append(args[2])
        return search(*args, **kwargs)

    monkeypatch.setattr(app.retrieval, "search", record_search)
    question = {
        "ordinary": "In the Alpen #core Slack message about GitHub pull request 2012, what did the author say was included? Cite the original message.",
        "paraphrase": "What was included, according to the #core Slack discussion about PR #2012? Cite that message.",
        "url": f"Find the exact Alpen #core Slack message that links {url}. What did it include?",
        "qualified": "In the #core Slack message about PR alpenlabs/alpen#2012, what did the author say was included?",
        "batch": "Compare the #core Slack messages for PR #2012 and PR #2013. What did they report?",
    }[wording]
    request = QuestionRequest(
        tenant_id=tenant,
        principal=principal(tenant),
        question_run_id=RunId("linked-original"),
        question=question,
        config=SemanticExecutionConfig(
            product_question=True, max_search_rounds=0, bootstrap_max_characters=8_000
        ),
    )
    if wording == "qualified":
        mistaken = request.model_copy(
            update={
                "question_run_id": RunId("ambiguous-work-reference"),
                "question": request.question.replace("alpenlabs/alpen#2012", "#2012"),
            }
        )
        with pytest.raises(QuestionNotAnswered, match="Specify the repository"):
            app.answering.ask_with_receipt(mistaken)
        assert model.calls == 0 and len(searches) == 1
        searches.clear()
    released = app.answering.ask_with_receipt(request)
    assert len(searches) == 1
    assert model.calls == 1 and released.answer.searches == 0
    assert released.answer.segments[0].citations[0].evidence_id == original.evidence_id
    replay = compose_runtime(connection_factory, model).answering.ask_with_receipt(
        request.model_copy(update={"snapshot": released.answer.snapshot}),
    )
    assert replay.answer.replayed and model.calls == 1
    assert replay.answer.segments == released.answer.segments


def test_followup_retrieves_current_source_and_keeps_history_for_the_answer(
    connection_factory,
    tenant,
    monkeypatch,
):
    from fyralis.semantic_loop.question_intent import NATIVE_CONVERSATION_HISTORY

    evidence = commit_evidence(
        EvidenceLedger(connection_factory),
        tenant,
        source="staging",
        item="fee",
        content="Slack channel: platform\n\nIn staging, the MIN_PROTOCOL_FEE is 3 credits.",
    )
    question = (
        "In the platform Slack channel, what was MIN_PROTOCOL_FEE in staging? Cite the message."
    )
    history = (
        NATIVE_CONVERSATION_HISTORY + "authorized dialogue):\n"
        "Founder: What held up the mobile release candidate?\n"
        "Assistant (earlier interpretation, not company evidence): The mobile release needed review."
    )

    class Provider:
        calls = 0

        def deliberate(self, turn):
            self.calls += 1
            assert turn.context.trigger.question == question + history
            assert turn.question_user_message == question
            (original,) = [
                row
                for row in turn.context.visible_evidence
                if row.content == evidence.candidate.content
            ]
            return SemanticTurnResponse(
                calls=(
                    AnswerCall(
                        segments=(
                            AnswerSegment(
                                text="3 credits.", factual=True, citation_handles=(original.handle,)
                            ),
                        ),
                        coverage_statement="The staging Slack report.",
                        message_interpretation=MessageInterpretation(),
                    ),
                )
            )

    model = Provider()
    app = compose_runtime(connection_factory, model)
    queries = []
    bootstrap = app.retrieval.bootstrap

    def capture(tenant_id, viewer, native_request, **kwargs):
        queries.append(native_request.question)
        return bootstrap(tenant_id, viewer, native_request, **kwargs)

    monkeypatch.setattr(app.retrieval, "bootstrap", capture)
    viewer = principal(tenant)
    request = QuestionRequest(
        tenant_id=tenant,
        principal=viewer,
        question_run_id=RunId("followup-current-source"),
        question=question + history,
        user_message=question,
        config=SemanticExecutionConfig(product_question=True, max_search_rounds=0),
    )
    answer = app.answering.ask_with_receipt(request)
    assert queries == [question]
    assert model.calls == 1 and answer.answer.searches == 0
    assert answer.answer.segments[0].citations[0].evidence_id == evidence.evidence_id
    app.answering.reauthorize(viewer, answer)
