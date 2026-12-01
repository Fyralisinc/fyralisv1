"""A fresh, six-contact synthetic reading probe; native proof never grants spending authority."""

import argparse
import hashlib
import json
import os
import signal
import time
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

from fyralis.app.media_reading import PROFILE_DIGEST, CliMediaReader, MediaReadError
from fyralis.connectors.media import capture_media, inspect_media, media_document
from fyralis.connectors.runtime.fakes import InMemoryRawObjectStore
from fyralis.evidence import DocumentEntitlement, EntitlementCapability
from fyralis.foundation import AccessLabel, SourceInstanceId, TenantId
from fyralis.providers import CodexCliConfig, CodexMediaTransport, LocalSpeechUnavailable
from fyralis.providers.codex_media import CodexMediaUnsupportedInput
from scripts.qualify_media_reading import require_proof

LIMITS = {
    "contacts": 6,
    "wall_seconds": 600,
    "audio_seconds": 60,
    "pdf_pages": 4,
    "images": 2,
    "reported_input_tokens_threshold": 100000,
}
NAMES = (
    "plant-voice.wav",
    "digital-noisy-voice.wav",
    "bill-photo.png",
    "visual-observation.png",
    "scanned-bill.pdf",
    "mixed-bill.pdf",
)


def freeze_inputs(directory: Path):
    manifest = json.loads((directory / "manifest.json").read_text())
    if (
        manifest.get("schema_version") != "media-reading-fixtures-v1"
        or tuple(e["name"] for e in manifest["fixtures"]) != NAMES
    ):
        raise ValueError("use exactly the six frozen synthetic originals")
    sources = tuple((e["name"], (directory / e["name"]).read_bytes()) for e in manifest["fixtures"])
    if any(
        hashlib.sha256(data).hexdigest() != entry["sha256"]
        for (_, data), entry in zip(sources, manifest["fixtures"], strict=True)
    ):
        raise ValueError("original fixture digest changed")
    inspected = [inspect_media(data) for _, data in sources]
    if (
        sum(i.audio_seconds or 0 for i in inspected) > LIMITS["audio_seconds"]
        or sum(i.unit_count for i in inspected if i.kind == "pdf") > LIMITS["pdf_pages"]
        or sum(i.kind == "image" for i in inspected) > LIMITS["images"]
        or tuple(i.kind for i in inspected) != ("audio", "audio", "image", "image", "pdf", "pdf")
    ):
        raise ValueError("fixture formats or amounts exceed frozen study")
    return sources


def plan(directory: Path, proof: Path) -> dict:
    require_proof(proof)
    return {
        "limits": LIMITS,
        "transport": "offline-local-speech; codex-cli-app-server-vision-v1",
        "profile_digest": PROFILE_DIGEST,
        "native_proof_sha256": hashlib.sha256(proof.read_bytes()).hexdigest(),
        "fixtures": [
            {
                "name": name,
                "sha256": hashlib.sha256(data).hexdigest(),
                "inspection": inspect_media(data).model_dump(mode="json"),
            }
            for name, data in freeze_inputs(directory)
        ],
        "quality": "Manual original-to-reading adjudication; expected meaning never model input",
        "tokens": "Local speech has zero provider tokens (not applicable); missing CLI usage "
        "stays unknown. Audio seconds also bounded.",
    }


def save(path: Path, value: dict) -> None:
    with path.open("xb") as stream:
        os.chmod(path, 0o600)
        stream.write((json.dumps(value, indent=2) + "\n").encode())
        stream.flush()
        os.fsync(stream.fileno())


