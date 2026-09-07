"""Discover, configure, activate, and diagnose the temporary Jira Cloud trial."""

from __future__ import annotations

import argparse
import getpass
import json
import os
from collections.abc import Sequence
from pathlib import Path
from urllib.parse import urlsplit

from pydantic import SecretStr, ValidationError

from fyralis.app.source_onboarding import (
    TrialOnboardingError,
    build_jira_cloud_trial_configuration,
    write_private_contract,
)
from fyralis.app.trial_onboarding_oauth import (
    JIRA_TOKEN_VARIABLE,
    TrialOAuthError,
    TrialSecretStore,
)
from fyralis.connectors import (
    JiraAcquisitionError,
    JiraCloudDiscoveryClientV1,
    JiraCloudDiscoveryConfigV1,
    JiraCloudDiscoveryResultV1,
    JiraCloudTrialInstallationConfigV1,
    SourceHttpLimitsV1,
    SourceRuntimeCredentialV1,
)

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
PASSPHRASE_REFERENCE = "FYRALIS_TRIAL_VAULT_PASSPHRASE"


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    discover = commands.add_parser("discover", help="discover visible Jira Cloud Projects")
    discover.add_argument("--site-url", required=True)
    discover.add_argument("--account-email", required=True)
    discover.add_argument("--credential-vault", type=Path, required=True)
    discover.add_argument("--vault-passphrase-reference", default=PASSPHRASE_REFERENCE)
    discover.add_argument("--output-directory", type=Path, required=True)
    discover.add_argument("--acknowledge-live-provider-read", action="store_true")
    configure = commands.add_parser("configure", help="write a disabled reviewed Jira selection")
    configure.add_argument("--inventory", type=Path, required=True)
    configure.add_argument("--project-id", action="append", required=True)
    configure.add_argument("--tenant-id", required=True)
    configure.add_argument("--account-email", required=True)
    configure.add_argument("--installation-generation", type=int, default=1)
    configure.add_argument("--output-directory", type=Path, required=True)
    activate = commands.add_parser("activate", help="activate one reviewed Jira selection")
    activate.add_argument("--input", type=Path, required=True)
    activate.add_argument("--output-directory", type=Path, required=True)
    activate.add_argument("--acknowledge-company-read", action="store_true")
    doctor = commands.add_parser("doctor", help="check Jira trial credentials and configuration")
    doctor.add_argument("--configuration", type=Path, required=True)
    doctor.add_argument("--credential-vault", type=Path, required=True)
    doctor.add_argument("--vault-passphrase-reference", default=PASSPHRASE_REFERENCE)
    return parser


def _external(path: Path, label: str) -> None:
    if not path.is_absolute() or path == REPOSITORY_ROOT or REPOSITORY_ROOT in path.parents:
        raise ValueError(f"{label} must be outside the repository")


def _read(path: Path, contract):  # type: ignore[no-untyped-def]
    if path.is_symlink() or not path.is_file() or path.stat().st_mode & 0o077:
        raise ValueError("protected Jira trial input is missing or has broad permissions")
    _external(path, "protected Jira trial input")
    raw = path.read_bytes()
    if len(raw) > 1_048_576:
        raise ValueError("Jira trial input exceeded byte bound")
    return contract.model_validate_json(raw, strict=True)


def _passphrase(reference: str) -> SecretStr:
    value = os.environ.get(reference) or getpass.getpass("Trial credential-vault passphrase: ")
    return SecretStr(value)


def _vault(path: Path, reference: str) -> TrialSecretStore:
    _external(path, "credential vault")
    return TrialSecretStore(path, passphrase=_passphrase(reference))


def _discover(args: argparse.Namespace) -> None:
    if not args.acknowledge_live_provider_read:
        raise ValueError("live Jira read was not acknowledged")
    _external(args.output_directory, "Jira inventory output")
    vault = _vault(args.credential_vault, args.vault_passphrase_reference)
    result = JiraCloudDiscoveryClientV1(
        JiraCloudDiscoveryConfigV1(
            base_url=args.site_url,
            site_url=args.site_url,
            account_email=args.account_email,
            http_limits=SourceHttpLimitsV1(),
        ),
        SourceRuntimeCredentialV1(secret=vault.resolve(JIRA_TOKEN_VARIABLE)),
    ).discover()
    write_private_contract(args.output_directory / "jira-inventory.json", result)


def _configure(args: argparse.Namespace) -> None:
    _external(args.output_directory, "Jira configuration output")
    inventory = _read(args.inventory, JiraCloudDiscoveryResultV1)
    host = urlsplit(inventory.site_url).hostname
    if host is None:
        raise ValueError("Jira inventory site is invalid")
    configuration = build_jira_cloud_trial_configuration(
        inventory,
        selected_project_ids=frozenset(args.project_id),
        tenant_id=args.tenant_id,
        source_instance_id=f"trial-jira-{host}",
        connector_installation_id=f"trial-jira-{host}-{inventory.account_id}",
        installation_generation=args.installation_generation,
        account_email=args.account_email,
        credential_variable_name=JIRA_TOKEN_VARIABLE,
    )
    write_private_contract(args.output_directory / "jira-installation.json", configuration)


def _activate(args: argparse.Namespace) -> None:
    if not args.acknowledge_company_read:
        raise ValueError("company Jira read was not acknowledged")
    configuration = _read(args.input, JiraCloudTrialInstallationConfigV1)
    if configuration.enabled:
        raise ValueError("Jira activation input must remain disabled")
    _external(args.output_directory, "active Jira configuration output")
    write_private_contract(
        args.output_directory / "jira-installation.json",
        configuration.model_copy(update={"enabled": True}),
    )


def _doctor(args: argparse.Namespace) -> dict[str, object]:
    configuration = _read(args.configuration, JiraCloudTrialInstallationConfigV1)
    if not configuration.enabled:
        raise ValueError("Jira configuration is not active")
    vault = _vault(args.credential_vault, args.vault_passphrase_reference)
    if configuration.credential_reference.variable_name not in vault.variable_names():
        raise ValueError("credential vault is missing the Jira credential")
    return {
        "configuration": "active_and_protected",
        "credential": "available_encrypted",
        "project_count": len(configuration.allowed_project_ids),
        "provider": "jira_cloud",
        "schema_version": "jira-trial-doctor-v1",
        "status": "ready",
    }


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.command == "discover":
            _discover(args)
            print("Jira inventory written: credential_logged=false")
        elif args.command == "configure":
            _configure(args)
            print("disabled Jira selection written: credential_logged=false")
        elif args.command == "activate":
            _activate(args)
            print("Jira selection activated: credential_logged=false")
        else:
            print(json.dumps(_doctor(args), sort_keys=True, separators=(",", ":")))
        return 0
    except (
        JiraAcquisitionError,
        OSError,
        TrialOAuthError,
        TrialOnboardingError,
        ValidationError,
        ValueError,
    ):
        print("Jira trial handoff failed safely")
        return 78


if __name__ == "__main__":
    raise SystemExit(main())
