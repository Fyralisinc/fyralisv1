"""Activate and verify the local Slack/Notion company-trial handoff."""

from __future__ import annotations

import argparse
import getpass
import json
import os
import shutil
import sys
from collections.abc import Sequence
from pathlib import Path

import psycopg
from pydantic import SecretStr, ValidationError

from fyralis.app.migrations import load_migration_bundle
from fyralis.app.source_onboarding import (
    build_notion_trial_configuration,
    build_slack_trial_configuration,
    write_private_contract,
)
from fyralis.app.trial_onboarding_oauth import (
    NOTION_TOKEN_VARIABLE,
    SLACK_TOKEN_VARIABLE,
    TrialOAuthError,
    TrialSecretStore,
)
from fyralis.connectors import (
    NotionDiscoveryClientV1,
    NotionDiscoveryConfigV1,
    NotionDiscoveryResultV1,
    SlackDiscoveryClientV1,
    SlackDiscoveryConfigV1,
    SlackDiscoveryResultV1,
    SourceHttpLimitsV1,
    SourceRuntimeCredentialV1,
)
from fyralis.connectors.notion import NotionInstallationConfigV1
from fyralis.connectors.slack import SlackInstallationConfigV1
from fyralis.foundation import TenantId

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
PASSPHRASE_REFERENCE = "FYRALIS_TRIAL_VAULT_PASSPHRASE"


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    discover = commands.add_parser(
        "discover", help="read provider-visible Slack/Notion inventory using encrypted credentials"
    )
    discover.add_argument("--credential-vault", type=Path, required=True)
    discover.add_argument("--vault-passphrase-reference", default=PASSPHRASE_REFERENCE)
    discover.add_argument("--output-directory", type=Path, required=True)
    discover.add_argument("--acknowledge-live-provider-read", action="store_true")
    configure = commands.add_parser(
        "configure", help="turn reviewed token-free inventories into disabled source selections"
    )
    configure.add_argument("--slack-inventory", type=Path, required=True)
    configure.add_argument("--notion-inventory", type=Path, required=True)
    configure.add_argument("--slack-conversation-id", action="append", required=True)
    configure.add_argument("--notion-page-id", action="append", required=True)
    configure.add_argument("--tenant-id", required=True)
    configure.add_argument("--installation-generation", type=int, default=1)
    configure.add_argument("--slack-oldest-timestamp", required=True)
    configure.add_argument("--output-directory", type=Path, required=True)
    activate = commands.add_parser(
        "activate", help="write enabled copies of two reviewed, disabled source selections"
    )
    activate.add_argument("--slack-input", type=Path, required=True)
    activate.add_argument("--notion-input", type=Path, required=True)
    activate.add_argument("--output-directory", type=Path, required=True)
    activate.add_argument("--acknowledge-company-read", action="store_true")
    doctor = commands.add_parser(
        "doctor", help="fail closed unless the company-trial host is ready to capture"
    )
    doctor.add_argument("--slack-configuration", type=Path, required=True)
    doctor.add_argument("--notion-configuration", type=Path, required=True)
    doctor.add_argument("--credential-vault", type=Path, required=True)
    doctor.add_argument("--vault-passphrase-reference", default=PASSPHRASE_REFERENCE)
    doctor.add_argument("--database-url-env", required=True)
    doctor.add_argument("--trial-root", type=Path, required=True)
    doctor.add_argument("--minimum-free-gib", type=float, default=20.0)
    doctor.add_argument("--require-live-think", action="store_true")
    return parser


def _read_contract(path: Path, contract):  # type: ignore[no-untyped-def]
    if path.is_symlink() or not path.is_file() or path.stat().st_mode & 0o077:
        raise ValueError("protected trial input is missing or has broad permissions")
    if REPOSITORY_ROOT in path.parents:
        raise ValueError("protected trial input must be outside the repository")
    raw = path.read_bytes()
    if len(raw) > 1_048_576:
        raise ValueError("source configuration exceeded byte bound")
    return contract.model_validate_json(raw, strict=True)


def _external_output_directory(path: Path) -> None:
    if not path.is_absolute() or REPOSITORY_ROOT in path.parents:
        raise ValueError("trial output must be outside the repository")


def _external_credential_vault(path: Path) -> None:
    if not path.is_absolute() or path == REPOSITORY_ROOT or REPOSITORY_ROOT in path.parents:
        raise ValueError("credential vault must be outside the repository")


