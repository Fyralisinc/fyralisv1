"""Run the protected, explicitly activated Jira Cloud trial stages."""

from __future__ import annotations

import argparse
import getpass
import json
import os
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import psycopg
from psycopg import Connection
from pydantic import SecretStr, ValidationError

from fyralis.app.source_onboarding import (
    TrialOnboardingError,
    build_jira_cloud_trial_configuration,
    write_private_contract,
)
from fyralis.app.source_trial import (
    TrialImportLimitsV1,
    TrialScriptedThinkControllerV1,
    TrialSourceImportError,
    TrialThinkControlsV1,
    TrialThinkPlannerV1,
)
from fyralis.app.source_trial_jira import JiraTrialSourceImporterV3
from fyralis.app.trial_onboarding_oauth import (
    JIRA_TOKEN_VARIABLE,
    TrialOAuthError,
    TrialSecretStore,
)
from fyralis.connectors import (
    JiraAcquisitionError,
    JiraCloudCaptureClientV1,
    JiraCloudCaptureLimitsV1,
    JiraCloudDiscoveryClientV1,
    JiraCloudDiscoveryConfigV1,
    JiraCloudDiscoveryResultV1,
    JiraCloudTrialInstallationConfigV1,
    SourceHttpLimitsV1,
    SourceRuntimeCredentialV1,
    normalize_jira_trial_capture_v2,
)
from fyralis.connectors.jira import jira_trial_configuration_digest_v1
from fyralis.connectors.runtime import (
    JiraTrialObservationSpoolV2,
    TrialFileCustody,
)
from fyralis.semantic_loop import SemanticExecutionConfig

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
    doctor.add_argument("--capture-root", type=Path)
    doctor.add_argument("--spool-root", type=Path)
    capture = commands.add_parser(
        "capture-normalize", help="capture and seal the activated Jira issue/comment snapshot"
    )
    capture.add_argument("--configuration", type=Path, required=True)
    capture.add_argument("--credential-vault", type=Path, required=True)
    capture.add_argument("--vault-passphrase-reference", default=PASSPHRASE_REFERENCE)
    capture.add_argument("--capture-root", type=Path, required=True)
    capture.add_argument("--spool-root", type=Path, required=True)
    capture.add_argument("--acknowledge-company-read", action="store_true")
    import_stage = commands.add_parser("import", help="import one sealed Jira V2 spool")
    import_stage.add_argument("--database-url-env", required=True)
    import_stage.add_argument("--capture-root", type=Path, required=True)
    import_stage.add_argument("--spool-root", type=Path, required=True)
    import_stage.add_argument("--output", type=Path, required=True)
    import_stage.add_argument("--max-observations", type=int, default=2_000_000)
    import_stage.add_argument("--max-evidence", type=int, default=5_000_000)
    import_stage.add_argument("--assimilation-batch-size", type=int, default=10)
    preflight = commands.add_parser(
        "think-preflight", help="freeze exact provider-free Jira Think batches"
    )
    preflight.add_argument("--database-url-env", required=True)
    preflight.add_argument("--import-receipt", type=Path, required=True)
    preflight.add_argument("--import-receipt-sha256", required=True)
    preflight.add_argument("--output", type=Path, required=True)
    preflight.add_argument("--batch-size", type=int, default=10)
    preflight.add_argument("--prompt-character-limit", type=int, default=60_000)
    preflight.add_argument("--bootstrap-max-characters", type=int, default=20_000)
    scripted = commands.add_parser(
        "think-scripted", help="drain frozen Jira batches through the local no-change model"
    )
    scripted.add_argument("--database-url-env", required=True)
    scripted.add_argument("--preflight-receipt", type=Path, required=True)
    scripted.add_argument("--preflight-receipt-sha256", required=True)
    scripted.add_argument("--output", type=Path, required=True)
    scripted.add_argument("--batch-limit", type=int, required=True)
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


def _connect(database_url: str) -> Callable[[], Connection[Any]]:
    return lambda: psycopg.connect(database_url)


def _database_url(reference: str) -> str:
    value = os.environ.get(reference)
    if not value:
        raise ValueError("configured database environment variable is absent or blank")
    return value


def _think_controls(args: argparse.Namespace) -> TrialThinkControlsV1:
    defaults = TrialThinkControlsV1()
    semantic_config = SemanticExecutionConfig.model_validate(
        {
            **defaults.semantic_config.model_dump(mode="python"),
            "bootstrap_max_characters": args.bootstrap_max_characters,
        },
        strict=True,
    )
    return TrialThinkControlsV1(
        assimilation_batch_size=args.batch_size,
        rendered_prompt_character_limit=args.prompt_character_limit,
        semantic_config=semantic_config,
    )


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
    result: dict[str, object] = {
        "configuration": "active_and_protected",
        "credential": "available_encrypted",
        "project_count": len(configuration.allowed_project_ids),
        "provider": "jira_cloud",
        "schema_version": "jira-trial-doctor-v1",
        "status": "ready",
    }
    if (args.capture_root is None) != (args.spool_root is None):
        raise ValueError("doctor capture and spool roots must be supplied together")
    if args.capture_root is not None and args.spool_root is not None:
        _external(args.capture_root, "Jira capture root")
        _external(args.spool_root, "Jira spool root")
        capture_manifest = TrialFileCustody(args.capture_root).verify_sealed()
        authority = capture_manifest.authority
        if (
            authority.tenant_id != configuration.tenant_id
            or authority.source_instance_id != configuration.source_instance_id
            or authority.connector_installation_id != configuration.connector_installation_id
            or authority.installation_generation != configuration.installation_generation
            or authority.configuration_digest
            != jira_trial_configuration_digest_v1(configuration, JiraCloudCaptureLimitsV1())
        ):
            raise ValueError("sealed Jira capture does not match the active configuration")
        JiraTrialObservationSpoolV2(args.spool_root, capture_manifest).verified_manifest()
        result.update(capture="sealed", normalized="sealed")
    return result


