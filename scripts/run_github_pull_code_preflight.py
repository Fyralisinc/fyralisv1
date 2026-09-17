"""Validate the local GitHub pull-code artifact chain without reading code or providers."""

from __future__ import annotations

import argparse
import json
import os
import stat
import sys
from collections.abc import Sequence
from pathlib import Path

from pydantic import BaseModel

from fyralis.app.github_pull_code_runtime import (
    GitHubPullCodeLocalRuntimeConfigV1,
    compose_github_pull_code_local_runtime_v1,
)
from fyralis.connectors.github import GitHubInstallationAuthorityV1

_MAX_INPUT_BYTES = 1_000_000


class _UnavailableRuntimeDependencies:
    def __call__(self):  # type: ignore[no-untyped-def]
        raise RuntimeError("preflight cannot read current runtime authority")

    def read_file_contexts(self, **_kwargs):  # type: ignore[no-untyped-def]
        raise RuntimeError("preflight cannot read code")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--configuration", required=True, type=Path)
    parser.add_argument("--acquisition-authority", required=True, type=Path)
    parser.add_argument(
        "--require-admitted",
        action="store_true",
        help="return status 2 unless the validated local runtime is admitted",
    )
    return parser


def _load_private_contract[ContractT: BaseModel](
    path: Path, contract: type[ContractT]
) -> ContractT:
    if not path.is_absolute() or path.resolve() != path.absolute():
        raise ValueError("preflight input path is not an absolute direct path")
    descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    with os.fdopen(descriptor, "rb") as stream:
        metadata = os.fstat(descriptor)
        if (
            not stat.S_ISREG(metadata.st_mode)
            or metadata.st_uid != os.geteuid()
            or stat.S_IMODE(metadata.st_mode) != 0o600
            or metadata.st_size > _MAX_INPUT_BYTES
        ):
            raise ValueError("preflight input is not a bounded private regular file")
        raw = stream.read(_MAX_INPUT_BYTES + 1)
    if len(raw) > _MAX_INPUT_BYTES:
        raise ValueError("preflight input exceeds its size bound")
    value = contract.model_validate_json(raw, strict=True)
    expected = (
        json.dumps(
            value.model_dump(mode="json"),
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
        + "\n"
    ).encode("utf-8")
    if raw != expected:
        raise ValueError("preflight input is not canonical")
    return value


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        configuration = _load_private_contract(
            args.configuration, GitHubPullCodeLocalRuntimeConfigV1
        )
        acquisition_authority = _load_private_contract(
            args.acquisition_authority, GitHubInstallationAuthorityV1
        )
        unavailable = _UnavailableRuntimeDependencies()
        runtime = compose_github_pull_code_local_runtime_v1(
            configuration,
            acquisition_authority=acquisition_authority,
            github_authority_reader=unavailable,
            code_authority_reader=unavailable,
            code_file_reader=unavailable,
        )
        health = runtime.health()
    except (OSError, TypeError, ValueError, RuntimeError):
        print("GitHub pull-code preflight failed safely", file=sys.stderr)
        return 1

    print(
        json.dumps(
            health.model_dump(mode="json"),
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
    )
    if args.require_admitted and health.status != "admitted":
        print("GitHub pull-code preflight is not admitted", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
