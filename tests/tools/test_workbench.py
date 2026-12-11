import hashlib
import json
import subprocess
from dataclasses import replace
from datetime import timedelta

from fyralis.app.work_artifacts import WorkArtifactService
from fyralis.connectors import artifact_bindings, repository_bindings, retire_repository_checkout
from fyralis.connectors.operations.repository import RepositoryState
from fyralis.execution import (
    CompletionCheck,
    PostgresWorkStore,
    WorkDecision,
    WorkRequest,
    WorkRunner,
    WorkService,
)
from fyralis.execution.contracts import InvocationInputReference, WorkPlan, WorkPlanStep
from fyralis.execution.preparation_contracts import ArgumentHandoff, DraftBoundStep
from fyralis.execution.runner import operation_id
from fyralis.foundation import AccessLabel, FrozenClock
from fyralis.tools import (
    PostgresActionExecutor,
    ToolContext,
    ToolDispatcher,
    ToolInvocation,
    UnknownReadback,
)
from tests.execution.test_runner import Script
from tests.execution.test_work import work_database as work_database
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
    for name in ("facts", "other", "missing"):
        match, request = call("artifact.index", "index-" + name, resource_id="local", query=name)
        rows = json.loads(match.data_json)["artifacts"]
        assert [row["artifact_id"] for row in rows] == ([name] if name != "missing" else [])
        assert d.result_is_current(P, request, match)
    found, _ = call("artifact.head", "head", resource_id="local", artifact_id="facts")
    assert json.loads(found.data_json)["artifacts"] == [source]
    denied, _ = call(
        "artifact.export", "outside", source=source, resource_id="local", path="../outside"
    )
    assert denied.status == "rejected" and not (tmp_path.parent / "outside").exists()
    destination = {"resource_id": "local", "path": "results/facts.csv"}
    absent, _ = call("artifact.destination", "read-absent", **destination)
    assert absent.status == "completed" and json.loads(absent.data_json)["sha256"] is None
    wrong_digest, _ = call(
        "artifact.export",
        "source-digest",
        source=source,
        expected_sha256=source["sha256"],
        **destination,
    )
    assert wrong_digest.status == "rejected" and wrong_digest.feedback.code == "revision_conflict"
    assert "artifact.destination" in wrong_digest.feedback.message
    assert not (tmp_path / destination["path"]).exists()
    exported, request = call(
        "artifact.export",
        "export",
        source=source,
        expected_sha256=json.loads(absent.data_json)["sha256"],
        **destination,
    )
    assert exported.status == "completed", exported
    assert (tmp_path / "results/facts.csv").read_text() == "id,n\nx,1\n"
    restored, _ = dispatcher(store, bindings, action_database)
    assert restored.invoke(P, request) == exported
    wrong, _ = call(
        "artifact.export", "wrong", source=source, resource_id="local", path="results/facts.csv"
    )
    assert wrong.status == "rejected" and wrong.feedback.code == "revision_conflict"
    current, _ = call("artifact.destination", "read-existing", **destination)
    expected = json.loads(current.data_json)["sha256"]
    assert expected == hashlib.sha256(b"id,n\nx,1\n").hexdigest()
    corrected, _ = call(
        "artifact.export",
        "correct",
        source=source,
        expected_sha256=expected,
        **destination,
    )
    assert corrected.status == "completed"
    allowed.clear()
    assert d.invoke(P, request).status == "rejected"
    allowed.add("local")
    assert d.invoke(P, request) == exported


