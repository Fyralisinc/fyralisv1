"""Host-installed text artifacts and repository reads; no arbitrary shell endpoint."""

import fcntl
import hashlib
import json
import os
import subprocess
from collections.abc import Mapping
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Annotated, cast

from pydantic import Field

from fyralis.connectors.operations.workbench import FILE_REVISION_SCHEMA
from fyralis.foundation import AccessLabel, Contract
from fyralis.tools import (
    ToolBinding,
    ToolContext,
    ToolRef,
    ToolRejected,
    ToolResource,
    canonical_json,
)
from fyralis.tools.reconciliation import confirmed_readback


class FileInput(Contract):
    resource_id: str
    path: Annotated[str, Field(min_length=1, max_length=500)]


class FileWrite(FileInput):
    text: Annotated[str, Field(max_length=400_000)]
    expected_sha256: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")] | None = Field(
        default=None,
        description="Current digest of this exact destination file, or null if it is absent.",
        json_schema_extra=FILE_REVISION_SCHEMA,
    )


class FileRecord(Contract):
    resource_id: str
    path: str
    sha256: str = Field(json_schema_extra=FILE_REVISION_SCHEMA)
    text: str


class RepositoryInput(Contract):
    resource_id: str
    revision: Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._/~-]{0,199}$")] = "HEAD"


class RepositoryRecord(Contract):
    resource_id: str
    revision: str
    content: str
    complete: bool


