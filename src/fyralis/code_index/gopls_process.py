"""Disabled sandboxed process adapter for the qualified Go definition service."""

import hashlib
import json
import os
import queue
import shutil
import signal
import stat
import subprocess
import tempfile
import threading
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from typing import IO, Any, Self
from urllib.parse import quote, unquote_to_bytes, urlparse

from fyralis.code_index.go_definition_navigation import (
    GOPLS_DEFINITION_TOOL_BINARY_SHA256_V1,
    GoDefinitionQueryV1,
    GoDefinitionSnapshotIdentityV1,
    LanguageServerDefinitionLocationV1,
    go_definition_session_cache_key_v1,
)

GOPLS_GO_TOOLCHAIN_VERSION_V1 = "go1.23.8"
GOPLS_GO_BINARY_SHA256_V1 = "0cdc4480040b5ef62eb17ba283ab92eca991794a937620604a2b5772201c2b59"
GOPLS_GO_TOOLCHAIN_TREE_SHA256_V1 = (
    "f5a8936802104a33206d11ccfb9f7fc26ea3c94d1a24e6427af8d86d66de0208"
)
GOPLS_SANDBOX_BINARY_V1 = Path("/usr/bin/bwrap")
GOPLS_MAX_JSON_RPC_BYTES_V1 = 8 * 1024 * 1024
GOPLS_MAX_DEFINITION_LOCATIONS_V1 = 32
GOPLS_MAX_RSS_KIB_V1 = 2 * 1024 * 1024


@dataclass(frozen=True)
class WorkspaceTreeLimitsV1:
    max_files: int = 2_000
    max_file_bytes: int = 8 * 1024 * 1024
    max_total_bytes: int = 32 * 1024 * 1024

    def __post_init__(self) -> None:
        if any(
            type(value) is not int or value < 1
            for value in (self.max_files, self.max_file_bytes, self.max_total_bytes)
        ):
            raise ValueError("workspace tree limits must be positive integers")


DEFAULT_WORKSPACE_TREE_LIMITS_V1 = WorkspaceTreeLimitsV1()
GO_TOOLCHAIN_TREE_LIMITS_V1 = WorkspaceTreeLimitsV1(
    max_files=20_000,
    max_file_bytes=32 * 1024 * 1024,
    max_total_bytes=512 * 1024 * 1024,
)


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _workspace_files(root: Path) -> tuple[Path, ...]:
    if not root.is_absolute() or root.is_symlink() or not root.is_dir():
        raise ValueError("workspace must be an absolute non-link directory")
    files: list[Path] = []
    for directory, names, filenames in os.walk(root, followlinks=False):
        directory_path = Path(directory)
        names.sort(key=lambda value: value.encode("utf-8"))
        filenames.sort(key=lambda value: value.encode("utf-8"))
        for name in names:
            path = directory_path / name
            if path.is_symlink():
                raise ValueError("workspace must not contain a symbolic link")
            if not stat.S_ISDIR(path.stat(follow_symlinks=False).st_mode):
                raise ValueError("workspace must contain only regular files and directories")
        for name in filenames:
            path = directory_path / name
            mode = path.stat(follow_symlinks=False).st_mode
            if stat.S_ISLNK(mode):
                raise ValueError("workspace must not contain a symbolic link")
            if not stat.S_ISREG(mode):
                raise ValueError("workspace must contain only regular files and directories")
            files.append(path)
    return tuple(sorted(files, key=lambda path: path.relative_to(root).as_posix().encode("utf-8")))


def workspace_tree_sha256_v1(
    root: Path,
    *,
    limits: WorkspaceTreeLimitsV1 = DEFAULT_WORKSPACE_TREE_LIMITS_V1,
) -> str:
    root = _canonical_input_path(root, context="workspace")
    files = _workspace_files(root)
    if len(files) > limits.max_files:
        raise ValueError("workspace file count exceeds limit")
    total_bytes = 0
    digest = hashlib.sha256(b"fyralis-workspace-tree-v1\x00")
    for path in files:
        relative = path.relative_to(root).as_posix().encode("utf-8")
        size = path.stat(follow_symlinks=False).st_size
        if size > limits.max_file_bytes:
            raise ValueError("workspace file size exceeds limit")
        total_bytes += size
        if total_bytes > limits.max_total_bytes:
            raise ValueError("workspace total size exceeds limit")
        digest.update(len(relative).to_bytes(4, "big"))
        digest.update(relative)
        digest.update(size.to_bytes(8, "big"))
        digest.update(bytes.fromhex(_sha256_file(path)))
    return digest.hexdigest()


