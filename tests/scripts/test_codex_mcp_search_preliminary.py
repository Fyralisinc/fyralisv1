from __future__ import annotations

import psycopg
import pytest

from fyralis.semantic_loop import (
    InlineSearchExecutor,
    InlineSearchQuestions,
    InvestigateCall,
    NoChangeCall,
    ObjectLocalStateRevisionSupportMode,
    SemanticDisposition,
    SemanticTurnRequest,
    SemanticTurnResponse,
    StateEntryAdd,
    StateEntryRevision,
    UpdateObjectStateCall,
)
from scripts import run_codex_mcp_search_preliminary as runner


def test_preliminary_loop_one_fixture_admits_its_governing_fact(
    postgres_database_url: str,
) -> None:
    fixture = runner._seed(postgres_database_url)
    request = runner._request(fixture, runner.SCENARIOS[0][0], 1)

    class Model:
        def supports_inline_search(self, turn: SemanticTurnRequest) -> bool:
            return True

        def deliberate_with_search(
            self,
            turn: SemanticTurnRequest,
            execute_search: InlineSearchExecutor,
        ) -> SemanticTurnResponse:
            del execute_search
            return SemanticTurnResponse(
                calls=(
                    UpdateObjectStateCall(
                        object=turn.object_state_target_handles[0],
                        add=(
                            StateEntryAdd(
                                dimension="launch approval status",
                                statement="Direct Project's launch approval was granted.",
                                basis_evidence_handles=turn.context.trigger.evidence_handles,
                            ),
                        ),
                    ),
                )
            )

        def deliberate(self, turn: SemanticTurnRequest) -> SemanticTurnResponse:
            raise AssertionError("the v34 fixture must use in-session deliberation")

    outcome = runner._loop(fixture, Model()).run(request)

    assert outcome.disposition == SemanticDisposition.COMPLETED_WITH_WRITES
    assert (outcome.semantic_calls, outcome.searches, outcome.repairs) == (1, 0, 0)
    with psycopg.connect(postgres_database_url) as connection:
        assert connection.execute(
            """
            SELECT count(*)
            FROM semantic_runs.object_local_state_entry_versions
            WHERE tenant_id = %s
            """,
            (str(request.tenant_id),),
        ).fetchone() == (1,)


def test_preliminary_search_assay_is_explicit_and_uses_the_real_search_callback(
    postgres_database_url: str,
) -> None:
    fixture = runner._seed(postgres_database_url)
    request = runner._request(fixture, runner.SCENARIOS[1][0], 2)

    class Model:
        def supports_inline_search(self, turn: SemanticTurnRequest) -> bool:
            return True

        def deliberate_with_search(
            self,
            turn: SemanticTurnRequest,
            execute_search: InlineSearchExecutor,
        ) -> SemanticTurnResponse:
            result = execute_search(
                InlineSearchQuestions(
                    questions=("What governing record establishes Atlas Hidden launch approval?",)
                )
            )
            assert result.search.new_result_count == 1
            return SemanticTurnResponse(
                calls=(NoChangeCall(reason="Provider-free Search assay completed."),)
            )

        def deliberate(self, turn: SemanticTurnRequest) -> SemanticTurnResponse:
            raise AssertionError("the v34 fixture must use in-session deliberation")

    outcome = runner._loop(fixture, Model()).run(request)

    assert (outcome.semantic_calls, outcome.searches, outcome.repairs) == (1, 1, 0)
    assert "Call search_memory exactly 1 time" in runner._assay_instruction(2, 1, 1)
    chained = runner._assay_instruction(3, 2, 2)
    assert "What governing dependency controls Chain Project delivery?" in chained
    assert "What governing record establishes Nimbus Service production approval?" in chained
    assert "must not repeat Chain Project" in chained


