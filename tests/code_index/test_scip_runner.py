import hashlib
import json
import shutil
from pathlib import Path

import pytest

from fyralis.code_index.scip import (
    ScipEnrichmentModeV1,
    ScipEnrichmentPolicyV1,
    ScipIndexerMatrixV1,
    ScipIndexerSpecV1,
)
from fyralis.code_index.scip_runner import (
    ScipProcessResultV1,
    ScipRunnerInvocationV1,
    ScipRunnerLimitsV1,
    ScipRunReceiptV1,
    ScipRunStatusV1,
    build_scip_sandbox_command_v1,
    run_scip_indexer_v1,
)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _write_executable(path: Path, text: str = "tool\n") -> None:
    path.write_text(text)
    path.chmod(0o700)


def _spec(indexer: Path, cli: Path) -> ScipIndexerSpecV1:
    return ScipIndexerSpecV1(
        language="go",
        tool_name="synthetic-scip-go",
        tool_version="1.0.0",
        runner_artifact_sha256=_sha256(indexer),
        scip_cli_version="0.10.0",
        scip_cli_artifact_sha256=_sha256(cli),
        position_encoding="utf8_code_unit",
        requires_build_environment=False,
    )


def _qualified(spec: ScipIndexerSpecV1) -> ScipEnrichmentPolicyV1:
    return ScipEnrichmentPolicyV1(
        mode=ScipEnrichmentModeV1.QUALIFIED,
        indexer_matrix=ScipIndexerMatrixV1(entries=(spec,)),
    )


def _workspace(path: Path) -> None:
    path.mkdir()
    (path / "main.go").write_text("package main\nfunc main() {}\n")


def _invocation() -> ScipRunnerInvocationV1:
    return ScipRunnerInvocationV1(
        language="go",
        indexer_arguments=("index", "--output", "/state/index.scip"),
    )


def test_disabled_mode_executes_nothing_and_needs_no_tools(tmp_path: Path) -> None:
    called = False

    def process_runner(command: tuple[str, ...], timeout_seconds: int, output_limit: int):
        nonlocal called
        called = True
        raise AssertionError(command)

    result = run_scip_indexer_v1(
        policy=ScipEnrichmentPolicyV1(),
        invocation=_invocation(),
        workspace_path=tmp_path / "absent-workspace",
        state_parent=tmp_path / "absent-state",
        indexer_path=tmp_path / "absent-indexer",
        scip_cli_path=tmp_path / "absent-cli",
        process_runner=process_runner,
    )

    assert result.receipt.status is ScipRunStatusV1.DISABLED
    assert result.scip_bytes is None
    assert result.json_bytes is None
    assert called is False


def test_runner_limits_and_receipts_reject_unbounded_or_incoherent_claims() -> None:
    with pytest.raises(ValueError, match="hard ceiling"):
        ScipRunnerLimitsV1(timeout_seconds=86_401)
    with pytest.raises(ValueError, match="cannot claim artifact"):
        ScipRunReceiptV1(
            status=ScipRunStatusV1.DISABLED,
            language="go",
            index_sha256="1" * 64,
        )
    with pytest.raises(ValueError, match="requires clean nonempty"):
        ScipRunReceiptV1(status=ScipRunStatusV1.COMPLETE, language="go")