def go_toolchain_tree_sha256_v1(root: Path) -> str:
    root = _canonical_input_path(root, context="Go toolchain")
    files = _workspace_files(root)
    limits = GO_TOOLCHAIN_TREE_LIMITS_V1
    if len(files) > limits.max_files:
        raise ValueError("Go toolchain file count exceeds limit")
    total_bytes = 0
    digest = hashlib.sha256(b"fyralis-go-toolchain-tree-v1\x00")
    for path in files:
        relative = path.relative_to(root).as_posix().encode("utf-8")
        details = path.stat(follow_symlinks=False)
        if details.st_size > limits.max_file_bytes:
            raise ValueError("Go toolchain file size exceeds limit")
        total_bytes += details.st_size
        if total_bytes > limits.max_total_bytes:
            raise ValueError("Go toolchain total size exceeds limit")
        digest.update(len(relative).to_bytes(4, "big"))
        digest.update(relative)
        digest.update(details.st_size.to_bytes(8, "big"))
        digest.update((details.st_mode & 0o111).to_bytes(2, "big"))
        digest.update(bytes.fromhex(_sha256_file(path)))
    return digest.hexdigest()


def build_gopls_sandbox_command_v1(
    *,
    tool_path: Path,
    toolchain_root: Path,
    workspace_path: Path,
    state_path: Path,
) -> list[str]:
    return [
        str(GOPLS_SANDBOX_BINARY_V1),
        "--unshare-all",
        "--die-with-parent",
        "--new-session",
        "--clearenv",
        "--cap-drop",
        "ALL",
        "--ro-bind",
        "/usr",
        "/usr",
        "--symlink",
        "usr/bin",
        "/bin",
        "--symlink",
        "usr/lib",
        "/lib",
        "--symlink",
        "usr/lib64",
        "/lib64",
        "--ro-bind",
        str(tool_path),
        "/tool/gopls",
        "--ro-bind",
        str(toolchain_root),
        "/toolchain",
        "--ro-bind",
        str(workspace_path),
        "/workspace",
        "--bind",
        str(state_path),
        "/state",
        "--proc",
        "/proc",
        "--dev",
        "/dev",
        "--tmpfs",
        "/tmp",
        "--setenv",
        "HOME",
        "/state/home",
        "--setenv",
        "PATH",
        "/toolchain/bin:/usr/bin:/bin",
        "--setenv",
        "GOTOOLCHAIN",
        "local",
        "--setenv",
        "GOPROXY",
        "off",
        "--setenv",
        "GOSUMDB",
        "off",
        "--setenv",
        "GOPATH",
        "/state/gopath",
        "--setenv",
        "GOMODCACHE",
        "/state/gomod",
        "--setenv",
        "GOCACHE",
        "/state/gocache",
        "--chdir",
        "/workspace",
        "/tool/gopls",
        "serve",
    ]


@dataclass(frozen=True)
class _ProcessFailure:
    message: str