def test_preliminary_loop_can_persist_the_configured_investigation(
    postgres_database_url: str,
) -> None:
    fixture = runner._seed(postgres_database_url)
    request = runner._request(fixture, runner.SCENARIOS[1][0], 2)

    class Model:
        def supports_inline_search(self, turn: SemanticTurnRequest) -> bool:
            return True

        def deliberate_with_search(
            self,
            turn: SemanticTurnRequest,
            execute_search: InlineSearchExecutor,
        ) -> SemanticTurnResponse:
            del execute_search
            return SemanticTurnResponse(
                calls=(
                    InvestigateCall(
                        focus_objects=(turn.object_state_target_handles[0],),
                        question="What governing record establishes Atlas Hidden launch status?",
                        materiality="The visible attributed report lacks governing authority.",
                        resolution_need="Retrieve the governing launch record.",
                        seed_evidence_handles=turn.context.trigger.evidence_handles,
                    ),
                )
            )

        def deliberate(self, turn: SemanticTurnRequest) -> SemanticTurnResponse:
            raise AssertionError("the v34 fixture must use in-session deliberation")

    outcome = runner._loop(fixture, Model()).run(request)

    assert outcome.disposition == SemanticDisposition.COMPLETED_WITH_INVESTIGATIONS
    with psycopg.connect(postgres_database_url) as connection:
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.investigations WHERE tenant_id = %s",
            (str(request.tenant_id),),
        ).fetchone() == (1,)


def test_loop_three_requires_its_second_search_to_expose_new_context() -> None:
    first = {
        "event": "tool_call_completed",
        "new_result_count": 1,
        "new_handles": ["h_first"],
    }
    empty_second = {
        "event": "tool_call_completed",
        "new_result_count": 0,
        "new_handles": [],
    }
    useful_second = {
        "event": "tool_call_completed",
        "new_result_count": 1,
        "new_handles": ["h_second"],
    }

    assert runner._search_acceptance_failures(3, [first, empty_second]) == [
        "second_search_added_no_context"
    ]
    assert runner._search_acceptance_failures(3, [first, useful_second]) == []
    assert runner._search_acceptance_failures(2, [first, empty_second]) == []


def test_loop_three_exact_two_hop_assay_exposes_new_context(
    postgres_database_url: str,
) -> None:
    fixture = runner._seed(postgres_database_url)
    request = runner._request(fixture, runner.SCENARIOS[2][0], 3)

    class Model:
        def supports_inline_search(self, turn: SemanticTurnRequest) -> bool:
            return True

        def deliberate_with_search(
            self,
            turn: SemanticTurnRequest,
            execute_search: InlineSearchExecutor,
        ) -> SemanticTurnResponse:
            first = execute_search(
                InlineSearchQuestions(
                    questions=("What governing dependency controls Chain Project delivery?",)
                )
            )
            second = execute_search(
                InlineSearchQuestions(
                    questions=(
                        "What governing record establishes Nimbus Service production approval?",
                    )
                )
            )
            assert first.search.new_result_count == 1
            assert second.search.new_result_count == 1
            assert any(
                "requires Nimbus Service approval" in item.content
                for item in first.search.results.visible_evidence
            )
            assert any(
                "production approval as granted" in item.content
                for item in second.search.results.visible_evidence
            )
            return SemanticTurnResponse(
                calls=(NoChangeCall(reason="Provider-free two-hop Search assay completed."),)
            )

        def deliberate(self, turn: SemanticTurnRequest) -> SemanticTurnResponse:
            raise AssertionError("the v34 fixture must use in-session deliberation")

    outcome = runner._loop(fixture, Model()).run(request)

    assert (outcome.semantic_calls, outcome.searches, outcome.repairs) == (1, 2, 0)