def run(
    directory: Path,
    proof: Path,
    output: Path,
    *,
    authorize_live: bool,
) -> dict:
    frozen = plan(directory, proof)  # Before credentials, allowance creation or HTTP client.
    if not authorize_live:
        raise PermissionError("fresh explicit authority required for this six-contact study")
    sources = freeze_inputs(directory)
    limits = LIMITS
    output.mkdir(parents=True, exist_ok=False, mode=0o700)
    save(
        output / "authority.json",
        {
            "explicit_cli_authority": True,
            **frozen,
            "limits": limits,
        },
    )
    started, calls, tokens = time.monotonic(), [], 0

    def deadline(signum, frame):
        raise TimeoutError("study deadline; no automatic retry")

    old_handler = signal.signal(signal.SIGALRM, deadline)
    signal.setitimer(signal.ITIMER_REAL, limits["wall_seconds"])
    try:
        for ordinal, (name, data) in enumerate(sources, start=1):
            require_proof(proof)
            remaining = limits["wall_seconds"] - (time.monotonic() - started)
            if (
                remaining <= 0
                or ordinal > limits["contacts"]
                or tokens >= limits["reported_input_tokens_threshold"]
            ):
                raise PermissionError("study limit reached before next contact")
            attempt = output / f"{ordinal:02d}-{name}"
            attempt.mkdir(mode=0o700)
            now, tenant = datetime.now(UTC), TenantId("synthetic-media-reading")
            occurrence = capture_media(
                data,
                objects=InMemoryRawObjectStore(),
                tenant_id=tenant,
                source_instance_id=SourceInstanceId("synthetic-media"),
                media_key=name,
                source_revision=hashlib.sha256(data).hexdigest(),
                title=name,
                source_locator=f"fyralis://synthetic-media/{name}",
                uploader_locator="synthetic-uploader:unknown-speaker",
                captured_at=now,
                access=AccessLabel(tenant_id=tenant),
                entitlement=DocumentEntitlement(
                    capability=EntitlementCapability.FINE_GRAINED,
                    allowed_principal_ids=("synthetic-reader",),
                    observed_at=now,
                ),
            )
            save(attempt / "occurrence.json", occurrence.model_dump(mode="json"))
            with (attempt / ("original." + occurrence.inspection.extension)).open("xb") as original:
                os.chmod(original.name, 0o600)
                original.write(data)
                original.flush()
                os.fsync(original.fileno())

            def receipt(body: bytes, attempt=attempt) -> None:
                with (attempt / "provider-response.json").open("xb") as stream:
                    os.chmod(stream.name, 0o600)
                    stream.write(body)
                    stream.flush()
                    os.fsync(stream.fileno())

            reader = CliMediaReader(
                receipt_sink=receipt,
                transport=CodexMediaTransport(
                    replace(CodexCliConfig(), timeout_seconds=min(120, remaining))
                ),
            )
            contact = {"ordinal": ordinal, "name": name, "state": "in_flight"}
            save(attempt / "contact-started.json", contact)
            calls.append(contact)
            usage_counted = False
            try:
                result = reader.read(occurrence, data)
                contact.update(state="completed", usage=result.usage.model_dump(mode="json"))
                if result.usage.input_tokens is not None:
                    tokens += result.usage.input_tokens
                    usage_counted = True
                save(attempt / "interpretation.json", result.model_dump(mode="json"))
                if result.usage.input_tokens is None:
                    raise MediaReadError("CLI token usage unknown; no next contact")
                if any(u.fragments for u in result.units):
                    document = media_document(occurrence, result, revision_order=1)
                    save(attempt / "document.json", document.model_dump(mode="json"))
                else:
                    contact["state"] = "unreadable"
            except (CodexMediaUnsupportedInput, LocalSpeechUnavailable) as error:
                contact.update(
                    state="unsupported_before_dispatch", model_turns_started=0, reason=str(error)
                )
            except BaseException as error:
                contact.update(state="failed_no_retry", error=type(error).__name__)
                if isinstance(error, MediaReadError) and error.usage is not None:
                    contact["usage"] = error.usage.model_dump(mode="json")
                    if error.usage.input_tokens is not None and not usage_counted:
                        tokens += error.usage.input_tokens
                raise
            finally:
                save(attempt / "contact-settled.json", contact)
                reader.close()
        return {"calls": calls, "quality": "pending manual adjudication"}
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, old_handler)
        save(
            output / "allowance-closeout.json",
            {
                "closed": True,
                "contacts_used": len(calls),
                "unused_contacts_retired": limits["contacts"] - len(calls),
                "calls": calls,
                "reported_input_tokens": tokens,
                "elapsed_seconds": time.monotonic() - started,
                "missing_token_usage_is_zero": False,
                "old_allowances_and_pauses": "untouched",
                "company_loop_executed": False,
            },
        )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--fixtures", type=Path, required=True)
    parser.add_argument("--native-proof", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--authorize-live", action="store_true")
    args = parser.parse_args()
    if not args.authorize_live:
        print(json.dumps(plan(args.fixtures, args.native_proof), indent=2))
        return 0
    if args.output is None:
        parser.error("live execution requires a fresh --output directory")
    run(
        args.fixtures,
        args.native_proof,
        args.output,
        authorize_live=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
