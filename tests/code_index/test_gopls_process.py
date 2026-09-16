import hashlib
import os
import shutil
from pathlib import Path

import pytest

import fyralis.code_index.gopls_process as process_module
from fyralis.code_index.go_definition_navigation import (
    GOPLS_DEFINITION_CONFIGURATION_SHA256_V1,
    GoDefinitionQueryV1,
)
from fyralis.code_index.gopls_process import (
    GOPLS_DEFINITION_WORKSPACE_TREE_SHA256_V1,
    SandboxedGoplsSessionV1,
    WorkspaceTreeLimitsV1,
    build_gopls_sandbox_command_v1,
    go_toolchain_tree_sha256_v1,
    workspace_tree_sha256_v1,
)

FIXTURES = Path(__file__).parent / "fixtures"
MOCK_GOPLS = FIXTURES / "mock_gopls_v1.py"
PROCESS_POLICY = FIXTURES / "gopls_process_v1" / "policy.json"


def _write_workspace(root: Path) -> None:
    root.mkdir()
    (root / "query.go").write_text("package fixture\nfunc query() { target() }\n")
    (root / "target.go").write_text("package fixture\n\nfunc target() {}\n")


def _write_toolchain(root: Path) -> None:
    (root / "bin").mkdir(parents=True)
    (root / "pkg" / "tool").mkdir(parents=True)
    (root / "VERSION").write_text("go1.23.8\n")
    (root / "bin" / "go").write_text("synthetic go tool\n")
    (root / "pkg" / "tool" / "compile").write_text("synthetic compiler\n")


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _patch_qualified_inputs(monkeypatch: pytest.MonkeyPatch, workspace: Path) -> None:
    monkeypatch.setattr(
        process_module,
        "GOPLS_DEFINITION_TOOL_BINARY_SHA256_V1",
        _sha256(MOCK_GOPLS),
    )
    monkeypatch.setattr(
        process_module,
        "GOPLS_DEFINITION_WORKSPACE_TREE_SHA256_V1",
        workspace_tree_sha256_v1(workspace),
    )
    monkeypatch.setattr(
        process_module,
        "GOPLS_GO_BINARY_SHA256_V1",
        _sha256(workspace.parent / "go" / "bin" / "go"),
    )
    monkeypatch.setattr(
        process_module,
        "GOPLS_GO_TOOLCHAIN_TREE_SHA256_V1",
        go_toolchain_tree_sha256_v1(workspace.parent / "go"),
    )