def test_loop_five_revises_loop_two_state_and_replays_without_calls(
    postgres_database_url: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fixture = runner._seed(postgres_database_url)
    loop_two_request = runner._request(fixture, runner.SCENARIOS[1][0], 2)

    class LoopTwoModel:
        calls = 0

        def supports_inline_search(self, turn: SemanticTurnRequest) -> bool:
            return True

        def deliberate_with_search(
            self,
            turn: SemanticTurnRequest,
            execute_search: InlineSearchExecutor,
        ) -> SemanticTurnResponse:
            self.calls += 1
            result = execute_search(
                InlineSearchQuestions(
                    questions=("What governing record establishes Atlas Hidden launch approval?",)
                )
            )
            authority = next(
                item
                for item in result.search.results.visible_evidence
                if "approval as granted" in item.content
            )
            return SemanticTurnResponse(
                calls=(
                    UpdateObjectStateCall(
                        object=turn.object_state_target_handles[0],
                        add=(
                            StateEntryAdd(
                                dimension="launch approval status",
                                statement="Atlas Hidden launch approval is granted.",
                                basis_evidence_handles=(authority.handle,),
                            ),
                        ),
                    ),
                )
            )

        def deliberate(self, turn: SemanticTurnRequest) -> SemanticTurnResponse:
            raise AssertionError("the v34 fixture must use in-session deliberation")

    loop_two_model = LoopTwoModel()
    loop_two = runner._loop(fixture, loop_two_model).run(loop_two_request)
    assert loop_two.disposition == SemanticDisposition.COMPLETED_WITH_WRITES
    assert (loop_two_model.calls, loop_two.searches) == (1, 1)

    runner._seed_lifecycle(fixture)
    loop_five_request = runner._request(fixture, runner.SCENARIOS[4][0], 5)

    class LoopFiveModel:
        calls = 0

        def supports_inline_search(self, turn: SemanticTurnRequest) -> bool:
            return True

        def deliberate_with_search(
            self,
            turn: SemanticTurnRequest,
            execute_search: InlineSearchExecutor,
        ) -> SemanticTurnResponse:
            self.calls += 1
            state = next(
                item
                for item in turn.object_local_states
                if any(entry.dimension == "launch approval status" for entry in item.entries)
            )
            prior = next(
                entry for entry in state.entries if entry.dimension == "launch approval status"
            )
            assert prior.statement == "Atlas Hidden launch approval is granted."
            assert prior.entry in turn.required_state_review_entry_handles
            result = execute_search(
                InlineSearchQuestions(
                    questions=("What governing correction changed Atlas Hidden launch approval?",)
                )
            )
            correction = next(
                item
                for item in result.search.results.visible_evidence
                if "correction revokes approval" in item.content
            )
            return SemanticTurnResponse(
                calls=(
                    UpdateObjectStateCall(
                        object=state.object_handle,
                        revise=(
                            StateEntryRevision(
                                entry=prior.entry,
                                support_mode=ObjectLocalStateRevisionSupportMode.REPLACE,
                                statement=(
                                    "Atlas Hidden launch approval is revoked and launch is blocked."
                                ),
                                basis_evidence_handles=(correction.handle,),
                            ),
                        ),
                    ),
                )
            )

        def deliberate(self, turn: SemanticTurnRequest) -> SemanticTurnResponse:
            raise AssertionError("the v34 fixture must use in-session deliberation")

    loop_five_model = LoopFiveModel()
    semantic_loop = runner._loop(fixture, loop_five_model)
    first = semantic_loop.run(loop_five_request)
    assert first.disposition == SemanticDisposition.COMPLETED_WITH_WRITES
    assert (loop_five_model.calls, first.searches, first.repairs) == (1, 1, 0)

    retrieval = fixture["retrieval"]

    def unexpected_search(*args: object, **kwargs: object) -> object:
        raise AssertionError("terminal replay must not execute Search")

    monkeypatch.setattr(retrieval, "search", unexpected_search)
    replay = semantic_loop.run(loop_five_request)

    assert replay.replayed is True
    assert loop_five_model.calls == 1
    with psycopg.connect(postgres_database_url) as connection:
        assert connection.execute(
            """
            SELECT statement
            FROM semantic_runs.object_local_state_entry_versions
            WHERE tenant_id = %s
            ORDER BY created_at, entry_version
            """,
            (str(loop_five_request.tenant_id),),
        ).fetchall() == [
            ("Atlas Hidden launch approval is granted.",),
            ("Atlas Hidden launch approval is revoked and launch is blocked.",),
        ]
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.searches WHERE tenant_id = %s",
            (str(loop_five_request.tenant_id),),
        ).fetchone() == (2,)
