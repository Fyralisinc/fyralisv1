"""Prepare inert WhatsApp media-Ask fixtures; never contacts a runtime or provider."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fyralis.connectors import inspect_media  # noqa: E402
from tests.support.whatsapp_media_ask_fixtures import image_bytes, manifest, pdf_bytes  # noqa: E402


def _write(path: Path, content: bytes) -> dict[str, object]:
    path.write_bytes(content)
    return {
        "path": path.name,
        "sha256": hashlib.sha256(content).hexdigest(),
        "byte_count": len(content),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audio", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()

    audio = args.audio.resolve()
    output = args.output.resolve()
    if not audio.is_file():
        parser.error("--audio must name a recorded audio file")
    audio_content = audio.read_bytes()
    audio_inspection = inspect_media(audio_content)
    if audio_inspection.kind != "audio":
        parser.error("--audio must contain one supported audio stream and no video")
    output.mkdir(parents=True, exist_ok=True)

    files = {
        "audio_document": _write(
            output / f"audio_document.{audio_inspection.extension}", audio_content
        ),
        "image": _write(output / "image.png", image_bytes()),
        "bounded_pdf": _write(output / "bounded.pdf", pdf_bytes()),
    }
    payload = manifest()
    payload["files"] = files
    payload["audio_inspection"] = audio_inspection.model_dump(mode="json")
    receipt = output / "manifest.json"
    receipt.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    shutil.copymode(audio, output / files["audio_document"]["path"])
    print(receipt)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