def workspace_bindings(
    connection_id: str, workspaces: Mapping[str, tuple[Path, AccessLabel]]
) -> tuple[ToolBinding, ...]:
    installed = {k: (p.resolve(strict=True), label) for k, (p, label) in workspaces.items()}

    def location(resource: str, relative: str) -> Path:
        if resource not in installed:
            raise ToolRejected("workspace_missing", "Choose an installed workspace.")
        base = installed[resource][0]
        path = Path(relative)
        if path.is_absolute() or any(
            part in {"..", ".git", ".fyralis-artifacts.lock", ".fyralis-managed"}
            for part in path.parts
        ):
            raise ToolRejected("path_denied", "Use a relative artifact path inside the workspace.")
        target = base / path
        # Reject symlinks, including intermediate components and the destination itself.
        current = base
        for part in path.parts:
            current = current / part
            if current.is_symlink():
                raise ToolRejected("path_denied", "Symlinks are not artifact destinations.")
        if not target.resolve().is_relative_to(base):
            raise ToolRejected("path_denied", "The artifact must stay in its workspace.")
        return target

    def resolve(
        context: ToolContext, value: Contract, *, write: bool = False
    ) -> tuple[ToolResource, ...]:
        resource_id = cast(FileInput | RepositoryInput, value).resource_id
        if resource_id not in installed:
            raise ToolRejected("workspace_missing", "Choose an installed workspace.")
        root = installed[resource_id][0]
        if not root.is_dir() or root.is_symlink() or root.resolve() != root:
            raise PermissionError("Installed workspace root changed")
        return (
            ToolResource(
                connection_id=connection_id,
                resource_id=resource_id,
                role="destination" if write else "input",
                label=installed[resource_id][1],
            ),
        )

    def read(context: ToolContext, value: Contract) -> FileRecord:
        args = cast(FileInput, value)
        path = location(args.resource_id, args.path)
        try:
            with path.open("rb") as stream:
                raw = stream.read(400_001)
        except FileNotFoundError:
            raise ToolRejected(
                "file_missing", "Choose an existing artifact path.", fields=("path",)
            ) from None
        if len(raw) > 400_000:
            raise ToolRejected("file_too_large", "Read a smaller text artifact.")
        return FileRecord(
            resource_id=args.resource_id,
            path=args.path,
            sha256=hashlib.sha256(raw).hexdigest(),
            text=raw.decode("utf-8"),
        )

    def reconcile(context: ToolContext, value: Contract) -> FileRecord | None:
        if context.acknowledgment_json is None:
            return None
        args = cast(FileWrite, value)
        saved = json.loads(context.acknowledgment_json)
        record = read(context, args)
        if record.sha256 != saved["sha256"] or record.text != args.text:
            return None
        return record

    def write(context: ToolContext, value: Contract) -> FileRecord:
        args = cast(FileWrite, value)
        path = location(args.resource_id, args.path)
        root = installed[args.resource_id][0]
        with (root / ".fyralis-artifacts.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            current = read(context, args).sha256 if path.exists() else None
            if current != args.expected_sha256:
                raise ToolRejected(
                    "revision_conflict",
                    "Read the current artifact and correct its revision.",
                    fields=("expected_sha256",),
                )
            context.check_dispatch()
            path.parent.mkdir(parents=True, exist_ok=True)
            raw = args.text.encode("utf-8")
            if len(raw) > 400_000:
                raise ToolRejected("file_too_large", "Use a smaller text artifact.")
            with NamedTemporaryFile(dir=path.parent, delete=False) as temporary:
                name = Path(temporary.name)
                try:
                    temporary.write(raw)
                    temporary.flush()
                    os.fsync(temporary.fileno())
                    name.replace(path)
                finally:
                    name.unlink(missing_ok=True)
            context.acknowledge(canonical_json({"sha256": hashlib.sha256(raw).hexdigest()}))
            return read(context, args)

    def git(context: ToolContext, value: Contract, *, diff: bool = False) -> RepositoryRecord:
        args = cast(RepositoryInput, value)
        root = installed[args.resource_id][0]
        env = {
            "PATH": "/usr/bin:/bin",
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": "/dev/null",
            "GIT_TERMINAL_PROMPT": "0",
            "GIT_OPTIONAL_LOCKS": "0",
        }
        prefix = [
            "/usr/bin/git",
            "--no-pager",
            "-c",
            "core.fsmonitor=false",
            "-c",
            "core.hooksPath=/dev/null",
            "-c",
            "log.showSignature=false",
            "-C",
            str(root),
        ]
        revision = subprocess.run(
            [*prefix, "rev-parse", "--verify", args.revision + "^{commit}"],
            env=env,
            capture_output=True,
            timeout=10,
            check=False,
        )
        if revision.returncode:
            raise ToolRejected("revision_missing", "Choose an existing commit revision.")
        oid = revision.stdout.decode().strip()
        # Fixed read commands, no hooks, filters, external diff or network.
        command = (
            ["diff", "--no-ext-diff", "--no-textconv", oid, "--"]
            if diff
            else ["show", "--no-ext-diff", "--no-textconv", "--format=fuller", "--stat", oid, "--"]
        )
        with NamedTemporaryFile() as output:
            result = subprocess.run(
                [*prefix, *command],
                env=env,
                stdout=output,
                stderr=subprocess.DEVNULL,
                timeout=15,
                check=False,
            )
            output.seek(0)
            raw = output.read(400_001)
        if result.returncode:
            raise ToolRejected("repository_read_failed", "Inspect this installed repository.")
        return RepositoryRecord(
            resource_id=args.resource_id,
            revision=oid,
            content=raw[:400_000].decode("utf-8", errors="replace"),
            complete=len(raw) <= 400_000,
        )

    return (
        ToolBinding(
            ToolRef(tool_id="artifact.read", version=1),
            "Read an installed text artifact",
            "read",
            connection_id,
            FileInput,
            FileRecord,
            resolve,
            read,
        ),
        ToolBinding(
            ToolRef(tool_id="artifact.write", version=1),
            "Write with an exact revision check",
            "write",
            connection_id,
            FileWrite,
            FileRecord,
            lambda c, a: resolve(c, a, write=True),
            write,
            confirmed_readback(reconcile),
        ),
        ToolBinding(
            ToolRef(tool_id="repository.inspect", version=1),
            "Inspect a repository commit",
            "read",
            connection_id,
            RepositoryInput,
            RepositoryRecord,
            resolve,
            git,
        ),
        ToolBinding(
            ToolRef(tool_id="repository.diff", version=1),
            "Read the current working diff",
            "read",
            connection_id,
            RepositoryInput,
            RepositoryRecord,
            resolve,
            lambda c, a: git(c, a, diff=True),
        ),
    )
