from __future__ import annotations

import argparse
import hashlib
import json
import os
import stat
import sys
import tempfile
from pathlib import Path

from pydantic import SecretStr, ValidationError, field_validator, model_validator

from fyralis.connectors.gmail import GmailAcquisitionError, GmailInstallationConfigV1
from fyralis.connectors.google_calendar import (
    GoogleCalendarAcquisitionError,
    GoogleCalendarInstallationConfigV1,
)
from fyralis.connectors.google_drive import (
    GoogleDriveAcquisitionError,
    GoogleDriveProviderFreeConfigV1,
)
from fyralis.connectors.google_workspace import (
    GoogleWorkspaceDirectoryError,
    GoogleWorkspaceDirectoryInventoryV1,
    GoogleWorkspaceDwdAuthorityV1,
    GoogleWorkspaceDwdError,
    GoogleWorkspaceDwdTokenIssuerV1,
    gmail_dwd_client_v1,
    google_calendar_dwd_client_v1,
    google_drive_dwd_client_v1,
    google_workspace_directory_dwd_client_v1,
)
from fyralis.foundation import Contract

_REPOSITORY_ROOT = Path(__file__).resolve().parents[1]


class GoogleWorkspaceDwdSpammerQualificationConfigV1(Contract):
    authority: GoogleWorkspaceDwdAuthorityV1
    directory_base_url: str
    directory_customer_id: str
    administrator_subject: str
    gmail: GmailInstallationConfigV1
    calendar: GoogleCalendarInstallationConfigV1
    drive: GoogleDriveProviderFreeConfigV1

    @field_validator("administrator_subject")
    @classmethod
    def administrator_is_approved(cls, value: str) -> str:
        return value.casefold()

    @model_validator(mode="after")
    def one_tenant_and_selected_administrator(
        self,
    ) -> GoogleWorkspaceDwdSpammerQualificationConfigV1:
        tenant = self.authority.tenant_id
        if (
            self.gmail.tenant_id != tenant
            or self.calendar.tenant_id != tenant
            or self.drive.authority.tenant_id != tenant
        ):
            raise ValueError("Google Workspace qualification tenants differ")
        if self.administrator_subject not in self.authority.allowed_subjects:
            raise ValueError("Directory administrator is outside DWD authority")
        return self


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Qualify one strict V1 Google Workspace DWD path against local mocks"
    )
    parser.add_argument("--configuration", type=Path, required=True)
    parser.add_argument("--service-account-key", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--acknowledge-provider-free-read", action="store_true")
    return parser


def _private_file(path: Path, *, label: str) -> bytes:
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"{label} is unavailable")
    resolved = path.resolve()
    if stat.S_IMODE(resolved.stat().st_mode) & 0o077:
        raise ValueError(f"{label} permissions are too broad")
    return resolved.read_bytes()


def _configuration(path: Path) -> tuple[GoogleWorkspaceDwdSpammerQualificationConfigV1, bytes]:
    raw = _private_file(path, label="DWD qualification configuration")
    try:
        return (
            GoogleWorkspaceDwdSpammerQualificationConfigV1.model_validate_json(raw, strict=True),
            raw,
        )
    except ValidationError as error:
        raise ValueError("DWD qualification configuration is malformed") from error


def _output(path: Path) -> Path:
    if path.is_symlink():
        raise ValueError("DWD qualification output cannot be a symlink")
    resolved = path.resolve()
    if resolved == _REPOSITORY_ROOT or _REPOSITORY_ROOT in resolved.parents:
        raise ValueError("DWD qualification output must be outside the repository")
    resolved.parent.mkdir(parents=True, exist_ok=True)
    resolved.parent.chmod(0o700)
    return resolved