def test_qualified_runner_verifies_tools_runs_index_lint_and_print(
    tmp_path: Path,
) -> None:
    workspace = tmp_path / "workspace"
    state = tmp_path / "state"
    indexer = tmp_path / "indexer"
    cli = tmp_path / "scip"
    _workspace(workspace)
    state.mkdir(mode=0o700)
    _write_executable(indexer)
    _write_executable(cli)
    spec = _spec(indexer, cli)
    calls: list[tuple[str, ...]] = []
    scip_bytes = b"synthetic-scip-index"
    json_bytes = json.dumps(
        {
            "metadata": {
                "tool_info": {
                    "name": "synthetic-scip-go",
                    "version": "1.0.0",
                    "arguments": [],
                },
                "project_root": "file:///workspace",
                "text_document_encoding": 1,
            },
            "documents": [],
            "external_symbols": [],
        },
        sort_keys=True,
    ).encode()

    def process_runner(command: tuple[str, ...], timeout_seconds: int, output_limit: int):
        calls.append(command)
        executable = command[command.index("--chdir") + 2]
        if executable == "/tool/indexer":
            state_bind = command.index("--bind")
            (Path(command[state_bind + 1]) / "index.scip").write_bytes(scip_bytes)
            return ScipProcessResultV1(returncode=0, stdout=b"", stderr=b"")
        if "lint" in command:
            return ScipProcessResultV1(returncode=0, stdout=b"", stderr=b"")
        return ScipProcessResultV1(returncode=0, stdout=json_bytes, stderr=b"")

    result = run_scip_indexer_v1(
        policy=_qualified(spec),
        invocation=_invocation(),
        workspace_path=workspace,
        state_parent=state,
        indexer_path=indexer,
        scip_cli_path=cli,
        process_runner=process_runner,
    )

    assert len(calls) == 3
    assert all("--unshare-all" in call and "--clearenv" in call for call in calls)
    assert "--bind" in calls[0]
    assert "--bind" not in calls[1]
    assert "--bind" not in calls[2]
    assert result.receipt.status is ScipRunStatusV1.COMPLETE
    assert result.receipt.language == "go"
    assert result.receipt.lint_clean is True
    assert result.receipt.index_sha256 == hashlib.sha256(scip_bytes).hexdigest()
    assert result.json_bytes is not None
    assert result.receipt.json_sha256 == hashlib.sha256(result.json_bytes).hexdigest()
    assert result.scip_bytes == scip_bytes
    assert json.loads(result.json_bytes) == json.loads(json_bytes)
    assert list(state.iterdir()) == []


def test_qualified_runner_fails_closed_on_digest_lint_and_size(
    tmp_path: Path,
) -> None:
    workspace = tmp_path / "workspace"
    state = tmp_path / "state"
    indexer = tmp_path / "indexer"
    cli = tmp_path / "scip"
    _workspace(workspace)
    state.mkdir(mode=0o700)
    _write_executable(indexer)
    _write_executable(cli)
    spec = _spec(indexer, cli)

    indexer.write_text("changed\n")
    with pytest.raises(ValueError, match="indexer binary digest"):
        run_scip_indexer_v1(
            policy=_qualified(spec),
            invocation=_invocation(),
            workspace_path=workspace,
            state_parent=state,
            indexer_path=indexer,
            scip_cli_path=cli,
        )

    _write_executable(indexer)
    spec = _spec(indexer, cli)

    def lint_failure(command: tuple[str, ...], timeout_seconds: int, output_limit: int):
        executable = command[command.index("--chdir") + 2]
        if executable == "/tool/indexer":
            state_bind = command.index("--bind")
            (Path(command[state_bind + 1]) / "index.scip").write_bytes(b"index")
            return ScipProcessResultV1(returncode=0, stdout=b"", stderr=b"")
        return ScipProcessResultV1(returncode=1, stdout=b"", stderr=b"private detail")

    with pytest.raises(RuntimeError, match="SCIP lint failed") as failure:
        run_scip_indexer_v1(
            policy=_qualified(spec),
            invocation=_invocation(),
            workspace_path=workspace,
            state_parent=state,
            indexer_path=indexer,
            scip_cli_path=cli,
            process_runner=lint_failure,
        )
    assert "private detail" not in str(failure.value)
    assert list(state.iterdir()) == []

    def oversized_index(command: tuple[str, ...], timeout_seconds: int, output_limit: int):
        state_bind = command.index("--bind")
        (Path(command[state_bind + 1]) / "index.scip").write_bytes(b"12345")
        return ScipProcessResultV1(returncode=0, stdout=b"", stderr=b"")

    with pytest.raises(ValueError, match="index exceeds"):
        run_scip_indexer_v1(
            policy=_qualified(spec),
            invocation=_invocation(),
            workspace_path=workspace,
            state_parent=state,
            indexer_path=indexer,
            scip_cli_path=cli,
            limits=ScipRunnerLimitsV1(max_index_bytes=4),
            process_runner=oversized_index,
        )


