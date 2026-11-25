"""Build a new source/frontend artifact without databases, providers or deployment."""

import argparse
import hashlib
import os
import shutil
import subprocess
from pathlib import Path

from scripts.company_release import (
    WorkQualification,
    file_digest,
    manifest_digest,
    release_files,
    source_digest,
    source_files,
    verify_release,
    write_manifest,
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--release-id", required=True)
    parser.add_argument(
        "--work",
        action="store_true",
        help="Bind reviewed Work and Goal qualification sources to this frontend build",
    )
    parser.add_argument("--alp-644-proof", type=Path, help="require the current ALP-644 release gate")
    args = parser.parse_args()
    source = Path(__file__).resolve().parents[1]
    target = args.output.resolve()
    if args.alp_644_proof:
        if not args.work:
            parser.error("--alp-644-proof requires --work")
        from scripts.qualify_goal_work_loop import require_goal_loop_proof

        require_goal_loop_proof(args.alp_644_proof, alp_644=True)
    before = source_digest(source)
    if args.work:
        from scripts.qualification_dependencies import require_defined_runtime_names

        require_defined_runtime_names(source)
    target.mkdir(parents=True, exist_ok=False)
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
    qualification = None
    if args.work:
        from scripts.qualify_goal_work_loop import source_manifest as goal_sources
        from scripts.work_system_gate import work_file_manifest

        work = work_file_manifest(static_root=target / "web/dist")
        goals = goal_sources()
        for name in release_files(target):
            digest = file_digest(target, name)
            if (
                (name in work and work[name] != digest)
                or (name in goals and goals[name] != digest)
                or (name.startswith("web/dist/") and name not in work)
            ):
                raise RuntimeError(f"Qualification source differs from packaged file: {name}")
        if source_digest(source) != before:
            raise RuntimeError("Source changed while preparing Work qualification fingerprints")
        qualification = WorkQualification(
            work_files_sha256=manifest_digest(work),
            goal_files_sha256=manifest_digest(goals),
            goal_checkout_sha256=hashlib.sha256(str(source.resolve()).encode()).hexdigest(),
        )
    manifest = write_manifest(
        target,
        release_id=args.release_id,
        source_revision=revision,
        work_qualification=qualification,
    )
    verify_release(manifest, static_root=target / "web/dist", runtime_root=target)
    if args.alp_644_proof:
        require_goal_loop_proof(args.alp_644_proof, qualification=qualification, alp_644=True)
    print(f"Prepared release: {manifest}")


if __name__ == "__main__":
    main()