def _discover(args: argparse.Namespace) -> None:
    if not args.acknowledge_live_provider_read:
        raise ValueError("live provider read was not acknowledged")
    _external_output_directory(args.output_directory)
    _external_credential_vault(args.credential_vault)
    vault = TrialSecretStore(
        args.credential_vault,
        passphrase=_vault_passphrase(args.vault_passphrase_reference),
    )
    slack = SlackDiscoveryClientV1(
        SlackDiscoveryConfigV1(
            base_url="https://slack.com",
            include_private_channels=True,
            include_direct_messages=True,
            http_limits=SourceHttpLimitsV1(),
        ),
        SourceRuntimeCredentialV1(secret=vault.resolve(SLACK_TOKEN_VARIABLE)),
    ).discover()
    notion = NotionDiscoveryClientV1(
        NotionDiscoveryConfigV1(
            base_url="https://api.notion.com",
            notion_version="2022-06-28",
            http_limits=SourceHttpLimitsV1(),
        ),
        SourceRuntimeCredentialV1(secret=vault.resolve(NOTION_TOKEN_VARIABLE)),
    ).discover()
    write_private_contract(args.output_directory / "slack-inventory.json", slack)
    write_private_contract(args.output_directory / "notion-inventory.json", notion)


def _configure(args: argparse.Namespace) -> None:
    _external_output_directory(args.output_directory)
    slack_inventory = _read_contract(args.slack_inventory, SlackDiscoveryResultV1)
    notion_inventory = _read_contract(args.notion_inventory, NotionDiscoveryResultV1)
    tenant_id = TenantId(args.tenant_id)
    slack = build_slack_trial_configuration(
        slack_inventory,
        selected_conversation_ids=frozenset(args.slack_conversation_id),
        tenant_id=tenant_id,
        source_instance_id=f"trial-slack-{slack_inventory.workspace_id}",
        connector_installation_id=f"trial-slack-{slack_inventory.workspace_id}",
        installation_generation=args.installation_generation,
        credential_variable_name=SLACK_TOKEN_VARIABLE,
        oldest_timestamp=args.slack_oldest_timestamp,
        base_url="https://slack.com",
    )
    slack = slack.model_copy(
        update={
            "limits": slack.limits.model_copy(
                update={
                    "acquisition_workers": 4,
                    "max_inventory_pages": 10_000,
                    "max_pages_per_resource": 100_000,
                    "max_messages": 10_000_000,
                    "max_requests": 10_000_000,
                }
            )
        }
    )
    notion = build_notion_trial_configuration(
        notion_inventory,
        selected_page_ids=frozenset(args.notion_page_id),
        tenant_id=tenant_id,
        source_instance_id=f"trial-notion-{notion_inventory.workspace_identity}",
        connector_installation_id=f"trial-notion-{notion_inventory.workspace_identity}",
        installation_generation=args.installation_generation,
        credential_variable_name=NOTION_TOKEN_VARIABLE,
        base_url="https://api.notion.com",
        notion_version="2022-06-28",
    )
    notion = notion.model_copy(
        update={
            "limits": notion.limits.model_copy(
                update={
                    "acquisition_workers": 2,
                    "max_pages": 100_000,
                    "max_block_pages": 1_000_000,
                    "max_blocks": 10_000_000,
                    "max_requests": 10_000_000,
                }
            ),
            "http_limits": notion.http_limits.model_copy(
                update={"minimum_request_interval_milliseconds": 350}
            ),
        }
    )
    write_private_contract(args.output_directory / "slack-installation.json", slack)
    write_private_contract(args.output_directory / "notion-installation.json", notion)


def _activate(args: argparse.Namespace) -> None:
    if not args.acknowledge_company_read:
        raise ValueError("company read was not acknowledged")
    slack = _read_contract(args.slack_input, SlackInstallationConfigV1)
    notion = _read_contract(args.notion_input, NotionInstallationConfigV1)
    if slack.enabled or notion.enabled:
        raise ValueError("activation input must remain disabled")
    if slack.tenant_id != notion.tenant_id:
        raise ValueError("source selections target different tenants")
    output = args.output_directory
    if not output.is_absolute() or REPOSITORY_ROOT in output.parents:
        raise ValueError("active source configuration must be outside the repository")
    write_private_contract(
        output / "slack-installation.json",
        slack.model_copy(update={"enabled": True}),
    )
    write_private_contract(
        output / "notion-installation.json",
        notion.model_copy(update={"enabled": True}),
    )


def _vault_passphrase(reference: str) -> SecretStr:
    value = os.environ.get(reference)
    if not value:
        value = getpass.getpass("Trial credential-vault passphrase: ")
    return SecretStr(value)