class SandboxedGoplsSessionV1:
    def __init__(
        self,
        *,
        cache_key_sha256: str,
        session_root: Path,
        workspace_path: Path,
        tool_path: Path,
        toolchain_root: Path,
        snapshot: GoDefinitionSnapshotIdentityV1,
        process: subprocess.Popen[bytes],
    ) -> None:
        self.cache_key_sha256 = cache_key_sha256
        self.session_root = session_root
        self._workspace_path = workspace_path
        self._tool_path = tool_path
        self._toolchain_root = toolchain_root
        self._snapshot = snapshot
        self._process = process
        self._next_request_id = 1
        self._pending: dict[int, queue.Queue[dict[str, Any] | _ProcessFailure]] = {}
        self._pending_lock = threading.Lock()
        self._write_lock = threading.Lock()
        self._document_lock = threading.Lock()
        self._opened_documents: dict[str, str] = {}
        self._closed = False
        self._peak_process_tree_rss_kib = 0
        self._resource_limit_exceeded = False
        self._reader = threading.Thread(target=self._read_messages, daemon=True)
        self._reader.start()
        self._start_resource_monitor()

    @classmethod
    def open(
        cls,
        *,
        cache_key_sha256: str,
        snapshot: GoDefinitionSnapshotIdentityV1,
        workspace_path: Path,
        tool_path: Path,
        toolchain_root: Path,
        state_parent: Path,
        ready_timeout_ms: int = 30_000,
    ) -> Self:
        _require_sha256(cache_key_sha256, context="language-server cache key")
        if type(snapshot) is not GoDefinitionSnapshotIdentityV1:
            raise TypeError("gopls session requires exact snapshot identity")
        snapshot = GoDefinitionSnapshotIdentityV1.model_validate(
            snapshot.model_dump(mode="python"), strict=True
        )
        if cache_key_sha256 != go_definition_session_cache_key_v1(snapshot):
            raise ValueError("language-server cache key does not match snapshot identity")
        if type(ready_timeout_ms) is not int or ready_timeout_ms < 1 or ready_timeout_ms > 30_000:
            raise ValueError("language-server readiness timeout must be within 1..30000 ms")
        workspace_path = _canonical_input_path(workspace_path, context="workspace")
        tool_path = _canonical_input_path(tool_path, context="gopls binary")
        toolchain_root = _canonical_input_path(toolchain_root, context="Go toolchain")
        state_parent = _canonical_input_path(state_parent, context="state parent")
        _verify_private_state_parent(state_parent)
        _verify_tool(tool_path)
        _verify_toolchain(toolchain_root)
        source_digest = workspace_tree_sha256_v1(workspace_path)
        if source_digest != snapshot.workspace_tree_sha256:
            raise ValueError("workspace digest does not match admitted snapshot")

        session_root = Path(tempfile.mkdtemp(prefix="gopls-v1-", dir=state_parent))
        session_root.chmod(0o700)
        snapshot_path = session_root / "workspace"
        state_path = session_root / "state"
        try:
            shutil.copytree(workspace_path, snapshot_path, symlinks=False)
            if workspace_tree_sha256_v1(workspace_path) != source_digest:
                raise ValueError("workspace changed while creating exact snapshot")
            if workspace_tree_sha256_v1(snapshot_path) != source_digest:
                raise ValueError("workspace snapshot digest differs from source")
            _make_snapshot_private(snapshot_path)
            state_path.mkdir(mode=0o700)
            for name in ("home", "gopath", "gomod", "gocache"):
                (state_path / name).mkdir(mode=0o700)
            command = build_gopls_sandbox_command_v1(
                tool_path=tool_path,
                toolchain_root=toolchain_root,
                workspace_path=snapshot_path,
                state_path=state_path,
            )
            process = _start_process(command)
            session = cls(
                cache_key_sha256=cache_key_sha256,
                session_root=session_root,
                workspace_path=snapshot_path,
                tool_path=tool_path,
                toolchain_root=toolchain_root,
                snapshot=snapshot,
                process=process,
            )
            try:
                session._initialize(timeout_ms=ready_timeout_ms)
            except BaseException:
                session.close()
                raise
            return session
        except BaseException:
            shutil.rmtree(session_root, ignore_errors=True)
            raise

    @property
    def process_pid(self) -> int:
        return self._process.pid

    @property
    def closed(self) -> bool:
        return self._closed

    @property
    def peak_process_tree_rss_kib(self) -> int:
        return self._peak_process_tree_rss_kib

    @property
    def resource_limit_exceeded(self) -> bool:
        return self._resource_limit_exceeded

    def __enter__(self) -> Self:
        return self

    def __exit__(self, exc_type: object, exc: object, traceback: object) -> None:
        self.close()

    def definition(
        self, query: GoDefinitionQueryV1, *, timeout_ms: int
    ) -> tuple[LanguageServerDefinitionLocationV1, ...]:
        if type(query) is not GoDefinitionQueryV1:
            raise TypeError("gopls session requires exact definition query")
        query = GoDefinitionQueryV1.model_validate(query.model_dump(mode="python"), strict=True)
        _require_timeout(timeout_ms)
        text = self._open_document(query.path)
        lines = text.splitlines()
        if query.line > len(lines):
            raise ValueError("definition query line is outside document")
        utf16_line_length = len(lines[query.line - 1].encode("utf-16-le")) // 2
        if query.character > utf16_line_length:
            raise ValueError("definition query character is outside UTF-16 line")
        result = self._request(
            "textDocument/definition",
            {
                "textDocument": {"uri": _workspace_uri(query.path)},
                "position": {"line": query.line - 1, "character": query.character},
            },
            timeout_ms=timeout_ms,
        )
        locations = _definition_locations(result)
        if any(not (self._workspace_path / location.path).is_file() for location in locations):
            raise ValueError("language-server definition target is absent from exact workspace")
        return locations

    def restart_after_timeout(self, *, expected_cache_key_sha256: str) -> None:
        if expected_cache_key_sha256 != self.cache_key_sha256:
            raise ValueError("restart cache identity does not match session")
        if self.cache_key_sha256 != go_definition_session_cache_key_v1(self._snapshot):
            raise ValueError("restart cache identity does not match snapshot")
        if self._closed:
            raise RuntimeError("language-server session is closed")
        self._stop_process(graceful=False)
        if workspace_tree_sha256_v1(self._workspace_path) != self._snapshot.workspace_tree_sha256:
            raise ValueError("workspace digest changed before language-server restart")
        _verify_tool(self._tool_path)
        _verify_toolchain(self._toolchain_root)
        self._opened_documents.clear()
        state_path = self.session_root / "state"
        command = build_gopls_sandbox_command_v1(
            tool_path=self._tool_path,
            toolchain_root=self._toolchain_root,
            workspace_path=self._workspace_path,
            state_path=state_path,
        )
        self._process = _start_process(command)
        self._reader = threading.Thread(target=self._read_messages, daemon=True)
        self._reader.start()
        self._start_resource_monitor()
        self._initialize(timeout_ms=30_000)

    def close(self) -> None:
        if self._closed:
            return
        try:
            self._stop_process(graceful=True)
        finally:
            self._closed = True
            shutil.rmtree(self.session_root)

    def _initialize(self, *, timeout_ms: int) -> None:
        result = self._request(
            "initialize",
            {
                "processId": None,
                "clientInfo": {"name": "fyralis", "version": "v1"},
                "rootUri": "file:///workspace",
                "workspaceFolders": [{"uri": "file:///workspace", "name": "workspace"}],
                "capabilities": {
                    "general": {"positionEncodings": ["utf-16"]},
                    "workspace": {"configuration": True},
                },
            },
            timeout_ms=timeout_ms,
        )
        if not isinstance(result, dict):
            raise RuntimeError("language-server initialize response is malformed")
        capabilities = result.get("capabilities")
        if not isinstance(capabilities, dict):
            raise RuntimeError("language-server capabilities are malformed")
        if capabilities.get("positionEncoding", "utf-16") != "utf-16":
            raise RuntimeError("language server did not negotiate UTF-16 positions")
        self._notify("initialized", {})

    def _open_document(self, relative_path: str) -> str:
        with self._document_lock:
            if relative_path in self._opened_documents:
                return self._opened_documents[relative_path]
            path = self._workspace_path / relative_path
            try:
                text = path.read_text(encoding="utf-8")
            except (OSError, UnicodeError) as error:
                raise ValueError("definition query path is not a readable UTF-8 file") from error
            self._notify(
                "textDocument/didOpen",
                {
                    "textDocument": {
                        "uri": _workspace_uri(relative_path),
                        "languageId": "go",
                        "version": 1,
                        "text": text,
                    }
                },
            )
            self._opened_documents[relative_path] = text
            return text

    def _request(self, method: str, params: object, *, timeout_ms: int) -> object:
        _require_timeout(timeout_ms)
        if self._closed:
            raise RuntimeError("language-server session is closed")
        response_queue: queue.Queue[dict[str, Any] | _ProcessFailure] = queue.Queue(maxsize=1)
        with self._pending_lock:
            request_id = self._next_request_id
            self._next_request_id += 1
            self._pending[request_id] = response_queue
        try:
            self._send({"jsonrpc": "2.0", "id": request_id, "method": method, "params": params})
            try:
                response = response_queue.get(timeout=timeout_ms / 1000)
            except queue.Empty as error:
                raise TimeoutError("language-server request timed out") from error
        finally:
            with self._pending_lock:
                self._pending.pop(request_id, None)
        if isinstance(response, _ProcessFailure):
            raise RuntimeError(response.message)
        if "error" in response:
            raise RuntimeError("language-server request failed")
        return response.get("result")

    def _notify(self, method: str, params: object) -> None:
        self._send({"jsonrpc": "2.0", "method": method, "params": params})

    def _send(self, message: dict[str, object]) -> None:
        payload = json.dumps(
            message, ensure_ascii=False, separators=(",", ":"), sort_keys=True
        ).encode("utf-8")
        if len(payload) > GOPLS_MAX_JSON_RPC_BYTES_V1:
            raise ValueError("language-server message exceeds byte limit")
        stream = self._process.stdin
        if stream is None:
            raise RuntimeError("language-server input pipe is unavailable")
        with self._write_lock:
            try:
                stream.write(f"Content-Length: {len(payload)}\r\n\r\n".encode("ascii"))
                stream.write(payload)
                stream.flush()
            except (BrokenPipeError, OSError) as error:
                raise RuntimeError("language-server process is unavailable") from error

    def _read_messages(self) -> None:
        stream = self._process.stdout
        if stream is None:
            self._fail_pending("language-server output pipe is unavailable")
            return
        try:
            while True:
                message = _read_json_rpc_message(stream)
                if message is None:
                    raise RuntimeError("language-server process ended")
                request_id = message.get("id")
                if "method" in message and request_id is not None:
                    self._answer_server_request(message)
                elif type(request_id) is int:
                    with self._pending_lock:
                        target = self._pending.get(request_id)
                    if target is not None:
                        target.put_nowait(message)
        except BaseException:
            self._fail_pending("language-server protocol failed")

    def _answer_server_request(self, message: dict[str, Any]) -> None:
        method = message.get("method")
        if method != "workspace/configuration":
            self._send(
                {
                    "jsonrpc": "2.0",
                    "id": message["id"],
                    "error": {"code": -32601, "message": "unsupported client method"},
                }
            )
            return
        params = message.get("params")
        items = params.get("items") if isinstance(params, dict) else None
        result = [None for _ in items] if isinstance(items, list) else []
        self._send({"jsonrpc": "2.0", "id": message["id"], "result": result})

    def _fail_pending(self, message: str) -> None:
        with self._pending_lock:
            pending = tuple(self._pending.values())
        for target in pending:
            with suppress(queue.Full):
                target.put_nowait(_ProcessFailure(message))

    def _start_resource_monitor(self) -> None:
        self._monitor_stop = threading.Event()

        def monitor() -> None:
            while not self._monitor_stop.is_set():
                observed = _process_tree_rss_kib(self._process.pid)
                self._peak_process_tree_rss_kib = max(self._peak_process_tree_rss_kib, observed)
                if observed > GOPLS_MAX_RSS_KIB_V1:
                    self._resource_limit_exceeded = True
                    with suppress(ProcessLookupError):
                        os.killpg(self._process.pid, signal.SIGKILL)
                    self._fail_pending("language-server resource limit exceeded")
                    return
                self._monitor_stop.wait(0.01)

        self._monitor = threading.Thread(target=monitor, daemon=True)
        self._monitor.start()

    def _stop_process(self, *, graceful: bool) -> None:
        process = self._process
        if process.poll() is None and graceful:
            try:
                self._request("shutdown", None, timeout_ms=2_000)
                self._notify("exit", {})
                process.wait(timeout=2)
            except (OSError, RuntimeError, subprocess.TimeoutExpired, TimeoutError):
                pass
        if process.poll() is None:
            try:
                os.killpg(process.pid, signal.SIGTERM)
                process.wait(timeout=2)
            except (ProcessLookupError, subprocess.TimeoutExpired):
                if process.poll() is None:
                    with suppress(ProcessLookupError):
                        os.killpg(process.pid, signal.SIGKILL)
                    process.wait(timeout=2)
        if process.stdin is not None:
            process.stdin.close()
        if process.stdout is not None:
            process.stdout.close()
        self._reader.join(timeout=2)
        self._monitor_stop.set()
        self._monitor.join(timeout=2)
        self._fail_pending("language-server process stopped")


