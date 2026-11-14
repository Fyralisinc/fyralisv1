"""Figma machine-credential onboarding through the native bounded REST contract."""

from __future__ import annotations

import hmac
from collections.abc import Callable, Mapping
from datetime import UTC, date, datetime, timedelta
from typing import Literal
from urllib.parse import unquote, urlparse

from pydantic import SecretStr

from fyralis.app.source_connection_lifecycle import SourceSecretReferenceV1
from fyralis.app.source_onboarding_machine import (
    MachineCredentialFieldV1,
    MachineCredentialProviderResultV1,
    MachineCredentialScopeV1,
)
from fyralis.connectors import (
    FigmaAuthorityV1,
    FigmaCanaryV1,
    FigmaClientV1,
    FigmaFolderDiscoveryV1,
    FigmaReadV1,
    FigmaWebhookClientV1,
    RawBroker,
    RawObjectStore,
    activate_figma_v1,
    discover_figma_folders_v1,
    read_figma_canary_v1,
)
from fyralis.foundation import SourceInstanceId, TenantId

ResolveSecret = Callable[[SourceSecretReferenceV1], SecretStr]
WriteAuthority = Callable[[FigmaAuthorityV1], None]
LoadAuthority = Callable[[], FigmaAuthorityV1]
LoadCanary = Callable[[], FigmaCanaryV1]
PersistCanary = Callable[[FigmaCanaryV1], None]
ResolveWebhookPasscode = Callable[[], SecretStr]

FIGMA_ONBOARDING_FIELDS_V1 = (
    MachineCredentialFieldV1(
        "token_kind",
        "Credential type",
        options=(
            ("plan_access_token", "Company plan access token (production)"),
            ("personal_access_token", "Personal access token (qualification only)"),
        ),
    ),
    MachineCredentialFieldV1(
        "credential_expires_on",
        "Token expiration date",
        input_type="date",
    ),
    MachineCredentialFieldV1(
        "resource_urls",
        "Figma team, folder or file URLs (comma-separated)",
        placeholder=(
            "https://www.figma.com/files/.../team/... , "
            "https://www.figma.com/design/..."
        ),
    ),
    MachineCredentialFieldV1(
        "organization_authority_confirmed",
        "I confirm these resources belong to this company and I am authorized to connect them",
        input_type="checkbox",
    ),
)


def _resource_roots(
    value: str,
) -> tuple[tuple[str, ...], tuple[str, ...], tuple[str, ...]]:
    files: set[str] = set()
    folders: set[str] = set()
    teams: set[str] = set()
    for raw in value.split(","):
        candidate = raw.strip()
        if not candidate:
            continue
        parsed = urlparse(candidate)
        if parsed.scheme != "https" or parsed.hostname not in {"figma.com", "www.figma.com"}:
            raise ValueError("Figma resources must be HTTPS figma.com URLs")
        parts = tuple(unquote(item) for item in parsed.path.split("/") if item)
        folder_index = next(
            (index for index, part in enumerate(parts) if part in {"folder", "project"}),
            None,
        )
        if folder_index is not None and len(parts) > folder_index + 1:
            folders.add(parts[folder_index + 1])
            continue
        team_index = next(
            (index for index, part in enumerate(parts) if part == "team"),
            None,
        )
        if team_index is not None and len(parts) > team_index + 1:
            teams.add(parts[team_index + 1])
            continue
        if len(parts) >= 2 and parts[0] in {"board", "design", "file", "make", "proto"}:
            files.add(parts[1])
            continue
        raise ValueError("Figma URL does not identify a supported file or folder")
    if not files and not folders and not teams:
        raise ValueError("At least one Figma team, folder or file URL is required")
    return tuple(sorted(files)), tuple(sorted(folders)), tuple(sorted(teams))


