#!/usr/bin/env python3
"""Publish only a clean, scanned candidate from the policy's GitHub tag workflow."""

from __future__ import annotations

import argparse
import json
import os
import re
from pathlib import Path
from typing import Any

from fyralis import __version__
from fyralis.app.release import load_release_policy, validate_release_manifest
from scripts.build_release import ROOT, _run, _source_snapshot, validate_candidate_artifacts
from scripts.verify_signed_release import cosign_container, verify_signed_release


def validate_publisher_identity(manifest: dict[str, Any], environment: dict[str, str]) -> None:
    tag = f"refs/tags/v{__version__}"
    expected = {
        "GITHUB_ACTIONS": "true",
        "GITHUB_EVENT_NAME": "push",
        "GITHUB_REPOSITORY": "Fyralisinc/fyralisv1",
        "GITHUB_REF": tag,
        "GITHUB_WORKFLOW_REF": f"Fyralisinc/fyralisv1/.github/workflows/release.yml@{tag}",
        "GITHUB_SHA": manifest["source"]["revision"],
    }
    if any(environment.get(k) != v for k, v in expected.items()) or any(
        not environment.get(k)
        for k in ("ACTIONS_ID_TOKEN_REQUEST_TOKEN", "ACTIONS_ID_TOKEN_REQUEST_URL")
    ):
        raise RuntimeError("publisher requires the exact release tag/workflow GitHub OIDC context")


def publish_release(output: Path) -> None:
    output = output.resolve()
    manifest_path = output / "release-manifest.json"
    manifest = json.loads(manifest_path.read_bytes())
    validate_release_manifest(manifest)
    wheel_name = manifest["wheel"]["filename"]
    if Path(wheel_name).name != wheel_name:
        raise ValueError("release wheel must be a filename")
    wheel, sbom, scan = (
        output / "wheel" / wheel_name,
        output / "sbom.cdx.json",
        output / "grype-report.json",
    )
    validate_candidate_artifacts(manifest, wheel=wheel, sbom=sbom, scan_report=scan)
    validate_publisher_identity(manifest, dict(os.environ))
    initial = _source_snapshot(ROOT)
    if initial != (manifest["source"]["revision"], "", manifest["source"]["tree_digest"]):
        raise RuntimeError("publisher source must match the clean candidate")
    if (
        _run(["git", "rev-parse", f"refs/tags/v{__version__}^{{commit}}"]).stdout.strip()
        != initial[0]
    ):
        raise RuntimeError("publisher tag does not point at the candidate revision")
    if (output / "manifest.sigstore.json").exists() or (output / "published-release.json").exists():
        raise RuntimeError("publisher output already contains signing artifacts")
    loaded = _run(["docker", "load", "--input", str(output / "fyralis-image.tar")]).stdout
    tags = re.findall(r"^Loaded image: (\S+)$", loaded, re.MULTILINE)
    if len(tags) != 1:
        raise RuntimeError("release archive must load exactly one image")
    actual = _run(
        ["docker", "image", "inspect", tags[0], "--format", "{{json .Descriptor}}"]
    ).stdout
    if json.loads(actual)["digest"] != manifest["image"]["digest"]:
        raise RuntimeError("release archive image digest mismatch")
    tag = f"{manifest['image']['repository']}:v{__version__}"
    # Revalidate after loading the archive and before the first remote mutation.
    validate_candidate_artifacts(manifest, wheel=wheel, sbom=sbom, scan_report=scan)
    if json.loads(manifest_path.read_bytes()) != manifest or _source_snapshot(ROOT) != initial:
        raise RuntimeError("release candidate changed before publication")
    _run(["docker", "tag", tags[0], tag])
    pushed = _run(["docker", "push", tag])
    if set(re.findall(r"digest: (sha256:[a-f0-9]{64})", pushed.stdout + pushed.stderr)) != {
        manifest["image"]["digest"]
    }:
        raise RuntimeError("published image digest differs from the qualified candidate")
    policy = load_release_policy()
    reference = f"{manifest['image']['repository']}@{manifest['image']['digest']}"
    _run(
        [
            *cosign_container(policy, signing=True),
            policy["tools"]["cosign"]["image"],
            "sign",
            "--yes",
            reference,
        ]
    )
    _run(
        [
            *cosign_container(policy, signing=True),
            "--volume",
            f"{output}:/release",
            policy["tools"]["cosign"]["image"],
            "sign-blob",
            "--yes",
            "--bundle",
            "/release/manifest.sigstore.json",
            "/release/release-manifest.json",
        ]
    )
    verified = verify_signed_release(
        manifest_path, output / "manifest.sigstore.json", wheel=wheel, sbom=sbom, scan_report=scan
    )
    if verified != manifest or _source_snapshot(ROOT) != initial:
        raise RuntimeError("publisher source or candidate changed during signing")
    (output / "published-release.json").write_text(
        json.dumps(
            {
                "image": reference,
                "manifest": "release-manifest.json",
                "signature_bundle": "manifest.sigstore.json",
                "verification": "cosign-manifest-and-image",
            },
            sort_keys=True,
        )
        + "\n"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    try:
        publish_release(args.output_dir)
    except (OSError, RuntimeError, ValueError, KeyError) as error:
        print(f"publish-release: FAIL: {error}")
        return 1
    print("publish-release: signed and cryptographically verified")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