def _start_process(command: list[str]) -> subprocess.Popen[bytes]:
    try:
        return subprocess.Popen(
            command,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            bufsize=0,
            start_new_session=True,
        )
    except OSError as error:
        raise RuntimeError("language-server sandbox could not start") from error


def _process_tree_rss_kib(root_pid: int) -> int:
    pending = [root_pid]
    seen: set[int] = set()
    total = 0
    while pending:
        pid = pending.pop()
        if pid in seen:
            continue
        seen.add(pid)
        try:
            for line in Path(f"/proc/{pid}/status").read_text(encoding="ascii").splitlines():
                if line.startswith("VmRSS:"):
                    total += int(line.split()[1])
                    break
            children = Path(f"/proc/{pid}/task/{pid}/children").read_text(encoding="ascii")
        except (FileNotFoundError, PermissionError, ProcessLookupError):
            continue
        pending.extend(int(value) for value in children.split())
    return total


def _verify_private_state_parent(path: Path) -> None:
    if path.is_symlink() or not path.is_dir():
        raise ValueError("language-server state parent must be a non-link directory")
    mode = stat.S_IMODE(path.stat(follow_symlinks=False).st_mode)
    if mode != 0o700 or path.stat(follow_symlinks=False).st_uid != os.getuid():
        raise ValueError("language-server state parent must be caller-owned with mode 0700")


