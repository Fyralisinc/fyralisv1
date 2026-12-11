"""Views consume core Person relationships without rewriting canonical Goals."""

import pytest

from fyralis.app.person_goals import PersonGoalService
from fyralis.foundation import RunId
from fyralis.objects import ObjectKind
from tests.goals.test_goal_store import scenario as scenario
from tests.goals.test_person_goal_core import card
from tests.retrieval.conftest import bind_objects, commit_evidence, register_object


def setup_service(scenario, connection_factory):
    tenant, viewer, _, _, goals, _, op, _, registry, ledger = scenario
    founder = register_object(registry, tenant, "Founder", "founder", kind=ObjectKind.PERSON)
    quote = "Founder requested the launch plan."
    source = commit_evidence(ledger, tenant, source="founder-direction", item="1", content=quote)
    bind_objects(registry, source, (founder,), viewer)
    original = goals.apply(
        tenant,
        RunId("first"),
        viewer,
        (op(contextual_object_ids=(founder.object_id,)),),
        expected_publication_sequence=0,
    ).versions[0]
    allowed = [True]

    class Model:
        calls = 0

        def prepare_person_goals(self, session):
            self.calls += 1
            handle = session.packet()["goals"][0]["handle"]
            session.goal(handle)
            found = session.search("Founder requested the launch plan")
            evidence = next(s for s in found["sources"] if quote in s["text"])
            value = card() | {"goal": handle}
            for field in (
                "relationship_support",
                "priority_support",
                "status_support",
                "next_support",
            ):
                value[field] = [{"source": evidence["handle"], "quote": quote}]
            assert session.submit(
                {
                    "cards": [value],
                    "dispositions": [],
                    "coverage": "One accessible active Goal reviewed against original sources.",
                }
            )["acknowledged"]
            session.check_coverage({"complete": True, "missing_or_incorrect": []})
            return session.released_result().model_dump(mode="json")

    model = Model()
    service = PersonGoalService(
        connection_factory,
        owner_object_ids=frozenset({original.owner_object_id}),
        reader_authorizer=lambda p, g: allowed[0],
        model=model,
        authorizer=lambda p, o: o == founder.object_id,
        person_object_id=founder.object_id,
    )
    return service, model, allowed, original, founder, source


def test_person_tag_and_saved_priority_status_next_publish_read_replay_and_invalidate(
    scenario, connection_factory
):
    tenant, viewer, _, _, goals, run, op, retrieval, _, _ = scenario
    service, model, allowed, original, founder, source = setup_service(scenario, connection_factory)
    result = service.prepare(viewer, founder.object_id, "prepare-1")
    assert result["canonical_goal_writes"] == 0
    record = service.read(viewer, founder.object_id)
    assert record["freshness"] == "current"
    assert record["cards"][0]["rank"] == 1
    assert record["cards"][0]["priority"] == "now"
    assert record["cards"][0]["status"] == "unknown"
    assert record["cards"][0]["next_move"] == "Ask the plan owner for the review result."
    assert record["cards"][0]["relationship_support"][0]["evidence_id"] == source.evidence_id
    snapshot = retrieval.freeze_snapshot(tenant, viewer, RunId("tag-read"))
    found = goals.load(tenant, viewer, snapshot, object_ids=(founder.object_id,)).goals[0]
    assert found.goal_id == original.goal_id
    assert (found.owner_object_id, found.desired_state, found.standing) == (
        original.owner_object_id,
        original.desired_state,
        original.standing,
    )
    assert service.prepare(viewer, founder.object_id, "prepare-1")["replayed"]
    assert model.calls == 1
    assert service.run_once(viewer)["status"] == "idle"
    assert model.calls == 1
    run("later-revision", 1)
    goals.apply(
        tenant,
        RunId("later-revision"),
        viewer,
        (
            op(
                operation="revise",
                expected_version=found.version,
                desired_state="Launch October 15",
                contextual_object_ids=found.contextual_object_ids,
                supporting_evidence_ids=found.supporting_evidence_ids,
                inherit_prior_support=True,
            ),
        ),
        expected_publication_sequence=0,
    )
    assert service.read(viewer, founder.object_id)["freshness"] == "stale"
    assert model.calls == 1
    allowed[0] = False
    with pytest.raises(PermissionError):
        service.read(viewer, founder.object_id)
    with pytest.raises(PermissionError):
        service.prepare(viewer, founder.object_id, "prepare-1")
    assert model.calls == 1


@pytest.mark.parametrize("failure", [RuntimeError, KeyboardInterrupt])
def test_failed_maintenance_needs_explicit_correction_without_an_automatic_new_allowance(
    scenario, connection_factory, failure
):
    _, viewer, _, _, _, _, _, _, _, _ = scenario
    service, model, _, _, founder, _ = setup_service(scenario, connection_factory)

    def failed(session):
        model.calls += 1
        raise failure("Source review did not complete")

    model.prepare_person_goals = failed
    with pytest.raises(failure, match="did not complete"):
        service.run_once(viewer)
    assert service.run_once(viewer)["status"] == "attention_required"
    assert service.read(viewer, founder.object_id) is None
    assert model.calls == 1