def _canonical(value: object) -> bytes:
    return (
        json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode()


def _write_once(path: Path, content: bytes) -> None:
    if path.exists():
        if path.is_symlink() or path.read_bytes() != content:
            raise ValueError("DWD qualification receipt contains different bytes")
        path.chmod(0o600)
        return
    descriptor, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        path.chmod(0o600)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def _selected_subjects(
    configuration: GoogleWorkspaceDwdSpammerQualificationConfigV1,
) -> tuple[str, ...]:
    subjects = {item.email_address for item in configuration.gmail.selected_mailboxes}
    subjects.update(item.email_address for item in configuration.calendar.selected_subjects)
    return tuple(sorted(subjects))


def _validate_directory_selection(
    inventory: GoogleWorkspaceDirectoryInventoryV1,
    selected_subjects: tuple[str, ...],
) -> None:
    by_email = {item.primary_email: item for item in inventory.users}
    for subject in selected_subjects:
        user = by_email.get(subject)
        if user is None:
            raise ValueError("selected Google Workspace subject is absent from Directory")
        if user.suspended or user.archived:
            raise ValueError("selected Google Workspace subject is not active")


def _qualify(
    configuration: GoogleWorkspaceDwdSpammerQualificationConfigV1,
    raw_configuration: bytes,
    key: SecretStr,
) -> dict[str, object]:
    issuer = GoogleWorkspaceDwdTokenIssuerV1(
        configuration.authority,
        key_loader=lambda _: key,
        current_authority=lambda: configuration.authority,
    )
    directory = google_workspace_directory_dwd_client_v1(
        base_url=configuration.directory_base_url,
        customer_id=configuration.directory_customer_id,
        administrator_subject=configuration.administrator_subject,
        issuer=issuer,
    )
    inventory = directory.discover_users()
    selected_subjects = _selected_subjects(configuration)
    _validate_directory_selection(inventory, selected_subjects)

    gmail_messages = 0
    for mailbox in configuration.gmail.selected_mailboxes:
        gmail_client = gmail_dwd_client_v1(configuration.gmail, mailbox.email_address, issuer)
        gmail_client.verify_mailbox(mailbox.email_address)
        gmail_messages += len(gmail_client.list_messages_page(mailbox.email_address).messages)

    calendar_entries = 0
    for subject in configuration.calendar.selected_subjects:
        calendar_client = google_calendar_dwd_client_v1(
            configuration.calendar, subject.email_address, issuer
        )
        calendar_entries += len(
            calendar_client.list_calendar_list_page(subject.email_address).entries
        )

    drive_files = 0
    drive_client = google_drive_dwd_client_v1(
        configuration.drive,
        configuration.administrator_subject,
        issuer,
        current_authority=lambda: configuration.drive.authority,
    )
    for root in configuration.drive.authority.selected_roots:
        stable = drive_client.crawl_selected_root_consistently(root.root_file_id)
        drive_files += stable.inventory.file_count

    active_users = sum(not item.suspended and not item.archived for item in inventory.users)
    return {
        "schema_version": "google-workspace-dwd-spammer-qualification-v1",
        "configuration_sha256": hashlib.sha256(raw_configuration).hexdigest(),
        "tenant_id": configuration.authority.tenant_id,
        "authority_id": configuration.authority.authority_id,
        "authority_generation": configuration.authority.authority_generation,
        "directory_pages": inventory.page_count,
        "directory_users": len(inventory.users),
        "directory_active_users": active_users,
        "selected_subjects": len(selected_subjects),
        "selected_subjects_sha256": hashlib.sha256(
            "\n".join(selected_subjects).encode()
        ).hexdigest(),
        "gmail_first_page_messages": gmail_messages,
        "calendar_first_page_entries": calendar_entries,
        "drive_inventory_files": drive_files,
        "canonical_evidence_written": False,
        "model_egress": False,
        "think_activated": False,
        "production_activation": False,
    }


def main() -> int:
    args = _parser().parse_args()
    try:
        if not args.acknowledge_provider_free_read:
            raise ValueError("provider-free DWD read was not acknowledged")
        configuration, raw_configuration = _configuration(args.configuration)
        key_raw = _private_file(args.service_account_key, label="DWD service-account key")
        receipt = _qualify(configuration, raw_configuration, SecretStr(key_raw.decode("utf-8")))
        output = _output(args.output)
        _write_once(output, _canonical(receipt))
        print(
            "Google Workspace DWD provider-free qualification passed: "
            f"users={receipt['directory_users']} "
            f"gmail_first_page={receipt['gmail_first_page_messages']} "
            f"calendar_first_page={receipt['calendar_first_page_entries']} "
            f"drive_files={receipt['drive_inventory_files']}"
        )
        return 0
    except (
        GmailAcquisitionError,
        GoogleCalendarAcquisitionError,
        GoogleDriveAcquisitionError,
        GoogleWorkspaceDirectoryError,
        GoogleWorkspaceDwdError,
        UnicodeDecodeError,
        ValueError,
        OSError,
    ) as error:
        print(f"Google Workspace DWD qualification failed safely: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
