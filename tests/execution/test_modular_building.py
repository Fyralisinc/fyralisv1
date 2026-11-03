"""Ordinary preparation builds, corrects and invokes a qualified tool in native work."""

import json

from fyralis.tools import ArtifactRef
from tests.execution.test_modular_company_preparation import (
    installed_company,
    run_until_wait_or_terminal,
)
from tests.support.modular_company_building import (
    LEFT_ID,
    RIGHT_ID,
    builder_seed_ability,
    building_profiles,
    wrap_model,
)
from tests.support.modular_company_workflows import default_seed_abilities


def test_normal_work_building_wrong_candidate_correction_qualification_original_scope_and_replay(
    connection_factory,
    tmp_path,
    tenant,
    instant,
):
    ability = builder_seed_ability()
    _, host, p, model, seeded, upload = installed_company(
        connection_factory,
        tmp_path,
        tenant,
        instant,
        abilities=(*default_seed_abilities(), ability),
        profiles=building_profiles(),
        wrap_model=wrap_model,
    )
    upload(LEFT_ID, b"id,value\nx,7.25\n", "text/csv")
    upload(RIGHT_ID, b"id,actual\nx,7.250\n", "text/csv")
    accepted = host.work.prepare_intent(
        p,
        "ordinary:build-comparison",
        ability.definition.name,
        ability.definition.outcome,
        "build_tool",
    )
    assert accepted.request.command_id == "ordinary:build-comparison"
    assert accepted.request.capability_id == seeded.records[-1].capability_id
    original = accepted.request
    done = run_until_wait_or_terminal(host, p, original.command_id)
    assert done.status == "completed", done.model_dump_json()
    assert done.request == original and done.model_calls <= original.max_model_calls
    assert done.tool_calls <= original.max_tool_calls
    assert done.invocation_sources and done.invalidated_commands and len(done.plan_history) >= 2
    failed = [r for r in done.results if r.feedback and r.feedback.code == "qualification_failed"]
    assert len(failed) == 1
    candidates = [
        r
        for r in done.results
        if r.status == "completed" and r.tool.tool_id == "artifact.write_text"
    ]
    assert len(candidates) == 2
    first, corrected = [
        ArtifactRef.model_validate(json.loads(r.data_json)["artifacts"][0]) for r in candidates
    ]
    assert first.artifact_id == corrected.artifact_id and first.logical_revision == 1
    assert corrected.logical_revision == 2 and not host.artifacts.is_current(p, first)
    assert host.artifacts.read(p, first) != host.artifacts.read(p, corrected)
    result = next(
        r for r in done.results if r.status == "completed" and r.tool.tool_id == "qualified.invoke"
    )
    output = ArtifactRef.model_validate(json.loads(result.data_json)["artifacts"][0])
    report = json.loads(host.artifacts.read(p, output))
    assert report["status"] == "consistent" and report["rows"][0]["key"] == ["x"]
    assert host.artifacts.is_current(p, output)
    with connection_factory() as c:
        rows = c.execute(
            "SELECT active,lifecycle_revision FROM tool_execution.artifact_qualifications"
        ).fetchall()
    assert rows == [(True, 2)]
    before = len(model.calls)
    assert (
        host.work.prepare_intent(
            p,
            original.command_id,
            ability.definition.name,
            ability.definition.outcome,
            "build_tool",
        )
        == done
    )
    assert len(model.calls) == before