def test_runner_rejects_ambiguous_json_before_sealing(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    state = tmp_path / "state"
    indexer = tmp_path / "indexer"
    cli = tmp_path / "scip"
    _workspace(workspace)
    state.mkdir(mode=0o700)
    _write_executable(indexer)
    _write_executable(cli)

    def ambiguous_json(command: tuple[str, ...], timeout_seconds: int, output_limit: int):
        executable = command[command.index("--chdir") + 2]
        if executable == "/tool/indexer":
            state_bind = command.index("--bind")
            (Path(command[state_bind + 1]) / "index.scip").write_bytes(b"index")
            return ScipProcessResultV1(0, b"", b"")
        if "lint" in command:
            return ScipProcessResultV1(0, b"", b"")
        return ScipProcessResultV1(0, b'{"documents":[],"documents":[]}', b"")

    with pytest.raises(ValueError, match="duplicate key"):
        run_scip_indexer_v1(
            policy=_qualified(_spec(indexer, cli)),
            invocation=_invocation(),
            workspace_path=workspace,
            state_parent=state,
            indexer_path=indexer,
            scip_cli_path=cli,
            process_runner=ambiguous_json,
        )


def test_runner_rejects_unowned_language_links_and_unsafe_arguments(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    state = tmp_path / "state"
    indexer = tmp_path / "indexer"
    cli = tmp_path / "scip"
    _workspace(workspace)
    state.mkdir(mode=0o700)
    _write_executable(indexer)
    _write_executable(cli)

    with pytest.raises(ValueError, match="matrix does not own"):
        run_scip_indexer_v1(
            policy=_qualified(_spec(indexer, cli)),
            invocation=ScipRunnerInvocationV1(
                language="rust",
                indexer_arguments=("scip", "/state/index.scip"),
            ),
            workspace_path=workspace,
            state_parent=state,
            indexer_path=indexer,
            scip_cli_path=cli,
        )
    with pytest.raises(ValueError, match="output path"):
        ScipRunnerInvocationV1(language="go", indexer_arguments=("index",))

    outside = tmp_path / "outside"
    outside.mkdir()
    linked = tmp_path / "linked"
    linked.symlink_to(outside, target_is_directory=True)
    with pytest.raises(ValueError, match="non-link"):
        run_scip_indexer_v1(
            policy=_qualified(_spec(indexer, cli)),
            invocation=_invocation(),
            workspace_path=linked,
            state_parent=state,
            indexer_path=indexer,
            scip_cli_path=cli,
        )


def test_sandbox_command_exposes_only_exact_inputs_and_disposable_state(tmp_path: Path) -> None:
    command = build_scip_sandbox_command_v1(
        executable_guest_path="/tool/indexer",
        arguments=("index", "--output", "/state/index.scip"),
        workspace_path=tmp_path / "workspace",
        state_path=tmp_path / "state",
        indexer_path=tmp_path / "indexer",
        scip_cli_path=tmp_path / "scip",
        writable_state=True,
    )

    assert command[0] == "/usr/bin/bwrap"
    assert "--unshare-all" in command
    assert "--clearenv" in command
    assert ["--ro-bind", "/", "/"] not in [
        command[index : index + 3] for index in range(len(command))
    ]
    assert ("--ro-bind", str(tmp_path / "workspace"), "/workspace") in [
        command[index : index + 3] for index in range(len(command))
    ]
    assert ("--bind", str(tmp_path / "state"), "/state") in [
        command[index : index + 3] for index in range(len(command))
    ]
    assert command[-4:] == ("/tool/indexer", "index", "--output", "/state/index.scip")


@pytest.mark.skipif(shutil.which("bwrap") is None, reason="Bubblewrap is unavailable")
def test_default_process_runner_executes_a_synthetic_tool_in_bubblewrap(tmp_path: Path) -> None:
    if not Path("/usr/bin/bwrap").exists():
        pytest.skip("the fixed Bubblewrap path is unavailable")
    workspace = tmp_path / "workspace"
    state = tmp_path / "state"
    indexer = tmp_path / "indexer"
    cli = tmp_path / "scip"
    _workspace(workspace)
    state.mkdir(mode=0o700)
    _write_executable(
        indexer,
        "#!/bin/sh\nprintf synthetic-index > /state/index.scip\n",
    )
    _write_executable(
        cli,
        "#!/bin/sh\n"
        'if [ "$1" = lint ]; then exit 0; fi\n'
        'printf \'{"metadata":{},"documents":[]}\'\n',
    )

    result = run_scip_indexer_v1(
        policy=_qualified(_spec(indexer, cli)),
        invocation=_invocation(),
        workspace_path=workspace,
        state_parent=state,
        indexer_path=indexer,
        scip_cli_path=cli,
    )

    assert result.receipt.status is ScipRunStatusV1.COMPLETE
    assert result.scip_bytes == b"synthetic-index"
