"""Exact Alpen source bodies in small authored historical-duplicate fixtures.

This proves correction mechanics through native writers, not whole-database replay,
semantic discovery, historical authority equivalence or live-model behavior.
"""

import hashlib
import json
from pathlib import Path

import pytest

from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock, RunId, SourceInstanceId
from fyralis.objects import (
    ContextualBindEvidenceRequest,
    CorrectIdentityRequest,
    Mention,
    ObjectKind,
    ObjectRegistry,
    RegisterObjectRequest,
    SourceReferenceInput,
)
from fyralis.retrieval import PostgresRetrieval
from fyralis.semantic_loop import PostgresObjectLocalStateStore, PostgresRunJournal
from fyralis.semantic_loop.goal_store import PostgresGoalStore
from fyralis.semantic_loop.goals import GoalOperation
from fyralis.semantic_loop.object_states import (
    ObjectLocalStateFormationContext,
    make_object_local_state_entry_effect,
    make_object_local_state_entry_mutation,
)
from tests.retrieval.conftest import commit_evidence, principal
from tests.support.semantic_loop_object_states import _start_run

INPUT = (
    Path(__file__).parents[2]
    / "artifacts/alpen-identity-core-20261025/historical-rehearsal-input.json"
)
FROZEN = json.loads(INPUT.read_text())


