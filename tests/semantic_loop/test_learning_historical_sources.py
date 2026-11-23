"""Completed research preserves authorized source history across later unrelated intake."""

import json
import os
import subprocess
import sys
from datetime import UTC, datetime

import pytest

from fyralis.connectors import normalize_document
from fyralis.retrieval import RetrievalStaleSnapshot
from fyralis.semantic_loop import SemanticRunConflict
from tests.semantic_loop.test_learning_publication_prerequisites import _publication
from tests.support.retrieval_document_retrieval import _entitlement, _ledger, _occurrence
from tests.support.semantic_loop_scientific_learning import ScientificModel, _runtime


@pytest.mark.parametrize("source_mode", ["page", "search_context"])
def test_completed_source_receipt_keeps_history_but_rechecks_actual_document_access(
    connection_factory,
    instant,
    evidence_ledger,
    object_registry,
    tenant,
    source_mode,
    postgres_database_url,
    tmp_path,
    record_property,
):
    ledger = _ledger(connection_factory, tenant)
    source = _occurrence(tenant, _entitlement("retrieval-test"), document_key="reported-release")
    ledger.append_document_revision(normalize_document(source), "reported-release-source")
    root = source.source_locator

    class Model(ScientificModel):
        def run_learning_pass_with_tools(self, discovery, select, prepare, **options):
            question = prepare(select(self.discover_learning(discovery))[0])
            question.search(
                (f"Read {root}",), source_reads=(root,) if source_mode == "page" else ()
            )
            question.explain(
                "Keep the reported source qualifications; execution remains unverified."
            )
            question.publish_capabilities(_publication(question.current()).model_dump(mode="json"))
            self.saved = question.current()
            question.submit(self.test_learning_hypothesis(question.current()))

    model = Model()
    loop, frontier, request = _runtime(
        connection_factory,
        instant,
        evidence_ledger,
        object_registry,
        tenant,
        model,
        fallback_owner=True,
    )
    outcome = loop.run_pass_with_tools(frontier, request)
    assert outcome.status == "completed"
    refs = model.saved.capability_writes
    assert len(refs) == 1
    assert bool(model.saved.source_read_pages) == (source_mode == "page")
    originals = tuple(
        e
        for r in model.saved.search_rounds
        if r.source_search is not None
        for e in r.source_search.results.visible_evidence
    )
    assert any(e.document_title == source.title for e in originals)
    before = model.saved.model_dump_json()
    expected = loop.capabilities.get_many(request.principal, refs, review=False)
    completed = loop.completed_input(frontier, request)
    assert completed is not None
    loop.authorize_completed_input(request.principal, completed)

    # A private, unrelated document is new company intake. Its grants must not turn
    # the still-authorized original source into inaccessible historical research.
    ledger.append_document_revision(
        normalize_document(
            _occurrence(
                tenant,
                _entitlement("someone-else"),
                document_key="unrelated-private-doc",
            )
        ),
        "unrelated-document-intake",
    )
    assert loop.capabilities.get_many(request.principal, refs, review=False) == expected
    loop.authorize_completed_input(request.principal, completed)
    # Completed-context authority cannot grant an unfinished/new author a stale snapshot.
    with pytest.raises(RetrievalStaleSnapshot, match="entitlement version changed"):
        loop._authorize_source_searches(request, model.saved)

    ledger.append_document_entitlement(
        tenant,
        source.source_instance_id,
        source.document_key,
        _entitlement("someone-else", observed_at=datetime(2026, 8, 13, tzinfo=UTC)),
        "withdraw-actual-source",
    )
    with pytest.raises(SemanticRunConflict, match="no longer authorized"):
        loop.capabilities.get_many(request.principal, refs, review=False)
    with pytest.raises(SemanticRunConflict, match="no longer authorized"):
        loop.authorize_completed_input(request.principal, completed)
    ledger.append_document_entitlement(
        tenant,
        source.source_instance_id,
        source.document_key,
        _entitlement("retrieval-test", observed_at=datetime(2026, 8, 14, tzinfo=UTC)),
        "restore-actual-source",
    )
    assert loop.capabilities.get_many(request.principal, refs, review=False) == expected
    loop.authorize_completed_input(request.principal, completed)
    assert model.saved.model_dump_json() == before

    inputs = tmp_path / "historical-sources.json"
    inputs.write_text(
        json.dumps(
            {
                "database": postgres_database_url,
                "instant": instant.isoformat(),
                "frontier": frontier.model_dump(mode="json"),
                "seed": request.model_dump(mode="json"),
                "completed": completed.model_dump(mode="json"),
                "capabilities": [view.record.model_dump(mode="json") for view in expected],
                "outcomes": [x.model_dump(mode="json") for x in outcome.outcomes],
            }
        )
    )
    script = tmp_path / "historical-sources-cold.py"
    script.write_text("""import json, sys, psycopg
from datetime import datetime
from fyralis.foundation import FrozenClock
from fyralis.semantic_loop import (
    PostgresObjectLocalStateStore,
    PostgresInvestigationStore,
    CapabilityReference,
    LearningRunInput,
)
from fyralis.semantic_loop.learning import PostgresLearningStateWriter
from fyralis.semantic_loop.scientific_learning import (
    PostgresScientificLearningLoop,
    ScientificLearningFrontierRequest,
    ScientificLearningSeedRequest,
)
from scripts.qualify_learning_saved_flow import ReplayCursor, SQL_PROOF, fingerprints

value = json.load(open(sys.argv[1]))
readonly = [True]
connect = lambda: psycopg.connect(
    value["database"],
    options="-c default_transaction_read_only=on" if readonly[0] else "",
    cursor_factory=ReplayCursor,
)


class NoModel:
    def __getattr__(self, name):
        def forbidden(*args, **kwargs):
            raise AssertionError("No cold provider: " + name)

        return forbidden


clock = FrozenClock(datetime.fromisoformat(value["instant"]))
states = PostgresObjectLocalStateStore(connect, clock=clock)
loop = PostgresScientificLearningLoop(
    connect,
    NoModel(),
    states,
    PostgresLearningStateWriter(connect, states, clock=clock),
    PostgresInvestigationStore(connect, clock=clock),
    clock=clock,
)
request = ScientificLearningSeedRequest.model_validate_json(json.dumps(value["seed"]))
frontier = ScientificLearningFrontierRequest.model_validate_json(json.dumps(value["frontier"]))
before = fingerprints(connect)
loop.authorize_completed_input(
    request.principal, LearningRunInput.model_validate_json(json.dumps(value["completed"]))
)
refs = tuple(
    CapabilityReference(capability_id=r["capability_id"], version=r["version"])
    for r in value["capabilities"]
)
assert [
    v.record.model_dump(mode="json")
    for v in loop.capabilities.get_many(request.principal, refs, review=False)
] == value["capabilities"]
# Canonical completed-pass replay retains its required row lock. Data writes are
# still rejected by ReplayCursor and all table fingerprints must remain exact.
readonly[0] = False
replayed = loop.run_pass_with_tools(frontier, request)
assert (
    replayed.replayed
    and [x.model_dump(mode="json") for x in replayed.outcomes] == value["outcomes"]
)
assert fingerprints(connect) == before
assert SQL_PROOF.get("write_attempts", 0) == 0
print(
    json.dumps(
        {"passed": True, "providers": 0, "unchanged_scopes": len(before), "sql": dict(SQL_PROOF)}
    )
)
""")
    cold = subprocess.run(
        [sys.executable, str(script), str(inputs)],
        check=True,
        capture_output=True,
        text=True,
        timeout=60,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": "src:."},
    )
    proof = json.loads(cold.stdout.splitlines()[-1])
    assert proof["passed"] and proof["providers"] == 0 and proof["unchanged_scopes"] >= 140
    record_property("historical_source_cold", json.dumps(proof))
