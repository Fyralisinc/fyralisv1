"""Fixed Git operations in host-owned isolated checkouts; no repository code runs."""

import ast
import fcntl
import hashlib
import json
import re
import shutil
import subprocess
from collections.abc import Mapping
from pathlib import Path
from tempfile import TemporaryFile
from typing import Any, cast

from pydantic import Field

from fyralis.connectors.operations.workbench import bounded_bytes, ordinary_path
from fyralis.foundation import Contract, PrincipalContext
from fyralis.tools import (
    ArtifactOutput,
    ArtifactRef,
    ArtifactStore,
    ToolBinding,
    ToolContext,
    ToolRef,
    ToolRejected,
    ToolResource,
    canonical_json,
)
from fyralis.tools.reconciliation import confirmed_readback

HEX = r"^[0-9a-f]{40,64}$"
REVISION = r"^(HEAD|[0-9a-f]{40,64})$"
IDENTITY = r"^[0-9a-f]{64}$"
OWNER = "fyralis-owner.json"


class RepositoryCheckout(Contract):
    resource_id: str
    revision: str = Field(default="HEAD", pattern=REVISION)
    branch: str = Field(pattern=r"^fyralis/[a-zA-Z0-9][a-zA-Z0-9._-]{0,100}$")


class RepositoryHandle(Contract):
    resource_id: str
    checkout_id: str = Field(pattern=IDENTITY)


class RepositoryApply(RepositoryHandle):
    patch: ArtifactRef
    expected_head: str = Field(pattern=HEX)
    expected_diff: str = Field(pattern=IDENTITY)


class RepositoryFile(RepositoryHandle):
    path: str = Field(min_length=1, max_length=500)


class RepositoryPacket(RepositoryHandle):
    output_id: str
    expected_revision: int | None = Field(default=None, ge=1)
    sources: tuple[ArtifactRef, ...] = Field(default=(), max_length=64)


class RepositoryState(Contract):
    resource_id: str
    checkout_id: str
    source_commit: str
    head_commit: str
    branch: str
    diff_sha256: str
    changed_files: tuple[str, ...]


class RepositoryText(Contract):
    state: RepositoryState
    path: str
    sha256: str
    text: str
    preview_complete: bool


class RepositoryChecks(Contract):
    state: RepositoryState
    syntax_valid: bool
    diff_valid: bool
    checked_files: int
    findings: tuple[str, ...]
    # Explicitly distinguishes the fixed checks from executing the repository's tests.
    checks_run: tuple[str, ...] = ("python_ast", "json_decode", "git_diff_check")


class RepositoryArtifacts(ArtifactOutput):
    state: RepositoryState


def _git(
    root: Path,
    args: list[str],
    *,
    limit: int = 2 * 1024 * 1024,
    input_bytes: bytes | None = None,
    reject: bool = True,
) -> tuple[int, bytes]:
    # No inherited Git configuration, credentials, hooks, filters or network protocols.
    env = {
        "PATH": "/usr/bin:/bin",
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": "/dev/null",
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_ALLOW_PROTOCOL": "file",
        "GIT_ATTR_NOSYSTEM": "1",
        "GIT_AUTHOR_NAME": "Fyralis local",
        "GIT_AUTHOR_EMAIL": "local@invalid",
        "GIT_COMMITTER_NAME": "Fyralis local",
        "GIT_COMMITTER_EMAIL": "local@invalid",
    }
    prefix = [
        "/usr/bin/git",
        "--no-pager",
        "-c",
        "core.hooksPath=/dev/null",
        "-c",
        "core.fsmonitor=false",
        "-c",
        "maintenance.auto=false",
        "-c",
        "gc.auto=0",
        "-c",
        "log.showSignature=false",
        "-C",
        str(root),
    ]
    with TemporaryFile() as output:
        result = subprocess.run(
            [*prefix, *args],
            env=env,
            input=input_bytes,
            stdout=output,
            stderr=subprocess.DEVNULL,
            timeout=15,
            check=False,
        )
        size = output.tell()
        if size > limit:
            raise ToolRejected("repository_too_large", "Use a smaller installed repository/patch.")
        output.seek(0)
        raw = output.read(limit + 1)
    if result.returncode and reject:
        raise ToolRejected("repository_command_failed", "Correct the revision or patch and retry.")
    return result.returncode, raw


