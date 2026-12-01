"""Qualification must use native company context and reject misleading source envelopes."""

import hashlib
import json
from datetime import UTC, datetime

import psycopg
import pytest

from fyralis.app import compose_runtime
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.identity_batch import IdentityBatchLookup
from fyralis.semantic_loop import (
    INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION,
    INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
    InlineSearchQuestions,
    SemanticExecutionConfig,
    reconciliation_request,
)
from scripts import qualify_goal_selection as qualification
from tests.goals.test_goal_runtime import CAPABILITIES, GoalProvider, prepare, request_for


def test_retired_read_only_model_dispatch_refuses_before_database_or_provider(
    monkeypatch, tmp_path, capsys
):
    import sys

    monkeypatch.setattr(
        sys,
        "argv",
        [
            "qualify_goal_selection",
            str(tmp_path / "uncreated"),
            "--database",
            "forbidden",
            "--expected-database-oid",
            "1",
            "--live",
        ],
    )
    monkeypatch.setattr(
        qualification.psycopg,
        "connect",
        lambda *a, **k: pytest.fail("Retired dispatch cannot open a database"),
    )
    with pytest.raises(SystemExit) as error:
        qualification.main()
    assert error.value.code == 2
    assert "Read-only model-only dispatch is retired" in capsys.readouterr().err
    assert not (tmp_path / "uncreated").exists()


def test_native_preparation_keeps_company_memory_and_corrects_bad_metadata(
    connection_factory,
    postgres_database_url,
    tmp_path,
    monkeypatch,
):
    writer = GoalProvider(sibling_state=True)
    app, tenant, viewer, owner, atlas = prepare(connection_factory, writer)
    request = request_for(app, tenant, viewer, owner, atlas, 1)
    outcome = app.semantic_loop.run(request)
    assert outcome.goal_receipt and outcome.object_state_receipt
    evidence = app.retrieval.expose(tenant, viewer, request.context).evidence[0].evidence_id
    original = app.evidence.get(tenant, evidence, viewer)
    corpus = tmp_path / "sources.json"
    corpus.write_text(
        json.dumps(
            {
                "sources": [
                    {
                        "evidence_id": str(evidence),
                        "content_sha256": hashlib.sha256(
                            original.candidate.content.encode()
                        ).hexdigest(),
                    }
                ]
            }
        )
    )
    monkeypatch.setattr(qualification, "CORPUS", corpus)

    def connect():
        return psycopg.connect(
            postgres_database_url,
            options="-c default_transaction_read_only=on",
        )

    def forbid_dispatch(*args, **kwargs):
        raise AssertionError("Preparation must not dispatch a model")

    provider = CodexCliProvider(
        CodexCliConfig(),
        runner=forbid_dispatch,
        tool_runner=forbid_dispatch,
    )
    reader = compose_runtime(
        connect,
        provider,
        identity_model=provider,
        normal_write_capabilities=CAPABILITIES,
        semantic_config=SemanticExecutionConfig(
            company_state_owner_object_id=owner.object_id,
            prompt_version=INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION,
            protocol_version=INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
        ),
    )
    case = {"evidence_ids": [str(evidence)]}
    session, turn, cards = qualification.prepare_case(reader, provider, viewer, case, tmp_path)
    projected = reconciliation_request(turn)
    assert any("Launch Atlas" in g.desired_state for g in projected.goals)
    assert "Atlas legal approval is complete" in projected.model_dump_json()
    assert cards[0]["candidate_links"]
    assert turn.remaining_search_rounds > 0
    assert projected.company_state_fallback_handle is not None
    without_company = turn.model_copy(update={"company_state_fallback_handle": None})
    with pytest.raises(AssertionError, match="company owner not issued"):
        qualification.verify_context(reader, viewer, session, without_company, case)

    # Reproduce the previous fixture corruption, then accept the original native context.
    trigger = turn.context.visible_evidence[0]
    stale = turn.model_copy(
        update={
            "context": turn.context.model_copy(
                update={
                    "visible_evidence": (
                        trigger.model_copy(
                            update={
                                "recorded_at": datetime(2026, 8, 10, tzinfo=UTC),
                            }
                        ),
                        *turn.context.visible_evidence[1:],
                    ),
                }
            )
        }
    )
    with pytest.raises(AssertionError, match="capture time changed"):
        qualification.verify_context(reader, viewer, session, stale, case)
    wrong_authority = turn.model_copy(
        update={
            "context": turn.context.model_copy(
                update={
                    "source_context": tuple(
                        s.model_copy(update={"authority_notes": "Invented authority"})
                        for s in turn.context.source_context
                    ),
                }
            )
        }
    )
    with pytest.raises(AssertionError, match="authority_notes changed"):
        qualification.verify_context(reader, viewer, session, wrong_authority, case)
    assert qualification.verify_context(reader, viewer, session, turn, case)["goals"] == 1

    lookup = session.lookup(
        IdentityBatchLookup.model_validate_json(
            json.dumps(
                {
                    "sources": [
                        {
                            "source": cards[0]["source"],
                            "names": ["Atlas"],
                        }
                    ]
                }
            )
        )
    )
    assert lookup["sources"][0]["candidates"]
    goal_page = session.lookup_goals({"owner": projected.goals[0].owner.model_dump(mode="json")})
    assert "Launch Atlas by September 30" in json.dumps(goal_page)
    searched = session.search(
        InlineSearchQuestions(
            questions=("What is the Atlas launch commitment and legal approval?",),
            breadth="focused",
        )
    )
    assert searched.identity_evidence_ids
    assert searched.remaining_search_rounds == turn.remaining_search_rounds - 1
    assert (tmp_path / "context-events.jsonl").exists()
    with connect() as connection:
        assert connection.execute("SHOW transaction_read_only").fetchone()[0] == "on"
    # No provider dispatch, canonical staging, or publication occurs on the read-only path.