def test_work_exports_with_a_destination_receipt_and_reopens(tmp_path, work_database):
    work_id = "destination-guard-work"
    path = "report.csv"
    content = b"id,n\nx,1\n"
    source_store = WorkArtifactService(
        {"local": (tmp_path, AccessLabel(tenant_id=P.tenant_id))},
        authorize=lambda p, r: p == P and r == "local",
    )
    source = source_store.put(P, "upload-report", "local", "report", content, "text/csv")
    bindings = artifact_bindings("jira", source_store, {"local": tmp_path})
    d, _ = dispatcher(source_store, bindings, work_database)
    by_name = {binding.ref.tool_id: binding.ref for binding in bindings}
    reader, writer = by_name["artifact.destination"], by_name["artifact.export"]
    destination = {"resource_id": "local", "path": path}
    steps = (("before", reader), ("export", writer), ("verify", reader))
    check = CompletionCheck(
        key="saved",
        description="Read the exported report",
        tool=reader,
        pointer="/sha256",
        equals_json=json.dumps(source.sha256),
        resource_ids=frozenset({"local"}),
    )
    req = WorkRequest(
        command_id=work_id,
        outcome="Export the report to this workspace file",
        checks=(check,),
        resource_ids=frozenset({"local"}),
        tools=(reader, writer),
        planning_required=True,
        step_bindings=tuple(
            DraftBoundStep(
                key=key,
                local_step_key=key,
                tools=(ref,),
                draft_evidence_id="export-draft",
                draft_digest="a" * 64,
            )
            for key, ref in steps
        ),
        handoffs=(
            ArgumentHandoff(
                source_step="before",
                source_tool=reader,
                output_pointer="/sha256",
                target_step="export",
                target_tool=writer,
                argument_pointer="/expected_sha256",
            ),
        ),
        max_tool_calls=3,
        max_model_calls=5,
        deadline=NOW + timedelta(minutes=10),
    )
    plan = WorkPlan(
        version=1,
        reason="Read, export, and verify the exact file",
        completion_keys=(check.key,),
        steps=tuple(
            WorkPlanStep(key=key, action=key, depends_on=(steps[index - 1][0],) if index else ())
            for index, (key, _) in enumerate(steps)
        ),
    )

    def invoke(step, ref, payload, references=()):
        return WorkDecision(
            kind="invoke",
            step_key=step,
            input_references=references,
            invocation=ToolInvocation(
                command_id=step,
                tool=ref,
                arguments_json=json.dumps(payload),
            ),
        )

    before_id = operation_id(work_id, "before")
    verify_id = operation_id(work_id, "verify")
    model = Script(
        [
            WorkDecision(kind="plan", plan=plan),
            invoke("before", reader, destination),
            invoke(
                "export",
                writer,
                {**destination, "source": source.model_dump(mode="json")},
                (
                    InvocationInputReference(
                        source_command_id=before_id,
                        output_pointer="/sha256",
                        target_pointer="/expected_sha256",
                    ),
                ),
            ),
            invoke("verify", reader, destination),
            WorkDecision(kind="complete", evidence_commands=(verify_id,)),
        ]
    )

    def service(dispatcher, script):
        return WorkService(
            PostgresWorkStore(work_database),
            WorkRunner(dispatcher, script, clock=FrozenClock(NOW)),
            authorize=lambda p, request: p == P and request == req,
        )

    work = service(d, model)
    work.submit(P, req)
    for _ in range(5):
        work.tick(P, work_id)
    reopened_dispatcher, _ = dispatcher(source_store, bindings, work_database)
    reopened = service(reopened_dispatcher, Script([])).read(P, work_id)
    assert reopened.status == "completed", reopened.messages
    assert [result.command_id for result in reopened.results if result.tool == writer] == [
        operation_id(work_id, "export")
    ]
    assert reopened.completion_commands == (verify_id,)
    assert (tmp_path / path).read_bytes() == content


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


def test_pinned_checkout_and_checks_stay_current_without_moving_source_head(
    tmp_path,
    action_database,
):
    source, files, owned = tmp_path / "source", tmp_path / "files", tmp_path / "owned"
    source.mkdir()
    files.mkdir()

    def git(path, *args):
        return subprocess.check_output(
            [
                "git",
                "-C",
                str(path),
                "-c",
                "core.hooksPath=/dev/null",
                "-c",
                "user.name=Fixture",
                "-c",
                "user.email=fixture@invalid",
                *args,
            ],
            text=True,
        ).strip()

    git(source, "init", "-q")
    (source / "app.py").write_text("value = 1\n")
    git(source, "add", ".")
    git(source, "commit", "-qm", "Valid source")
    head = git(source, "rev-parse", "HEAD")
    alternate = tmp_path / "alternate"
    git(source, "worktree", "add", "-q", "--detach", str(alternate))
    (alternate / "app.py").write_text("def malformed()\n")
    git(alternate, "commit", "-qam", "Alternate invalid source")
    pinned = git(alternate, "rev-parse", "HEAD")
    git(source, "branch", "invalid", pinned)
    git(source, "worktree", "remove", str(alternate))

    store = WorkArtifactService(
        {"local": (files, AccessLabel(tenant_id=P.tenant_id))}, authorize=lambda p, r: p == P
    )
    bindings = repository_bindings("jira", store, {"local": source}, owned)
    dispatch, call = dispatcher(store, bindings, action_database)
    checkout, checkout_request = call(
        "repository.checkout",
        "pinned-checkout",
        resource_id="local",
        branch="fyralis/pinned",
        revision=pinned,
    )
    assert checkout.status == "completed", checkout
    assert dispatch.result_is_current(P, checkout_request, checkout)
    state = RepositoryState.model_validate_json(checkout.data_json)
    assert state.source_commit == pinned
    checked, check_request = call(
        "repository.check",
        "pinned-check",
        resource_id="local",
        checkout_id=state.checkout_id,
    )
    assert checked.status == "completed" and json.loads(checked.data_json)["syntax_valid"] is False
    cold, _ = dispatcher(store, bindings, action_database)
    assert cold.result_is_current(P, checkout_request, checkout)
    assert cold.result_is_current(P, check_request, checked)
    assert git(source, "rev-parse", "HEAD") == head

    head_checkout, head_request = call(
        "repository.checkout",
        "head-checkout",
        resource_id="local",
        branch="fyralis/head",
    )
    assert dispatch.result_is_current(P, head_request, head_checkout)
    git(source, "commit", "--allow-empty", "-qm", "Advance source HEAD independently")
    assert not dispatch.result_is_current(P, head_request, head_checkout)
    assert cold.result_is_current(P, check_request, checked)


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