def _protected_trial_root(path: Path, minimum_free_gib: float) -> None:
    if minimum_free_gib < 0:
        raise ValueError("minimum free space cannot be negative")
    if not path.is_absolute() or path == REPOSITORY_ROOT or REPOSITORY_ROOT in path.parents:
        raise ValueError("trial data root must be outside the repository")
    path.mkdir(parents=True, exist_ok=True)
    if path.is_symlink() or not path.is_dir():
        raise ValueError("trial data root is invalid")
    path.chmod(0o700)
    if path.stat().st_mode & 0o077:
        raise ValueError("trial data root permissions are too broad")
    minimum_bytes = int(minimum_free_gib * 1024**3)
    if shutil.disk_usage(path).free < minimum_bytes:
        raise ValueError("trial data root has insufficient free space")


def _database_check(database_url: str) -> None:
    bundle = load_migration_bundle()
    expected = {
        (component.name, migration): bundle.file_digests[migration]
        for component in bundle.components
        for migration in component.migrations
    }
    with psycopg.connect(database_url) as connection:
        rows = connection.execute(
            """
            SELECT component, migration_id, checksum
            FROM fyralis_migrations.applied_migrations
            """
        ).fetchall()
        actual = {(str(row[0]), str(row[1])): str(row[2]) for row in rows}
        if actual != expected:
            raise ValueError("database does not have the exact repository migration set")
        vector = connection.execute(
            "SELECT extversion FROM pg_extension WHERE extname = 'vector'"
        ).fetchone()
        if vector is None or tuple(int(part) for part in vector[0].split(".")) < (0, 8, 0):
            raise ValueError("database requires pgvector 0.8 or newer")
        counts = connection.execute(
            """
            SELECT
                (SELECT count(*) FROM evidence.items),
                (SELECT count(*) FROM objects.objects),
                (SELECT count(*) FROM semantic_runs.runs)
            """
        ).fetchone()
        if counts is None or any(int(value) != 0 for value in counts):
            raise ValueError("company trial database is not empty")


def _doctor(args: argparse.Namespace) -> dict[str, object]:
    if sys.version_info[:2] != (3, 12):
        raise ValueError("company trial requires Python 3.12")
    slack = _read_contract(args.slack_configuration, SlackInstallationConfigV1)
    notion = _read_contract(args.notion_configuration, NotionInstallationConfigV1)
    if not slack.enabled or not notion.enabled:
        raise ValueError("both source configurations must be explicitly enabled")
    if slack.base_url != "https://slack.com" or notion.base_url != "https://api.notion.com":
        raise ValueError("company capture requires the exact official provider origins")
    if slack.tenant_id != notion.tenant_id:
        raise ValueError("source configurations target different tenants")
    if shutil.which("gpg") is None:
        raise ValueError("GPG is required for the encrypted credential vault")
    if args.require_live_think and shutil.which("codex") is None:
        raise ValueError("Codex CLI is required for the selected live Think stage")
    _protected_trial_root(args.trial_root, args.minimum_free_gib)
    _external_credential_vault(args.credential_vault)
    vault = TrialSecretStore(
        args.credential_vault,
        passphrase=_vault_passphrase(args.vault_passphrase_reference),
    )
    available = frozenset(vault.variable_names())
    required = {
        slack.credential_reference.variable_name,
        notion.credential_reference.variable_name,
    }
    if not required <= available:
        raise ValueError("credential vault is missing a configured provider credential")
    database_url = os.environ.get(args.database_url_env)
    if not database_url:
        raise ValueError("database URL reference is not available")
    _database_check(database_url)
    return {
        "database": "empty_and_migrated",
        "live_think_executable": "required" if args.require_live_think else "not_requested",
        "provider_credentials": "available_encrypted",
        "provider_origins": "official",
        "schema_version": "company-trial-handoff-doctor-v1",
        "status": "ready",
        "tenant_id": str(slack.tenant_id),
    }


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.command == "discover":
            _discover(args)
            print("provider inventory written: credentials_logged=false")
        elif args.command == "configure":
            _configure(args)
            print("disabled company source selections written: credentials_logged=false")
        elif args.command == "activate":
            _activate(args)
            print("company source selections activated: credentials_logged=false")
        else:
            print(json.dumps(_doctor(args), sort_keys=True, separators=(",", ":")))
        return 0
    except (OSError, psycopg.Error, TrialOAuthError, ValidationError, ValueError):
        print("company trial handoff check failed safely")
        return 78


if __name__ == "__main__":
    raise SystemExit(main())
