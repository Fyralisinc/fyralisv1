"""Actual provider projection checks; semantic quality is a separately scored live gate."""

import json

from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.semantic_loop import RunMode, SemanticToolName
from fyralis.semantic_loop.prompts import trusted_instructions
from scripts.run_semantic_compiler_live_qualification import build_case_fixtures


def test_actual_state_only_wire_has_one_policy_and_preserves_evidence_and_identity() -> None:
    fixture = next(
        item
        for item in build_case_fixtures()
        if item.case["case_id"] == "SC17_REVISION_RETAINS_UNCHANGED_FACTOR"
    )
    provider = CodexCliProvider(CodexCliConfig())
    rendered = provider.render_prompt(fixture.request)
    payload = json.loads(
        rendered.split("SEMANTIC_TURN_REQUEST_JSON_BEGIN\n")[1].split(
            "\nSEMANTIC_TURN_REQUEST_JSON_END"
        )[0]
    )
    assert payload["instructions"] == fixture.request.instructions
    assert payload["instructions"].count("CONSTRUCT THE RESULTING UNDERSTANDING") == 1
    assert "CURRENT-STATE PROJECTION" not in payload["instructions"]
    assert "Do not execute external tools" in rendered
    assert "or private reasoning" not in rendered
    visible = {item["handle"]: item for item in payload["record_catalog"]["evidence"]}
    for evidence in fixture.request.context.visible_evidence:
        assert visible[evidence.handle.token]["content"] == evidence.content
    issued = {
        entry.entry.token for obj in fixture.request.object_local_states for entry in obj.entries
    }
    projected = {
        entry["entry"] for obj in payload["object_local_states"] for entry in obj["entries"]
    }
    assert projected == issued
    assert payload["allowed_tools"] == [tool.value for tool in fixture.request.allowed_tools]


def test_investigation_scope_guidance_is_capability_selected_without_action_authority() -> None:
    minimal = (SemanticToolName.UPDATE_OBJECT_STATE, SemanticToolName.NO_CHANGE)
    plain = trusted_instructions(RunMode.ASSIMILATE, state_only=True, allowed_tools=minimal)
    followup = trusted_instructions(
        RunMode.ASSIMILATE,
        state_only=True,
        allowed_tools=(*minimal, SemanticToolName.OPEN_INVESTIGATION),
    )
    assert "INVESTIGATIONS\n" not in plain
    assert "local progress must not silently settle a broader question" in followup
    assert "do not perform company actions" in followup
    assert "Preserve\nexplicit source-reported policies" in followup


def test_comparison_preflight_round_trips_saved_json_and_freezes_only_arm_policy(tmp_path) -> None:
    from scripts.run_world_model_prompt_comparison import prepare

    fixture = build_case_fixtures()[0]
    source = tmp_path / "saved.jsonl"
    source.write_text(
        json.dumps(
            {
                "event": "started",
                "ordinal": 2,
                "request": fixture.request.model_dump(mode="json"),
            }
        )
        + "\n"
    )
    root = tmp_path / "freeze"
    prepare(root, source)
    freeze = json.loads((root / "freeze.json").read_text())
    assert len(freeze["calls"]) == freeze["call_cap"] == 16
    for baseline, candidate in zip(freeze["calls"][::2], freeze["calls"][1::2], strict=True):
        old = json.loads((root / baseline["request"]).read_text())
        new = json.loads((root / candidate["request"]).read_text())
        assert old.pop("instructions") != new.pop("instructions")
        assert old == new
        assert "expected_actions" not in json.dumps(new)