def _marker(path: Path, p: PrincipalContext, resource: str, identifier: str) -> dict[str, Any]:
    if path.is_symlink() or not path.is_dir() or (path / ".git").is_symlink():
        raise PermissionError("Owned repository checkout is unavailable")
    marker = path / ".git" / OWNER
    if marker.is_symlink() or not marker.is_file():
        raise PermissionError("Owned repository identity is unavailable")
    data: dict[str, Any] = json.loads(marker.read_bytes())
    if (
        data.get("tenant_id"),
        data.get("principal_id"),
        data.get("resource_id"),
        data.get("checkout_id"),
    ) != (str(p.tenant_id), str(p.principal_id), resource, identifier):
        raise PermissionError("Owned repository identity changed")
    return data


def repository_bindings(
    connection_id: str, store: ArtifactStore, repositories: Mapping[str, Path], checkout_root: Path
) -> tuple[ToolBinding, ...]:
    installed = {k: p.resolve(strict=True) for k, p in repositories.items()}
    owned_root = checkout_root.resolve()
    if any(
        owned_root.is_relative_to(p) or p.is_relative_to(owned_root) for p in installed.values()
    ):
        raise ValueError("Owned checkout root must be separate from installed repositories")

    def location(ctx: ToolContext, args: RepositoryHandle) -> tuple[Path, dict[str, Any]]:
        store.label(ctx.principal, args.resource_id)
        if (
            args.resource_id not in installed
            or owned_root.is_symlink()
            or owned_root.resolve() != owned_root
            or installed[args.resource_id].is_symlink()
            or installed[args.resource_id].resolve() != installed[args.resource_id]
        ):
            raise PermissionError("Installed repository is unavailable")
        path = owned_root / args.checkout_id
        return path, _marker(path, ctx.principal, args.resource_id, args.checkout_id)

    def state(ctx: ToolContext, args: RepositoryHandle) -> RepositoryState:
        path, marker = location(ctx, args)
        _, head = _git(path, ["rev-parse", "--verify", "HEAD^{commit}"])
        _, branch = _git(path, ["symbolic-ref", "--short", "HEAD"])
        _, diff = _git(
            path, ["diff", "--no-ext-diff", "--no-textconv", "HEAD", "--"], limit=16 * 1024 * 1024
        )
        _, names = _git(path, ["diff", "--name-only", "HEAD", "--"])
        return RepositoryState(
            resource_id=args.resource_id,
            checkout_id=args.checkout_id,
            source_commit=marker["source_commit"],
            head_commit=head.decode().strip(),
            branch=branch.decode().strip(),
            diff_sha256=hashlib.sha256(diff).hexdigest(),
            changed_files=tuple(names.decode().splitlines()),
        )

    def checkout_id(ctx: ToolContext) -> str:
        return hashlib.sha256(
            canonical_json(
                [str(ctx.principal.tenant_id), str(ctx.principal.principal_id), ctx.command_id]
            ).encode()
        ).hexdigest()

    def checkout(ctx: ToolContext, value: Contract) -> RepositoryState:
        args = cast(RepositoryCheckout, value)
        store.label(ctx.principal, args.resource_id)
        if args.resource_id not in installed:
            raise ToolRejected("repository_missing", "Choose an installed local repository.")
        source = installed[args.resource_id]
        if (
            source.is_symlink()
            or source.resolve() != source
            or owned_root.is_symlink()
            or owned_root.resolve() != owned_root
        ):
            raise PermissionError("Installed repository root changed")
        _, oid = _git(source, ["rev-parse", "--verify", args.revision + "^{commit}"])
        commit = oid.decode().strip()
        # Reject links/submodules and bound the complete immutable tree before materializing it.
        _, tree = _git(source, ["ls-tree", "-rlz", commit], limit=2 * 1024 * 1024)
        records = [r for r in tree.split(b"\0") if r]
        if len(records) > 2000:
            raise ToolRejected("repository_too_large", "Use a repository of at most2000 files.")
        total = 0
        for record in records:
            meta, name = record.split(b"\t", 1)
            mode, kind, _oid, size = meta.split()
            if mode not in {b"100644", b"100755"} or kind != b"blob":
                raise ToolRejected("repository_unsupported", "Links/submodules are unsupported.")
            total += int(size)
            if int(size) > 16 * 1024 * 1024 or total > 64 * 1024 * 1024:
                raise ToolRejected("repository_too_large", "Repository tree exceeds bounded size.")
            ordinary_path(source, name.decode())
        identifier = checkout_id(ctx)
        handle = RepositoryHandle(resource_id=args.resource_id, checkout_id=identifier)
        path = owned_root / identifier
        ctx.check_dispatch()
        owned_root.mkdir(parents=True, exist_ok=True)
        if path.exists():
            marker = _marker(path, ctx.principal, args.resource_id, identifier)
            if (
                marker.get("source_commit") != commit
                or marker.get("source_revision", args.revision) != args.revision
                or marker.get("branch") != args.branch
            ):
                raise ToolRejected("command_conflict", "Use a fresh command for another checkout.")
            if not marker.get("ready"):
                raise PermissionError("Incomplete checkout requires explicit host cleanup")
        else:
            path.mkdir()
            _git(path, ["init", "--quiet"])
            marker = {
                "tenant_id": str(ctx.principal.tenant_id),
                "principal_id": str(ctx.principal.principal_id),
                "resource_id": args.resource_id,
                "checkout_id": identifier,
                "source_commit": commit,
                "source_revision": args.revision,
                "branch": args.branch,
                "ready": False,
            }
            (path / ".git" / OWNER).write_text(canonical_json(marker))
            _git(
                path,
                [
                    "fetch",
                    "--quiet",
                    "--no-tags",
                    "--depth=1",
                    "--upload-pack=/usr/bin/git-upload-pack",
                    "--",
                    str(source),
                    commit,
                ],
            )
            _git(path, ["checkout", "--quiet", "-b", args.branch, "FETCH_HEAD"])
            marker["ready"] = True
            (path / ".git" / OWNER).write_text(canonical_json(marker))
        receipt = state(ctx, handle)
        ctx.acknowledge(receipt.model_dump_json())
        return receipt

    def status(ctx: ToolContext, value: Contract) -> RepositoryState:
        return state(ctx, cast(RepositoryHandle, value))

    def read(ctx: ToolContext, value: Contract) -> RepositoryText:
        args = cast(RepositoryFile, value)
        path, _ = location(ctx, args)
        raw = bounded_bytes(ordinary_path(path, args.path))
        text = raw.decode("utf-8")
        return RepositoryText(
            state=state(ctx, args),
            path=args.path,
            sha256=hashlib.sha256(raw).hexdigest(),
            text=text[:8000],
            preview_complete=len(text) <= 8000,
        )

    def apply(ctx: ToolContext, value: Contract) -> RepositoryState:
        args = cast(RepositoryApply, value)
        path, _ = location(ctx, args)
        if not store.is_current(ctx.principal, args.patch):
            raise ToolRejected("artifact_stale", "Read the current patch artifact before applying.")
        raw = store.read(ctx.principal, args.patch)
        if len(raw) > 1024 * 1024:
            raise ToolRejected("patch_too_large", "Use a text patch of at most1MiB.")
        text = raw.decode("utf-8")
        for line in text.splitlines():
            if line.startswith("diff --git "):
                names = line.removeprefix("diff --git ").split(" ")
                if len(names) != 2 or any(
                    not re.fullmatch(r"[ab]/[A-Za-z0-9_./-]+", n) for n in names
                ):
                    raise ToolRejected("patch_path", "Use plain relative patch paths.")
                for name in names:
                    ordinary_path(path, name[2:])
            if line.startswith(("rename ", "copy ", "GIT binary patch", "Binary files")):
                raise ToolRejected(
                    "patch_unsupported", "Use an ordinary text patch without renames."
                )
            if line.startswith(
                ("old mode ", "new mode ", "new file mode ", "deleted file mode ")
            ) and not line.endswith("100644"):
                raise ToolRejected("patch_unsupported", "Use ordinary non-executable text files.")
            if line.startswith(("+++ ", "--- ")):
                relative = line[4:]
                if relative == "/dev/null":
                    continue
                if not re.fullmatch(r"[ab]/[A-Za-z0-9_./-]+", relative):
                    raise ToolRejected("patch_path", "Use plain relative file paths in the patch.")
                ordinary_path(path, relative[2:])
        with (path / ".git" / "fyralis.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            before = state(ctx, args)
            if (before.head_commit, before.diff_sha256) != (args.expected_head, args.expected_diff):
                raise ToolRejected(
                    "revision_conflict", "Read checkout status and correct head/diff."
                )
            code, _ = _git(
                path, ["apply", "--check", "--whitespace=error", "-"], input_bytes=raw, reject=False
            )
            if code:
                raise ToolRejected(
                    "patch_invalid", "Correct patch context/whitespace against checkout."
                )
            ctx.check_dispatch()
            _git(path, ["apply", "--whitespace=error", "-"], input_bytes=raw)
            # Include newly added files in the native diff; no repository hooks are invoked.
            _git(path, ["add", "--intent-to-add", "--all", "--", "."])
            receipt = state(ctx, args)
            commands = path / ".git" / "fyralis-commands"
            commands.mkdir(exist_ok=True)
            command = hashlib.sha256(ctx.command_id.encode()).hexdigest()
            (commands / command).write_text(receipt.model_dump_json())
            ctx.acknowledge(receipt.model_dump_json())
            return receipt

    def check(ctx: ToolContext, value: Contract) -> RepositoryChecks:
        args = cast(RepositoryHandle, value)
        path, _ = location(ctx, args)
        _, files = _git(path, ["ls-files", "-z"])
        findings: list[str] = []
        count = 0
        for name in files.decode().split("\0"):
            if not name or Path(name).suffix not in {".py", ".json"}:
                continue
            file = ordinary_path(path, name)
            if not file.exists():
                continue
            count += 1
            try:
                text = bounded_bytes(file).decode()
                if name.endswith(".py"):
                    ast.parse(text, filename=name)
                else:
                    json.loads(
                        text,
                        parse_constant=lambda _: (_ for _ in ()).throw(
                            ValueError("nonfinite JSON")
                        ),
                    )
            except (SyntaxError, ValueError, RecursionError) as error:
                findings.append(f"{name}: {str(error)[:200]}")
        code, _ = _git(path, ["diff", "--check", "HEAD", "--"], reject=False)
        return RepositoryChecks(
            state=state(ctx, args),
            syntax_valid=not findings,
            diff_valid=code == 0,
            checked_files=count,
            findings=tuple(findings[:100]),
        )

    def packet(ctx: ToolContext, value: Contract) -> RepositoryArtifacts:
        args = cast(RepositoryPacket, value)
        checks = check(ctx, args)
        path, _ = location(ctx, args)
        _, diff = _git(
            path, ["diff", "--no-ext-diff", "--no-textconv", "HEAD", "--"], limit=16 * 1024 * 1024
        )
        data = canonical_json(
            {
                "state": checks.state.model_dump(mode="json"),
                "checks": checks.model_dump(mode="json"),
                "diff": diff.decode(),
                "source_refs": [r.model_dump(mode="json") for r in args.sources],
            }
        )
        ctx.check_dispatch()
        ref = store.put(
            ctx.principal,
            ctx.command_id,
            args.resource_id,
            args.output_id,
            data.encode(),
            "application/json",
            expected_revision=args.expected_revision,
            sources=args.sources,
        )
        ctx.acknowledge(ref.model_dump_json())
        return RepositoryArtifacts(
            state=checks.state,
            artifacts=(ref,),
            summary_json=canonical_json(
                {"syntax_valid": checks.syntax_valid, "diff_valid": checks.diff_valid}
            ),
        )

    def refs(value: Contract) -> tuple[ArtifactRef, ...]:
        return (
            (value.patch,)
            if isinstance(value, RepositoryApply)
            else value.sources
            if isinstance(value, RepositoryPacket)
            else ()
        )

    def resolve(ctx: ToolContext, value: Contract) -> tuple[ToolResource, ...]:
        resource = cast(RepositoryHandle | RepositoryCheckout, value).resource_id
        result = [
            ToolResource(
                connection_id=connection_id,
                resource_id=resource,
                role="target"
                if isinstance(value, (RepositoryCheckout, RepositoryApply, RepositoryPacket))
                else "input",
                label=store.label(ctx.principal, resource),
            )
        ]
        result.extend(
            ToolResource(
                connection_id=connection_id,
                resource_id=r.resource_id,
                role="input",
                label=store.manifest(ctx.principal, r).access,
                revision=r.sha256,
            )
            for r in refs(value)
        )
        return tuple(result)

    def saved(ctx: ToolContext, value: Contract) -> Contract | None:
        if isinstance(value, RepositoryPacket):
            ref = store.receipt(ctx.principal, value.resource_id, ctx.command_id)
            if ref is None:
                return None
            raw = json.loads(store.read(ctx.principal, ref))
            return RepositoryArtifacts(
                state=RepositoryState.model_validate(raw["state"]), artifacts=(ref,)
            )
        if ctx.acknowledgment_json:
            return RepositoryState.model_validate_json(ctx.acknowledgment_json)
        if isinstance(value, RepositoryCheckout):
            handle = RepositoryHandle(resource_id=value.resource_id, checkout_id=checkout_id(ctx))
            if not (owned_root / handle.checkout_id).exists():
                return None
            path, marker = location(ctx, handle)
            _, commit = _git(
                installed[value.resource_id],
                ["rev-parse", "--verify", value.revision + "^{commit}"],
            )
            expected = commit.decode().strip()
            actual = state(ctx, handle)
            _, dirty = _git(
                path, ["status", "--porcelain=v1", "--untracked-files=all", "--ignored"]
            )
            if (
                marker.get("ready") is not True
                or marker.get("source_commit") != expected
                or marker.get("source_revision", value.revision) != value.revision
                or marker.get("branch") != value.branch
                or actual.head_commit != expected
                or actual.branch != value.branch
                or actual.diff_sha256 != hashlib.sha256(b"").hexdigest()
                or dirty
            ):
                return None
            return actual
        if isinstance(value, RepositoryApply):
            path, _ = location(ctx, value)
            command = (
                path
                / ".git"
                / "fyralis-commands"
                / hashlib.sha256(ctx.command_id.encode()).hexdigest()
            )
            return (
                RepositoryState.model_validate_json(command.read_bytes())
                if command.is_file()
                else None
            )
        return None

    def authorize(ctx: ToolContext, value: Contract, output: Contract) -> bool:
        resource = cast(RepositoryHandle | RepositoryCheckout, value).resource_id
        store.label(ctx.principal, resource)
        for ref in refs(value):
            store.read(ctx.principal, ref)
        if isinstance(output, RepositoryArtifacts):
            for ref in output.artifacts:
                store.read(ctx.principal, ref)
        return True

    def current(ctx: ToolContext, value: Contract, output: Contract) -> bool:
        original = (
            output
            if isinstance(output, RepositoryState)
            else cast(RepositoryText | RepositoryChecks | RepositoryArtifacts, output).state
        )
        handle = RepositoryHandle(
            resource_id=original.resource_id, checkout_id=original.checkout_id
        )
        now = state(ctx, handle)
        _, marker = location(ctx, handle)
        # Old checkout markers predate the selector and keep their HEAD freshness rule.
        revision = marker.get("source_revision", "HEAD")
        if (
            not isinstance(revision, str)
            or re.fullmatch(REVISION, revision) is None
            or now.source_commit != original.source_commit
        ):
            return False
        _, source_commit = _git(
            installed[handle.resource_id], ["rev-parse", "--verify", revision + "^{commit}"]
        )
        return (now.head_commit, now.diff_sha256, source_commit.decode().strip()) == (
            original.head_commit,
            original.diff_sha256,
            original.source_commit,
        ) and all(store.is_current(ctx.principal, r) for r in refs(value))

    return (
        ToolBinding(
            ToolRef(tool_id="repository.checkout", version=1),
            "Create an isolated owned checkout",
            "write",
            connection_id,
            RepositoryCheckout,
            RepositoryState,
            resolve,
            checkout,
            confirmed_readback(saved),
            authorize,
            current,
        ),
        ToolBinding(
            ToolRef(tool_id="repository.status", version=1),
            "Read isolated checkout state",
            "read",
            connection_id,
            RepositoryHandle,
            RepositoryState,
            resolve,
            status,
            None,
            authorize,
            current,
        ),
        ToolBinding(
            ToolRef(tool_id="repository.read", version=1),
            "Read bounded checkout text",
            "read",
            connection_id,
            RepositoryFile,
            RepositoryText,
            resolve,
            read,
            None,
            authorize,
            current,
        ),
        ToolBinding(
            ToolRef(tool_id="repository.apply", version=1),
            "Apply a checked text patch with exact head/diff",
            "write",
            connection_id,
            RepositoryApply,
            RepositoryState,
            resolve,
            apply,
            confirmed_readback(saved),
            authorize,
            current,
        ),
        ToolBinding(
            ToolRef(tool_id="repository.check", version=1),
            "Run fixed syntax and diff checks",
            "read",
            connection_id,
            RepositoryHandle,
            RepositoryChecks,
            resolve,
            check,
            None,
            authorize,
            current,
        ),
        ToolBinding(
            ToolRef(tool_id="repository.packet", version=1),
            "Write an exact change/check packet",
            "write",
            connection_id,
            RepositoryPacket,
            RepositoryArtifacts,
            resolve,
            packet,
            confirmed_readback(saved),
            authorize,
            current,
        ),
    )


def retire_repository_checkout(
    checkout_root: Path, receipt: RepositoryState, principal: PrincipalContext
) -> None:
    """Host-only cleanup after the owner establishes there is no active consumer."""
    path = checkout_root.resolve() / receipt.checkout_id
    _marker(path, principal, receipt.resource_id, receipt.checkout_id)
    shutil.rmtree(path)
