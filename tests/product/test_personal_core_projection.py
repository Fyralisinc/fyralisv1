"""Canonical involvement reaches personal reads without personal inference or repair."""

from pydantic import SecretStr

from fyralis.app import GoalHostPolicy, compose_runtime
from fyralis.app.goal_graph import GoalRelationWriteRequest
from fyralis.foundation import RunId
from fyralis.product import ProductGoalApiHttpApp
from fyralis.providers import ScriptedProvider
from fyralis.semantic_loop import GoalRelation
from tests.goals.test_goal_next_maintenance import maintained as maintained
from tests.goals.test_goal_store import scenario as scenario
from tests.goals.test_person_goal_service import setup_service
from tests.product.test_goal_projections import TOKEN, invoke


def test_core_links_dependencies_and_outcomes_read_without_a_prepared_view(
    scenario, connection_factory, monkeypatch
):
    tenant, viewer, _, _, store, run, op, _, _, _ = scenario
    _, model, _, direct, person, _ = setup_service(scenario, connection_factory)
    watermark = direct.publication_sequence
    for identifier in ("parent", "child", "grandchild", "sibling", "denied", "unlinked"):
        run(identifier)
        receipt = store.apply(
            tenant,
            RunId(identifier),
            viewer,
            (op(goal_id=identifier),),
            expected_publication_sequence=watermark,
        )
        watermark = receipt.versions[-1].publication_sequence
    denied = set()
    owners = frozenset({direct.owner_object_id})
    policy = GoalHostPolicy(
        principal=viewer, actor_object_id=person.object_id, product_goal_owner_object_ids=owners
    )

    def allowed(p, goal):
        return p == viewer and goal.owner_object_id in owners and goal.goal_id not in denied

    runtime = compose_runtime(
        connection_factory,
        ScriptedProvider(()),
        goal_gap_reader_authorizer=allowed,
        goal_graph_reader_authorizer=allowed,
        goal_graph_authorizer=allowed,
    )
    for parent, child in (
        ("parent", direct.goal_id),
        (direct.goal_id, "child"),
        ("child", "grandchild"),
        ("parent", "sibling"),
        (direct.goal_id, "denied"),
    ):
        runtime.goal_graphs.write_relation(
            viewer,
            GoalRelationWriteRequest(
                command_id=parent + child,
                expected_version=0,
                relation=GoalRelation(
                    relation_id=parent + child,
                    parent_goal_id=parent,
                    child_goal_id=child,
                    relation_type="contributes_to" if child == "grandchild" else "required_for",
                    rationale="Recorded planning dependency.",
                ),
            ),
        )
    denied.add("denied")
    product = ProductGoalApiHttpApp(runtime, bearer_secret=SecretStr(TOKEN), policy=policy)
    reads = []
    read_graph = runtime.goal_graphs.read_by_goal

    def track_graph(reader, goal_ids):
        reads.extend(goal_ids)
        return read_graph(reader, goal_ids)

    with monkeypatch.context() as patch:
        patch.setattr(runtime.goal_graphs, "read_by_goal", track_graph)
        status, response = invoke(product, path="/company/personal-goals")
    assert status == 200, response
    assert reads and len(reads) == len(set(reads))
    assert response["view"] is None and model.calls == 0
    core = response["core"]
    items = {item["goal"]["goal_id"]: item for item in core["items"]}
    assert set(items) == {"parent", direct.goal_id, "child", "grandchild"}
    assert items[direct.goal_id]["relevance"][0]["kind"] == "participant"
    assert items["parent"]["relevance"][0]["kind"] == "outcome"
    assert items["child"]["relevance"][0]["related_goal_id"] == direct.goal_id
    assert items["grandchild"]["relevance"][0]["relation_type"] == "contributes_to"
    assert all(item["gap"]["freshness"] == "unassessed" for item in items.values())
    assert all(item["latest_next"] is None for item in items.values())
    assert "denied" not in str(core) and "sibling" not in str(core)
    focused_status, focused = invoke(product, path=f"/goals/{direct.goal_id}/focus")
    assert focused_status == 200, focused
    assert {g["goal_id"] for g in focused["related_goals"]} == {"parent", "child"}
    assert "denied" not in str(focused["graph"])
    assert invoke(product, path="/company/personal-goals", token="wrong")[0] == 401
    denied.add(direct.goal_id)
    assert invoke(product, path="/company/personal-goals")[1]["core"]["items"] == []
    with connection_factory() as c:
        assert c.execute("SELECT count(*) FROM semantic_runs.person_goal_views").fetchone()[0] == 0


