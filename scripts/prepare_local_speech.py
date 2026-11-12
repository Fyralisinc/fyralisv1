"""Explicit one-time pinned speech model setup; contribution processing stays offline."""

import argparse
import hashlib
import os
import urllib.request
from pathlib import Path

from fyralis.providers.local_speech import (
    MODEL_FILES,
    MODEL_ID,
    MODEL_REVISION,
    model_directory,
    verify_model,
)
from scripts.qualify_media_reading import require_proof


def prepare(proof: Path, *, download: bool) -> Path:
    require_proof(proof)
    directory = model_directory()
    if not download:
        verify_model(directory)
        return directory
    directory.mkdir(parents=True, exist_ok=True)
    for name, expected in MODEL_FILES.items():
        target = directory / name
        if target.is_file():
            with target.open("rb") as stream:
                if hashlib.file_digest(stream, "sha256").hexdigest() == expected:
                    continue
        temporary = directory / (name + ".part")
        digest, size = hashlib.sha256(), 0
        try:
            with (
                urllib.request.urlopen(
                    f"https://huggingface.co/{MODEL_ID}/resolve/{MODEL_REVISION}/{name}", timeout=60
                ) as response,
                temporary.open("xb") as stream,
            ):
                os.chmod(temporary, 0o600)
                while chunk := response.read(1024 * 1024):
                    size += len(chunk)
                    if size > 500_000_000:
                        raise ValueError("speech asset exceeds bounded download")
                    digest.update(chunk)
                    stream.write(chunk)
                stream.flush()
                os.fsync(stream.fileno())
            if digest.hexdigest() != expected:
                raise ValueError("speech asset checksum does not match pinned revision")
            temporary.replace(target)
        finally:
            temporary.unlink(missing_ok=True)
    verify_model(directory)
    return directory


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--native-proof", required=True, type=Path)
    parser.add_argument("--download", action="store_true")
    args = parser.parse_args()
    print(prepare(args.native_proof, download=args.download))


if __name__ == "__main__":
    main()
