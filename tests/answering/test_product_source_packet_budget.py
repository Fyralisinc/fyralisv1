"""Native source reads fit the complete packet without model-sized bookkeeping."""

import json

import pytest

from fyralis.answering import QuestionRequest
from fyralis.app.compose import compose_runtime
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock, RunId
from fyralis.objects import ObjectRegistry
from fyralis.providers.codex_cli import _strict_output_schema
from fyralis.providers.codex_transport import CodexCliConfig
from fyralis.providers.product_ask_cli import ProductAskCliProvider
from fyralis.retrieval import BootstrapMode, BootstrapRequest, RetrievalBudget
from fyralis.semantic_loop import (
    AnswerCall,
    AnswerSegment,
    SearchCall,
    SemanticExecutionConfig,
    SemanticTurnResponse,
)
from fyralis.semantic_loop.errors import SemanticModelPreflightError
from tests.retrieval.conftest import principal, register_object
from tests.support.semantic_loop_state_discovery import seed


def test_initial_hydration_counts_existing_originals(connection_factory, tenant, instant):
    evidence = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    objects = ObjectRegistry(connection_factory, evidence, clock=FrozenClock(instant))
    rows = []
    for name in ("Vega", "Tethys"):
        owner = register_object(objects, tenant, name, name.lower())
        raw = seed(
            connection_factory,
            evidence,
            objects,
            tenant,
            owner,
            f"{name} requires a reviewed rehearsal. " * 45,
        )
        rows.append((owner, raw))
    wire = ProductAskCliProvider(CodexCliConfig())
    app = compose_runtime(connection_factory, wire)
    viewer = principal(tenant)
    config = SemanticExecutionConfig(product_question=True, bootstrap_max_characters=3_000)
    request = QuestionRequest(
        tenant_id=tenant,
        principal=viewer,
        question_run_id=RunId("initial-budget"),
        question="Compare original source requirements for Vega and Tethys.",
        state_candidate_version_ids=(f"{rows[1][0].object_id}-role-v1",),
        config=config,
    )
    steps = app.answering.answer_steps(request)
    native = next(steps)
    initial = app.retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=request.question_run_id,
            snapshot=native.context.snapshot,
            question="Vega",
            budget=RetrievalBudget(max_results=1, max_characters=3_000),
        ),
    )
    assert len(initial.visible_evidence) == 1
    initial = initial.model_copy(update={"trigger": native.context.trigger})
    native = native.model_copy(update={"context": initial})
    prepared = app.semantic_loop.prepare_identity_context(native)
    result = app.semantic_loop._hydrate_discovered_state(
        native,
        initial,
        prepared.state.object_state_snapshot,
    )
    assert sum(len(e.content) for e in result.visible_evidence) <= 3_000
    assert result.visible_evidence == initial.visible_evidence
    assert result.retrieval_coverage.truncated
    steps.close()


@pytest.mark.parametrize("search_rounds", (1, 2))
def test_optional_search_fits_without_model_repair_and_replays(
    connection_factory,
    tenant,
    instant,
    monkeypatch,
    search_rounds,
):
    evidence = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    objects = ObjectRegistry(connection_factory, evidence, clock=FrozenClock(instant))
    rows = []
    for name, copies in (("Vega", 40), ("Rigel", 240), ("Tethys", 80)):
        owner = register_object(objects, tenant, name, name.lower())
        raw = seed(
            connection_factory,
            evidence,
            objects,
            tenant,
            owner,
            f"{name} requires an independently reviewed rehearsal before launch. " * copies,
            statement=f"{name} requires a reviewed launch rehearsal.",
        )
        rows.append((owner, raw))
    wire = ProductAskCliProvider(CodexCliConfig())

    class Model:
        calls = 0
        limit = None
        rejected = 0

        def preflight(self, turn):
            size = len(wire.render_prompt(turn)) + len(json.dumps(_strict_output_schema(turn)))
            if self.limit is None:
                self.limit = size + (10_000 if search_rounds == 1 else 1_000)
            if size > self.limit:
                self.rejected += 1
                raise SemanticModelPreflightError("question_input_budget_exceeded")

        def deliberate(self, turn):
            self.calls += 1
            assert turn.repair_scope is None
            if self.calls <= search_rounds:
                return SemanticTurnResponse(
                    calls=(
                        SearchCall(
                            questions=(
                                "Rigel Tethys original reviewed launch rehearsal"
                                + (" additional records" if self.calls == 2 else ""),
                            ),
                        ),
                    )
                )
            originals = {
                e.handle: e
                for e in (
                    *turn.context.visible_evidence,
                    *(e for s in turn.search_results for e in s.results.visible_evidence),
                )
            }
            selected = [
                e
                for e in originals.values()
                if ("Tethys" if search_rounds == 1 else "Vega") in e.content
            ]
            assert selected
            packet = json.JSONDecoder().raw_decode(
                wire.render_prompt(turn).partition("QUESTION_RECORDS_JSON\n")[2]
            )[0]
            assert packet["search_coverage"][0]["truncated"]
            assert packet["search_coverage"][0]["omissions"]
            return SemanticTurnResponse(
                calls=(
                    AnswerCall(
                        segments=tuple(
                            AnswerSegment(
                                text=e.content.split(".")[0] + ".",
                                factual=True,
                                citation_handles=(e.handle,),
                            )
                            for e in selected
                        ),
                        coverage_statement=(
                            "The captured Tethys requirement."
                            if search_rounds == 1
                            else "The captured Vega requirement; the bounded reads do not establish "
                            "Tethys's original requirement."
                        ),
                    ),
                )
            )

    model = Model()
    app = compose_runtime(connection_factory, model)
    original_search = app.retrieval.search
    searches = []

    def search(*args):
        searches.append(args[2])
        return original_search(*args)

    monkeypatch.setattr(app.retrieval, "search", search)
    request = QuestionRequest(
        tenant_id=tenant,
        principal=principal(tenant),
        question_run_id=RunId("fitted-search"),
        question="Compare original source requirements for Vega and Tethys.",
        state_candidate_version_ids=tuple(f"{o.object_id}-role-v1" for o, _ in rows),
        config=SemanticExecutionConfig(
            product_question=True,
            bootstrap_max_characters=4_000,
            search_max_characters=20_000 if search_rounds == 1 else 80_000,
            max_search_rounds=search_rounds,
        ),
    )
    request = request.model_copy(update={"snapshot": app.answering.freeze_product_request(request)})
    released = app.answering.ask_with_receipt(request)
    assert model.calls == search_rounds + 1
    if search_rounds == 1:
        assert 1 <= model.rejected <= 3
        assert 2 <= len(searches) <= 4
    else:
        assert model.rejected >= 8
        assert 10 <= len(searches) <= 20
        assert min(s.budget.max_characters for s in searches) < 10_000
    assert released.answer.searches == search_rounds
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT repair_count FROM semantic_runs.runs WHERE tenant_id=%s AND semantic_run_id=%s",
            (str(tenant), str(request.question_run_id)),
        ).fetchone() == (0,)
    assert searches[-1].budget.max_characters < searches[0].budget.max_characters
    assert all(s.snapshot == searches[0].snapshot for s in searches)
    for questions in {s.questions for s in searches}:
        attempts = [s for s in searches if s.questions == questions]
        assert all(s.anchors == attempts[0].anchors for s in attempts)
    app.answering.reauthorize(request.principal, released)
    replay = app.answering.ask_with_receipt(request)
    assert replay.answer.replayed and model.calls == search_rounds + 1
    assert replay.answer.model_copy(update={"replayed": False}) == released.answer