def _canonical_input_path(path: Path, *, context: str) -> Path:
    if not isinstance(path, Path) or not path.is_absolute():
        raise ValueError(f"{context} path must be absolute")
    try:
        resolved = path.resolve(strict=True)
    except OSError as error:
        raise ValueError(f"{context} path is unavailable") from error
    if resolved != path:
        raise ValueError(f"{context} path must not contain symbolic links or traversal")
    return resolved


def _verify_tool(path: Path) -> None:
    mode = path.stat(follow_symlinks=False).st_mode
    if path.is_symlink() or not stat.S_ISREG(mode) or not os.access(path, os.X_OK):
        raise ValueError("gopls binary must be an executable non-link regular file")
    if _sha256_file(path) != GOPLS_DEFINITION_TOOL_BINARY_SHA256_V1:
        raise ValueError("gopls binary digest does not match qualified tool")


def _verify_toolchain(root: Path) -> None:
    if root.is_symlink() or not root.is_dir():
        raise ValueError("Go toolchain must be a non-link directory")
    try:
        version = (root / "VERSION").read_text(encoding="ascii").splitlines()[0]
    except (OSError, UnicodeError, IndexError) as error:
        raise ValueError("Go toolchain version is unavailable") from error
    if version != GOPLS_GO_TOOLCHAIN_VERSION_V1:
        raise ValueError("Go toolchain version does not match qualified toolchain")
    go_binary = root / "bin" / "go"
    if go_binary.is_symlink() or not go_binary.is_file():
        raise ValueError("Go toolchain binary is unavailable")
    if _sha256_file(go_binary) != GOPLS_GO_BINARY_SHA256_V1:
        raise ValueError("Go toolchain binary digest does not match qualified toolchain")
    if go_toolchain_tree_sha256_v1(root) != GOPLS_GO_TOOLCHAIN_TREE_SHA256_V1:
        raise ValueError("Go toolchain tree digest does not match qualified toolchain")


