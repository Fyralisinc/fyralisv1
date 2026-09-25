#!/usr/bin/env python3
"""Run one disabled or explicitly qualified local SCIP candidate."""

import argparse
import json
import os
from pathlib import Path

from fyralis.code_index.scip import ScipEnrichmentPolicyV1, ScipIndexerMatrixV1
from fyralis.code_index.scip_runner import (
    ScipRunnerBindingV1,
    ScipRunnerBundleV1,
    ScipRunnerInvocationV1,
    ScipRunStatusV1,
    run_scip_indexer_v1,
)
from fyralis.foundation import Contract


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    selection = parser.add_mutually_exclusive_group(required=True)
    selection.add_argument("--policy-file", type=Path)
    selection.add_argument("--candidate-matrix-file", type=Path)
    parser.add_argument("--invocation-file", type=Path, required=True)
    parser.add_argument("--runner-bundle-file", type=Path)
    parser.add_argument("--runner-binding", action="append", default=[])
    parser.add_argument("--output-directory", type=Path, required=True)
    parser.add_argument("--workspace", type=Path)
    parser.add_argument("--state-parent", type=Path)
    parser.add_argument("--indexer", type=Path)
    parser.add_argument("--scip-cli", type=Path)
    return parser


def _read_contract[ContractT: Contract](path: Path, contract_type: type[ContractT]) -> ContractT:
    if not path.is_absolute() or path.is_symlink() or not path.is_file():
        raise ValueError("contract input must be an absolute non-link file")
    return contract_type.model_validate_json(path.read_bytes(), strict=True)


def _output_directory(path: Path) -> Path:
    if not path.is_absolute() or path.is_symlink():
        raise ValueError("output directory must be an absolute non-link path")
    path.mkdir(mode=0o700)
    if path.stat().st_mode & 0o077:
        raise ValueError("output directory must not be accessible by group or other")
    if any(path.iterdir()):
        raise ValueError("output directory must be empty")
    return path.resolve(strict=True)


def _write_private(path: Path, payload: bytes) -> None:
    temporary = path.with_name(f".{path.name}.tmp")
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if temporary.exists():
            temporary.unlink()


def _runner_bindings(values: list[str]) -> tuple[ScipRunnerBindingV1, ...]:
    bindings: list[ScipRunnerBindingV1] = []
    for value in values:
        name, separator, raw_path = value.partition("=")
        path = Path(raw_path)
        if not separator or not name or not path.is_absolute():
            raise ValueError("runner bindings must use name=/absolute/path")
        bindings.append(ScipRunnerBindingV1(name=name, path=path))
    if len({binding.name for binding in bindings}) != len(bindings):
        raise ValueError("runner binding names must be unique")
    return tuple(bindings)


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    policy = (
        _read_contract(args.policy_file, ScipEnrichmentPolicyV1)
        if args.policy_file is not None
        else None
    )
    candidate_matrix = (
        _read_contract(args.candidate_matrix_file, ScipIndexerMatrixV1)
        if args.candidate_matrix_file is not None
        else None
    )
    runner_bundle = (
        _read_contract(args.runner_bundle_file, ScipRunnerBundleV1)
        if args.runner_bundle_file is not None
        else None
    )
    runner_bindings = _runner_bindings(args.runner_binding)
    invocation = _read_contract(args.invocation_file, ScipRunnerInvocationV1)
    output = _output_directory(args.output_directory)
    if candidate_matrix is not None or (policy is not None and policy.mode.value == "qualified"):
        missing = [
            name
            for name in ("workspace", "state_parent", "indexer", "scip_cli")
            if getattr(args, name) is None
        ]
        if missing:
            raise ValueError("qualified SCIP requires all execution paths")
    artifact = run_scip_indexer_v1(
        policy=policy,
        candidate_matrix=candidate_matrix,
        invocation=invocation,
        workspace_path=args.workspace or Path("/disabled"),
        state_parent=args.state_parent or Path("/disabled"),
        indexer_path=args.indexer or Path("/disabled"),
        scip_cli_path=args.scip_cli or Path("/disabled"),
        runner_bundle=runner_bundle,
        runner_bindings=runner_bindings,
    )
    receipt = (
        json.dumps(
            artifact.receipt.model_dump(mode="json"),
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        ).encode("utf-8")
        + b"\n"
    )
    if artifact.receipt.status is not ScipRunStatusV1.DISABLED:
        if artifact.scip_bytes is None or artifact.json_bytes is None:
            raise RuntimeError("complete SCIP result omitted its candidate artifacts")
        _write_private(output / "index.scip", artifact.scip_bytes)
        _write_private(output / "index.json", artifact.json_bytes + b"\n")
    # The receipt is the commit marker and must be published after its bound artifacts.
    _write_private(output / "receipt.json", receipt)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
