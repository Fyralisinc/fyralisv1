from __future__ import annotations

import argparse
import hashlib
import json
import os
import stat
import sys
import tempfile
from collections.abc import Sequence
from pathlib import Path
from typing import cast

from pydantic import SecretStr, ValidationError

from fyralis.connectors.gmail import (
    GmailAcquisitionError,
    GmailAuthorizationModeV1,
    GmailInstallationConfigV1,
    GmailMalformedResponse,
    GmailNormalizationError,
    GmailReadOnlyClientV1,
    gmail_authority_digest_v1,
    normalize_gmail_message_bundle_v1,
)
from fyralis.connectors.gmail.custody import gmail_message_bundle_bytes_v1
from fyralis.connectors.http import SourceHttpError, SourceRuntimeCredentialV1
from fyralis.connectors.runtime import (
    TrialCaptureAuthorityV1,
    TrialCustodyError,
    TrialFileCustody,
)

_SOURCE = "gmail"
_DISCOVERY = "messages"
_REPOSITORY_ROOT = Path(__file__).resolve().parents[1]


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run one bounded, read-only Gmail live qualification"
    )
    parser.add_argument("--configuration", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--acknowledge-live-read", action="store_true")
    parser.add_argument("--replay-only", action="store_true")
    return parser


def _canonical(value: object) -> bytes:
    return (
        json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode()


def _config(path: Path) -> tuple[GmailInstallationConfigV1, bytes]:
    if path.is_symlink() or not path.is_file():
        raise ValueError("Gmail configuration is unavailable")
    resolved = path.resolve()
    if stat.S_IMODE(resolved.stat().st_mode) & 0o077:
        raise ValueError("Gmail configuration permissions are too broad")
    raw = resolved.read_bytes()
    try:
        configuration = GmailInstallationConfigV1.model_validate_json(raw, strict=True)
    except ValidationError as error:
        raise ValueError("Gmail configuration is malformed") from error
    if not configuration.enabled:
        raise ValueError("Gmail configuration is disabled")
    if configuration.authorization_mode is not GmailAuthorizationModeV1.USER_OAUTH:
        raise ValueError("Gmail live runner currently requires one user-OAuth mailbox")
    if not configuration.credential_reference.variable_name.startswith("FYRALIS_GMAIL_"):
        raise ValueError("Gmail credential reference is outside the allowed namespace")
    return configuration, raw


def _external(path: Path) -> Path:
    if path.is_symlink():
        raise ValueError("Gmail qualification output cannot be a symlink")
    resolved = path.resolve()
    if resolved == _REPOSITORY_ROOT or _REPOSITORY_ROOT in resolved.parents:
        raise ValueError("Gmail qualification output must be outside the repository")
    resolved.mkdir(parents=True, exist_ok=True)
    resolved.chmod(0o700)
    return resolved


def _write_once(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.parent.chmod(0o700)
    if path.exists():
        if path.read_bytes() != content:
            raise ValueError("Gmail qualification artifact contains different bytes")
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


def _message_resource(message_id: str) -> str:
    return f"message:{hashlib.sha256(message_id.encode()).hexdigest()}"


def _capture(
    custody: TrialFileCustody,
    configuration: GmailInstallationConfigV1,
    client: GmailReadOnlyClientV1,
) -> int:
    mailbox = configuration.selected_mailboxes[0].email_address
    client.verify_mailbox(mailbox)
    checkpoint = custody.checkpoint(_SOURCE, _DISCOVERY)
    seen = sum(receipt.resource_id != _DISCOVERY for receipt, _ in custody.iter_all_pages(_SOURCE))
    while not checkpoint.complete:
        if checkpoint.sequence >= configuration.limits.max_pages:
            raise ValueError("Gmail discovery page bound exceeded")
        page = client.list_messages_page(mailbox, page_token=checkpoint.cursor)
        pending = tuple(
            reference
            for reference in page.messages
            if not custody.checkpoint(_SOURCE, _message_resource(reference.message_id)).complete
        )
        if seen + len(pending) > configuration.limits.max_messages:
            raise ValueError("Gmail message bound exceeded")
        for reference in pending:
            resource = _message_resource(reference.message_id)
            hydration = client.hydrate_message(mailbox, reference.message_id)
            if hydration.thread_id != reference.thread_id:
                raise ValueError("Gmail hydration changed thread identity")
            custody.commit_page(
                source_type=_SOURCE,
                resource_id=resource,
                cursor_before=None,
                cursor_after=None,
                complete=True,
                raw_response=gmail_message_bundle_bytes_v1(hydration),
            )
            seen += 1
        custody.commit_page(
            source_type=_SOURCE,
            resource_id=_DISCOVERY,
            cursor_before=checkpoint.cursor,
            cursor_after=page.next_page_token,
            complete=page.next_page_token is None,
            raw_response=page.raw_response,
        )
        checkpoint = custody.checkpoint(_SOURCE, _DISCOVERY)
    return seen


def _resources(custody: TrialFileCustody) -> tuple[str, ...]:
    values = {_DISCOVERY}
    values.update(receipt.resource_id for receipt, _ in custody.iter_all_pages(_SOURCE))
    return tuple(sorted(values))


def _normalize(custody: TrialFileCustody, output: Path) -> tuple[list[str], int, int, int]:
    digests: list[str] = []
    body_blocks = 0
    attachments = 0
    messages = 0
    for receipt, raw in custody.iter_all_pages(_SOURCE):
        if receipt.resource_id == _DISCOVERY:
            continue
        dossier = normalize_gmail_message_bundle_v1(raw)
        normalized = _canonical(dossier.model_dump(mode="json"))
        digest = hashlib.sha256(normalized).hexdigest()
        _write_once(output / "normalized" / f"{digest}.json", normalized)
        digests.append(digest)
        messages += 1
        body_blocks += len(dossier.body_blocks)
        attachments += len(dossier.attachments)
    stored = {item.stem for item in (output / "normalized").glob("*.json")}
    if stored != set(digests):
        raise ValueError("Gmail normalized directory contains unexpected artifacts")
    return sorted(digests), messages, body_blocks, attachments


def _run(args: argparse.Namespace) -> dict[str, object]:
    configuration, raw_configuration = _config(args.configuration)
    output = _external(args.output_root)
    custody = TrialFileCustody(output / "capture")
    custody.bind_authority(
        TrialCaptureAuthorityV1(
            tenant_id=configuration.tenant_id,
            source_instance_id=configuration.source_instance_id,
            connector_installation_id=configuration.connector_installation_id,
            installation_generation=configuration.installation_generation,
            configuration_digest=hashlib.sha256(raw_configuration).hexdigest(),
        )
    )
    if args.replay_only:
        manifest = custody.verify_sealed()
    else:
        if not args.acknowledge_live_read:
            raise ValueError("live Gmail read was not acknowledged")
        token = os.environ.get(configuration.credential_reference.variable_name)
        if not token:
            raise ValueError("Gmail credential reference is unavailable")
        mailbox = configuration.selected_mailboxes[0].email_address
        client = GmailReadOnlyClientV1(
            configuration,
            SourceRuntimeCredentialV1(secret=SecretStr(token)),
            credential_mailbox_address=mailbox,
        )
        _capture(custody, configuration, client)
        manifest = custody.seal(_SOURCE, _resources(custody))
    if manifest.resource_ids != _resources(custody):
        raise ValueError("Gmail sealed resources do not match capture")
    digests, messages, body_blocks, attachments = _normalize(custody, output)
    discovery_pages = custody.checkpoint(_SOURCE, _DISCOVERY).sequence
    receipt: dict[str, object] = {
        "schema_version": "gmail-live-qualification-v1",
        "authority": {
            "tenant_id": configuration.tenant_id,
            "source_instance_id": configuration.source_instance_id,
            "connector_installation_id": configuration.connector_installation_id,
            "installation_generation": configuration.installation_generation,
            "mailbox": configuration.selected_mailboxes[0].email_address,
            "authority_digest": gmail_authority_digest_v1(configuration),
        },
        "capture": {
            "discovery_pages": discovery_pages,
            "messages": messages,
            "raw_objects": len(manifest.raw_object_digests),
        },
        "capture_digest": manifest.capture_digest,
        "normalized": {
            "attachments": attachments,
            "body_blocks": body_blocks,
            "messages": messages,
            "normalized_digests": digests,
        },
        "claims": {
            "database_write": False,
            "gmail_write": False,
            "model_egress": False,
            "production_qualified": False,
            "think_activation": False,
        },
    }
    _write_once(output / "qualification-receipt.json", _canonical(receipt))
    return receipt


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        receipt = _run(args)
    except (
        GmailAcquisitionError,
        GmailMalformedResponse,
        GmailNormalizationError,
        OSError,
        SourceHttpError,
        TrialCustodyError,
        ValidationError,
        ValueError,
    ) as error:
        print(f"Gmail live qualification failed safely: {error}", file=sys.stderr)
        return 1
    normalized = cast(dict[str, object], receipt["normalized"])
    print(
        "Gmail live qualification sealed: "
        f"messages={normalized['messages']} credential_logged=false"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
