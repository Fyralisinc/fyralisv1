"""Run explicitly selected, bounded Slack/Notion trial stages."""

import argparse
import getpass
import os
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any, Literal

import psycopg
from psycopg import Connection
from pydantic import SecretStr, ValidationError

from fyralis.app.source_trial import (
    TrialGroundingCatalogV1,
    TrialImportLimitsV1,
    TrialLiveThinkControllerV1,
    TrialScriptedThinkControllerV1,
    TrialSourceImportError,
    TrialSourceImporterV1,
    TrialThinkControlsV1,
    TrialThinkPlannerV1,
)
from fyralis.app.trial_onboarding_oauth import TrialOAuthError, TrialSecretStore
from fyralis.connectors.http import SourceRuntimeCredentialV1
from fyralis.connectors.notion import (
    NotionClientV1,
    NotionInstallationConfigV1,
    normalize_notion_capture_v1,
    notion_configuration_digest_v1,
)
from fyralis.connectors.runtime import (
    TrialCaptureAuthorityV1,
    TrialFileCustody,
    TrialObservationSpool,
)
from fyralis.connectors.slack import (
    SlackClientV1,
    SlackExportReaderV1,
    SlackExportSelectionV1,
    SlackInstallationConfigV1,
    normalize_slack_capture_v1,
    slack_configuration_digest_v1,
    slack_export_selection_digest_v1,
)

TrialSource = Literal["slack", "notion"]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    capture = commands.add_parser(
        "capture-normalize", help="capture and normalize one explicitly configured source"
    )
    capture.add_argument("--source", choices=("slack", "notion"), required=True)
    capture.add_argument("--configuration", type=Path, required=True)
    capture.add_argument("--capture-root", type=Path, required=True)
    capture.add_argument("--spool-root", type=Path, required=True)
    capture.add_argument("--credential-vault", type=Path)
    capture.add_argument(
        "--vault-passphrase-reference",
        default="FYRALIS_TRIAL_VAULT_PASSPHRASE",
    )
    export = commands.add_parser(
        "capture-normalize-slack-export",
        help="capture an authorized extracted Slack export into the sealed normalized path",
    )
    export.add_argument("--configuration", type=Path, required=True)
    export.add_argument("--export-root", type=Path, required=True)
    export.add_argument("--capture-root", type=Path, required=True)
    export.add_argument("--spool-root", type=Path, required=True)
    import_stage = commands.add_parser("import", help="import exact sealed source spools")
    import_stage.add_argument("--database-url-env", required=True)
    import_stage.add_argument(
        "--input",
        action="append",
        nargs=2,
        metavar=("CAPTURE_ROOT", "SPOOL_ROOT"),
        required=True,
    )
    import_stage.add_argument("--output", type=Path, required=True)
    import_stage.add_argument("--max-observations", type=int, default=2_000_000)
    import_stage.add_argument("--max-evidence", type=int, default=5_000_000)
    import_stage.add_argument("--cohort-size", type=int, default=25)
    import_stage.add_argument("--assimilation-batch-size", type=int, default=10)
    import_stage.add_argument("--import-workers", type=int, default=1)
    import_stage.add_argument("--grounding-catalog", type=Path)
    preflight = commands.add_parser("think-preflight", help="freeze provider-free batch controls")
    scripted = commands.add_parser("think-scripted", help="run the bounded no-change model fake")
    live = commands.add_parser(
        "think-live-codex", help="run frozen pending batches through the explicit Codex lane"
    )
    for command in (preflight, scripted, live):
        command.add_argument("--database-url-env", required=True)
        command.add_argument("--output", type=Path, required=True)
    preflight.add_argument("--import-receipt", type=Path, required=True)
    preflight.add_argument("--import-receipt-sha256", required=True)
    preflight.add_argument("--batch-size", type=int, default=10)
    preflight.add_argument("--prompt-character-limit", type=int, default=60_000)
    scripted.add_argument("--preflight-receipt", type=Path, required=True)
    scripted.add_argument("--preflight-receipt-sha256", required=True)
    scripted.add_argument("--batch-limit", type=int, required=True)
    live.add_argument("--preflight-receipt", type=Path, required=True)
    live.add_argument("--preflight-receipt-sha256", required=True)
    live.add_argument(
        "--acknowledge-external-model-data-egress",
        action="store_true",
        required=True,
    )
    live.add_argument("--acknowledge-physical-call-ceiling", type=int, required=True)
    live.add_argument(
        "--batch-limit",
        type=int,
        help="optional explicit partial drain; omit to process every pending frozen batch",
    )
    return parser


def _connect(database_url: str) -> Callable[[], Connection[Any]]:
    return lambda: psycopg.connect(database_url)


