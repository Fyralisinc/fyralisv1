"""Fresh, local-only proof on the two saved originals; never invokes a paid model."""

import argparse
import hashlib
import json
import signal
import time
from pathlib import Path

from fyralis.app.media_reading import CliMediaReader
from fyralis.connectors import media_document
from fyralis.ingestion import MediaOccurrence
from fyralis.providers.local_speech import LocalSpeechTransport
from scripts.qualify_media_reading import require_proof
from scripts.run_media_reading_probe import save

NAMES = ("plant-voice.wav", "digital-noisy-voice.wav")
LIMITS = {
    "local_transcriptions": 2,
    "audio_seconds": 60,
    "wall_seconds": 600,
    "provider_contacts": 0,
}


def run(originals: Path, proof: Path, output: Path, *, authorize_local: bool) -> dict:
    require_proof(proof)  # Before weights or model runtime access.
    if not authorize_local:
        raise PermissionError("explicit local model authority required")
    sources = []
    for name in NAMES:
        folder = originals / name
        occurrence = MediaOccurrence.model_validate_json((folder / "occurrence.json").read_bytes())
        data = (folder / "original.wav").read_bytes()
        if (
            occurrence.inspection.kind != "audio"
            or hashlib.sha256(data).hexdigest() != occurrence.inspection.content_digest
        ):
            raise ValueError("saved original is not the captured recording")
        sources.append((name, occurrence, data))
    if sum(o.inspection.audio_seconds or 0 for _, o, _ in sources) > LIMITS["audio_seconds"]:
        raise ValueError("saved recordings exceed local study audio bound")
    output.mkdir(parents=True, exist_ok=False, mode=0o700)
    save(
        output / "authority.json",
        {
            "explicit_local_authority": True,
            "limits": LIMITS,
            "native_proof_sha256": hashlib.sha256(proof.read_bytes()).hexdigest(),
            "source_digests": {name: o.inspection.content_digest for name, o, _ in sources},
            "old_paid_allowances": "closed and untouched",
        },
    )
    started, calls = time.monotonic(), []

    def deadline(signum, frame):
        raise TimeoutError("local study deadline; no automatic retry")

    old_handler = signal.signal(signal.SIGALRM, deadline)
    signal.setitimer(signal.ITIMER_REAL, LIMITS["wall_seconds"])
    try:
        for name, occurrence, data in sources:
            require_proof(proof)
            folder = output / name
            folder.mkdir(mode=0o700)
            save(folder / "occurrence.json", occurrence.model_dump(mode="json"))
            call = {"name": name, "state": "in_flight"}
            calls.append(call)
            save(folder / "started.json", call)

            def receipt(body, folder=folder):
                save(folder / "local-response.json", json.loads(body))

            reader = CliMediaReader(speech=LocalSpeechTransport(), receipt_sink=receipt)
            try:
                reading = reader.read(occurrence, data)
                save(folder / "interpretation.json", reading.model_dump(mode="json"))
                if any(u.fragments for u in reading.units):
                    document = media_document(occurrence, reading, revision_order=1)
                    save(folder / "document.json", document.model_dump(mode="json"))
                    call["state"] = "readable"
                else:
                    call["state"] = "unreadable"
                call["usage"] = reading.usage.model_dump(mode="json")
            except BaseException as error:
                call.update(state="failed_no_retry", error=type(error).__name__)
                raise
            finally:
                reader.close()
                save(folder / "settled.json", call)
        return {"calls": calls}
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, old_handler)
        save(
            output / "closeout.json",
            {
                "closed": True,
                "limits": LIMITS,
                "calls": calls,
                "local_transcriptions_initiated": len(calls),
                "elapsed_seconds": time.monotonic() - started,
                "provider_contacts": 0,
                "provider_tokens_applicable": False,
                "company_understanding_executed": False,
            },
        )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--originals", required=True, type=Path)
    parser.add_argument("--native-proof", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--authorize-local", action="store_true")
    args = parser.parse_args()
    print(
        json.dumps(
            run(
                args.originals, args.native_proof, args.output, authorize_local=args.authorize_local
            )
        )
    )


if __name__ == "__main__":
    main()
