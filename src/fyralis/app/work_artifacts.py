"""Host-owned artifact custody, atomic heads and read-only historical reconciliation."""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path
from tempfile import NamedTemporaryFile

from fyralis.connectors import (
    DOCX,
    PDF,
    extract_document,
)
from fyralis.foundation import AccessLabel, PrincipalContext, can_read
from fyralis.tools import (
    ArtifactIndex,
    ArtifactManifest,
    ArtifactPreview,
    ArtifactRef,
    ToolRejected,
    canonical_json,
)

MAX_BYTES = 16 * 1024 * 1024
MANAGED = ".fyralis-managed"


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _key(value: object) -> str:
    return digest(canonical_json(value).encode())


class WorkArtifactService:
    def __init__(
        self,
        workspaces: Mapping[str, tuple[Path, AccessLabel]],
        *,
        authorize: Callable[[PrincipalContext, str], bool],
        authorize_evidence: Callable[[PrincipalContext, ArtifactRef], bool] = lambda p, r: False,
        authorize_occurrence: Callable[[PrincipalContext, ArtifactRef], bool] = lambda p, r: True,
    ):
        self.workspaces = {
            k: (p.resolve(strict=True), label) for k, (p, label) in workspaces.items()
        }
        self.authorize, self.authorize_evidence = authorize, authorize_evidence
        self.authorize_occurrence = authorize_occurrence

    def _scope(self, principal: PrincipalContext, resource: str) -> tuple[Path, AccessLabel]:
        item = self.workspaces.get(resource)
        if (
            item is None
            or not item[0].is_dir()
            or item[0].is_symlink()
            or item[0].resolve() != item[0]
            or not self.authorize(principal, resource)
            or not can_read(item[1], principal)
        ):
            raise PermissionError("Artifact workspace is unavailable")
        return item

    def label(self, principal: PrincipalContext, resource: str) -> AccessLabel:
        return self._scope(principal, resource)[1]

    def reference(
        self,
        principal: PrincipalContext,
        resource_id: str,
        artifact_id: str,
        revision: int | None = None,
    ) -> ArtifactRef:
        root = self._managed(principal, resource_id)
        if revision is None:
            ref = self._head(root, artifact_id)
            if ref is None:
                raise KeyError("Artifact is unavailable")
        else:
            if revision < 1:
                raise ValueError("Artifact revision must be positive")
            path = root / "manifests" / _key(artifact_id) / f"{revision}.json"
            if not path.is_file() or path.is_symlink():
                raise KeyError("Artifact revision is unavailable")
            ref = ArtifactRef.model_validate(json.loads(path.read_bytes())["manifest"]["ref"])
        if ref.resource_id != resource_id or ref.artifact_id != artifact_id:
            raise PermissionError("Artifact identity changed")
        self.manifest(principal, ref)
        return ref

    def index(
        self,
        principal: PrincipalContext,
        resource_id: str,
        offset: int = 0,
        limit: int = 100,
        *,
        query: str = "",
        later_created_artifacts: tuple[ArtifactRef, ...] = (),
    ) -> ArtifactIndex:
        if offset < 0 or not 1 <= limit <= 100:
            raise ValueError("Use a nonnegative index cursor and at most100 heads")
        root = self._managed(principal, resource_id)
        folder = root / "heads"
        self._safe_managed(folder)
        omitted: set[str] = set()
        for ref in later_created_artifacts:
            if ref.resource_id == resource_id and ref.logical_revision == 1:
                head = self._head(root, ref.artifact_id)
                if head is not None and self._base(head) == self._base(ref):
                    omitted.add(_key(ref.artifact_id) + ".json")
        if query:
            target = folder / (_key(query) + ".json")
            paths = [target] if target.exists() and target.name not in omitted else []
        else:
            paths = sorted(path for path in folder.glob("*.json") if path.name not in omitted)
        selected = paths[offset : offset + limit]
        refs = []
        for path in selected:
            self._safe_managed(path)
            ref = ArtifactRef.model_validate_json(path.read_bytes())
            if ref.resource_id != resource_id or (query and ref.artifact_id != query):
                raise PermissionError("Artifact head identity changed")
            self.manifest(principal, ref)
            refs.append(ref)
        end = offset + len(selected)
        return ArtifactIndex(
            resource_id=resource_id,
            artifacts=tuple(refs),
            next_offset=end if end < len(paths) else None,
            complete=end >= len(paths),
        )

    def _managed(self, principal: PrincipalContext, resource: str) -> Path:
        root = self._scope(principal, resource)[0] / MANAGED
        # No attacker-controlled relative component or symlink enters managed custody.
        if root.is_symlink():
            raise PermissionError("Managed artifact root changed")
        return root

    def location(self, principal: PrincipalContext, resource: str, relative: str) -> Path:
        root = self._scope(principal, resource)[0]
        path = Path(relative)
        if (
            path.is_absolute()
            or not path.parts
            or any(p in {"..", ".git", MANAGED, ".fyralis-artifacts.lock"} for p in path.parts)
        ):
            raise ToolRejected("path_denied", "Choose a relative ordinary workspace path.")
        current = root
        for part in path.parts:
            current /= part
            if current.is_symlink():
                raise ToolRejected("path_denied", "Symlinks are not artifact locations.")
        if not current.resolve().is_relative_to(root):
            raise ToolRejected("path_denied", "Keep the file inside the installed workspace.")
        if current.exists() and not current.is_file():
            raise ToolRejected("path_denied", "Select a regular file.")
        return current

    @staticmethod
    def _base(ref: ArtifactRef) -> ArtifactRef:
        return ref.model_copy(update={"evidence_id": None, "payload_digest": None})

    @staticmethod
    def _safe_managed(path: Path) -> None:
        # Every managed ancestor is host custody, never a writable symlink traversal.
        for ancestor in (path, *path.parents):
            if ancestor.is_symlink():
                raise PermissionError("Artifact custody path changed")
            if ancestor.name == MANAGED:
                return
        raise PermissionError("Artifact custody root is missing")

    @staticmethod
    def _write(path: Path, raw: bytes, *, immutable: bool = False) -> None:
        WorkArtifactService._safe_managed(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.is_symlink() or path.parent.is_symlink():
            raise PermissionError("Artifact custody path changed")
        if immutable and path.exists():
            if path.read_bytes() != raw:
                raise PermissionError("Immutable artifact custody changed")
            return
        with NamedTemporaryFile(dir=path.parent, delete=False) as temporary:
            temp = Path(temporary.name)
            try:
                temporary.write(raw)
                temporary.flush()
                os.fsync(temporary.fileno())
                temp.replace(path)
            finally:
                temp.unlink(missing_ok=True)

    @contextmanager
    def _lock(self, root: Path) -> Iterator[None]:
        root.mkdir(parents=True, exist_ok=True)
        lock = root / "lock"
        if lock.is_symlink():
            raise PermissionError("Artifact lock changed")
        with lock.open("a") as stream:
            fcntl.flock(stream, fcntl.LOCK_EX)
            yield

    def _head(self, root: Path, artifact_id: str) -> ArtifactRef | None:
        path = root / "heads" / (_key(artifact_id) + ".json")
        self._safe_managed(path)
        if not path.exists():
            return None
        if path.is_symlink():
            raise PermissionError("Artifact head changed")
        return ArtifactRef.model_validate_json(path.read_bytes())

    def head(
        self, principal: PrincipalContext, resource_id: str, artifact_id: str
    ) -> ArtifactRef | None:
        ref = self._head(self._managed(principal, resource_id), artifact_id)
        if ref is not None:
            self.manifest(principal, ref)
        return ref

    @staticmethod
    def _manifest_path(root: Path, ref: ArtifactRef) -> Path:
        return root / "manifests" / _key(ref.artifact_id) / f"{ref.logical_revision}.json"

    def _published(self, root: Path, ref: ArtifactRef) -> bool:
        head = self._head(root, ref.artifact_id)
        while head is not None and head.logical_revision >= ref.logical_revision:
            path = self._manifest_path(root, head)
            self._safe_managed(path)
            envelope = json.loads(path.read_bytes())
            raw = canonical_json(envelope["manifest"]).encode()
            value = ArtifactManifest.model_validate_json(raw)
            if digest(raw) != envelope["digest"] or self._base(value.ref) != self._base(head):
                raise PermissionError("Published artifact ancestry changed")
            if self._base(head) == self._base(ref):
                return True
            previous = value.previous_revision
            if previous is None:
                break
            if previous >= head.logical_revision or previous < 1:
                raise PermissionError("Published artifact ancestry is invalid")
            previous_path = self._manifest_path(
                root, head.model_copy(update={"logical_revision": previous})
            )
            self._safe_managed(previous_path)
            head = ArtifactRef.model_validate(
                json.loads(previous_path.read_bytes())["manifest"]["ref"]
            )
        return False

    def manifest(
        self,
        principal: PrincipalContext,
        ref: ArtifactRef,
        _seen: frozenset[str] = frozenset(),
        _count: list[int] | None = None,
    ) -> ArtifactManifest:
        if _count is None:
            _count = [0]
        _count[0] += 1
        identity = _key(ref.model_dump(mode="json"))
        if identity in _seen or len(_seen) >= 64 or _count[0] > 256:
            raise PermissionError("Artifact source closure is cyclic or too large")
        root = self._managed(principal, ref.resource_id)
        if not self._published(root, ref):
            raise PermissionError("Artifact revision was never published")
        path = self._manifest_path(root, ref)
        self._safe_managed(path)
        if path.is_symlink() or not path.is_file():
            raise PermissionError("Artifact manifest is unavailable")
        envelope = json.loads(path.read_bytes())
        raw = canonical_json(envelope["manifest"]).encode()
        if digest(raw) != envelope["digest"]:
            raise PermissionError("Artifact manifest digest changed")
        value = ArtifactManifest.model_validate_json(raw)
        if self._base(value.ref) != self._base(ref) or not can_read(value.access, principal):
            raise PermissionError("Artifact reference or access changed")
        # Native capture is server-owned occurrence custody, even when a caller or an
        # older immutable manifest carries no optional Evidence annotation.
        if not self.authorize_occurrence(principal, self._base(value.ref)):
            raise PermissionError("Artifact original source is inaccessible")
        for source_ref in (value.ref, ref):
            if source_ref.evidence_id and not self.authorize_evidence(principal, source_ref):
                raise PermissionError("Artifact original source is inaccessible")
        labels = [value.access, self.workspaces[ref.resource_id][1]]
        for source in value.sources:
            labels.append(self.manifest(principal, source, _seen | {identity}, _count).access)
        access = AccessLabel(
            tenant_id=value.access.tenant_id,
            required_compartments=frozenset().union(
                *(label.required_compartments for label in labels)
            ),
        )
        if not can_read(access, principal):
            raise PermissionError("Artifact current source restrictions are inaccessible")
        return value.model_copy(update={"access": access})

    def read(self, principal: PrincipalContext, ref: ArtifactRef) -> bytes:
        self.manifest(principal, ref)
        path = self._managed(principal, ref.resource_id) / "blobs" / ref.sha256
        self._safe_managed(path)
        if path.is_symlink() or not path.is_file():
            raise PermissionError("Artifact bytes are unavailable")
        with path.open("rb") as stream:
            raw = stream.read(MAX_BYTES + 1)
        if len(raw) != ref.byte_count or len(raw) > MAX_BYTES or digest(raw) != ref.sha256:
            raise PermissionError("Artifact byte custody changed")
        return raw

    def receipt(
        self, principal: PrincipalContext, resource_id: str, command_id: str
    ) -> ArtifactRef | None:
        root = self._managed(principal, resource_id)
        command = _key([str(principal.principal_id), command_id])
        path = root / "commands" / (command + ".json")
        self._safe_managed(path)
        if not path.exists():
            return None
        if path.is_symlink():
            raise PermissionError("Artifact command custody changed")
        ref = ArtifactRef.model_validate_json(path.read_bytes())
        if not self._published(root, ref):
            return None
        expected = self.manifest(principal, ref)
        if expected.command_digest != command:
            raise PermissionError("Artifact command changed")
        self.read(principal, ref)
        return ref

    def put(
        self,
        principal: PrincipalContext,
        command_id: str,
        resource_id: str,
        artifact_id: str,
        raw: bytes,
        media_type: str,
        *,
        expected_revision: int | None = None,
        sources: tuple[ArtifactRef, ...] = (),
        imported_path: str | None = None,
        evidence_id: str | None = None,
        payload_digest: str | None = None,
    ) -> ArtifactRef:
        if len(raw) > MAX_BYTES:
            raise ToolRejected("artifact_too_large", "Use an artifact of at most16MiB.")
        root = self._managed(principal, resource_id)
        source_labels = [self.manifest(principal, source).access for source in sources]
        label = self._scope(principal, resource_id)[1]
        if any(
            not item.required_compartments <= label.required_compartments for item in source_labels
        ):
            raise PermissionError("Artifact destination cannot disclose all source inputs")
        if imported_path is not None:
            self.location(principal, resource_id, imported_path)
        intent = _key(
            [
                resource_id,
                artifact_id,
                digest(raw),
                media_type,
                expected_revision,
                [s.model_dump(mode="json") for s in sources],
                imported_path,
                evidence_id,
                payload_digest,
            ]
        )
        with self._lock(root):
            command_digest = _key([str(principal.principal_id), command_id])
            command_path = root / "commands" / (command_digest + ".json")
            saved = self.receipt(principal, resource_id, command_id)
            if saved is not None:
                if self.manifest(principal, saved).intent_digest != intent:
                    raise ToolRejected(
                        "command_conflict", "The command already names another artifact."
                    )
                return saved
            head = self._head(root, artifact_id)
            if (head.logical_revision if head else None) != expected_revision:
                raise ToolRejected(
                    "revision_conflict",
                    "Read the current artifact head and correct expected_revision.",
                    fields=("expected_revision",),
                )
            head_path = root / "heads" / (_key(artifact_id) + ".json")
            if command_path.exists():
                # The immutable command pointer is staged before the head. An interrupted
                # publisher can advance that head only from the original expected revision.
                ref = ArtifactRef.model_validate_json(command_path.read_bytes())
                manifest_path = self._manifest_path(root, ref)
                self._safe_managed(manifest_path)
                envelope = json.loads(manifest_path.read_bytes())
                manifest_bytes = canonical_json(envelope["manifest"]).encode()
                staged = ArtifactManifest.model_validate_json(manifest_bytes)
                if (
                    envelope["digest"] != digest(manifest_bytes)
                    or staged.ref != ref
                    or staged.command_digest != command_digest
                    or ref.resource_id != resource_id
                    or (head is not None and ref.logical_revision <= head.logical_revision)
                ):
                    raise PermissionError("Staged artifact custody changed")
                if (
                    staged.intent_digest != intent
                    or staged.previous_revision != expected_revision
                    or staged.access != label
                    or staged.sources != sources
                    or staged.imported_path != imported_path
                    or ref.artifact_id != artifact_id
                    or ref.media_type != media_type
                    or ref.evidence_id != evidence_id
                    or ref.payload_digest != payload_digest
                ):
                    raise ToolRejected(
                        "command_conflict", "The command already names another artifact."
                    )
                blob = root / "blobs" / ref.sha256
                self._safe_managed(blob)
                if (
                    ref.sha256 != digest(raw)
                    or ref.byte_count != len(raw)
                    or blob.stat().st_size != len(raw)
                    or digest(blob.read_bytes()) != ref.sha256
                ):
                    raise PermissionError("Staged artifact bytes changed")
                self._write(head_path, ref.model_dump_json().encode())
                if self.receipt(principal, resource_id, command_id) != ref:
                    raise RuntimeError("Recovered artifact head readback failed")
                return ref
            folder = root / "manifests" / _key(artifact_id)
            revisions = [int(p.stem) for p in folder.glob("*.json")] if folder.exists() else []
            ref = ArtifactRef(
                resource_id=resource_id,
                artifact_id=artifact_id,
                logical_revision=max(revisions, default=0) + 1,
                sha256=digest(raw),
                media_type=media_type,
                byte_count=len(raw),
                evidence_id=evidence_id,
                payload_digest=payload_digest,
            )
            manifest = ArtifactManifest(
                ref=ref,
                access=label,
                sources=sources,
                imported_path=imported_path,
                previous_revision=head.logical_revision if head else None,
                command_digest=command_digest,
                intent_digest=intent,
            )
            self._write(root / "blobs" / ref.sha256, raw, immutable=True)
            data = manifest.model_dump(mode="json")
            self._write(
                self._manifest_path(root, ref),
                canonical_json({"manifest": data, "digest": _key(data)}).encode(),
                immutable=True,
            )
            self._write(
                command_path,
                ref.model_dump_json().encode(),
                immutable=True,
            )
            self._write(head_path, ref.model_dump_json().encode())
            if self.receipt(principal, resource_id, command_id) != ref:
                raise RuntimeError("Artifact head readback failed")
            return ref

    def is_current(self, principal: PrincipalContext, ref: ArtifactRef) -> bool:
        manifest = self.manifest(principal, ref)
        return self._snapshot_is_current(principal, ref, manifest) and all(
            self.is_current(principal, source) for source in manifest.sources
        )

    def snapshot_is_current(self, principal: PrincipalContext, ref: ArtifactRef) -> bool:
        """Check this exact current file; independent checkers assess its dependencies."""
        return self._snapshot_is_current(principal, ref, self.manifest(principal, ref))

    def _snapshot_is_current(
        self, principal: PrincipalContext, ref: ArtifactRef, manifest: ArtifactManifest
    ) -> bool:
        head = self._head(self._managed(principal, ref.resource_id), ref.artifact_id)
        if head is None or head.model_copy(
            update={"evidence_id": None, "payload_digest": None}
        ) != ref.model_copy(update={"evidence_id": None, "payload_digest": None}):
            return False
        if manifest.imported_path is not None:
            path = self.location(principal, ref.resource_id, manifest.imported_path)
            if not path.is_file():
                return False
            with path.open("rb") as stream:
                if digest(stream.read(MAX_BYTES + 1)) != ref.sha256:
                    return False
        return True

    def preview(
        self, principal: PrincipalContext, ref: ArtifactRef, offset: int = 0, limit: int = 8000
    ) -> ArtifactPreview:
        if offset < 0 or not 1 <= limit <= 8000:
            raise ValueError("Use nonnegative offset and at most8000 preview characters")
        raw = self.read(principal, ref)
        if ref.media_type in {DOCX, PDF}:
            from xml.etree.ElementTree import ParseError

            from docx.exceptions import InvalidXmlError
            from docx.opc.exceptions import OpcError
            from pypdf.errors import PyPdfError

            # Decode only bytes already checked through native manifest/access/hash custody.
            # The shared local reader retains its existing archive/PDF expansion bounds.
            try:
                text = "\n\n".join(page["text"] for page in extract_document(raw, ref.media_type))
            except (
                ValueError,
                KeyError,
                ParseError,
                InvalidXmlError,
                OpcError,
                PyPdfError,
            ) as error:
                raise ValueError(
                    "Document text preview is unavailable. Download the original file to review it."
                ) from error
        elif ref.media_type not in {"text/plain", "text/markdown", "text/csv", "application/json"}:
            text = "Binary artifact; download its exact bytes."
        else:
            text = raw.decode("utf-8")
        end = min(len(text), offset + limit)
        return ArtifactPreview(
            ref=ref,
            text=text[offset:end],
            offset=offset,
            next_offset=end if end < len(text) else None,
            preview_complete=end >= len(text),
        )
