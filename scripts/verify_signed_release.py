#!/usr/bin/env python3
"""Verify the signed manifest and registry image without trusting a manifest status flag."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from typing import Any, cast

from fyralis.app.release import load_release_policy, validate_release_manifest
from scripts.build_release import _run, validate_candidate_artifacts


def cosign_container(policy: dict[str, Any], *, signing: bool = False) -> list[str]:
    command = [
        "docker",
        "run",
        "--rm",
        "--user",
        f"{os.getuid()}:{os.getgid()}",
        "--env",
        "HOME=/tmp",
        "--tmpfs",
        "/tmp:rw,nosuid,nodev,size=64m",
    ]
    config = Path(os.environ.get("DOCKER_CONFIG", str(Path.home() / ".docker"))).resolve()
    if (config / "config.json").is_file():
        command += [
            "--volume",
            f"{config}:/docker-config:ro",
            "--env",
            "DOCKER_CONFIG=/docker-config",
        ]
    if signing:
        for name in (
            "GITHUB_ACTIONS",
            "ACTIONS_ID_TOKEN_REQUEST_TOKEN",
            "ACTIONS_ID_TOKEN_REQUEST_URL",
        ):
            command += ["--env", name]
    return command


def verify_signed_release(
    manifest_path: Path, bundle: Path, *, wheel: Path, sbom: Path, scan_report: Path
) -> dict[str, Any]:
    paths = (manifest_path, bundle, wheel, sbom, scan_report)
    captured = {p: p.read_bytes() for p in paths}
    manifest = cast(dict[str, Any], json.loads(captured[manifest_path]))
    validate_release_manifest(manifest)
    validate_candidate_artifacts(manifest, wheel=wheel, sbom=sbom, scan_report=scan_report)
    policy = load_release_policy()
    identity = [
        "--certificate-oidc-issuer",
        policy["signing"]["issuer"],
        "--certificate-identity-regexp",
        policy["signing"]["identity_regexp"],
    ]
    command = cosign_container(policy)
    command += [
        "--volume",
        f"{manifest_path.resolve()}:/release/manifest.json:ro",
        "--volume",
        f"{bundle.resolve()}:/release/manifest.sigstore.json:ro",
        policy["tools"]["cosign"]["image"],
        "verify-blob",
        *identity,
        "--bundle",
        "/release/manifest.sigstore.json",
        "/release/manifest.json",
    ]
    _run(command)
    image = manifest["image"]
    reference = f"{image['repository']}@{image['digest']}"
    _run(
        [
            *cosign_container(policy),
            policy["tools"]["cosign"]["image"],
            "verify",
            *identity,
            reference,
        ]
    )
    validate_candidate_artifacts(manifest, wheel=wheel, sbom=sbom, scan_report=scan_report)
    if any(p.read_bytes() != content for p, content in captured.items()):
        raise RuntimeError("signed release artifacts changed during verification")
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--signature-bundle", type=Path, required=True)
    parser.add_argument("--wheel", type=Path, required=True)
    parser.add_argument("--sbom", type=Path, required=True)
    parser.add_argument("--scan-report", type=Path, required=True)
    args = parser.parse_args()
    try:
        verify_signed_release(
            args.manifest,
            args.signature_bundle,
            wheel=args.wheel,
            sbom=args.sbom,
            scan_report=args.scan_report,
        )
    except (OSError, RuntimeError, ValueError) as error:
        print(f"signed-release: FAIL: {error}")
        return 1
    print("signed-release: cryptographic manifest and image verification passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
