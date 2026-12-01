from __future__ import annotations

import json
from pathlib import Path

from fyralis.connectors.telegram.tdlib import (
    TDLibNativePinV1,
    TDLibSourceLockV1,
    load_tdlib_native_pin_v1,
    load_tdlib_source_lock_v1,
)

ROOT = Path(__file__).parents[2]
LOCK = ROOT / "deploy" / "telegram" / "tdlib" / "lock.json"
DOCKERFILE = ROOT / "deploy" / "telegram" / "tdlib" / "Dockerfile"
NATIVE_PIN = ROOT / "deploy" / "telegram" / "tdlib" / "native-pin-linux-amd64.json"


def test_tdlib_source_and_linux_amd64_build_inputs_are_exactly_locked() -> None:
    lock = load_tdlib_source_lock_v1(LOCK)

    assert lock == TDLibSourceLockV1(
        schema_version="fyralis-tdlib-source-lock-v1",
        source_repository="https://github.com/tdlib/td",
        source_commit="4c6377aa7386c39217878a9a56d581922ad37ca4",
        source_archive_url=(
            "https://github.com/tdlib/td/archive/4c6377aa7386c39217878a9a56d581922ad37ca4.tar.gz"
        ),
        source_archive_sha256=("472015605fffa826bfba6ccf7d888905b436ecce94c8a6826203792edfbe5731"),
        source_archive_size_bytes=5_901_194,
        license_spdx="BSL-1.0",
        build_image=(
            "debian@sha256:99c0b25c46d0214d5a2091092e7908907dcaecd6a962cde0ac700acee222b6f3"
        ),
        target_platform="linux/amd64",
        cmake_target="tdjson",
    )


def test_tdlib_build_recipe_uses_only_the_locked_source_and_target() -> None:
    lock = json.loads(LOCK.read_bytes())
    recipe = DOCKERFILE.read_text(encoding="utf-8")

    assert f"FROM --platform=linux/amd64 {lock['build_image']}" in recipe
    assert lock["source_archive_url"] in recipe
    assert lock["source_archive_sha256"] in recipe
    assert lock["source_commit"] in recipe
    assert "--target tdjson" in recipe
    assert "build-packages-linux-amd64.txt" in recipe
    assert "dpkg-query" in recipe
    assert "git clone" not in recipe
    assert ":latest" not in recipe
    assert "curl |" not in recipe
    assert "wget |" not in recipe


def test_locally_qualified_native_artifact_is_exactly_pinned() -> None:
    source = load_tdlib_source_lock_v1(LOCK)
    native = load_tdlib_native_pin_v1(NATIVE_PIN)
    assert native.source_commit == source.source_commit
    assert native == TDLibNativePinV1(
        library_sha256="b7731d9aaeada9eee6877edae046ba81e477cd7845e5c632868342db7b479b41",
        source_commit="4c6377aa7386c39217878a9a56d581922ad37ca4",
        expected_version="1.8.69",
        target_platform="linux/amd64",
    )