class FigmaMachineCredentialOperationsV1:
    """Admin-attested organization plus credential-backed selected-root reads."""

    def __init__(
        self,
        *,
        tenant_id: str,
        source_instance_id: str,
        connector_installation_id: str,
        installation_generation: int,
        required_compartments: frozenset[str],
        resolve_secret: ResolveSecret,
        write_disabled: WriteAuthority,
        write_enabled: WriteAuthority,
        load_disabled: LoadAuthority | None = None,
        load_canary: LoadCanary | None = None,
        persist_canary: PersistCanary | None = None,
        objects: RawObjectStore,
        broker: RawBroker,
        operator_id: str,
        cycle_id: str,
        webhook_endpoint: str,
        webhook_passcode_reference: str,
        resolve_webhook_passcode: ResolveWebhookPasscode,
        resolve_projected_webhook_passcode: ResolveWebhookPasscode,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._tenant_id = tenant_id
        self._source_instance_id = source_instance_id
        self._connector_installation_id = connector_installation_id
        self._generation = installation_generation
        self._required_compartments = required_compartments
        self._resolve_secret = resolve_secret
        self._write_disabled = write_disabled
        self._write_enabled = write_enabled
        self._load_disabled = load_disabled
        self._load_canary = load_canary
        self._persist_canary = persist_canary
        self._objects = objects
        self._broker = broker
        self._operator_id = operator_id
        self._cycle_id = cycle_id
        self._webhook_endpoint = webhook_endpoint
        self._webhook_passcode_reference = webhook_passcode_reference
        self._resolve_webhook_passcode = resolve_webhook_passcode
        self._resolve_projected_webhook_passcode = resolve_projected_webhook_passcode
        self._now = now
        self._authority: FigmaAuthorityV1 | None = None
        self._canary: FigmaCanaryV1 | None = None

    def recover(
        self,
        reference: SourceSecretReferenceV1,
        values: Mapping[str, str],
        authority_reference: str,
        scope_ids: tuple[str, ...],
        canary_item_count: int | None,
    ) -> None:
        if not scope_ids:
            return
        files = tuple(
            item.removeprefix("file:") for item in scope_ids if item.startswith("file:")
        )
        folders = tuple(
            item.removeprefix("project:")
            for item in scope_ids
            if item.startswith("project:")
        )
        self._authority = self._authority_from(
            reference,
            values,
            files=files,
            folders=folders,
        )
        selected = self._selected(authority_reference, scope_ids)
        if self._load_disabled is None:
            raise ValueError("Figma reviewed disabled authority is unavailable")
        loaded = self._load_disabled()
        if loaded.model_copy(
            update={"webhook_ids": (), "webhook_passcode_reference": None}
        ) != selected:
            raise ValueError("Figma reviewed disabled authority is unavailable")
        self._authority = loaded
        if canary_item_count is not None:
            if self._load_canary is None or canary_item_count != 1:
                raise ValueError("Figma reviewed canary receipt is unavailable")
            self._canary = self._load_canary()

    def verify(
        self, reference: SourceSecretReferenceV1, values: Mapping[str, str]
    ) -> MachineCredentialProviderResultV1:
        files, explicit_folders, teams = _resource_roots(values["resource_urls"])
        discovery = (
            discover_figma_folders_v1(
                self._resolve_secret(reference),
                team_ids=teams,
                folder_ids=explicit_folders,
            )
            if teams or explicit_folders
            else FigmaFolderDiscoveryV1(folders=())
        )
        folder_names = {item.folder_id: item.name for item in discovery.folders}
        folders = tuple(sorted(folder_names))
        authority = self._authority_from(
            reference,
            values,
            files=files,
            folders=folders,
        )
        enabled = authority.model_copy(update={"enabled": True})
        read = FigmaReadV1(
            kind="file" if authority.file_keys else "project",
            resource_id=authority.file_keys[0] if authority.file_keys else authority.project_ids[0],
            cycle_id=self._cycle_id,
        )
        FigmaClientV1(enabled, lambda _reference: self._resolve_secret(reference)).read(read)
        self._authority = authority
        scopes = tuple(
            sorted(
                (
                    *(
                        MachineCredentialScopeV1(f"file:{item}", f"File {item}")
                        for item in authority.file_keys
                    ),
                    *(
                        MachineCredentialScopeV1(
                            f"project:{item}",
                            f"Folder {folder_names.get(item, item)}",
                        )
                        for item in authority.project_ids
                    ),
                ),
                key=lambda item: item.scope_id,
            )
        )
        return MachineCredentialProviderResultV1(
            authority_reference=f"organization:{authority.organization_id}", scopes=scopes
        )

    def bind_scope(
        self,
        _reference: SourceSecretReferenceV1,
        authority_reference: str,
        scope_ids: tuple[str, ...],
        _values: Mapping[str, str],
    ) -> None:
        selected = self._selected(authority_reference, scope_ids)
        subscriptions = FigmaWebhookClientV1(
            self._resolve_secret(_reference)
        ).ensure_paused(
            selected,
            endpoint=self._webhook_endpoint,
            passcode=self._resolve_webhook_passcode(),
        )
        prepared = selected.model_copy(
            update={
                "webhook_ids": tuple(item.webhook_id for item in subscriptions),
                "webhook_passcode_reference": self._webhook_passcode_reference,
            }
        )
        self._authority = prepared
        self._write_disabled(prepared)

    def run_canary(
        self,
        reference: SourceSecretReferenceV1,
        authority_reference: str,
        scope_ids: tuple[str, ...],
        item_limit: int,
    ) -> int:
        authority = self._selected(authority_reference, scope_ids)
        self._canary = read_figma_canary_v1(
            authority,
            lambda _reference: self._resolve_secret(reference),
            cycle_id=self._cycle_id,
            captured_at=self._now(),
            objects=self._objects,
            broker=self._broker,
        )
        if self._persist_canary is None:
            raise ValueError("Figma canary receipt persistence is required")
        self._persist_canary(self._canary)
        return min(1, item_limit)

    def activate(
        self,
        _reference: SourceSecretReferenceV1,
        authority_reference: str,
        scope_ids: tuple[str, ...],
    ) -> None:
        authority = self._selected(authority_reference, scope_ids)
        if self._canary is None:
            raise ValueError("Figma activation requires its reviewed canary")
        expected = self._resolve_webhook_passcode().get_secret_value()
        projected = self._resolve_projected_webhook_passcode().get_secret_value()
        if not expected or not hmac.compare_digest(expected.encode(), projected.encode()):
            raise ValueError("Figma webhook passcode projection is not ready")
        FigmaWebhookClientV1(self._resolve_secret(_reference)).activate(
            authority, endpoint=self._webhook_endpoint
        )
        self._write_enabled(
            activate_figma_v1(authority, self._canary, operator_id=self._operator_id)
        )

    def disconnect(
        self,
        reference: SourceSecretReferenceV1,
        authority_reference: str,
        scope_ids: tuple[str, ...],
    ) -> None:
        authority = self._selected(authority_reference, scope_ids)
        FigmaWebhookClientV1(self._resolve_secret(reference)).delete(
            authority, endpoint=self._webhook_endpoint
        )

    def _authority_from(
        self,
        reference: SourceSecretReferenceV1,
        values: Mapping[str, str],
        *,
        files: tuple[str, ...],
        folders: tuple[str, ...],
    ) -> FigmaAuthorityV1:
        if values["organization_authority_confirmed"] != "yes":
            raise ValueError("Figma organization authority must be confirmed")
        try:
            expires_on = date.fromisoformat(values["credential_expires_on"])
        except ValueError:
            raise ValueError("Figma token expiration date is invalid") from None
        if expires_on <= self._now().date():
            raise ValueError("Figma token must remain valid after onboarding")
        raw_token_kind = values["token_kind"]
        token_kind: Literal["plan_access_token", "personal_access_token"]
        if raw_token_kind == "plan_access_token":
            token_kind = "plan_access_token"
        elif raw_token_kind == "personal_access_token":
            token_kind = "personal_access_token"
        else:
            raise ValueError("Figma credential type is unsupported")
        maximum_lifetime = 366 if token_kind == "plan_access_token" else 90
        if expires_on > self._now().date() + timedelta(days=maximum_lifetime):
            raise ValueError("Figma token expiration exceeds its supported lifetime")
        scopes: tuple[Literal["file_content:read", "folders:read"], ...] = (
            ("file_content:read", "folders:read") if folders else ("file_content:read",)
        )
        return FigmaAuthorityV1(
            tenant_id=TenantId(self._tenant_id),
            source_instance_id=SourceInstanceId(self._source_instance_id),
            connector_installation_id=self._connector_installation_id,
            installation_generation=self._generation,
            organization_id=self._tenant_id,
            organization_attestation_reference=(
                f"attestation:source-onboarding/{self._operator_id}"
            ),
            credential_reference=reference.secret_id,
            token_kind=token_kind,
            credential_expires_on=expires_on,
            file_keys=files,
            project_ids=folders,
            selected_scopes=scopes,
            required_compartments=self._required_compartments,
        )

    def _selected(self, authority_reference: str, scope_ids: tuple[str, ...]) -> FigmaAuthorityV1:
        authority = self._authority
        if authority is None or authority_reference != f"organization:{authority.organization_id}":
            raise ValueError("Figma organization authority changed")
        available = {
            **{f"file:{item}": ("file", item) for item in authority.file_keys},
            **{f"project:{item}": ("project", item) for item in authority.project_ids},
        }
        if not scope_ids or not set(scope_ids) <= set(available):
            raise ValueError("Figma selection is outside the verified roots")
        files = tuple(
            value for key, (kind, value) in available.items() if key in scope_ids and kind == "file"
        )
        projects = tuple(
            value
            for key, (kind, value) in available.items()
            if key in scope_ids and kind == "project"
        )
        scopes = ("file_content:read", "folders:read") if projects else ("file_content:read",)
        return authority.model_copy(
            update={"file_keys": files, "project_ids": projects, "selected_scopes": scopes}
        )


__all__ = ["FIGMA_ONBOARDING_FIELDS_V1", "FigmaMachineCredentialOperationsV1"]
