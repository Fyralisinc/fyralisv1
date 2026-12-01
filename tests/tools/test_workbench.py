import hashlib
import json
import subprocess
from dataclasses import replace

from fyralis.app.work_artifacts import WorkArtifactService
from fyralis.connectors import artifact_bindings, repository_bindings, retire_repository_checkout
from fyralis.connectors.operations.repository import RepositoryState
from fyralis.foundation import AccessLabel, FrozenClock
from fyralis.tools import (
    PostgresActionExecutor,
    ToolContext,
    ToolDispatcher,
    ToolInvocation,
    UnknownReadback,
)
from tests.tools.test_actions import action_database as action_database
from tests.tools.test_dispatch import NOW, P, setup


def dispatcher(store, bindings, database):
    _, state, _ = setup()
    grants = {
        b.ref: state["grant"].model_copy(
            update={"tool": b.ref, "effect": b.effect, "resource_ids": frozenset({"local"})}
        )
        for b in bindings
    }
    d = ToolDispatcher(
        connections=lambda _: state["connection"],
        grants=lambda p, t: grants.get(t),
        effects=PostgresActionExecutor(database),
        clock=FrozenClock(NOW),
    )
    for b in bindings:
        d.register(b)

    def call(name, command, **payload):
        binding = next(b for b in bindings if b.ref.tool_id == name)
        request = ToolInvocation(
            command_id=command, tool=binding.ref, arguments_json=json.dumps(payload)
        )
        return d.invoke(P, request), request

    return d, call


def test_native_file_discovery_import_export_correction_history_and_restore(
    tmp_path, action_database
):
    allowed = {"local"}
    store = WorkArtifactService(
        {"local": (tmp_path, AccessLabel(tenant_id=P.tenant_id))},
        authorize=lambda p, r: p == P and r in allowed,
    )
    bindings = artifact_bindings("jira", store, {"local": tmp_path})
    d, call = dispatcher(store, bindings, action_database)
    (tmp_path / "facts.csv").write_text("id,n\nx,1\n")
    result, _ = call(
        "artifact.import",
        "import",
        resource_id="local",
        path="facts.csv",
        artifact_id="facts",
        media_type="text/csv",
    )
    assert result.status == "completed", result
    source = json.loads(result.data_json)["artifacts"][0]
    index, index_request = call("artifact.index", "index", resource_id="local")
    assert json.loads(index.data_json)["artifacts"] == [source]
    store.put(P, "new-upload", "local", "other", b"new", "text/plain")
    assert not d.result_is_current(P, index_request, index)
    found, _ = call("artifact.head", "head", resource_id="local", artifact_id="facts")
    assert json.loads(found.data_json)["artifacts"] == [source]
    denied, _ = call(
        "artifact.export", "outside", source=source, resource_id="local", path="../outside"
    )
    assert denied.status == "rejected" and not (tmp_path.parent / "outside").exists()
    exported, request = call(
        "artifact.export", "export", source=source, resource_id="local", path="results/facts.csv"
    )
    assert exported.status == "completed", exported
    assert (tmp_path / "results/facts.csv").read_text() == "id,n\nx,1\n"
    restored, _ = dispatcher(store, bindings, action_database)
    assert restored.invoke(P, request) == exported
    wrong, _ = call(
        "artifact.export", "wrong", source=source, resource_id="local", path="results/facts.csv"
    )
    assert wrong.status == "rejected" and wrong.feedback.code == "revision_conflict"
    corrected, _ = call(
        "artifact.export",
        "correct",
        source=source,
        resource_id="local",
        path="results/facts.csv",
        expected_sha256=hashlib.sha256(b"id,n\nx,1\n").hexdigest(),
    )
    assert corrected.status == "completed"
    allowed.clear()
    assert d.invoke(P, request).status == "rejected"
    allowed.add("local")
    assert d.invoke(P, request) == exported


