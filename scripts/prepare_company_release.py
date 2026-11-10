"""Build a new source/frontend artifact without databases, providers or deployment."""

import argparse
import os
import shutil
import subprocess
from pathlib import Path

from scripts.company_release import source_digest, source_files, verify_release, write_manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--release-id", required=True)
    args = parser.parse_args()
    source = Path(__file__).resolve().parents[1]
    target = args.output.resolve()
    target.mkdir(parents=True, exist_ok=False)
    before = source_digest(source)
    for name in source_files(source):
        destination = target / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source / name, destination)
    # Build the selected source bytes with existing locked tooling, then compare both
    # inventories again. No node_modules copy or installation in the original checkout.
    subprocess.run(
        [str(source / "web/node_modules/.bin/vite"), "build", "--outDir", str(target / "web/dist")],
        cwd=source / "web",
        check=True,
        env={**os.environ, "VITE_FYRALIS_RELEASE_ID": args.release_id},
    )
    if source_digest(source) != before or source_digest(target) != before:
        raise RuntimeError(
            "Source changed during preparation; preserve this failed artifact and rebuild"
        )
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=source, text=True).strip()
    manifest = write_manifest(target, release_id=args.release_id, source_revision=revision)
    verify_release(manifest, static_root=target / "web/dist", runtime_root=target)
    print(f"Prepared provider-disabled release: {manifest}")


if __name__ == "__main__":
    main()