def _runtime_credential(
    variable_name: str,
    *,
    credential_vault: Path | None = None,
    vault_passphrase_reference: str = "FYRALIS_TRIAL_VAULT_PASSPHRASE",
) -> SourceRuntimeCredentialV1:
    if credential_vault is not None:
        passphrase = os.environ.get(vault_passphrase_reference)
        if not passphrase:
            passphrase = getpass.getpass("Trial credential-vault passphrase: ")
        try:
            secret = TrialSecretStore(
                credential_vault,
                passphrase=SecretStr(passphrase),
            ).resolve(variable_name)
        except TrialOAuthError as error:
            raise SystemExit(str(error)) from None
        return SourceRuntimeCredentialV1(secret=secret)
    try:
        secret = os.environ[variable_name]
    except KeyError:
        raise SystemExit("configured source credential environment variable is absent") from None
    if not secret:
        raise SystemExit("configured source credential environment variable is blank")
    return SourceRuntimeCredentialV1(secret=SecretStr(secret))


def _assert_capture_authority(
    authority: TrialCaptureAuthorityV1,
    *,
    tenant_id: str,
    source_instance_id: str,
    connector_installation_id: str,
    installation_generation: int,
    configuration_digest: str,
) -> None:
    if (
        authority.tenant_id != tenant_id
        or authority.source_instance_id != source_instance_id
        or authority.connector_installation_id != connector_installation_id
        or authority.installation_generation != installation_generation
        or authority.configuration_digest != configuration_digest
    ):
        raise TrialSourceImportError("sealed capture does not match source configuration")


def _capture_normalize(
    source: TrialSource,
    configuration_path: Path,
    capture_root: Path,
    spool_root: Path,
    credential_vault: Path | None = None,
    vault_passphrase_reference: str = "FYRALIS_TRIAL_VAULT_PASSPHRASE",
) -> tuple[int, int, str]:
    raw_configuration = configuration_path.read_bytes()
    try:
        if source == "slack":
            slack_configuration = SlackInstallationConfigV1.model_validate_json(
                raw_configuration, strict=True
            )
        else:
            notion_configuration = NotionInstallationConfigV1.model_validate_json(
                raw_configuration, strict=True
            )
    except ValidationError:
        raise SystemExit("source configuration is invalid") from None
    custody = TrialFileCustody(capture_root)
    manifest_path = capture_root / "manifest.json"
    if source == "slack":
        if manifest_path.exists():
            capture_manifest = custody.verify_sealed()
        else:
            credential = _runtime_credential(
                slack_configuration.credential_reference.variable_name,
                credential_vault=credential_vault,
                vault_passphrase_reference=vault_passphrase_reference,
            )
            SlackClientV1(slack_configuration, credential).capture(custody)
            capture_manifest = custody.verify_sealed()
        if capture_manifest.source_type != "slack":
            raise TrialSourceImportError("sealed capture source is not Slack")
        _assert_capture_authority(
            capture_manifest.authority,
            tenant_id=slack_configuration.tenant_id,
            source_instance_id=slack_configuration.source_instance_id,
            connector_installation_id=slack_configuration.connector_installation_id,
            installation_generation=slack_configuration.installation_generation,
            configuration_digest=slack_configuration_digest_v1(slack_configuration),
        )
        spool = TrialObservationSpool(spool_root, capture_manifest)
        spool_manifest_path = spool_root / "manifest.json"
        if spool_manifest_path.exists():
            spool_manifest = spool.verified_manifest()
        else:
            slack_summary = normalize_slack_capture_v1(custody, slack_configuration, spool)
            spool_manifest = spool.seal(
                skips=slack_summary.skip_reasons,
                truncations=slack_summary.truncation_reasons,
            )
    else:
        if manifest_path.exists():
            capture_manifest = custody.verify_sealed()
        else:
            credential = _runtime_credential(
                notion_configuration.credential_reference.variable_name,
                credential_vault=credential_vault,
                vault_passphrase_reference=vault_passphrase_reference,
            )
            NotionClientV1(notion_configuration, credential).capture(custody)
            capture_manifest = custody.verify_sealed()
        if capture_manifest.source_type != "notion":
            raise TrialSourceImportError("sealed capture source is not Notion")
        _assert_capture_authority(
            capture_manifest.authority,
            tenant_id=notion_configuration.tenant_id,
            source_instance_id=notion_configuration.source_instance_id,
            connector_installation_id=notion_configuration.connector_installation_id,
            installation_generation=notion_configuration.installation_generation,
            configuration_digest=notion_configuration_digest_v1(notion_configuration),
        )
        spool = TrialObservationSpool(spool_root, capture_manifest)
        spool_manifest_path = spool_root / "manifest.json"
        if spool_manifest_path.exists():
            spool_manifest = spool.verified_manifest()
        else:
            notion_summary = normalize_notion_capture_v1(custody, notion_configuration, spool)
            spool_manifest = spool.seal(
                skips=notion_summary.skip_reasons,
                truncations=notion_summary.truncation_reasons,
            )
    return spool_manifest.record_count, len(spool_manifest.skips), spool_manifest.spool_digest


def _database_url(variable_name: str) -> str:
    try:
        return os.environ[variable_name]
    except KeyError:
        raise SystemExit("configured database environment variable is absent") from None


