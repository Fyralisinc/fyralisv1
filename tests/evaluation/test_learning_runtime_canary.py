import json

from scripts.run_learning_runtime_canary import PREFLIGHT, _runtime_digest, _validate_preflight


def test_learning_runtime_preflight_matches_current_bytes_and_writes_once() -> None:
    receipt = _validate_preflight(PREFLIGHT, _runtime_digest())
    persisted = json.loads(PREFLIGHT.read_text(encoding="utf-8"))

    assert receipt == persisted
    assert receipt["failed_invariants"] == []
    assert receipt["physical_model_calls"] == 0
    assert receipt["outcome"]["disposition"] == "written"
    assert receipt["outcome"]["provider_calls"] == 1
    assert receipt["replay"]["replayed"] is True
    assert receipt["database_metrics"]["synthesized_entry_versions"] == 1
    assert receipt["database_metrics"]["checkpoint_matches_batch"] is True
    assert len(receipt["model_request"]["trajectories"]) == 3
    trajectory_owners = tuple(
        next(iter({entry["object_id"] for entry in trajectory["entries"]}))
        for trajectory in receipt["model_request"]["trajectories"]
    )
    assert len(set(trajectory_owners)) == 3
    assert all(
        {entry["object_id"] for entry in trajectory["entries"]} == {owner}
        for trajectory, owner in zip(
            receipt["model_request"]["trajectories"], trajectory_owners, strict=True
        )
    )
    assert receipt["model_request"]["eligible_owner_ids_nearest_first"][0] not in set(
        trajectory_owners
    )
