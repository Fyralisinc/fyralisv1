"""Source/configuration/build-bound native Work proof; never grants model or account authority."""

import hashlib
from pathlib import Path
from typing import Literal

from pydantic import Field, model_validator

from fyralis.foundation import Contract
from scripts.company_release import WorkQualification, manifest_digest
from scripts.qualify_unfamiliar_company_work import environment_manifest, source_file_manifest

ROOT = Path(__file__).resolve().parents[1]
LEGACY_REQUIRED = frozenset(
    {
        "authority",
        "reconciliation",
        "scans",
        "controls",
        "context",
        "knowledge",
        "decisions",
        "one_off",
        "tools",
        "replies_maintenance",
        "reuse",
        "origins_access",
        "contracts_build",
        "retirement",
        "browser",
    }
)
REQUIRED = LEGACY_REQUIRED | {"goal_completion"}


def work_file_manifest(*, static_root: Path | None = None) -> dict[str, str]:
    result = source_file_manifest(ROOT)
    for directory in (
        "tests/product",
        "tests/capabilities",
        "plugins/web/client/src",
        "plugins/web/client/dist",
        "plugins/web/client/public",
    ):
        base = (
            static_root
            if directory == "plugins/web/client/dist" and static_root is not None
            else ROOT / directory
        )
        for path in base.rglob("*"):
            if path.is_file() and "__pycache__" not in path.parts and path.suffix != ".pyc":
                name = (Path(directory) / path.relative_to(base)).as_posix()
                result[name] = hashlib.sha256(path.read_bytes()).hexdigest()
    for name in (
        "plugins/web/client/package.json",
        "plugins/web/client/package-lock.json",
        "plugins/web/client/vite.config.ts",
    ):
        result[name] = hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
    return result


def source_manifest() -> dict[str, str]:
    return work_file_manifest() | environment_manifest()


class NativeWorkProof(Contract):
    version: Literal["work-native-g14-v1", "work-native-g15-v2"] = "work-native-g15-v2"
    run_id: str = Field(min_length=1, max_length=200)
    source_manifest: dict[str, str]
    configuration_sha256: frozenset[str] = Field(min_length=1, max_length=21)
    checks: dict[str, bool]
    evidence: dict[str, str]
    physical_model_contacts: Literal[0] = 0
    company_account_contacts: Literal[0] = 0

    @model_validator(mode="after")
    def complete_inventory(self) -> "NativeWorkProof":
        expected = LEGACY_REQUIRED if self.version == "work-native-g14-v1" else REQUIRED
        if set(self.checks) != expected or set(self.evidence) != expected:
            raise ValueError("Native Work proof has an incomplete required gate inventory")
        return self


def require_work_proof(
    path: Path,
    *,
    run_id: str,
    configuration_sha256: frozenset[str],
    manifest: dict[str, str] | None = None,
    qualification: WorkQualification | None = None,
) -> NativeWorkProof:
    proof = NativeWorkProof.model_validate_json(path.read_bytes())
    if qualification is None:
        matches = proof.source_manifest == (manifest if manifest is not None else source_manifest())
    else:
        files = {
            name: digest
            for name, digest in proof.source_manifest.items()
            if not name.startswith("@")
        }
        environment = {
            name: digest for name, digest in proof.source_manifest.items() if name.startswith("@")
        }
        matches = (
            manifest is None
            and manifest_digest(files) == qualification.work_files_sha256
            and environment == environment_manifest()
        )
    if (
        proof.version != "work-native-g15-v2"
        or proof.run_id != run_id
        or not matches
        or not configuration_sha256
        or not configuration_sha256 <= proof.configuration_sha256
        or not all(proof.checks.values())
    ):
        raise PermissionError(
            "Missing, failed, stale, foreign or differently configured Work proof blocks contact"
        )
    return proof


def config_digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()