def test_native_isolated_branch_bad_patch_correction_checks_packet_replay_cleanup(
    tmp_path, action_database
):
    source, files, owned = tmp_path / "source", tmp_path / "files", tmp_path / "owned"
    source.mkdir()
    files.mkdir()
    subprocess.run(["git", "init", "-q", str(source)], check=True)
    (source / "app.py").write_text("value = 1\n")
    (source / "never_execute.py").write_text("raise RuntimeError('must never run')\n")
    subprocess.run(["git", "-C", str(source), "add", "."], check=True)
    subprocess.run(
        [
            "git",
            "-C",
            str(source),
            "-c",
            "user.name=local",
            "-c",
            "user.email=local@invalid",
            "-c",
            "core.hooksPath=/dev/null",
            "commit",
            "-qm",
            "fixture",
        ],
        check=True,
    )
    store = WorkArtifactService(
        {"local": (files, AccessLabel(tenant_id=P.tenant_id))}, authorize=lambda p, r: p == P
    )
    bindings = repository_bindings("jira", store, {"local": source}, owned)
    _d, call = dispatcher(store, bindings, action_database)
    result, _ = call("repository.checkout", "checkout", resource_id="local", branch="fyralis/fix")
    assert result.status == "completed", result
    state = json.loads(result.data_json)
    handle = {"resource_id": "local", "checkout_id": state["checkout_id"]}
    bad = store.put(P, "bad", "local", "bad", b"not a patch\n", "text/plain")
    failed, _ = call(
        "repository.apply",
        "bad-patch",
        **handle,
        patch=bad.model_dump(mode="json"),
        expected_head=state["head_commit"],
        expected_diff=state["diff_sha256"],
    )
    assert failed.status == "rejected" and failed.feedback.code == "patch_invalid"
    patch = store.put(
        P,
        "patch",
        "local",
        "patch",
        b"diff --git a/app.py b/app.py\n--- a/app.py\n+++ b/app.py\n"
        b"@@ -1 +1 @@\n-value = 1\n+value = 2\n",
        "text/plain",
    )
    changed, request = call(
        "repository.apply",
        "fix",
        **handle,
        patch=patch.model_dump(mode="json"),
        expected_head=state["head_commit"],
        expected_diff=state["diff_sha256"],
    )
    assert changed.status == "completed", changed
    assert (source / "app.py").read_text() == "value = 1\n"
    assert (owned / state["checkout_id"] / "app.py").read_text() == "value = 2\n"
    check, _ = call("repository.check", "check", **handle)
    assert check.status == "completed", check
    checked = json.loads(check.data_json)
    assert checked["syntax_valid"] and checked["diff_valid"] and checked["checked_files"] == 2
    packet, _ = call(
        "repository.packet",
        "packet",
        **handle,
        output_id="release-packet",
        sources=[patch.model_dump(mode="json")],
    )
    assert packet.status == "completed", packet
    artifact = json.loads(packet.data_json)["artifacts"][0]
    assert (
        "value = 2" in store.read(P, store.reference(P, "local", artifact["artifact_id"])).decode()
    )
    restored, _ = dispatcher(
        store, repository_bindings("jira", store, {"local": source}, owned), action_database
    )
    assert restored.invoke(P, request) == changed
    moved = tmp_path / "original-checkouts"
    outside = tmp_path / "outside-checkouts"
    outside.mkdir()
    owned.rename(moved)
    owned.symlink_to(outside, target_is_directory=True)
    denied, _ = call("repository.status", "root-replaced", **handle)
    assert denied.status == "rejected" and not tuple(outside.iterdir())
    owned.unlink()
    moved.rename(owned)
    receipt = RepositoryState.model_validate_json(changed.data_json)
    retire_repository_checkout(owned, receipt, P)
    assert not (owned / state["checkout_id"]).exists() and (source / "app.py").is_file()


