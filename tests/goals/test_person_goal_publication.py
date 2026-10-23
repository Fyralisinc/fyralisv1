"""Personal views consume core relationships and perform zero canonical Goal writes."""

from tests.goals.test_goal_store import scenario as scenario
from tests.goals.test_person_goal_service import setup_service


def test_personal_view_preserves_core_versions_without_a_tag_publication_run(
    scenario, connection_factory
):
    tenant, viewer, _, _, _, _, _, _, _, _ = scenario
    service, model, _, original, founder, _ = setup_service(scenario, connection_factory)
    with connection_factory() as c:
        before = c.execute(
            "SELECT count(*) FROM semantic_runs.goal_versions WHERE tenant_id=%s", (str(tenant),)
        ).fetchone()[0]
    result = service.prepare(viewer, founder.object_id, "view-only")
    assert result["canonical_goal_writes"] == 0
    assert (
        service.read(viewer, founder.object_id)["cards"][0]["goal_version_id"]
        == original.version_id
    )
    with connection_factory() as c:
        assert (
            c.execute(
                "SELECT count(*) FROM semantic_runs.goal_versions WHERE tenant_id=%s",
                (str(tenant),),
            ).fetchone()[0]
            == before
        )
    assert model.calls == 1
