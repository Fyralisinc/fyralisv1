"""Native Jira capture through Learning publication and signed Ask original readback."""

import asyncio
import re
from copy import deepcopy

import pytest
from psycopg_pool import ConnectionPool, NullConnectionPool

from fyralis.app import GoalHostPolicy, compose_runtime
from fyralis.app.database_scope import reset_pool_connection
from fyralis.foundation import FrozenClock, PostgresSessionLocks
from fyralis.objects import ObjectKind
from fyralis.semantic_loop import AnswerCall, AnswerSegment, SearchCall, SemanticTurnResponse
from fyralis.semantic_loop.types import MessageInterpretation
from tests.product.test_product_human_feedback import browser
from tests.retrieval.conftest import principal as operator_principal
from tests.retrieval.conftest import register_object
from tests.support.full_fyralis_intake import (
    SOURCE,
    check_audit_answer,
    qualify_audit_comparison,
    run_intake_journey,
)


@pytest.fixture
def host_connections(postgres_database_url):
    with (
        ConnectionPool(
            postgres_database_url, min_size=2, max_size=8, reset=reset_pool_connection
        ) as pool,
        NullConnectionPool(postgres_database_url, max_size=8) as lock_pool,
    ):
        pool.wait()
        yield pool.connection, PostgresSessionLocks(lock_pool.connection)
        assert pool.get_stats().get("requests_errors", 0) == 0


def test_jira_intake_learns_only_comparable_audits_and_signed_ask_reopens_each_original(
    host_connections,
    tenant,
    instant,
    tmp_path,
):
    connection_factory, session_locks = host_connections

    class ReadAuditRates:
        def deliberate(self, turn):
            evidence = {
                item.source_item_key: item
                for context in (turn.context, *(search.results for search in turn.search_results))
                for item in context.visible_evidence
            }
            claims = []
            for key, label, pattern in (
                ("jira:issue:20001", "Current", r"conversion=(\d+%)"),
                ("jira:issue:20002", "Prior", r"recorded (\d+%) conversion"),
            ):
                if key not in evidence:
                    return SemanticTurnResponse(
                        calls=(
                            SearchCall(
                                questions=(f"Find original {key} comparable pipeline audit",)
                            ),
                        )
                    )
                source = evidence[key]
                rate = re.search(pattern, source.content)
                assert rate is not None
                claims.append(
                    AnswerSegment(
                        text=f"{label} audit: {rate[1]}",
                        factual=True,
                        citation_handles=(source.handle,),
                    )
                )
            return SemanticTurnResponse(
                calls=(
                    AnswerCall(
                        segments=tuple(claims),
                        coverage_statement="Both comparable audits.",
                        message_interpretation=MessageInterpretation(),
                    ),
                )
            )

    clock = FrozenClock(instant)
    principal = operator_principal(tenant)
    runtime = compose_runtime(
        connection_factory,
        ReadAuditRates(),
        clock=clock,
        session_locks=session_locks,
    )
    owner = register_object(
        runtime.objects,
        tenant,
        "Audit team",
        "company",
        kind=ObjectKind.ORGANIZATION,
    )
    intake = run_intake_journey(
        connection_factory,
        tmp_path / "connector",
        clock,
        principal,
        owner.object_id,
        session_locks=session_locks,
    )

    assert intake.answer["answer_origin"] == "stored_state"
    assert intake.answer["state_entry_version_id"] == intake.learned_entry_version_id
    prior = runtime.evidence.head(tenant, SOURCE, "jira:issue:20002").evidence_id
    assert set(intake.cited_evidence_ids) == {intake.baseline_evidence_id, prior}
    app, _, headers = browser(
        runtime,
        GoalHostPolicy(
            principal=principal,
            product_goal_owner_object_ids=frozenset({owner.object_id}),
        ),
    )
    saved = asyncio.run(qualify_audit_comparison(app, headers, intake.baseline_evidence_id, prior))
    expected = [
        ("Current audit: 18%", (intake.baseline_evidence_id,)),
        ("Prior audit: 19%", (prior,)),
    ]
    for swapped_field in ("rates", "citations"):
        wrong = deepcopy(saved)
        current, previous = wrong["segments"]
        if swapped_field == "rates":
            current["text"], previous["text"] = "Current audit: 19%", "Prior audit: 18%"
        else:
            current["citations"], previous["citations"] = (
                previous["citations"],
                current["citations"],
            )
        with pytest.raises(AssertionError):
            check_audit_answer(wrong, expected)
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT (SELECT count(*) FROM tool_execution.work WHERE tenant_id=%s), "
            "(SELECT count(*) FROM tool_execution.actions WHERE tenant_id=%s)",
            (tenant, tenant),
        ).fetchone() == (0, 0)
