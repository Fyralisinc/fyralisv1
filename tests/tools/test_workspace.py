import json
import subprocess

from fyralis.connectors.operations.workspace import workspace_bindings
from fyralis.foundation import AccessLabel, FrozenClock
from fyralis.tools import PostgresActionExecutor, ToolDispatcher, ToolInvocation
from tests.tools.test_actions import action_database as action_database
from tests.tools.test_dispatch import NOW, P, setup


def test_artifact_correction_readback_replay_scope_and_repository(tmp_path, action_database):
    _, state, _ = setup()
    bindings = workspace_bindings("jira", {"F-1": (tmp_path, AccessLabel(tenant_id=P.tenant_id))})
    grants = {
        b.ref: state["grant"].model_copy(update={"tool": b.ref, "effect": b.effect})
        for b in bindings
    }
    dispatcher = ToolDispatcher(
        connections=lambda _: state["connection"],
        grants=lambda p, t: grants.get(t),
        effects=PostgresActionExecutor(action_database),
        clock=FrozenClock(NOW),
    )
    for binding in bindings:
        dispatcher.register(binding)

    def call(name, command, **args):
        binding = next(b for b in bindings if b.ref.tool_id == name)
        return dispatcher.invoke(
            P,
            ToolInvocation(
                command_id=command,
                tool=binding.ref,
                arguments_json=json.dumps({"resource_id": "F-1", **args}),
            ),
        )

    first = call("artifact.write", "create", path="review.md", text="Review packet R2")
    assert first.status == "completed"
    digest = json.loads(first.data_json)["sha256"]
    assert (
        call("artifact.write", "stale", path="review.md", text="Review packet R3").feedback.code
        == "revision_conflict"
    )
    corrected = call(
        "artifact.write", "fresh", path="review.md", text="Review packet R3", expected_sha256=digest
    )
    assert corrected.status == "completed"
    assert (
        call(
            "artifact.write",
            "fresh",
            path="review.md",
            text="Review packet R3",
            expected_sha256=digest,
        ).data_json
        == corrected.data_json
    )
    assert (
        json.loads(call("artifact.read", "read", path="review.md").data_json)["text"]
        == "Review packet R3"
    )
    assert call("artifact.read", "escape", path="../secret").feedback.code == "path_denied"
    (tmp_path / "link").symlink_to(tmp_path.parent)
    assert (
        call("artifact.write", "symlink", path="link/secret", text="bad").feedback.code
        == "path_denied"
    )
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "add", "review.md"], check=True)
    subprocess.run(
        [
            "git",
            "-C",
            str(tmp_path),
            "-c",
            "user.name=Fixture",
            "-c",
            "user.email=f@example.invalid",
            "commit",
            "-qm",
            "Fixture",
        ],
        check=True,
    )
    result = call("repository.inspect", "commit")
    assert result.status == "completed" and "Fixture" in json.loads(result.data_json)["content"]
    (tmp_path / "review.md").write_text("changed\n")
    diff = call("repository.diff", "diff")
    assert diff.status == "completed" and "changed" in json.loads(diff.data_json)["content"]
    original = tmp_path.parent / (tmp_path.name + "-original")
    tmp_path.rename(original)
    tmp_path.symlink_to(original, target_is_directory=True)
    try:
        denied = call("repository.inspect", "root-replaced")
        assert denied.status == "rejected" and denied.feedback.code == "operation_failed"
    finally:
        tmp_path.unlink()
        original.rename(tmp_path)
    assert call("repository.inspect", "root-replaced").status == "completed"
