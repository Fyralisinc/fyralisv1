#!/usr/bin/env python3
"""Publisher-only bounded acquisition of the pinned public model; no runtime download."""

import argparse
import hashlib
import json
import os
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Any
from urllib.request import urlopen

from fyralis.code_index.embedding import (
    JINA_CODE_MODEL_REPOSITORY_V1,
    JINA_CODE_MODEL_REVISION_V1,
    PINNED_JINA_CODE_MODEL_FILES_V1,
)


def fetch_pinned_code_model(
    destination: Path,
    *,
    opener: Callable[..., Any] = urlopen,
) -> dict[str, object]:
    if not destination.is_absolute() or destination.is_symlink():
        raise ValueError("model destination must be an absolute nonsymlink directory")
    destination.mkdir(parents=True, exist_ok=True, mode=0o700)
    verified = {}
    for name, expected in PINNED_JINA_CODE_MODEL_FILES_V1.items():
        target = destination / name
        if any(parent.is_symlink() for parent in target.parents):
            raise ValueError(f"model parent cannot be a symlink: {name}")
        if target.exists() or target.is_symlink():
            if target.is_symlink() or not target.is_file():
                raise ValueError(f"model path must be a regular file: {name}")
            with target.open("rb") as stream:
                if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
                    raise ValueError(
                        f"existing model file is not pinned; remove it and retry: {name}"
                    )
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            uri = (
                f"https://huggingface.co/{JINA_CODE_MODEL_REPOSITORY_V1}/resolve/"
                f"{JINA_CODE_MODEL_REVISION_V1}/{name}"
            )
            temporary = None
            try:
                with (
                    opener(uri, timeout=40) as response,
                    tempfile.NamedTemporaryFile(
                        dir=target.parent,
                        prefix=".model-",
                        delete=False,
                    ) as out,
                ):
                    temporary = Path(out.name)
                    digest = hashlib.sha256()
                    size = 0
                    while block := response.read(1024 * 1024):
                        size += len(block)
                        if size > 256 * 1024 * 1024:
                            raise ValueError("model artifact exceeded the download bound")
                        digest.update(block)
                        out.write(block)
                    if digest.hexdigest() != expected:
                        raise ValueError(f"downloaded model file is not pinned: {name}")
                os.replace(temporary, target)
                target.chmod(0o644)
            finally:
                if temporary is not None:
                    temporary.unlink(missing_ok=True)
        verified[name] = {"sha256": expected, "bytes": target.stat().st_size}
    return {
        "repository": JINA_CODE_MODEL_REPOSITORY_V1,
        "revision": JINA_CODE_MODEL_REVISION_V1,
        "files": verified,
        "remote_inference": False,
        "remote_code_executed": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    try:
        receipt = fetch_pinned_code_model(args.output_dir.absolute())
    except (OSError, ValueError) as error:
        print(f"code-model: FAILED: {error}")
        return 1
    print(json.dumps(receipt, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
