"""Bounded ordinary files and immutable artifacts through the existing dispatcher."""

import fcntl
import hashlib
import os
from collections.abc import Mapping
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any, Literal, cast

from pydantic import Field

from fyralis.foundation import HANDOFF_ROLE, Contract, PrincipalContext
from fyralis.tools import (
    ArtifactIndex,
    ArtifactOutput,
    ArtifactPreview,
    ArtifactRef,
    ArtifactStore,
    ToolBinding,
    ToolContext,
    ToolRef,
    ToolRejected,
    ToolResource,
    confirmed_readback,
)

MAX_BYTES = 16 * 1024 * 1024
PROTECTED = {".git", ".fyralis-managed", ".fyralis-artifacts.lock"}
FILE_REVISION_SCHEMA: dict[str, Any] = {HANDOFF_ROLE: "workspace-file-revision"}


class ArtifactList(Contract):
    resource_id: str
    query: str = Field(default="", max_length=200)
    offset: int = Field(default=0, ge=0, le=2000)
    limit: int = Field(default=50, ge=1, le=100)


class ArtifactIndexRequest(ArtifactList):
    query: str = Field(default="", max_length=200, description="Exact managed artifact ID.")


class FileEntry(Contract):
    path: str
    byte_count: int


class FileListing(Contract):
    resource_id: str
    entries: tuple[FileEntry, ...]
    next_offset: int | None
    complete: bool


class ArtifactImport(Contract):
    resource_id: str
    path: str = Field(min_length=1, max_length=500)
    artifact_id: str = Field(min_length=1, max_length=200)
    media_type: str = Field(pattern=r"^[a-zA-Z0-9!#$&^_.+-]+/[a-zA-Z0-9!#$&^_.+-]+$")
    expected_revision: int | None = Field(default=None, ge=1)


class ArtifactText(Contract):
    resource_id: str
    artifact_id: str = Field(min_length=1, max_length=200)
    text: str = Field(max_length=400000)
    media_type: Literal["text/plain", "text/markdown", "application/json", "text/csv"] = (
        "text/plain"
    )
    expected_revision: int | None = Field(default=None, ge=1)
    sources: tuple[ArtifactRef, ...] = Field(default=(), max_length=64)


class ArtifactView(Contract):
    source: ArtifactRef
    offset: int = Field(default=0, ge=0)
    limit: int = Field(default=8000, ge=1, le=8000)


class ArtifactHead(Contract):
    resource_id: str
    artifact_id: str
    revision: int | None = Field(default=None, ge=1)


class ArtifactDestination(Contract):
    resource_id: str
    path: str = Field(min_length=1, max_length=500)


class DestinationState(ArtifactDestination):
    sha256: str | None = Field(
        description="Current digest of this exact workspace file. Null means it does not exist.",
        json_schema_extra=FILE_REVISION_SCHEMA,
    )


class ArtifactExport(ArtifactDestination):
    source: ArtifactRef
    expected_sha256: str | None = Field(
        default=None,
        pattern=r"^[0-9a-f]{64}$",
        description=(
            "Use the current destination digest from artifact.destination for this exact "
            "workspace and path. Use null to create a missing destination."
        ),
        json_schema_extra=FILE_REVISION_SCHEMA,
    )


class ExportReceipt(ArtifactDestination):
    source: ArtifactRef
    sha256: str = Field(json_schema_extra=FILE_REVISION_SCHEMA)


def ordinary_path(root: Path, relative: str) -> Path:
    path = Path(relative)
    if path.is_absolute() or not path.parts or any(p in PROTECTED | {".."} for p in path.parts):
        raise ToolRejected(
            "path_denied", "Use an ordinary relative path in the installed workspace."
        )
    target = root
    for part in path.parts:
        target /= part
        if target.is_symlink():
            raise ToolRejected("path_denied", "Symlinks are not ordinary file destinations.")
    if not target.resolve().is_relative_to(root) or (target.exists() and not target.is_file()):
        raise ToolRejected("path_denied", "Choose a regular file inside the installed workspace.")
    return target


def bounded_bytes(path: Path) -> bytes:
    try:
        with path.open("rb") as stream:
            raw = stream.read(MAX_BYTES + 1)
    except FileNotFoundError:
        raise ToolRejected("file_missing", "Select an existing ordinary file.") from None
    if len(raw) > MAX_BYTES:
        raise ToolRejected("artifact_too_large", "Use an artifact of at most16MiB.")
    return raw


