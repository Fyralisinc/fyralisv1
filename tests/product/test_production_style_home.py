"""Native personal Home publication/replay over sourced synthetic Goal state."""

import hashlib
import json
from types import SimpleNamespace

import pytest

from fyralis.app import compose_runtime
from fyralis.foundation import FrozenClock, RunId
from fyralis.objects import ObjectKind
from fyralis.semantic_loop import GoalOperation
from tests.goals.test_goal_store import scenario as scenario
from tests.retrieval.conftest import bind_objects, commit_evidence, register_object
from tests.support.modular_company_seed import NoSemanticCalls
from tests.support.production_style_home import install_production_style_home
from tests.support.semantic_loop_object_states import _start_run


def _saved_hashes(connect):
    result = {}
    with connect() as connection:
        for table in (
            "semantic_runs.person_goal_views",
            "semantic_runs.goal_versions",
            "semantic_runs.goal_gap_changes",
            "evidence.items",
        ):
            rows = connection.execute("SELECT row_to_json(t) FROM " + table + " t").fetchall()
            encoded = sorted(json.dumps(row[0], sort_keys=True, default=str) for row in rows)
            result[table] = hashlib.sha256("\n".join(encoded).encode()).hexdigest()
    return result


def test_native_personal_home_source_priority_replay_readonly_and_access_recovery(
    scenario, connection_factory, tmp_path, instant
):
    tenant, principal, original_sources, _, _, _, op, _, registry, ledger = scenario
    actor = register_object(registry, tenant, "Preparer", "demo-person", kind=ObjectKind.PERSON)
    role = "Preparer leads the operating review and owns the launch readiness decision."
    position = "Launch is waiting on a current passing security report; no approval is recorded."
    action = (
        "Preparer should ask the security owner for the current report before approving launch."
    )
    source = commit_evidence(
        ledger,
        tenant,
        source="authored-operating-review",
        item="1",
        content="Synthetic Rook company scenario.\n" + "\n".join((role, position, action)),
    )
    owner_record = registry.get(tenant, op().owner_object_id, principal)
    assert owner_record is not None
    bind_objects(registry, source, (actor, owner_record), principal)
    allowed = [True]

    def reader(viewer, goal):
        return allowed[0] and viewer == principal and goal.tenant_id == tenant

    runtime = compose_runtime(
        connection_factory,
        NoSemanticCalls(),
        clock=FrozenClock(instant),
        goal_gap_reader_authorizer=reader,
    )
    basis = _start_run(
        runtime.retrieval, runtime.journal, tenant, principal, source, "home-demo-goals"
    )
    owner = op().owner_object_id
    operation = dict(
        operation="add",
        expected_version=0,
        owner_object_id=owner,
        grounded_object_ids=(owner,),
        operation_evidence_ids=(original_sources[0].evidence_id,),
        supporting_evidence_ids=(original_sources[0].evidence_id,),
        reason="Authored explicit synthetic operating-review outcome and source relationship.",
        access_scope_digest=basis.snapshot.access_scope_digest,
    )
    runtime.goals.apply(
        tenant,
        RunId("home-demo-goals"),
        principal,
        (
            GoalOperation(
                **operation,
                goal_id="demo-launch-ready",
                ordinal=1,
                desired_state="Launch has current passing security evidence and explicit review.",
                contextual_object_ids=(actor.object_id,),
            ),
            GoalOperation(
                **(
                    operation
                    | {
                        "operation_evidence_ids": (original_sources[0].evidence_id,),
                        "supporting_evidence_ids": (original_sources[0].evidence_id,),
                    }
                ),
                goal_id="other-company-outcome",
                ordinal=2,
                desired_state="The company launch remains an independently browsable outcome.",
            ),
        ),
        expected_publication_sequence=0,
    )
    context = {
        "goal_ids": {"operating_review": "demo-launch-ready"},
        "source_ids": {"operating_review": str(source.evidence_id)},
        "owner_ids": [str(owner)],
        "home_cards": [
            {
                "key": "operating_review",
                "title": "Review launch readiness",
                "desired_state": "Launch has current passing security evidence and explicit review.",
                "source_query": "Preparer operating review security report",
                "relationship": "You lead the operating review and readiness decision.",
                "priority": "now",
                "priority_reason": "Security evidence must precede approval.",
                "status": "blocked",
                "position": position,
                "next_move": "Ask the security owner for the current passing report.",
                "next_reason": "Review the evidence before deciding whether launch is ready.",
                "relationship_quote": role,
                "priority_quote": action,
                "status_quote": position,
                "next_quote": action,
            }
        ],
    }
    seed = SimpleNamespace(actor=actor)
    first = install_production_style_home(runtime, principal, seed, context, tmp_path / "first")
    assert first["prepared"]["canonical_goal_writes"] == 0
    assert first["authored_preparation_calls"] == 1 and first["physical_model_calls"] == 0
    view = first["view"]
    assert view["freshness"] == "current" and view["unresolved_goal_count"] == 1
    card = view["cards"][0]
    assert (card["goal_id"], card["person_id"], card["rank"], card["priority"], card["status"]) == (
        "demo-launch-ready",
        str(actor.object_id),
        1,
        "now",
        "blocked",
    )
    assert card["next_support"][0]["evidence_id"] == source.evidence_id
    assert card["next_support"][0]["quote"] == action
    saved = _saved_hashes(connection_factory)
    replay = install_production_style_home(runtime, principal, seed, context, tmp_path / "replay")
    assert replay["prepared"]["replayed"] and replay["authored_preparation_calls"] == 0
    original_receipt = tmp_path / "first" / "personal-home.json"
    original_bytes = original_receipt.read_bytes()
    readback = install_production_style_home(
        runtime,
        principal,
        seed,
        context,
        tmp_path / "first",
        read_only=True,
    )
    assert readback["view"] == view and not runtime.person_goals.configured
    assert original_receipt.read_bytes() == original_bytes
    missing_directory = tmp_path / "readback"
    assert (
        install_production_style_home(
            runtime,
            principal,
            seed,
            context,
            missing_directory,
            read_only=True,
        )["view"]
        == view
    )
    assert not missing_directory.exists()
    assert _saved_hashes(connection_factory) == saved
    allowed[0] = False
    with pytest.raises(PermissionError, match="catalog input access changed"):
        runtime.person_goals.read(principal, actor.object_id)
    allowed[0] = True
    assert runtime.person_goals.read(principal, actor.object_id) == view
    assert _saved_hashes(connection_factory) == saved
