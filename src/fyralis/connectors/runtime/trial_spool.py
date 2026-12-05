import fcntl
import hashlib
import json
import os
import struct
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Annotated, Literal, cast

from pydantic import Field, model_validator

from fyralis.foundation import Contract
from fyralis.ingestion import (
    NormalizedObservationV1,
    NormalizedObservationV2,
    deserialize_normalized_observation_v1,
    deserialize_normalized_observation_v2,
    observation_identity_digest_v1,
    observation_identity_digest_v2,
    observation_semantic_digest_v1,
    observation_semantic_digest_v2,
    serialize_normalized_observation_v1,
    serialize_normalized_observation_v2,
)

from .trial_files import TrialCaptureAuthorityV1, TrialCaptureManifestV1

Sha256Hex = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
TrialSpoolSourceTypeV1 = Literal["slack", "notion", "fireflies", "web"]


class TrialSpoolError(Exception):
    pass


class TrialSpoolConflict(TrialSpoolError):
    pass


class TrialObservationSpoolManifestV1(Contract):
    schema_version: Literal["trial-observation-spool-manifest-v1"] = (
        "trial-observation-spool-manifest-v1"
    )
    authority: TrialCaptureAuthorityV1
    source_type: TrialSpoolSourceTypeV1
    capture_digest: Sha256Hex
    record_count: Annotated[int, Field(ge=0)]
    record_identity_digests: tuple[Sha256Hex, ...]
    record_wire_digests: tuple[Sha256Hex, ...]
    spool_filename: Literal["observations-v1.spool"] = "observations-v1.spool"
    spool_digest: Sha256Hex
    skips: tuple[str, ...]
    truncations: tuple[str, ...]

    @model_validator(mode="after")
    def canonical_shape(self) -> "TrialObservationSpoolManifestV1":
        if self.record_count != len(self.record_identity_digests) or self.record_count != len(
            self.record_wire_digests
        ):
            raise ValueError("trial spool manifest record arrays must match its count")
        if self.record_identity_digests != tuple(sorted(set(self.record_identity_digests))):
            raise ValueError("trial spool manifest identities must be sorted and unique")
        if self.skips != tuple(sorted(set(self.skips))) or self.truncations != tuple(
            sorted(set(self.truncations))
        ):
            raise ValueError("trial spool accounting must be sorted and unique")
        return self


class JiraTrialObservationSpoolManifestV2(Contract):
    schema_version: Literal["trial-observation-spool-manifest-v2"] = (
        "trial-observation-spool-manifest-v2"
    )
    authority: TrialCaptureAuthorityV1
    source_type: Literal["jira"] = "jira"
    capture_digest: Sha256Hex
    record_count: Annotated[int, Field(ge=0)]
    record_identity_digests: tuple[Sha256Hex, ...]
    record_wire_digests: tuple[Sha256Hex, ...]
    spool_filename: Literal["observations-v2.spool"] = "observations-v2.spool"
    spool_digest: Sha256Hex
    skips: tuple[str, ...]
    truncations: tuple[str, ...]

    @model_validator(mode="after")
    def canonical_shape(self) -> "JiraTrialObservationSpoolManifestV2":
        if self.record_count != len(self.record_identity_digests) or self.record_count != len(
            self.record_wire_digests
        ):
            raise ValueError("Jira trial spool manifest record arrays must match its count")
        if self.record_identity_digests != tuple(sorted(set(self.record_identity_digests))):
            raise ValueError("Jira trial spool manifest identities must be sorted and unique")
        if self.skips != tuple(sorted(set(self.skips))) or self.truncations != tuple(
            sorted(set(self.truncations))
        ):
            raise ValueError("Jira trial spool accounting must be sorted and unique")
        return self