def _capture_normalize_slack_export(
    configuration_path: Path,
    export_root: Path,
    capture_root: Path,
    spool_root: Path,
) -> tuple[int, int, str]:
    try:
        configuration = SlackInstallationConfigV1.model_validate_json(
            configuration_path.read_bytes(), strict=True
        )
    except (OSError, ValidationError):
        raise SystemExit("source configuration is invalid") from None
    if not configuration.enabled:
        raise SystemExit("source configuration is disabled")
    selection = SlackExportSelectionV1(
        tenant_id=configuration.tenant_id,
        source_instance_id=configuration.source_instance_id,
        connector_installation_id=configuration.connector_installation_id,
        installation_generation=configuration.installation_generation,
        allowed_channel_ids=configuration.allowed_channel_ids,
        limits=configuration.limits,
    )
    custody = TrialFileCustody(capture_root)
    if (capture_root / "manifest.json").exists():
        capture = custody.verify_sealed()
    else:
        SlackExportReaderV1(selection).capture(export_root, custody)
        capture = custody.verify_sealed()
    _assert_capture_authority(
        capture.authority,
        tenant_id=selection.tenant_id,
        source_instance_id=selection.source_instance_id,
        connector_installation_id=selection.connector_installation_id,
        installation_generation=selection.installation_generation,
        configuration_digest=slack_export_selection_digest_v1(selection),
    )
    spool = TrialObservationSpool(spool_root, capture)
    if (spool_root / "manifest.json").exists():
        manifest = spool.verified_manifest()
    else:
        summary = normalize_slack_capture_v1(
            custody,
            selection,
            spool,
            export_workspace_id=configuration.expected_workspace_id,
        )
        manifest = spool.seal(
            skips=summary.skip_reasons,
            truncations=summary.truncation_reasons,
        )
    return manifest.record_count, len(manifest.skips), manifest.spool_digest


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "capture-normalize":
        count, skip_kinds, spool_digest = _capture_normalize(
            args.source,
            args.configuration,
            args.capture_root,
            args.spool_root,
            args.credential_vault,
            args.vault_passphrase_reference,
        )
        print(
            "sealed source spool: "
            f"source={args.source} observations={count} skip_kinds={skip_kinds} "
            f"spool_sha256={spool_digest}"
        )
        return 0
    if args.command == "capture-normalize-slack-export":
        count, skip_kinds, spool_digest = _capture_normalize_slack_export(
            args.configuration,
            args.export_root,
            args.capture_root,
            args.spool_root,
        )
        print(
            "sealed source spool: source=slack-export "
            f"observations={count} skip_kinds={skip_kinds} spool_sha256={spool_digest}"
        )
        return 0

    database_url = _database_url(args.database_url_env)
    if args.command == "import":
        spools = []
        for capture_value, spool_value in args.input:
            manifest = TrialFileCustody(Path(capture_value)).verify_sealed()
            spools.append(TrialObservationSpool(Path(spool_value), manifest))
        catalog = TrialGroundingCatalogV1()
        if args.grounding_catalog is not None:
            try:
                catalog = TrialGroundingCatalogV1.model_validate_json(
                    args.grounding_catalog.read_bytes(), strict=True
                )
            except (OSError, ValidationError):
                raise SystemExit("trial grounding catalog is invalid") from None
        receipt = TrialSourceImporterV1(_connect(database_url)).run(
            tuple(spools),
            args.output,
            limits=TrialImportLimitsV1(
                max_observations=args.max_observations,
                max_evidence=args.max_evidence,
                cohort_size=args.cohort_size,
                assimilation_batch_size=args.assimilation_batch_size,
                import_workers=args.import_workers,
            ),
            grounding_catalog=catalog,
        )
        print(
            "wrote content-free import receipt: "
            f"{args.output} observations={receipt.observation_count} "
            f"evidence={receipt.evidence_count} pending_routes={receipt.pending_routes}"
        )
        return 0
    if args.command == "think-preflight":
        controls = TrialThinkControlsV1(
            assimilation_batch_size=args.batch_size,
            rendered_prompt_character_limit=args.prompt_character_limit,
        )
        TrialThinkPlannerV1(_connect(database_url)).freeze(
            args.import_receipt,
            args.import_receipt_sha256,
            controls,
            args.output,
        )
    elif args.command == "think-scripted":
        TrialScriptedThinkControllerV1(_connect(database_url)).run(
            args.preflight_receipt,
            args.preflight_receipt_sha256,
            args.output,
            batch_limit=args.batch_limit,
        )
    else:
        TrialLiveThinkControllerV1(_connect(database_url)).run(
            args.preflight_receipt,
            args.preflight_receipt_sha256,
            args.output,
            data_egress_acknowledged=args.acknowledge_external_model_data_egress,
            acknowledged_physical_call_ceiling=args.acknowledge_physical_call_ceiling,
            batch_limit=args.batch_limit,
        )
    print(f"wrote content-free receipt: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
