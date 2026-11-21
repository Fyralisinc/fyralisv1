"""Optional Notion webhook custody configuration; provider pins come from guided setup."""

from pathlib import Path

from pydantic import field_validator

from fyralis.app.source_onboarding_credential_custody import KubernetesSecretTargetV1
from fyralis.foundation import Contract


class NotionWebhookRuntimeConfigV1(Contract):
    state_directory: Path
    secret_target: KubernetesSecretTargetV1
    secret_mount_root: Path

    @field_validator("state_directory", "secret_mount_root")
    @classmethod
    def protected_absolute_directory(cls, value: Path) -> Path:
        if not value.is_absolute() or value.is_symlink():
            raise ValueError("Notion webhook directories must be absolute and not symlinks")
        return value

    @field_validator("state_directory")
    @classmethod
    def state_is_private(cls, value: Path) -> Path:
        if value.exists() and (not value.is_dir() or value.stat().st_mode & 0o077):
            raise ValueError("Notion webhook state directory must be protected")
        return value
