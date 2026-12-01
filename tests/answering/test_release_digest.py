"""Native release signatures survive JSONB object ordering without weakening old receipts."""

import hashlib
import json

import pytest

from fyralis.answering import (
    GroundedAnswer,
    QuestionCoverageChanged,
    QuestionNotAnswered,
    QuestionReleaseReceipt,
    QuestionRequest,
    ReleasedQuestionAnswer,
)
from fyralis.answering.service import _answer_digest
from fyralis.app import compose_runtime
from fyralis.foundation import RunId
from fyralis.semantic_loop import (
    AnswerCall,
    AnswerSegment,
    SemanticExecutionConfig,
    SemanticTurnResponse,
)
from fyralis.semantic_loop.types import MessageInterpretation
from fyralis.tools import canonical_json
from tests.retrieval.conftest import principal, register_object
from tests.support.semantic_loop_state_discovery import seed


def _reordered(value):
    if isinstance(value, dict):
        return {key: _reordered(item) for key, item in reversed(tuple(value.items()))}
    if isinstance(value, list):
        return [_reordered(item) for item in value]
    return value


def test_native_release_jsonb_nested_work_values_read_and_strict_legacy_signatures(
    connection_factory, tenant, monkeypatch
):
    message = "Prepare a local audited report for Vega."
    values = {
        "very_long_output_name": "réconciliation.csv",
        "x": {"long_quantity": 4, "a": [{"long_flag": True, "b": "é"}]},
    }

    class Provider:
        calls = 0
        failure = None

        def deliberate(self, turn):
            self.calls += 1
            try:
                return self.respond(turn)
            except Exception as error:
                self.failure = error
                raise

        def respond(self, turn):
            if turn.context.visible_evidence:
                source = turn.context.visible_evidence[0]
                segment = AnswerSegment(
                    text=source.content, factual=True, citation_handles=(source.handle,)
                )
            else:
                entry = turn.object_local_states[0].entries[0]
                segment = AnswerSegment(
                    text=entry.statement,
                    factual=True,
                    state_entry_version_ids=(entry.entry_version_id,),
                    citation_handles=entry.supporting_evidence_handles,
                )
            return SemanticTurnResponse(
                calls=(
                    AnswerCall(
                        segments=(segment,),
                        coverage_statement="Native release supplies current coverage.",
                        message_interpretation=MessageInterpretation(
                            work_outcome="A local audited report",
                            work_passage=message,
                            work_kind="execute",
                            work_values=values,
                        ),
                    ),
                )
            )

    provider = Provider()
    app = compose_runtime(connection_factory, provider)
    viewer = principal(tenant)
    owner = register_object(app.objects, tenant, "Vega", "digest-vega")
    seed(
        connection_factory,
        app.evidence,
        app.objects,
        tenant,
        owner,
        "Vega requires an independently checked local report.",
    )
    request = QuestionRequest(
        tenant_id=tenant,
        principal=viewer,
        question_run_id=RunId("product-ask:nested-values-digest"),
        question=message,
        user_message=message,
        state_candidate_version_ids=(f"{owner.object_id}-role-v1",),
        config=SemanticExecutionConfig(product_question=True, max_search_rounds=0),
    )
    store = app.answering.product_requests
    assert store is not None
    store.submit(request, "d" * 64, None)
    issued = store.run(app.answering, viewer, str(request.question_run_id))
    if provider.failure is not None:
        raise provider.failure
    if issued is None:
        with connection_factory() as connection:
            diagnostic = connection.execute(
                "SELECT terminal_outcome FROM semantic_runs.runs WHERE tenant_id=%s "
                "AND semantic_run_id=%s",
                (str(tenant), str(request.question_run_id)),
            ).fetchone()
        pytest.fail(f"Authored release failed after {provider.calls} calls: {diagnostic}")
    assert issued is not None and provider.calls == 1
    row = store.read(viewer, str(request.question_run_id))
    assert row["status"] == "completed" and row["release_receipt"]
    receipt = QuestionReleaseReceipt.model_validate_json(json.dumps(row["release_receipt"]))
    persisted = GroundedAnswer.model_validate_json(json.dumps(row["answer"]))
    assert receipt.version == 3 and issued == persisted
    # The actual PostgreSQL roundtrip reproduces the original order-sensitive failure.
    assert issued.model_dump_json() != persisted.model_dump_json()
    assert _answer_digest(issued, version=2) != _answer_digest(persisted, version=2)
    assert receipt.answer_digest == _answer_digest(persisted, version=3)
    assert (
        receipt.answer_digest
        == hashlib.sha256(canonical_json(persisted.model_dump(mode="json")).encode()).hexdigest()
    )
    saved = store.answer(app.answering, viewer, row)
    assert saved is not None and saved.message_interpretation.work_values == values

    reordered = GroundedAnswer.model_validate_json(
        json.dumps(_reordered(issued.model_dump(mode="json")))
    )
    assert reordered == issued
    assert _answer_digest(reordered, version=3) == _answer_digest(issued, version=3)
    app.answering.reauthorize(viewer, ReleasedQuestionAnswer(answer=reordered, receipt=receipt))

    seen_coverage = []
    original_matches = app.answering._coverage_matches

    def matches(request, coverage, *, legacy_receipt=False):
        seen_coverage.append(legacy_receipt)
        return original_matches(request, coverage, legacy_receipt=legacy_receipt)

    monkeypatch.setattr(app.answering, "_coverage_matches", matches)
    legacy_releases = []
    for version in (1, 2):
        legacy = receipt.model_copy(
            update={"version": version, "answer_digest": _answer_digest(issued, version=version)}
        )
        if version == 1:
            # Persisted receipts with no version retain the original v1 decoder.
            legacy = QuestionReleaseReceipt.model_validate_json(
                legacy.model_dump_json(exclude={"version"})
            )
            assert legacy.version == 1
        release = ReleasedQuestionAnswer(answer=issued, receipt=legacy)
        legacy_releases.append(release)
        before = len(seen_coverage)
        app.answering.reauthorize(viewer, release)
        assert seen_coverage[before:] == [version == 1, version == 1]
        changed = issued.model_copy(update={"rendered_text": "A changed saved answer"})
        with pytest.raises(QuestionNotAnswered, match="does not match"):
            app.answering.reauthorize(viewer, release.model_copy(update={"answer": changed}))
        # Semantic reordering is not retroactively accepted for old signatures.
        with pytest.raises(QuestionNotAnswered, match="does not match"):
            app.answering.reauthorize(viewer, release.model_copy(update={"answer": persisted}))

    # v2 and v3 keep strict current-coverage verification, rather than v1 fallback.
    def changed_coverage(_request, _coverage, *, legacy_receipt=False):
        assert legacy_receipt is False
        return False

    with monkeypatch.context() as patch:
        patch.setattr(app.answering, "_coverage_matches", changed_coverage)
        for release in (
            legacy_releases[1],
            ReleasedQuestionAnswer(answer=persisted, receipt=receipt),
        ):
            with pytest.raises(QuestionCoverageChanged, match="coverage changed"):
                app.answering.reauthorize(viewer, release)

    # A changed value is rejected through the actual persisted-read boundary; restoring
    # the exact original answer restores the same saved read without any new inference.
    with connection_factory() as connection:
        connection.execute(
            "UPDATE semantic_runs.product_ask_requests SET answer=jsonb_set("
            "answer,'{message_interpretation,work_values,x,long_quantity}','999'::jsonb) "
            "WHERE tenant_id=%s AND request_id=%s",
            (str(tenant), str(request.question_run_id)),
        )
    changed_row = store.read(viewer, str(request.question_run_id))
    with pytest.raises(QuestionNotAnswered, match="does not match"):
        store.answer(app.answering, viewer, changed_row)
    with connection_factory() as connection:
        connection.execute(
            "UPDATE semantic_runs.product_ask_requests SET answer=%s::jsonb "
            "WHERE tenant_id=%s AND request_id=%s",
            (issued.model_dump_json(), str(tenant), str(request.question_run_id)),
        )
    restored = store.answer(app.answering, viewer, store.read(viewer, str(request.question_run_id)))
    assert restored == saved and provider.calls == 1