def _capture_normalize(
    args: argparse.Namespace,
    *,
    provider_free_base_url: str | None = None,
) -> tuple[int, int, int, str]:
    if not args.acknowledge_company_read:
        raise ValueError("company Jira content read was not acknowledged")
    configuration = _read(args.configuration, JiraCloudTrialInstallationConfigV1)
    if not configuration.enabled:
        raise ValueError("Jira configuration is not active")
    _external(args.capture_root, "Jira capture root")
    _external(args.spool_root, "Jira spool root")
    limits = JiraCloudCaptureLimitsV1()
    vault = _vault(args.credential_vault, args.vault_passphrase_reference)
    credential = SourceRuntimeCredentialV1(
        secret=vault.resolve(configuration.credential_reference.variable_name)
    )
    custody = TrialFileCustody(args.capture_root)
    client_options: dict[str, Any] = {"limits": limits}
    if provider_free_base_url is not None:
        client_options["provider_free_base_url"] = provider_free_base_url
    JiraCloudCaptureClientV1(
        configuration,
        credential,
        **client_options,
    ).capture(custody)
    capture_manifest = custody.verify_sealed()
    spool = JiraTrialObservationSpoolV2(args.spool_root, capture_manifest)
    if (args.spool_root / "manifest.json").exists():
        spool_manifest = spool.verified_manifest()
    else:
        summary = normalize_jira_trial_capture_v2(custody, configuration, spool, limits=limits)
        spool_manifest = spool.seal(
            skips=summary.skip_reasons,
            truncations=summary.truncation_reasons,
        )
    return (
        spool_manifest.record_count,
        len(spool_manifest.skips),
        len(spool_manifest.truncations),
        spool_manifest.spool_digest,
    )


def _import(args: argparse.Namespace) -> None:
    for path, label in (
        (args.capture_root, "Jira capture root"),
        (args.spool_root, "Jira spool root"),
        (args.output, "Jira import receipt"),
    ):
        _external(path, label)
    capture_manifest = TrialFileCustody(args.capture_root).verify_sealed()
    spool = JiraTrialObservationSpoolV2(args.spool_root, capture_manifest)
    receipt = JiraTrialSourceImporterV3(_connect(_database_url(args.database_url_env))).run(
        spool,
        args.output,
        limits=TrialImportLimitsV1(
            max_observations=args.max_observations,
            max_evidence=args.max_evidence,
            assimilation_batch_size=args.assimilation_batch_size,
        ),
    )
    print(
        "Jira Evidence imported: "
        f"evidence={receipt.evidence_count} pending_routes={receipt.pending_routes}"
    )


def _think_preflight(args: argparse.Namespace) -> None:
    _external(args.output, "Jira Think preflight receipt")
    TrialThinkPlannerV1(_connect(_database_url(args.database_url_env))).freeze(
        args.import_receipt,
        args.import_receipt_sha256,
        _think_controls(args),
        args.output,
    )
    print("Jira Think preflight written: content_logged=false")


def _think_scripted(args: argparse.Namespace) -> None:
    _external(args.output, "Jira scripted Think receipt")
    receipt = TrialScriptedThinkControllerV1(_connect(_database_url(args.database_url_env))).run(
        args.preflight_receipt,
        args.preflight_receipt_sha256,
        args.output,
        batch_limit=args.batch_limit,
    )
    print(
        f"Jira scripted Think complete: batches={receipt.completed_batches} external_model_calls=0"
    )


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
        elif args.command == "doctor":
            print(json.dumps(_doctor(args), sort_keys=True, separators=(",", ":")))
        elif args.command == "capture-normalize":
            observations, skips, truncations, digest = _capture_normalize(args)
            print(
                "Jira capture and normalization sealed: "
                f"observations={observations} skips={skips} truncations={truncations} "
                f"spool_sha256={digest} credential_logged=false"
            )
        elif args.command == "import":
            _import(args)
        elif args.command == "think-preflight":
            _think_preflight(args)
        else:
            _think_scripted(args)
        return 0
    except (
        JiraAcquisitionError,
        OSError,
        psycopg.Error,
        TrialOAuthError,
        TrialOnboardingError,
        TrialSourceImportError,
        ValidationError,
        ValueError,
    ):
        print("Jira trial handoff failed safely")
        return 78


if __name__ == "__main__":
    raise SystemExit(main())
