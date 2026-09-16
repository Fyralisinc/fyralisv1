"""Frozen prompt comparison requires its original Git revision, never the current gate."""

import json

from scripts.run_semantic_compiler_live_qualification import build_case_fixtures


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