def test_workspace_tree_digest_is_deterministic_and_content_bound(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    _write_workspace(workspace)

    first = workspace_tree_sha256_v1(workspace)
    second = workspace_tree_sha256_v1(workspace)
    (workspace / "target.go").write_text("package fixture\n\nfunc changed() {}\n")

    assert first == second
    assert workspace_tree_sha256_v1(workspace) != first
    assert len(GOPLS_DEFINITION_WORKSPACE_TREE_SHA256_V1) == 64


def test_service_configuration_digest_matches_immutable_process_policy() -> None:
    assert _sha256(PROCESS_POLICY) == GOPLS_DEFINITION_CONFIGURATION_SHA256_V1


def test_workspace_tree_rejects_links_and_size_overflow(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    _write_workspace(workspace)
    (workspace / "escape").symlink_to(tmp_path / "outside")

    with pytest.raises(ValueError, match="symbolic link"):
        workspace_tree_sha256_v1(workspace)

    (workspace / "escape").unlink()
    with pytest.raises(ValueError, match="file count"):
        workspace_tree_sha256_v1(
            workspace,
            limits=WorkspaceTreeLimitsV1(max_files=1, max_file_bytes=1_000, max_total_bytes=2_000),
        )


def test_sandbox_command_has_no_host_root_or_network_access(tmp_path: Path) -> None:
    command = build_gopls_sandbox_command_v1(
        tool_path=tmp_path / "gopls",
        toolchain_root=tmp_path / "go",
        workspace_path=tmp_path / "workspace",
        state_path=tmp_path / "state",
    )

    assert command[0] == "/usr/bin/bwrap"
    assert "--unshare-all" in command
    assert "--clearenv" in command
    assert "--die-with-parent" in command
    assert ["--cap-drop", "ALL"] in [command[index : index + 2] for index in range(len(command))]
    assert ["--ro-bind", "/", "/"] not in [
        command[index : index + 3] for index in range(len(command))
    ]
    assert ["--ro-bind", str(tmp_path / "workspace"), "/workspace"] in [
        command[index : index + 3] for index in range(len(command))
    ]
    assert ["--bind", str(tmp_path / "state"), "/state"] in [
        command[index : index + 3] for index in range(len(command))
    ]
    assert command[-2:] == ["/tool/gopls", "serve"]
    assert "GOPROXY" in command and "off" in command


def test_open_rejects_wrong_tool_workspace_and_toolchain(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    workspace = tmp_path / "workspace"
    toolchain = tmp_path / "go"
    state = tmp_path / "state"
    _write_workspace(workspace)
    _write_toolchain(toolchain)
    state.mkdir(mode=0o700)

    monkeypatch.setattr(process_module, "GOPLS_DEFINITION_TOOL_BINARY_SHA256_V1", "0" * 64)
    with pytest.raises(ValueError, match="binary digest"):
        SandboxedGoplsSessionV1.open(
            cache_key_sha256="1" * 64,
            workspace_path=workspace,
            tool_path=MOCK_GOPLS,
            toolchain_root=toolchain,
            state_parent=state,
        )

    monkeypatch.setattr(
        process_module, "GOPLS_DEFINITION_TOOL_BINARY_SHA256_V1", _sha256(MOCK_GOPLS)
    )
    monkeypatch.setattr(
        process_module,
        "GOPLS_GO_BINARY_SHA256_V1",
        _sha256(toolchain / "bin" / "go"),
    )
    monkeypatch.setattr(
        process_module,
        "GOPLS_GO_TOOLCHAIN_TREE_SHA256_V1",
        go_toolchain_tree_sha256_v1(toolchain),
    )
    monkeypatch.setattr(process_module, "GOPLS_DEFINITION_WORKSPACE_TREE_SHA256_V1", "2" * 64)
    with pytest.raises(ValueError, match="workspace digest"):
        SandboxedGoplsSessionV1.open(
            cache_key_sha256="1" * 64,
            workspace_path=workspace,
            tool_path=MOCK_GOPLS,
            toolchain_root=toolchain,
            state_parent=state,
        )

    monkeypatch.setattr(
        process_module,
        "GOPLS_DEFINITION_WORKSPACE_TREE_SHA256_V1",
        workspace_tree_sha256_v1(workspace),
    )
    monkeypatch.setattr(
        process_module,
        "GOPLS_GO_BINARY_SHA256_V1",
        _sha256(toolchain / "bin" / "go"),
    )
    (toolchain / "VERSION").write_text("go1.24.0\n")
    with pytest.raises(ValueError, match="toolchain version"):
        SandboxedGoplsSessionV1.open(
            cache_key_sha256="1" * 64,
            workspace_path=workspace,
            tool_path=MOCK_GOPLS,
            toolchain_root=toolchain,
            state_parent=state,
        )

    (toolchain / "VERSION").write_text("go1.23.8\n")
    (toolchain / "pkg" / "tool" / "compile").write_text("changed compiler\n")
    with pytest.raises(ValueError, match="toolchain tree digest"):
        SandboxedGoplsSessionV1.open(
            cache_key_sha256="1" * 64,
            workspace_path=workspace,
            tool_path=MOCK_GOPLS,
            toolchain_root=toolchain,
            state_parent=state,
        )


@pytest.mark.skipif(shutil.which("bwrap") is None, reason="Bubblewrap is unavailable")
def test_synthetic_session_queries_restarts_and_cleans_up(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    workspace = tmp_path / "workspace"
    toolchain = tmp_path / "go"
    state = tmp_path / "state"
    _write_workspace(workspace)
    _write_toolchain(toolchain)
    state.mkdir(mode=0o700)
    _patch_qualified_inputs(monkeypatch, workspace)

    session = SandboxedGoplsSessionV1.open(
        cache_key_sha256="1" * 64,
        workspace_path=workspace,
        tool_path=MOCK_GOPLS,
        toolchain_root=toolchain,
        state_parent=state,
    )
    first_pid = session.process_pid
    session_root = session.session_root
    try:
        result = session.definition(
            GoDefinitionQueryV1(
                generation_id="gix_v1_" + "2" * 64,
                path="query.go",
                line=2,
                character=15,
            ),
            timeout_ms=2_000,
        )
        assert tuple((item.path, item.line, item.character) for item in result) == (
            ("target.go", 3, 4),
        )
        assert session.cache_key_sha256 == "1" * 64
        assert 0 < session.peak_process_tree_rss_kib <= process_module.GOPLS_MAX_RSS_KIB_V1
        assert not session.resource_limit_exceeded

        session.restart_after_timeout(expected_cache_key_sha256="1" * 64)
        assert session.process_pid != first_pid
        assert session.definition(
            GoDefinitionQueryV1(
                generation_id="gix_v1_" + "2" * 64,
                path="query.go",
                line=2,
                character=15,
            ),
            timeout_ms=2_000,
        )
    finally:
        session.close()

    assert session.closed
    assert not session_root.exists()
    assert list(state.iterdir()) == []


@pytest.mark.skipif(shutil.which("bwrap") is None, reason="Bubblewrap is unavailable")
def test_resource_overflow_terminates_process_and_cleans_session(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    workspace = tmp_path / "workspace"
    toolchain = tmp_path / "go"
    state = tmp_path / "state"
    _write_workspace(workspace)
    _write_toolchain(toolchain)
    state.mkdir(mode=0o700)
    _patch_qualified_inputs(monkeypatch, workspace)
    monkeypatch.setattr(process_module, "GOPLS_MAX_RSS_KIB_V1", 1)

    with pytest.raises(RuntimeError, match="language-server"):
        SandboxedGoplsSessionV1.open(
            cache_key_sha256="1" * 64,
            workspace_path=workspace,
            tool_path=MOCK_GOPLS,
            toolchain_root=toolchain,
            state_parent=state,
        )

    assert list(state.iterdir()) == []


@pytest.mark.skipif(shutil.which("bwrap") is None, reason="Bubblewrap is unavailable")
def test_source_mutation_after_snapshot_does_not_change_session(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    workspace = tmp_path / "workspace"
    toolchain = tmp_path / "go"
    state = tmp_path / "state"
    _write_workspace(workspace)
    _write_toolchain(toolchain)
    state.mkdir(mode=0o700)
    _patch_qualified_inputs(monkeypatch, workspace)

    with SandboxedGoplsSessionV1.open(
        cache_key_sha256="1" * 64,
        workspace_path=workspace,
        tool_path=MOCK_GOPLS,
        toolchain_root=toolchain,
        state_parent=state,
    ) as session:
        (workspace / "query.go").write_text("secret replacement")
        result = session.definition(
            GoDefinitionQueryV1(
                generation_id="gix_v1_" + "2" * 64,
                path="query.go",
                line=2,
                character=15,
            ),
            timeout_ms=2_000,
        )

    assert result[0].path == "target.go"


@pytest.mark.skipif(shutil.which("bwrap") is None, reason="Bubblewrap is unavailable")
def test_restart_revalidates_private_workspace_snapshot(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    workspace = tmp_path / "workspace"
    toolchain = tmp_path / "go"
    state = tmp_path / "state"
    _write_workspace(workspace)
    _write_toolchain(toolchain)
    state.mkdir(mode=0o700)
    _patch_qualified_inputs(monkeypatch, workspace)

    session = SandboxedGoplsSessionV1.open(
        cache_key_sha256="1" * 64,
        workspace_path=workspace,
        tool_path=MOCK_GOPLS,
        toolchain_root=toolchain,
        state_parent=state,
    )
    try:
        (session.session_root / "workspace" / "query.go").write_text("changed")
        with pytest.raises(ValueError, match="workspace digest"):
            session.restart_after_timeout(expected_cache_key_sha256="1" * 64)
    finally:
        session.close()

    assert list(state.iterdir()) == []


def test_state_parent_must_be_private(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    workspace = tmp_path / "workspace"
    toolchain = tmp_path / "go"
    state = tmp_path / "state"
    _write_workspace(workspace)
    _write_toolchain(toolchain)
    state.mkdir(mode=0o755)
    _patch_qualified_inputs(monkeypatch, workspace)

    with pytest.raises(ValueError, match="mode 0700"):
        SandboxedGoplsSessionV1.open(
            cache_key_sha256="1" * 64,
            workspace_path=workspace,
            tool_path=MOCK_GOPLS,
            toolchain_root=toolchain,
            state_parent=state,
        )


def test_invalid_cache_key_is_rejected_before_filesystem_work(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="cache key"):
        SandboxedGoplsSessionV1.open(
            cache_key_sha256="not-a-digest",
            workspace_path=tmp_path / "missing",
            tool_path=tmp_path / "missing",
            toolchain_root=tmp_path / "missing",
            state_parent=tmp_path / "missing",
        )


@pytest.mark.skipif(shutil.which("bwrap") is None, reason="Bubblewrap is unavailable")
def test_query_position_must_fit_utf16_line(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    workspace = tmp_path / "workspace"
    toolchain = tmp_path / "go"
    state = tmp_path / "state"
    _write_workspace(workspace)
    unicode_line = "func query() { target() } // 🚀"
    (workspace / "query.go").write_text(f"package fixture\n{unicode_line}\n")
    _write_toolchain(toolchain)
    state.mkdir(mode=0o700)
    _patch_qualified_inputs(monkeypatch, workspace)

    with SandboxedGoplsSessionV1.open(
        cache_key_sha256="1" * 64,
        workspace_path=workspace,
        tool_path=MOCK_GOPLS,
        toolchain_root=toolchain,
        state_parent=state,
    ) as session:
        utf16_units = len(unicode_line.encode("utf-16-le")) // 2
        assert session.definition(
            GoDefinitionQueryV1(
                generation_id="gix_v1_" + "2" * 64,
                path="query.go",
                line=2,
                character=utf16_units,
            ),
            timeout_ms=2_000,
        )
        with pytest.raises(ValueError, match="UTF-16 line"):
            session.definition(
                GoDefinitionQueryV1(
                    generation_id="gix_v1_" + "2" * 64,
                    path="query.go",
                    line=2,
                    character=utf16_units + 1,
                ),
                timeout_ms=2_000,
            )


def test_fixture_does_not_read_environment_credentials() -> None:
    source = MOCK_GOPLS.read_text()
    assert "environ" not in source
    assert "token" not in source.lower()
    assert os.access(MOCK_GOPLS, os.R_OK)
