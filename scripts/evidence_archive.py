"""Verify or retrieve immutable bulk evidence using its checked-in checksum manifest."""

import argparse
import hashlib
import json
import os
import shutil
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "docs/archive/20260916/bulk-evidence.json"


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("verify", "restore"))
    parser.add_argument("--archive", type=Path, default=os.environ.get("FYRALIS_EVIDENCE_ARCHIVE"))
    parser.add_argument("--prefix", default="artifacts/")
    args = parser.parse_args()
    if args.archive is None:
        parser.error("set --archive or FYRALIS_EVIDENCE_ARCHIVE to the evidence archive directory")
    entries = [
        e for e in json.loads(MANIFEST.read_text())["files"] if e["path"].startswith(args.prefix)
    ]
    if not entries:
        parser.error("prefix matches no archived evidence")
    for entry in entries:
        source = args.archive / "objects" / entry["sha256"]
        if not source.is_file() or digest(source) != entry["sha256"]:
            raise RuntimeError(f"Missing or changed archive object for {entry['path']}")
        if args.command == "restore":
            destination = (ROOT / entry["path"]).resolve()
            if not destination.is_relative_to(ROOT / "artifacts"):
                raise ValueError("archive path is outside artifacts")
            if destination.exists():
                if digest(destination) != entry["sha256"]:
                    raise RuntimeError(
                        f"Refusing to replace changed local evidence: {entry['path']}"
                    )
                continue
            destination.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=destination.parent, delete=False) as staged:
                temporary = Path(staged.name)
                with source.open("rb") as stream:
                    shutil.copyfileobj(stream, staged)
            try:
                if digest(temporary) != entry["sha256"]:
                    raise RuntimeError("archive copy failed checksum verification")
                temporary.replace(destination)
            finally:
                temporary.unlink(missing_ok=True)
    print(f"{args.command}: {len(entries)} verified evidence files")


if __name__ == "__main__":
    main()