def _make_snapshot_private(root: Path) -> None:
    for path in root.rglob("*"):
        path.chmod(0o700 if path.is_dir() else 0o600)
    root.chmod(0o700)


def _require_sha256(value: str, *, context: str) -> None:
    if (
        type(value) is not str
        or len(value) != 64
        or any(character not in "0123456789abcdef" for character in value)
    ):
        raise ValueError(f"{context} must be lowercase SHA-256")


def _require_timeout(value: int) -> None:
    if type(value) is not int or value < 1 or value > 30_000:
        raise ValueError("language-server timeout must be within 1..30000 ms")


def _workspace_uri(relative_path: str) -> str:
    return "file:///workspace/" + quote(relative_path, safe="/")


def _read_json_rpc_message(stream: IO[bytes]) -> dict[str, Any] | None:
    headers: dict[str, str] = {}
    while True:
        line = stream.readline()
        if not line:
            return None
        if len(line) > 8_192:
            raise ValueError("language-server header exceeds byte limit")
        if line == b"\r\n":
            break
        try:
            key, value = line.decode("ascii").split(":", 1)
        except (UnicodeDecodeError, ValueError) as error:
            raise ValueError("language-server header is malformed") from error
        key = key.lower()
        if key in headers:
            raise ValueError("language-server header is repeated")
        headers[key] = value.strip()
    if set(headers) != {"content-length"}:
        raise ValueError("language-server framing headers are unsupported")
    try:
        length = int(headers["content-length"])
    except ValueError as error:
        raise ValueError("language-server content length is invalid") from error
    if length < 2 or length > GOPLS_MAX_JSON_RPC_BYTES_V1:
        raise ValueError("language-server message length is outside bounds")
    payload = stream.read(length)
    if len(payload) != length:
        raise ValueError("language-server message ended early")
    try:
        value = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError("language-server message is invalid JSON") from error
    if not isinstance(value, dict) or value.get("jsonrpc") != "2.0":
        raise ValueError("language-server message is not a JSON-RPC object")
    return value


