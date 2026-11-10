import hashlib
import json
import shutil
from pathlib import Path

import pytest

from fyralis.code_index.gopls_process import WorkspaceTreeLimitsV1
from fyralis.code_index.scip import (
    ScipEnrichmentModeV1,
    ScipEnrichmentPolicyV1,
    ScipIndexerMatrixV1,
    ScipIndexerSpecV1,
)
from fyralis.code_index.scip_runner import (
    ScipEnvironmentVariableV1,
    ScipProcessResultV1,
    ScipRunnerArtifactKindV1,
    ScipRunnerArtifactSpecV1,
    ScipRunnerBindingV1,
    ScipRunnerBundleV1,
    ScipRunnerInvocationV1,
    ScipRunnerLimitsV1,
    ScipRunReceiptV1,
    ScipRunStatusV1,
    build_scip_sandbox_command_v1,
    canonicalize_scip_json_bytes_v1,
    derive_scip_runner_bundle_digest_v1,
    run_scip_indexer_v1,
    scip_runner_tree_sha256_v1,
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


def test_runner_rejects_ambiguous_execution_authority(tmp_path: Path) -> None:
    invocation = _invocation()
    disabled = ScipEnrichmentPolicyV1()
    bundle = ScipRunnerBundleV1(
        entries=(
            ScipRunnerArtifactSpecV1(
                name="indexer",
                kind=ScipRunnerArtifactKindV1.FILE,
                guest_path="/runner/indexer",
                artifact_sha256="1" * 64,
            ),
        )
    )
    matrix = ScipIndexerMatrixV1(
        entries=(
            ScipIndexerSpecV1(
                language="go",
                tool_name="synthetic",
                tool_version="1",
                runner_artifact_sha256="2" * 64,
                scip_cli_version="1",
                scip_cli_artifact_sha256="3" * 64,
                position_encoding="utf8_code_unit",
                requires_build_environment=False,
            ),
        )
    )

    with pytest.raises(ValueError, match="either policy or candidate"):
        run_scip_indexer_v1(
            policy=disabled,
            candidate_matrix=matrix,
            invocation=invocation,
            workspace_path=tmp_path,
            state_parent=tmp_path,
            indexer_path=tmp_path / "indexer",
            scip_cli_path=tmp_path / "scip",
        )
    with pytest.raises(ValueError, match="disabled SCIP cannot accept"):
        run_scip_indexer_v1(
            policy=disabled,
            invocation=invocation,
            workspace_path=tmp_path,
            state_parent=tmp_path,
            indexer_path=tmp_path / "indexer",
            scip_cli_path=tmp_path / "scip",
            runner_bundle=bundle,
        )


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


def test_runner_bundle_is_deterministic_and_binds_every_read_only_input() -> None:
    entries = (
        ScipRunnerArtifactSpecV1(
            name="toolchain",
            kind=ScipRunnerArtifactKindV1.TREE,
            guest_path="/runner/toolchain",
            artifact_sha256="2" * 64,
        ),
        ScipRunnerArtifactSpecV1(
            name="indexer",
            kind=ScipRunnerArtifactKindV1.FILE,
            guest_path="/runner/indexer",
            artifact_sha256="1" * 64,
        ),
    )
    first = ScipRunnerBundleV1(entries=entries)
    replay = ScipRunnerBundleV1(entries=tuple(reversed(entries)))

    assert first == replay
    assert derive_scip_runner_bundle_digest_v1(first) == derive_scip_runner_bundle_digest_v1(replay)
    with pytest.raises(ValueError, match="unique names"):
        ScipRunnerBundleV1(entries=(entries[0], entries[0]))
    with pytest.raises(ValueError, match="guest paths"):
        ScipRunnerArtifactSpecV1(
            name="escape",
            kind=ScipRunnerArtifactKindV1.FILE,
            guest_path="/usr/bin/escape",
            artifact_sha256="3" * 64,
        )


def test_runner_tree_digest_binds_executable_permissions(tmp_path: Path) -> None:
    toolchain = tmp_path / "toolchain"
    binary = toolchain / "bin" / "go"
    binary.parent.mkdir(parents=True)
    binary.write_bytes(b"synthetic-go")
    limits = WorkspaceTreeLimitsV1(
        max_files=10,
        max_file_bytes=1_024,
        max_total_bytes=4_096,
    )

    binary.chmod(0o600)
    non_executable = scip_runner_tree_sha256_v1(toolchain, limits=limits)
    binary.chmod(0o700)
    executable = scip_runner_tree_sha256_v1(toolchain, limits=limits)

    assert executable != non_executable

    (toolchain / "empty").mkdir()
    with_empty_directory = scip_runner_tree_sha256_v1(toolchain, limits=limits)

    assert with_empty_directory != executable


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
    assert calls[2][-3:] == ("print", "--json", "/state/index.scip")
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


def test_scip_canonical_json_sorts_only_order_free_collections() -> None:
    left = (
        b'{"documents":[{"relative_path":"x.go",'
        b'"symbols":[{"symbol":"b"},{"symbol":"a"}],'
        b'"occurrences":[{"range":[2]},{"range":[1]}]}],"external_symbols":[]}'
    )
    right = (
        b'{"external_symbols":[],"documents":[{'
        b'"occurrences":[{"range":[1]},{"range":[2]}],'
        b'"symbols":[{"symbol":"a"},{"symbol":"b"}],"relative_path":"x.go"}]}'
    )

    assert canonicalize_scip_json_bytes_v1(left) == canonicalize_scip_json_bytes_v1(right)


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


def test_build_environment_bundle_is_verified_mounted_and_environment_bound(
    tmp_path: Path,
) -> None:
    workspace = tmp_path / "workspace"
    state = tmp_path / "state"
    indexer = tmp_path / "indexer"
    cli = tmp_path / "scip"
    toolchain = tmp_path / "toolchain"
    _workspace(workspace)
    state.mkdir(mode=0o700)
    toolchain.mkdir()
    (toolchain / "VERSION").write_text("synthetic-v1\n")
    _write_executable(indexer)
    _write_executable(cli)
    toolchain_digest = scip_runner_tree_sha256_v1(
        toolchain,
        limits=WorkspaceTreeLimitsV1(max_files=10, max_file_bytes=1_000, max_total_bytes=2_000),
    )
    bundle = ScipRunnerBundleV1(
        entries=(
            ScipRunnerArtifactSpecV1(
                name="indexer",
                kind=ScipRunnerArtifactKindV1.FILE,
                guest_path="/runner/indexer",
                artifact_sha256=_sha256(indexer),
            ),
            ScipRunnerArtifactSpecV1(
                name="toolchain",
                kind=ScipRunnerArtifactKindV1.TREE,
                guest_path="/runner/toolchain",
                artifact_sha256=toolchain_digest,
            ),
        )
    )
    spec = ScipIndexerSpecV1(
        language="go",
        tool_name="synthetic-scip-go",
        tool_version="1.0.0",
        runner_artifact_sha256=derive_scip_runner_bundle_digest_v1(bundle),
        scip_cli_version="0.10.0",
        scip_cli_artifact_sha256=_sha256(cli),
        position_encoding="utf8_code_unit",
        requires_build_environment=True,
    )
    invocation = ScipRunnerInvocationV1(
        language="go",
        indexer_guest_path="/runner/indexer",
        indexer_arguments=("index", "--output", "/state/index.scip"),
        environment=(
            ScipEnvironmentVariableV1(name="GOROOT", value="/runner/toolchain"),
            ScipEnvironmentVariableV1(name="GOPROXY", value="off"),
        ),
    )
    calls: list[tuple[str, ...]] = []

    def process_runner(command: tuple[str, ...], timeout_seconds: int, output_limit: int):
        calls.append(command)
        executable = command[command.index("--chdir") + 2]
        if executable == "/runner/indexer":
            state_bind = command.index("--bind")
            (Path(command[state_bind + 1]) / "index.scip").write_bytes(b"index")
            return ScipProcessResultV1(0, b"", b"")
        if "lint" in command:
            return ScipProcessResultV1(0, b"", b"")
        return ScipProcessResultV1(0, b'{"metadata":{},"documents":[]}', b"")

    result = run_scip_indexer_v1(
        candidate_matrix=ScipIndexerMatrixV1(entries=(spec,)),
        invocation=invocation,
        workspace_path=workspace,
        state_parent=state,
        indexer_path=indexer,
        scip_cli_path=cli,
        runner_bundle=bundle,
        runner_bindings=(
            ScipRunnerBindingV1(name="indexer", path=indexer),
            ScipRunnerBindingV1(name="toolchain", path=toolchain),
        ),
        process_runner=process_runner,
    )

    assert result.receipt.status is ScipRunStatusV1.CANDIDATE_COMPLETE
    assert result.receipt.runner_bundle_sha256 == derive_scip_runner_bundle_digest_v1(bundle)
    assert ("--ro-bind", str(toolchain.resolve()), "/runner/toolchain") in [
        call[index : index + 3] for call in calls for index in range(len(call))
    ]
    assert "GOROOT" in calls[0] and "/runner/toolchain" in calls[0]
    assert "GOPROXY" in calls[0] and "off" in calls[0]

    with pytest.raises(ValueError, match="bundle digest"):
        run_scip_indexer_v1(
            candidate_matrix=ScipIndexerMatrixV1(
                entries=(
                    ScipIndexerSpecV1(
                        **{
                            **spec.model_dump(),
                            "runner_artifact_sha256": "9" * 64,
                        }
                    ),
                )
            ),
            invocation=invocation,
            workspace_path=workspace,
            state_parent=state,
            indexer_path=indexer,
            scip_cli_path=cli,
            runner_bundle=bundle,
            runner_bindings=(
                ScipRunnerBindingV1(name="indexer", path=indexer),
                ScipRunnerBindingV1(name="toolchain", path=toolchain),
            ),
        )

    def mutate_bundle(command: tuple[str, ...], timeout_seconds: int, output_limit: int):
        executable = command[command.index("--chdir") + 2]
        if executable == "/runner/indexer":
            state_bind = command.index("--bind")
            (Path(command[state_bind + 1]) / "index.scip").write_bytes(b"index")
            (toolchain / "VERSION").write_text("changed\n")
            return ScipProcessResultV1(0, b"", b"")
        if "lint" in command:
            return ScipProcessResultV1(0, b"", b"")
        return ScipProcessResultV1(0, b'{"metadata":{},"documents":[]}', b"")

    with pytest.raises(ValueError, match="artifact digest mismatch"):
        run_scip_indexer_v1(
            candidate_matrix=ScipIndexerMatrixV1(entries=(spec,)),
            invocation=invocation,
            workspace_path=workspace,
            state_parent=state,
            indexer_path=indexer,
            scip_cli_path=cli,
            runner_bundle=bundle,
            runner_bindings=(
                ScipRunnerBindingV1(name="indexer", path=indexer),
                ScipRunnerBindingV1(name="toolchain", path=toolchain),
            ),
            process_runner=mutate_bundle,
        )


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