def test_checkout_lost_ack_exact_pristine_readback_restart_and_native_completion(
    tmp_path, action_database
):
    source, files, owned = tmp_path / "source", tmp_path / "files", tmp_path / "owned"
    source.mkdir()
    files.mkdir()
    subprocess.run(["git", "init", "-q", str(source)], check=True)
    (source / "app.py").write_text("value = 1\n")
    subprocess.run(["git", "-C", str(source), "add", "."], check=True)
    subprocess.run(
        [
            "git",
            "-C",
            str(source),
            "-c",
            "user.name=local",
            "-c",
            "user.email=local@invalid",
            "-c",
            "core.hooksPath=/dev/null",
            "commit",
            "-qm",
            "fixture",
        ],
        check=True,
    )
    store = WorkArtifactService(
        {"local": (files, AccessLabel(tenant_id=P.tenant_id))}, authorize=lambda p, r: p == P
    )
    bindings = repository_bindings("jira", store, {"local": source}, owned)
    checkout = next(b for b in bindings if b.ref.tool_id == "repository.checkout")
    writes = []

    def lose_ack(ctx, value):
        writes.append(ctx.command_id)

        def lost(_):
            raise ConnectionError("Lost the response before native acknowledgment")

        return checkout.invoke(replace(ctx, acknowledge=lost), value)

    broken = tuple(replace(b, invoke=lose_ack) if b == checkout else b for b in bindings)
    _d, call = dispatcher(store, broken, action_database)
    uncertain, request = call(
        "repository.checkout", "lost-checkout", resource_id="local", branch="fyralis/recover"
    )
    assert uncertain.status == "uncertain", uncertain
    with action_database() as conn:
        assert conn.execute(
            "SELECT status,acknowledgment_json FROM tool_execution.actions "
            "WHERE tenant_id=%s AND principal_id=%s AND command_id=%s",
            (str(P.tenant_id), str(P.principal_id), request.command_id),
        ).fetchone() == ("uncertain", None)
    (checkout_path,) = owned.iterdir()
    marker_path = checkout_path / ".git" / "fyralis-owner.json"
    original_marker = json.loads(marker_path.read_text())

    def no_checkout_dispatch(ctx, value):
        raise AssertionError("Reconciliation/replay must never invoke checkout again")

    restored_bindings = tuple(
        replace(b, invoke=no_checkout_dispatch) if b.ref == checkout.ref else b
        for b in repository_bindings("jira", store, {"local": source}, owned)
    )
    restored, restored_call = dispatcher(store, restored_bindings, action_database)
    changed_intent = request.model_copy(
        update={"arguments_json": json.dumps({"resource_id": "local", "branch": "fyralis/other"})}
    )
    assert restored.invoke(P, changed_intent, reconcile=True).status == "uncertain"
    for field, invalid in (
        ("tenant_id", "another-tenant"),
        ("principal_id", "another-actor"),
        ("resource_id", "another-resource"),
        ("checkout_id", "0" * 64),
        ("source_commit", "0" * 40),
        ("branch", "fyralis/other"),
        ("ready", False),
    ):
        marker_path.write_text(json.dumps({**original_marker, field: invalid}))
        assert restored.invoke(P, request, reconcile=True).status == "uncertain", field
    marker_path.write_text(json.dumps(original_marker))
    (checkout_path / "untracked.py").write_text("value = 2\n")
    assert restored.invoke(P, request, reconcile=True).status == "uncertain"
    (checkout_path / "untracked.py").unlink()
    (checkout_path / "app.py").write_text("value = 2\n")
    assert restored.invoke(P, request, reconcile=True).status == "uncertain"
    (checkout_path / "app.py").write_text("value = 1\n")
    fresh_checkout = next(b for b in restored_bindings if b.ref == checkout.ref)
    _, authority, _ = setup()
    assert isinstance(
        fresh_checkout.reconcile(
            ToolContext(P, "other-command", authority["connection"]),
            fresh_checkout.input_type.model_validate_json(request.arguments_json),
        ),
        UnknownReadback,
    )
    recovered = restored.invoke(P, request, reconcile=True)
    assert recovered.status == "completed", recovered
    assert writes == ["lost-checkout"]
    assert restored.invoke(P, request) == recovered
    assert tuple(owned.iterdir()) == (checkout_path,)
    receipt = RepositoryState.model_validate_json(recovered.data_json)
    checked, _ = restored_call(
        "repository.check", "recovered-check", resource_id="local", checkout_id=receipt.checkout_id
    )
    assert checked.status == "completed" and json.loads(checked.data_json)["syntax_valid"]
    packet, _ = restored_call(
        "repository.packet",
        "recovered-packet",
        resource_id="local",
        checkout_id=receipt.checkout_id,
        output_id="recovered-packet",
    )
    assert packet.status == "completed", packet
    assert store.read(P, store.reference(P, "local", "recovered-packet"))
    retire_repository_checkout(owned, receipt, P)
    assert not checkout_path.exists() and (source / "app.py").read_text() == "value = 1\n"