def artifact_bindings(
    connection_id: str, store: ArtifactStore, workspaces: Mapping[str, Path]
) -> tuple[ToolBinding, ...]:
    installed = {key: path.resolve(strict=True) for key, path in workspaces.items()}

    def root(p: PrincipalContext, resource: str) -> Path:
        store.label(p, resource)
        if resource not in installed:
            raise ToolRejected("workspace_missing", "Choose an installed local workspace.")
        return installed[resource]

    def sources(value: Contract) -> tuple[ArtifactRef, ...]:
        if isinstance(value, (ArtifactView, ArtifactExport)):
            return (value.source,)
        return value.sources if isinstance(value, ArtifactText) else ()

    def resolve(ctx: ToolContext, value: Contract) -> tuple[ToolResource, ...]:
        result = [
            ToolResource(
                connection_id=connection_id,
                resource_id=r.resource_id,
                role="input",
                label=store.manifest(ctx.principal, r).access,
                revision=r.sha256,
            )
            for r in sources(value)
        ]
        if not isinstance(value, ArtifactView):
            resource = cast(
                ArtifactList | ArtifactImport | ArtifactText | ArtifactDestination | ArtifactHead,
                value,
            ).resource_id
            root(ctx.principal, resource)
            result.append(
                ToolResource(
                    connection_id=connection_id,
                    resource_id=resource,
                    role="input"
                    if isinstance(value, (ArtifactList, ArtifactHead))
                    or type(value) is ArtifactDestination
                    else "destination",
                    label=store.label(ctx.principal, resource),
                )
            )
        return tuple(result)

    def listing(ctx: ToolContext, value: Contract) -> FileListing:
        args = cast(ArtifactList, value)
        base = root(ctx.principal, args.resource_id)
        entries: list[FileEntry] = []
        scanned = 0
        complete = True
        for directory, folders, files in os.walk(base, followlinks=False):
            folders[:] = sorted(
                f for f in folders if f not in PROTECTED and not (Path(directory) / f).is_symlink()
            )
            for name in sorted(files):
                scanned += 1
                if scanned > 2000:
                    complete = False
                    break
                path = Path(directory) / name
                relative = path.relative_to(base).as_posix()
                if (
                    name not in PROTECTED
                    and not path.is_symlink()
                    and args.query.casefold() in relative.casefold()
                ):
                    entries.append(FileEntry(path=relative, byte_count=path.stat().st_size))
            if not complete:
                break
        end = args.offset + args.limit
        return FileListing(
            resource_id=args.resource_id,
            entries=tuple(entries[args.offset : end]),
            next_offset=end if end < len(entries) else None,
            complete=complete and end >= len(entries),
        )

    def head(ctx: ToolContext, value: Contract) -> ArtifactOutput:
        args = cast(ArtifactHead, value)
        return ArtifactOutput(
            artifacts=(
                store.reference(ctx.principal, args.resource_id, args.artifact_id, args.revision),
            )
        )

    def index(ctx: ToolContext, value: Contract) -> ArtifactIndex:
        args = cast(ArtifactList, value)
        return store.index(
            ctx.principal, args.resource_id, args.offset, args.limit, query=args.query
        )

    def import_file(ctx: ToolContext, value: Contract) -> ArtifactOutput:
        args = cast(ArtifactImport, value)
        path = ordinary_path(root(ctx.principal, args.resource_id), args.path)
        raw = bounded_bytes(path)
        ctx.check_dispatch()
        ref = store.put(
            ctx.principal,
            ctx.command_id,
            args.resource_id,
            args.artifact_id,
            raw,
            args.media_type,
            expected_revision=args.expected_revision,
            imported_path=args.path,
        )
        ctx.acknowledge(ref.model_dump_json())
        return ArtifactOutput(artifacts=(ref,))

    def write(ctx: ToolContext, value: Contract) -> ArtifactOutput:
        args = cast(ArtifactText, value)
        ctx.check_dispatch()
        ref = store.put(
            ctx.principal,
            ctx.command_id,
            args.resource_id,
            args.artifact_id,
            args.text.encode(),
            args.media_type,
            expected_revision=args.expected_revision,
            sources=args.sources,
        )
        ctx.acknowledge(ref.model_dump_json())
        return ArtifactOutput(artifacts=(ref,))

    def preview(ctx: ToolContext, value: Contract) -> ArtifactPreview:
        args = cast(ArtifactView, value)
        return store.preview(ctx.principal, args.source, args.offset, args.limit)

    def destination(ctx: ToolContext, value: Contract) -> DestinationState:
        args = cast(ArtifactDestination, value)
        path = ordinary_path(root(ctx.principal, args.resource_id), args.path)
        return DestinationState(
            resource_id=args.resource_id,
            path=args.path,
            sha256=hashlib.sha256(bounded_bytes(path)).hexdigest() if path.exists() else None,
        )

    def export(ctx: ToolContext, value: Contract) -> ExportReceipt:
        args = cast(ArtifactExport, value)
        # Reuse source-label disclosure checks by validating the destination label explicitly.
        label = store.manifest(ctx.principal, args.source).access
        if (
            not label.required_compartments
            <= store.label(ctx.principal, args.resource_id).required_compartments
        ):
            raise PermissionError("Destination cannot disclose the artifact source")
        base = root(ctx.principal, args.resource_id)
        path = ordinary_path(base, args.path)
        lock_path = base / ".fyralis-artifacts.lock"
        if lock_path.is_symlink():
            raise PermissionError("Workspace lock custody changed")
        with lock_path.open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            existing = hashlib.sha256(bounded_bytes(path)).hexdigest() if path.exists() else None
            if existing != args.expected_sha256:
                raise ToolRejected(
                    "revision_conflict",
                    "Read this destination with artifact.destination and use its current digest "
                    "for expected_sha256. Use null for an absent file.",
                    fields=("expected_sha256",),
                )
            raw = store.read(ctx.principal, args.source)
            ctx.check_dispatch()
            path.parent.mkdir(parents=True, exist_ok=True)
            with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
                temporary = Path(stream.name)
                try:
                    stream.write(raw)
                    stream.flush()
                    os.fsync(stream.fileno())
                    temporary.replace(path)
                finally:
                    temporary.unlink(missing_ok=True)
            receipt = ExportReceipt(
                source=args.source,
                resource_id=args.resource_id,
                path=args.path,
                sha256=hashlib.sha256(raw).hexdigest(),
            )
            if bounded_bytes(path) != raw:
                raise RuntimeError("Export readback failed")
            ctx.acknowledge(receipt.model_dump_json())
            return receipt

    def reconcile(ctx: ToolContext, value: Contract) -> Contract | None:
        if isinstance(value, ArtifactExport):
            if not ctx.acknowledgment_json:
                return None
            receipt = ExportReceipt.model_validate_json(ctx.acknowledgment_json)
            path = ordinary_path(root(ctx.principal, receipt.resource_id), receipt.path)
            return (
                receipt
                if hashlib.sha256(bounded_bytes(path)).hexdigest() == receipt.sha256
                else None
            )
        args = cast(ArtifactImport | ArtifactText, value)
        ref = store.receipt(ctx.principal, args.resource_id, ctx.command_id)
        return ArtifactOutput(artifacts=(ref,)) if ref else None

    def authorize(ctx: ToolContext, value: Contract, output: Contract) -> bool:
        for ref in sources(value):
            store.read(ctx.principal, ref)
        if isinstance(output, ArtifactOutput):
            for ref in output.artifacts:
                store.read(ctx.principal, ref)
        if isinstance(output, (FileListing, ArtifactIndex, DestinationState)):
            root(ctx.principal, output.resource_id)
        if isinstance(output, ArtifactIndex):
            for ref in output.artifacts:
                store.read(ctx.principal, ref)
        return True

    def current(ctx: ToolContext, value: Contract, output: Contract) -> bool:
        if isinstance(output, ArtifactIndex):
            args = cast(ArtifactList, value)
            return (
                store.index(
                    ctx.principal,
                    args.resource_id,
                    args.offset,
                    args.limit,
                    query=args.query,
                    later_created_artifacts=ctx.later_created_artifacts,
                )
                == output
            )
        if isinstance(output, FileListing):
            return listing(ctx, value) == output
        refs = sources(value)
        if isinstance(output, ArtifactOutput):
            refs += output.artifacts
        if isinstance(output, ExportReceipt):
            path = ordinary_path(root(ctx.principal, output.resource_id), output.path)
            if (
                not path.exists()
                or hashlib.sha256(bounded_bytes(path)).hexdigest() != output.sha256
            ):
                return False
        return all(store.is_current(ctx.principal, r) for r in refs)

    descriptions = {
        "artifact.destination": "Read the current digest or absence of an exact workspace file.",
        "artifact.export": "Export a managed artifact under an exact destination revision check.",
    }
    return tuple(
        ToolBinding(
            ToolRef(tool_id=name, version=1),
            descriptions.get(name, name),
            cast(Literal["read", "write"], effect),
            connection_id,
            typ,
            out,
            resolve,
            fn,
            confirmed_readback(reconcile) if effect == "write" else None,
            authorize,
            # The destination digest is a historical compare-and-swap input. The guarded
            # writer checks it under the lock; that write can then change the destination.
            None if typ is ArtifactDestination else current,
        )
        for name, effect, typ, out, fn in (
            ("artifact.list", "read", ArtifactList, FileListing, listing),
            ("artifact.index", "read", ArtifactIndexRequest, ArtifactIndex, index),
            ("artifact.head", "read", ArtifactHead, ArtifactOutput, head),
            ("artifact.import", "write", ArtifactImport, ArtifactOutput, import_file),
            ("artifact.write_text", "write", ArtifactText, ArtifactOutput, write),
            ("artifact.preview", "read", ArtifactView, ArtifactPreview, preview),
            ("artifact.destination", "read", ArtifactDestination, DestinationState, destination),
            ("artifact.export", "write", ArtifactExport, ExportReceipt, export),
        )
    )