def _definition_locations(value: object) -> tuple[LanguageServerDefinitionLocationV1, ...]:
    if value is None:
        return ()
    raw_locations = value if isinstance(value, list) else [value]
    if len(raw_locations) > GOPLS_MAX_DEFINITION_LOCATIONS_V1:
        raise ValueError("language-server returned too many definition locations")
    locations: list[LanguageServerDefinitionLocationV1] = []
    for raw in raw_locations:
        if not isinstance(raw, dict):
            raise ValueError("language-server definition location is malformed")
        uri = raw.get("targetUri", raw.get("uri"))
        span = raw.get("targetSelectionRange", raw.get("range"))
        if not isinstance(uri, str) or not isinstance(span, dict):
            raise ValueError("language-server definition location is malformed")
        parsed = urlparse(uri)
        if parsed.scheme != "file" or parsed.netloc or parsed.query or parsed.fragment:
            raise ValueError("language-server definition URI is outside workspace")
        try:
            decoded_path = unquote_to_bytes(parsed.path).decode("utf-8")
        except UnicodeDecodeError as error:
            raise ValueError("language-server definition URI is invalid UTF-8") from error
        prefix = "/workspace/"
        if not decoded_path.startswith(prefix):
            raise ValueError("language-server definition URI is outside workspace")
        relative = decoded_path[len(prefix) :]
        start = span.get("start")
        if not isinstance(start, dict):
            raise ValueError("language-server definition range is malformed")
        line = start.get("line")
        character = start.get("character")
        if type(line) is not int or line < 0 or type(character) is not int or character < 0:
            raise ValueError("language-server definition position is malformed")
        locations.append(
            LanguageServerDefinitionLocationV1(
                path=relative,
                line=line + 1,
                character=character,
            )
        )
    return tuple(locations)
