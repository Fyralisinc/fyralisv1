import hashlib
import json
from types import SimpleNamespace

import pytest

from scripts.changing_story_prefix import SavedPrefixProvider


def _saved(tmp_path):
    records = [
        {"event": "started", "ordinal": 1, "stage": "question", "request": {"value": "issued"}},
        {"event": "completed", "ordinal": 1, "response": {"answer": "saved"}},
    ]
    (tmp_path / "model-calls.jsonl").write_text("\n".join(map(json.dumps, records)))
    for name in ["frozen.json", "checkpoint-5.json", "receipt.json"]:
        (tmp_path / name).write_text("{}")
    manifest = {
        p.name: {"sha256": hashlib.sha256(p.read_bytes()).hexdigest()} for p in tmp_path.iterdir()
    }
    (tmp_path / "file-manifest-v1.json").write_text(json.dumps(manifest))
    return tmp_path


def test_prefix_mismatch_never_falls_back_to_live(tmp_path):
    delegate = SimpleNamespace(deliberate=lambda request: pytest.fail("live fallback"))
    replay = SavedPrefixProvider(_saved(tmp_path), delegate, through=1)
    request = SimpleNamespace(model_dump=lambda **kwargs: {"value": "foreign"})
    with pytest.raises(RuntimeError, match="call 1 mismatch"):
        replay._call("question", request, None, "deliberate")
    assert replay.used == 0


def test_prefix_exact_response_and_exhaustion_are_explicit(tmp_path):
    replay = SavedPrefixProvider(_saved(tmp_path), None, through=1)
    request = SimpleNamespace(model_dump=lambda **kwargs: {"value": "issued"})
    result = SimpleNamespace(model_validate=lambda value: value)
    assert replay._call("question", request, result, "deliberate") == {"answer": "saved"}
    assert replay.used == 1
    with pytest.raises(RuntimeError, match="unauthorized live call"):
        replay._call("question", request, result, "deliberate")


def test_prefix_rejects_tampered_source_before_any_call(tmp_path):
    source = _saved(tmp_path)
    (source / "model-calls.jsonl").write_text("tampered")
    with pytest.raises(AssertionError):
        SavedPrefixProvider(source, None, through=1)