def _canonical(value: Contract) -> bytes:
    return json.dumps(
        value.model_dump(mode="json"), ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode()


def _atomic_write(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.parent.chmod(0o700)
    descriptor, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        directory = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def _file_digest(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(1_048_576):
            digest.update(chunk)
    return digest.hexdigest()


@contextmanager
def _spool_lock(root: Path, mode: int) -> Iterator[None]:
    with (root / ".seal.lock").open("ab") as lock:
        fcntl.flock(lock, mode)
        yield


def _retire_staged_duplicates(
    root: Path, manifest: TrialObservationSpoolManifestV1 | JiraTrialObservationSpoolManifestV2
) -> None:
    records = root / "records"
    if records.is_symlink() or not records.is_dir():
        return
    removed = False
    for identity, digest in zip(
        manifest.record_identity_digests, manifest.record_wire_digests, strict=True
    ):
        path = records / f"{identity}.json"
        if not path.is_symlink() and path.is_file() and _file_digest(path) == digest:
            path.unlink()
            removed = True
    if removed:
        directory = os.open(records, os.O_RDONLY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)


class TrialObservationSpool:
    def __init__(self, root: Path, capture_manifest: TrialCaptureManifestV1) -> None:
        if capture_manifest.source_type not in {"slack", "notion", "fireflies", "web"}:
            raise TrialSpoolError(
                "trial observation spool supports only Slack, Notion, Fireflies and Web"
            )
        if root.is_symlink():
            raise TrialSpoolError("trial spool root cannot be a symlink")
        self._root = root.resolve()
        self._root.mkdir(parents=True, exist_ok=True)
        self._root.chmod(0o700)
        self._capture_manifest = capture_manifest
        self._authority = capture_manifest.authority
        input_path = self._root / "capture-manifest.json"
        rendered = _canonical(capture_manifest)
        if input_path.exists() and input_path.read_bytes() != rendered:
            raise TrialSpoolConflict("trial spool capture manifest or authority does not match")
        if not input_path.exists():
            _atomic_write(input_path, rendered)

    def assert_capture(self, capture_manifest: TrialCaptureManifestV1) -> None:
        if capture_manifest != self._capture_manifest:
            raise TrialSpoolConflict("normalization capture does not match trial spool input")

    def _assert_observation_authority(self, value: NormalizedObservationV1) -> None:
        assertion = value.authority_assertion
        if (
            assertion.tenant_id != self._authority.tenant_id
            or assertion.source_instance_id != self._authority.source_instance_id
            or assertion.connector_installation_id != self._authority.connector_installation_id
            or assertion.installation_generation != self._authority.installation_generation
        ):
            raise TrialSpoolConflict("observation authority does not match spool")
        if value.source_type != self._capture_manifest.source_type:
            raise TrialSpoolConflict("observation source type does not match capture")

    def stage(self, value: NormalizedObservationV1) -> bool:
        with _spool_lock(self._root, fcntl.LOCK_EX):
            return self._stage(value)

    def _stage(self, value: NormalizedObservationV1) -> bool:
        if (self._root / "manifest.json").exists():
            raise TrialSpoolConflict("trial observation spool is already sealed")
        self._assert_observation_authority(value)
        identity = observation_identity_digest_v1(value)
        path = self._root / "records" / f"{identity}.json"
        rendered = serialize_normalized_observation_v1(value)
        if path.exists():
            existing = deserialize_normalized_observation_v1(path.read_bytes())
            if observation_semantic_digest_v1(existing) != observation_semantic_digest_v1(value):
                raise TrialSpoolConflict(
                    "same observation identity has different normalized content"
                )
            return False
        _atomic_write(path, rendered)
        return True

    def seal(
        self, *, skips: tuple[str, ...], truncations: tuple[str, ...]
    ) -> TrialObservationSpoolManifestV1:
        with _spool_lock(self._root, fcntl.LOCK_EX):
            manifest = self._seal(skips=skips, truncations=truncations)
            for _ in self.iter_verified():
                pass
            _retire_staged_duplicates(self._root, manifest)
            return manifest

    def _seal(
        self, *, skips: tuple[str, ...], truncations: tuple[str, ...]
    ) -> TrialObservationSpoolManifestV1:
        manifest_path = self._root / "manifest.json"
        if manifest_path.exists():
            try:
                existing = TrialObservationSpoolManifestV1.model_validate_json(
                    manifest_path.read_bytes(), strict=True
                )
            except Exception as error:
                raise TrialSpoolConflict("trial spool manifest is malformed") from error
            if existing.skips != skips or existing.truncations != truncations:
                raise TrialSpoolConflict("trial spool was sealed with different accounting")
            return existing

        identities: list[str] = []
        wire_digests: list[str] = []
        records = self._root / "records"
        spool_path = self._root / "observations-v1.spool"
        descriptor, temporary = tempfile.mkstemp(prefix=".observations-v1.", dir=self._root)
        spool_digest = hashlib.sha256()
        try:
            with os.fdopen(descriptor, "wb") as stream:
                for path in sorted(records.glob("*.json") if records.exists() else ()):
                    raw = path.read_bytes()
                    value = deserialize_normalized_observation_v1(raw)
                    identity = observation_identity_digest_v1(value)
                    if path.name != f"{identity}.json":
                        raise TrialSpoolConflict(
                            "staged observation identity does not match filename"
                        )
                    identities.append(identity)
                    wire_digests.append(hashlib.sha256(raw).hexdigest())
                    framed = struct.pack(">Q", len(raw))
                    stream.write(framed)
                    stream.write(raw)
                    spool_digest.update(framed)
                    spool_digest.update(raw)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, spool_path)
            directory = os.open(self._root, os.O_RDONLY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)
        manifest = TrialObservationSpoolManifestV1(
            authority=self._authority,
            source_type=cast(TrialSpoolSourceTypeV1, self._capture_manifest.source_type),
            capture_digest=self._capture_manifest.capture_digest,
            record_count=len(identities),
            record_identity_digests=tuple(identities),
            record_wire_digests=tuple(wire_digests),
            spool_digest=spool_digest.hexdigest(),
            skips=skips,
            truncations=truncations,
        )
        _atomic_write(manifest_path, _canonical(manifest))
        return manifest

    def _manifest(self) -> TrialObservationSpoolManifestV1:
        path = self._root / "manifest.json"
        if not path.is_file():
            raise TrialSpoolConflict("trial observation spool is not sealed")
        try:
            return TrialObservationSpoolManifestV1.model_validate_json(
                path.read_bytes(), strict=True
            )
        except Exception as error:
            raise TrialSpoolConflict("trial spool manifest is malformed") from error

    def verified_manifest(self) -> TrialObservationSpoolManifestV1:
        manifest = self._manifest()
        self._verify(manifest)
        return manifest

    def _verify(self, manifest: TrialObservationSpoolManifestV1) -> Path:
        if manifest.authority != self._authority:
            raise TrialSpoolConflict("trial spool manifest authority does not match")
        if (
            manifest.source_type != self._capture_manifest.source_type
            or manifest.capture_digest != self._capture_manifest.capture_digest
        ):
            raise TrialSpoolConflict("trial spool manifest capture does not match")
        path = self._root / manifest.spool_filename
        if _file_digest(path) != manifest.spool_digest:
            raise TrialSpoolConflict("trial observation spool digest does not match")
        return path

    def iter_verified(self) -> Iterator[NormalizedObservationV1]:
        manifest = self._manifest()
        path = self._verify(manifest)
        count = 0
        with path.open("rb") as stream:
            while prefix := stream.read(8):
                if len(prefix) != 8:
                    raise TrialSpoolConflict("trial observation spool has a truncated length")
                length = struct.unpack(">Q", prefix)[0]
                if length > 268_435_456:
                    raise TrialSpoolConflict("trial observation record exceeds byte bound")
                record = stream.read(length)
                if len(record) != length:
                    raise TrialSpoolConflict("trial observation spool has a truncated record")
                if count >= manifest.record_count:
                    raise TrialSpoolConflict("trial observation spool exceeds manifest count")
                value = deserialize_normalized_observation_v1(record)
                self._assert_observation_authority(value)
                if (
                    observation_identity_digest_v1(value) != manifest.record_identity_digests[count]
                    or hashlib.sha256(record).hexdigest() != manifest.record_wire_digests[count]
                ):
                    raise TrialSpoolConflict(
                        "trial observation spool records do not match manifest"
                    )
                count += 1
                yield value
        if count != manifest.record_count:
            raise TrialSpoolConflict("trial observation spool record count does not match manifest")

    def read_verified(self) -> tuple[NormalizedObservationV1, ...]:
        return tuple(self.iter_verified())


class JiraTrialObservationSpoolV2:
    """Isolated V2 Jira spool; V1 Slack/Notion semantics remain unchanged."""

    def __init__(self, root: Path, capture_manifest: TrialCaptureManifestV1) -> None:
        if capture_manifest.source_type != "jira":
            raise TrialSpoolError("Jira V2 spool requires a Jira capture")
        if root.is_symlink():
            raise TrialSpoolError("trial spool root cannot be a symlink")
        self._root = root.resolve()
        self._root.mkdir(parents=True, exist_ok=True)
        self._root.chmod(0o700)
        self._capture_manifest = capture_manifest
        self._authority = capture_manifest.authority
        input_path = self._root / "capture-manifest.json"
        rendered = _canonical(capture_manifest)
        if input_path.exists() and input_path.read_bytes() != rendered:
            raise TrialSpoolConflict("trial spool capture manifest or authority does not match")
        if not input_path.exists():
            _atomic_write(input_path, rendered)

    def assert_capture(self, capture_manifest: TrialCaptureManifestV1) -> None:
        if capture_manifest != self._capture_manifest:
            raise TrialSpoolConflict("normalization capture does not match trial spool input")

    def _assert_observation_authority(self, value: NormalizedObservationV2) -> None:
        assertion = value.authority_assertion
        if (
            assertion.tenant_id != self._authority.tenant_id
            or assertion.source_instance_id != self._authority.source_instance_id
            or assertion.connector_installation_id != self._authority.connector_installation_id
            or assertion.installation_generation != self._authority.installation_generation
        ):
            raise TrialSpoolConflict("observation authority does not match spool")
        if value.source_type != "jira":
            raise TrialSpoolConflict("observation source type does not match capture")

    def stage(self, value: NormalizedObservationV2) -> bool:
        with _spool_lock(self._root, fcntl.LOCK_SH):
            return self._stage(value)

    def _stage(self, value: NormalizedObservationV2) -> bool:
        if (self._root / "manifest.json").exists():
            raise TrialSpoolConflict("trial observation spool is already sealed")
        self._assert_observation_authority(value)
        identity = observation_identity_digest_v2(value)
        path = self._root / "records" / f"{identity}.json"
        rendered = serialize_normalized_observation_v2(value)
        lock_path = self._root / "locks" / f"{identity}.lock"
        lock_path.parent.mkdir(parents=True, exist_ok=True)
        lock_path.parent.chmod(0o700)
        with lock_path.open("a+b") as lock:
            lock_path.chmod(0o600)
            fcntl.flock(lock, fcntl.LOCK_EX)
            if path.exists():
                existing = deserialize_normalized_observation_v2(path.read_bytes())
                if observation_semantic_digest_v2(existing) != observation_semantic_digest_v2(
                    value
                ):
                    raise TrialSpoolConflict(
                        "same observation identity has different normalized content"
                    )
                return False
            _atomic_write(path, rendered)
            return True

    def seal(
        self, *, skips: tuple[str, ...], truncations: tuple[str, ...]
    ) -> JiraTrialObservationSpoolManifestV2:
        with _spool_lock(self._root, fcntl.LOCK_EX):
            manifest = self._seal(skips=skips, truncations=truncations)
            for _ in self.iter_verified():
                pass
            _retire_staged_duplicates(self._root, manifest)
            return manifest

    def _seal(
        self, *, skips: tuple[str, ...], truncations: tuple[str, ...]
    ) -> JiraTrialObservationSpoolManifestV2:
        canonical_skips = tuple(sorted(set(skips)))
        canonical_truncations = tuple(sorted(set(truncations)))
        manifest_path = self._root / "manifest.json"
        if manifest_path.exists():
            try:
                existing = JiraTrialObservationSpoolManifestV2.model_validate_json(
                    manifest_path.read_bytes(), strict=True
                )
            except Exception as error:
                raise TrialSpoolConflict("trial spool manifest is malformed") from error
            if existing.skips != canonical_skips or existing.truncations != canonical_truncations:
                raise TrialSpoolConflict("trial spool was sealed with different accounting")
            return existing

        identities: list[str] = []
        wire_digests: list[str] = []
        records = self._root / "records"
        spool_path = self._root / "observations-v2.spool"
        descriptor, temporary = tempfile.mkstemp(prefix=".observations-v2.", dir=self._root)
        spool_digest = hashlib.sha256()
        try:
            with os.fdopen(descriptor, "wb") as stream:
                for path in sorted(records.glob("*.json") if records.exists() else ()):
                    raw = path.read_bytes()
                    value = deserialize_normalized_observation_v2(raw)
                    identity = observation_identity_digest_v2(value)
                    if path.name != f"{identity}.json":
                        raise TrialSpoolConflict(
                            "staged observation identity does not match filename"
                        )
                    identities.append(identity)
                    wire_digests.append(hashlib.sha256(raw).hexdigest())
                    framed = struct.pack(">Q", len(raw))
                    stream.write(framed)
                    stream.write(raw)
                    spool_digest.update(framed)
                    spool_digest.update(raw)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, spool_path)
            directory = os.open(self._root, os.O_RDONLY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)
        manifest = JiraTrialObservationSpoolManifestV2(
            authority=self._authority,
            capture_digest=self._capture_manifest.capture_digest,
            record_count=len(identities),
            record_identity_digests=tuple(identities),
            record_wire_digests=tuple(wire_digests),
            spool_digest=spool_digest.hexdigest(),
            skips=canonical_skips,
            truncations=canonical_truncations,
        )
        _atomic_write(manifest_path, _canonical(manifest))
        return manifest

    def _manifest(self) -> JiraTrialObservationSpoolManifestV2:
        path = self._root / "manifest.json"
        if not path.is_file():
            raise TrialSpoolConflict("trial observation spool is not sealed")
        try:
            return JiraTrialObservationSpoolManifestV2.model_validate_json(
                path.read_bytes(), strict=True
            )
        except Exception as error:
            raise TrialSpoolConflict("trial spool manifest is malformed") from error

    def verified_manifest(self) -> JiraTrialObservationSpoolManifestV2:
        manifest = self._manifest()
        self._verify(manifest)
        return manifest

    def _verify(self, manifest: JiraTrialObservationSpoolManifestV2) -> Path:
        if manifest.authority != self._authority:
            raise TrialSpoolConflict("trial spool manifest authority does not match")
        if manifest.capture_digest != self._capture_manifest.capture_digest:
            raise TrialSpoolConflict("trial spool manifest capture does not match")
        path = self._root / manifest.spool_filename
        if _file_digest(path) != manifest.spool_digest:
            raise TrialSpoolConflict("trial observation spool digest does not match")
        return path

    def iter_verified(self) -> Iterator[NormalizedObservationV2]:
        manifest = self._manifest()
        path = self._verify(manifest)
        count = 0
        with path.open("rb") as stream:
            while prefix := stream.read(8):
                if len(prefix) != 8:
                    raise TrialSpoolConflict("trial observation spool has a truncated length")
                length = struct.unpack(">Q", prefix)[0]
                if length > 268_435_456:
                    raise TrialSpoolConflict("trial observation record exceeds byte bound")
                record = stream.read(length)
                if len(record) != length:
                    raise TrialSpoolConflict("trial observation spool has a truncated record")
                if count >= manifest.record_count:
                    raise TrialSpoolConflict("trial observation spool exceeds manifest count")
                value = deserialize_normalized_observation_v2(record)
                self._assert_observation_authority(value)
                if (
                    observation_identity_digest_v2(value) != manifest.record_identity_digests[count]
                    or hashlib.sha256(record).hexdigest() != manifest.record_wire_digests[count]
                ):
                    raise TrialSpoolConflict(
                        "trial observation spool records do not match manifest"
                    )
                count += 1
                yield value
        if count != manifest.record_count:
            raise TrialSpoolConflict("trial observation spool record count does not match manifest")

    def read_verified(self) -> tuple[NormalizedObservationV2, ...]:
        return tuple(self.iter_verified())
