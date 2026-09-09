from types import SimpleNamespace

from fyralis.evidence import EvidenceLedger
from fyralis.objects import ObjectRegistry
from fyralis.semantic_loop import AnswerCall, AnswerSegment, SemanticTurnResponse
from scripts.run_question_continuity_qa import run_questions
from tests.retrieval.conftest import bind_objects, commit_evidence, principal, register_object


def test_qa_harness_releases_real_evidence_and_replays_without_calls(
    connection_factory, tenant, tmp_path
):
    ledger = EvidenceLedger(connection_factory)
    registry = ObjectRegistry(connection_factory, ledger)
    atlas = register_object(registry, tenant, "Atlas", "atlas")
    evidence = commit_evidence(
        ledger, tenant, source="chat", item="atlas", content="Atlas is in review."
    )
    bind_objects(registry, evidence, (atlas,), principal(tenant))

    class Model:
        _runner = SimpleNamespace(calls=0)

        def deliberate(self, request):
            self._runner.calls += 1
            item = next(
                e
                for e in request.context.visible_evidence
                if e.content == evidence.candidate.content
            )
            return SemanticTurnResponse(
                calls=(
                    AnswerCall(
                        segments=(
                            AnswerSegment(
                                text=item.content, factual=True, citation_handles=(item.handle,)
                            ),
                        ),
                        coverage_statement="Controlled source-backed answer.",
                    ),
                )
            )

    class Embeddings:
        model_id = "controlled-embedding"
        model_digest = "a" * 64
        dimensions = 512
        calls = 0

        def embed(self, texts):
            self.calls += 1
            return tuple((1.0, *(0.0 for _ in range(511))) for _ in texts)

    model = Model()
    result = run_questions(
        connection_factory,
        model,
        Embeddings(),
        tenant,
        tmp_path,
        selected=(("atlas", "What is Atlas's status?"),),
    )
    assert result[0]["replay_call_free"]
    assert model._runner.calls == 1
    assert result[0]["answer"]["segments"][0]["citations"][0]["evidence_id"] == evidence.evidence_id