def test_submitted_publication_recovers_without_another_model_call(
    scenario, connection_factory, monkeypatch
):
    from psycopg.types.json import Jsonb

    from scripts.compact_database_history import compact_history

    tenant, viewer, _, _, _, _, _, _, _, _ = scenario
    service, model, _, _, founder, _ = setup_service(scenario, connection_factory)
    publish = service._publish

    def interrupted(*args, **kwargs):
        raise RuntimeError("Interrupted before derived view publication")

    monkeypatch.setattr(service, "_publish", interrupted)
    with pytest.raises(RuntimeError, match="Interrupted"):
        service.prepare(viewer, founder.object_id, "prepare-1")
    assert service.read(viewer, founder.object_id) is None
    with connection_factory() as connection:
        (legacy,) = connection.execute(
            "SELECT result FROM semantic_runs.person_goal_views WHERE status='submitted'"
        ).fetchone()
        assert legacy
        assert compact_history(connection, str(tenant))["person_views"] == 0
    monkeypatch.setattr(service, "_publish", publish)
    completed = service.prepare(viewer, founder.object_id, "prepare-1")
    assert completed["status"] == "completed"
    published = service.read(viewer, founder.object_id)
    assert published["cards"]
    with connection_factory() as connection:
        (result,) = connection.execute(
            "SELECT result FROM semantic_runs.person_goal_views WHERE view_id=%s",
            (completed["view_id"],),
        ).fetchone()
        assert result is None
        connection.execute(
            "UPDATE semantic_runs.person_goal_views SET result=%s WHERE view_id=%s",
            (Jsonb(legacy), completed["view_id"]),
        )
        assert compact_history(connection, str(tenant))["person_views"] == 1
        assert compact_history(connection, str(tenant))["person_views"] == 0
    assert service.read(viewer, founder.object_id) == published
    assert service.prepare(viewer, founder.object_id, "prepare-1")["replayed"]
    assert model.calls == 1


def test_new_source_reaches_maintenance_and_changes_saved_position_without_changing_intent(
    scenario, connection_factory
):
    tenant, viewer, _, _, _, _, _, _, registry, ledger = scenario
    service, model, _, original, founder, _ = setup_service(scenario, connection_factory)
    service.run_once(viewer)
    quote = "The launch is blocked pending the security review."
    update = commit_evidence(
        ledger,
        tenant,
        source="launch-readiness",
        item="1",
        content="Founder received this update: " + quote,
    )
    bind_objects(registry, update, (founder,), viewer)
    assert service.read(viewer, founder.object_id)["freshness"] == "stale"
    prepare = model.prepare_person_goals

    def changed(session):
        result = prepare(session)
        found = session.search("launch blocked security review")
        evidence = next(s for s in found["sources"] if quote in s["text"])
        result["cards"][0].update(
            status="blocked",
            position="Launch is waiting on the security review.",
            status_support=[{"source": evidence["handle"], "quote": quote}],
        )
        assert session.submit(result)["acknowledged"]
        session.check_coverage({"complete": True, "missing_or_incorrect": []})
        return session.released_result().model_dump(mode="json")

    model.prepare_person_goals = changed
    assert service.run_once(viewer)["status"] == "completed"
    saved = service.read(viewer, founder.object_id)
    assert saved["freshness"] == "current"
    assert saved["cards"][0]["status"] == "blocked"
    assert saved["cards"][0]["status_support"][0]["evidence_id"] == update.evidence_id
    assert model.calls == 2
    assert service.run_once(viewer)["status"] == "idle"
    assert model.calls == 2
    with connection_factory() as c:
        intent = c.execute(
            "SELECT record FROM semantic_runs.goal_versions WHERE tenant_id=%s "
            "AND goal_id=%s ORDER BY version DESC LIMIT 1",
            (str(tenant), original.goal_id),
        ).fetchone()[0]
    assert (intent["desired_state"], intent["owner_object_id"], intent["standing"]) == (
        original.desired_state,
        original.owner_object_id,
        original.standing,
    )


def test_unconfigured_person_inference_is_denied_without_a_call(scenario, connection_factory):
    _, viewer, _, _, _, _, _, _, registry, _ = scenario
    founder = register_object(
        registry, viewer.tenant_id, "Founder", "founder", kind=ObjectKind.PERSON
    )
    with pytest.raises(PermissionError, match="separate inference"):
        PersonGoalService(connection_factory).prepare(viewer, founder.object_id, "prepare-1")