@pytest.mark.parametrize("case", FROZEN["cases"], ids=lambda case: case["label"])
def test_source_backed_historical_correction_continuity_and_replay(
    connection_factory,
    instant,
    tenant,
    case,
):
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    registry = ObjectRegistry(connection_factory, ledger, clock=FrozenClock(instant))
    viewer = principal(tenant)
    records = {item["evidence_id"]: item for item in FROZEN["evidence"]}
    proof = case["supporting_evidence"][0]
    original = records[proof["evidence_id"]]
    assert hashlib.sha256(original["content"].encode()).hexdigest() == proof["content_sha256"]
    assert proof["quote"] in original["content"]
    evidence = commit_evidence(
        ledger,
        tenant,
        source=original["source_instance_id"],
        item=original["source_item_key"],
        revision=original["revision_key"],
        content=original["content"],
        locator=original["source_locator"],
        attributes=tuple(tuple(attribute) for attribute in original["attributes"]),
    )
    native_key = next(
        ref for ref in case["target"]["native_keys"] if ref["reference_namespace"] != "author"
    )
    native = registry.register(
        RegisterObjectRequest(
            tenant_id=tenant,
            kind=ObjectKind(case["target"]["object_kind"]),
            canonical_name=case["target"]["canonical_name"],
            source_reference=SourceReferenceInput(
                source_instance_id=SourceInstanceId(native_key["source_instance_id"]),
                namespace=native_key["reference_namespace"],
                value=native_key["reference_value"],
            ),
        ),
        "historical-native",
    ).object
    # Explicitly author a prior source-derived duplicate. This is not a claim that
    # current IdentityService would admit the old mistake or that old rows were replayed.
    origin = registry.register(
        RegisterObjectRequest(
            tenant_id=tenant,
            kind=ObjectKind(case["source"]["object_kind"]),
            canonical_name=case["source"]["canonical_name"],
        ),
        "authored-historical-duplicate",
    ).object
    with connection_factory() as connection:
        connection.execute(
            "INSERT INTO objects.identity_definition_support VALUES (%s,%s,%s)",
            (str(tenant), str(origin.object_id), [str(evidence.evidence_id)]),
        )
    quote = proof["quote"]
    start = original["content"].index(quote)
    registry.bind(
        ContextualBindEvidenceRequest(
            tenant_id=tenant,
            evidence_id=evidence.evidence_id,
            mention=Mention(text=quote, start=start, end=start + len(quote)),
            resolver_version="authored-historical-fixture",
            principal=viewer,
            selected_object_ids=(origin.object_id,),
            support_evidence_ids=(evidence.evidence_id,),
            expected_registry_version=registry.object_registry_version(tenant),
        ),
        "historical-binding",
    )
    retrieval = PostgresRetrieval(connection_factory)
    journal = PostgresRunJournal(connection_factory, clock=FrozenClock(instant))
    states = PostgresObjectLocalStateStore(connection_factory, clock=FrozenClock(instant))
    goals = PostgresGoalStore(connection_factory, clock=FrozenClock(instant))
    before = _start_run(retrieval, journal, tenant, viewer, evidence, "before")
    target = states.load(tenant, viewer, before.snapshot, (origin.object_id,)).targets[0]
    mutation = make_object_local_state_entry_mutation(
        operation_ordinal=1,
        operation="add",
        dimension="source orientation",
        entry_id="historical-entry",
        entry_version=1,
        entry_version_id="historical-entry-v1",
        statement=quote,
        basis_evidence_ids=(evidence.evidence_id,),
        grounded_object_ids=(origin.object_id,),
        predecessor_version_id=None,
        close_disposition=None,
        close_reason=None,
    )
    effect = make_object_local_state_entry_effect(
        effect_ordinal=1,
        object_id=origin.object_id,
        expected_object_version=target.object_version,
        expected_state_version=0,
        expected_prior_effect_digest=None,
        supporting_evidence_ids=(evidence.evidence_id,),
        grounded_object_ids=(origin.object_id,),
        entry_mutations=(mutation,),
        active_entry_version_ids=(mutation.entry_version_id,),
        access_scope_digest=before.snapshot.access_scope_digest,
        formation_context=ObjectLocalStateFormationContext(
            turn_request_digest="1" * 64,
            model_evidence_ids=(evidence.evidence_id,),
            trigger_evidence_ids=(evidence.evidence_id,),
        ),
    )
    states.apply_effects(tenant, RunId("before"), viewer, (effect,))
    goal = None
    if origin.kind == ObjectKind.PERSON:
        goal = GoalOperation(
            goal_id="fixture-goal",
            operation="add",
            ordinal=1,
            expected_version=0,
            owner_object_id=origin.object_id,
            desired_state="Review this source-backed assignment",
            standing="inferred",
            grounded_object_ids=(origin.object_id,),
            operation_evidence_ids=(evidence.evidence_id,),
            supporting_evidence_ids=(evidence.evidence_id,),
            reason="Authored prior-Goal fixture, not a semantic extraction claim",
            access_scope_digest=before.snapshot.access_scope_digest,
        )
        goals.apply(tenant, RunId("before"), viewer, (goal,), expected_publication_sequence=0)
    correction = CorrectIdentityRequest(
        tenant_id=tenant,
        source_object_id=origin.object_id,
        target_object_id=native.object_id,
        expected_object_registry_version=registry.object_registry_version(tenant),
        principal=viewer,
        evidence_id=evidence.evidence_id,
        quote=quote,
        reason="Reviewed explicit source key/account mapping in the frozen Alpen plan",
    )
    corrected = registry.merge(correction, "source-backed-correction")
    assert registry.merge(correction, "source-backed-correction") == corrected
    after = _start_run(retrieval, journal, tenant, viewer, evidence, "after")
    loaded = states.load(tenant, viewer, after.snapshot, (native.object_id,))
    kept = next(item for item in loaded.targets if item.object_id == origin.object_id)
    assert kept.representative_object_id == native.object_id
    assert kept.current.active_entry_version_ids == (mutation.entry_version_id,)
    assert kept.current.active_entries[0].basis_evidence_ids == (evidence.evidence_id,)
    assert (
        states.load_version(tenant, viewer, origin.object_id, 1).active_entries[0].statement
        == quote
    )
    if goal is not None:
        assert (
            goals.load(tenant, viewer, after.snapshot, owner_object_ids=(native.object_id,))
            .goals[0]
            .owner_object_id
            == origin.object_id
        )
    with connection_factory() as connection:
        assert connection.execute("SELECT count(*) FROM objects.object_merges").fetchone()[0] == 1
        assert (
            connection.execute(
                "SELECT count(*) FROM semantic_runs.object_local_state_entry_versions"
            ).fetchone()[0]
            == 1
        )