def test_changed_core_relationship_disappears_without_waiting_for_personal_review(
    scenario, connection_factory
):
    _, viewer, _, _, store, run, op, _, _, _ = scenario
    tenant = viewer.tenant_id
    _, _, _, goal, person, _ = setup_service(scenario, connection_factory)
    owners = frozenset({goal.owner_object_id})
    policy = GoalHostPolicy(
        principal=viewer, actor_object_id=person.object_id, product_goal_owner_object_ids=owners
    )
    runtime = compose_runtime(
        connection_factory,
        ScriptedProvider(()),
        goal_gap_reader_authorizer=policy.product_goal_authorizer,
    )
    app = ProductGoalApiHttpApp(runtime, bearer_secret=SecretStr(TOKEN), policy=policy)
    assert len(invoke(app, path="/company/personal-goals")[1]["core"]["items"]) == 1
    run("participation-correction")
    store.apply(
        tenant,
        RunId("participation-correction"),
        viewer,
        (op(operation="revise", expected_version=1, contextual_object_ids=()),),
        expected_publication_sequence=0,
    )
    response = invoke(app, path="/company/personal-goals")[1]
    assert response["core"]["items"] == [] and response["view"] is None


def test_personal_read_uses_shared_maintained_assessment_next_and_invalidation(
    maintained, monkeypatch
):
    from fyralis.objects import ObjectKind
    from fyralis.semantic_loop import GoalOperation
    from tests.retrieval.conftest import bind_objects, commit_evidence, register_object
    from tests.support.semantic_loop_object_states import _start_run

    runtime, model, viewer, original = maintained
    person = register_object(
        runtime.objects, viewer.tenant_id, "Founder", "reader-founder", kind=ObjectKind.PERSON
    )
    evidence = commit_evidence(
        runtime.evidence,
        viewer.tenant_id,
        source="founder-plan",
        item="1",
        content="Founder sponsors the existing Atlas launch outcome.",
    )
    bind_objects(runtime.objects, evidence, (person,), viewer)
    run = _start_run(
        runtime.retrieval, runtime.journal, viewer.tenant_id, viewer, evidence, "person-link"
    )
    operation = GoalOperation(
        goal_id=original.goal_id,
        operation="revise",
        ordinal=1,
        expected_version=original.version,
        owner_object_id=original.owner_object_id,
        desired_state=original.desired_state,
        standing=original.standing,
        grounded_object_ids=original.grounded_object_ids,
        contextual_object_ids=(person.object_id,),
        operation_evidence_ids=(evidence.evidence_id,),
        supporting_evidence_ids=tuple(
            sorted({*original.supporting_evidence_ids, evidence.evidence_id})
        ),
        inherit_prior_support=True,
        reason="Source establishes the sponsor without changing intent.",
        access_scope_digest=run.snapshot.access_scope_digest,
    )
    goal = runtime.goals.apply(
        viewer.tenant_id,
        RunId("person-link"),
        viewer,
        (operation,),
        expected_publication_sequence=0,
    ).versions[0]
    result = runtime.goal_gap_worker.run_once(viewer, goal_ids=(goal.goal_id,))
    assert result.processed == result.next_processed == 1
    policy = GoalHostPolicy(
        principal=viewer,
        actor_object_id=person.object_id,
        product_goal_owner_object_ids=frozenset({goal.owner_object_id}),
    )
    app = ProductGoalApiHttpApp(runtime, bearer_secret=SecretStr(TOKEN), policy=policy)
    calls = len(model.requests)

    def no_read_acquisition(*args, **kwargs):
        raise AssertionError("Saved personal/Goal detail must not retrieve a new company context")

    monkeypatch.setattr(runtime.retrieval, "_bounded_bootstrap", no_read_acquisition)
    status, response = invoke(app, path="/company/personal-goals")
    assert status == 200, response
    assert response["view"] is None
    item = response["core"]["items"][0]
    focused = invoke(app, path=f"/goals/{goal.goal_id}/focus")[1]
    assert item["gap"] == focused["gap"]
    assert item["latest_next"] == focused["latest_next"]
    assert item["gap"]["freshness"] == "current"
    assert item["latest_next"]["status"] == "completed"
    assert len(model.requests) == calls
    owner = runtime.objects.get(viewer.tenant_id, goal.owner_object_id, viewer)
    update = commit_evidence(
        runtime.evidence,
        viewer.tenant_id,
        source="founder-plan",
        item="2",
        content=f"{owner.canonical_name} reports Atlas readiness requires another security review.",
    )
    bind_objects(runtime.objects, update, (owner,), viewer)
    stale = invoke(app, path="/company/personal-goals")[1]["core"]["items"][0]
    # Pending source processing can make the prior assessment unavailable, rather than merely
    # stale. Both surfaces must preserve that shared freshness decision without recomputing.
    assert stale["gap"]["freshness"] != "current"
    assert stale["gap"] == invoke(app, path=f"/goals/{goal.goal_id}/focus")[1]["gap"]
    assert len(model.requests) == calls
