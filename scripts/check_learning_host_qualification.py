#!/usr/bin/env python3
"""Fail closed on incomplete Learning host performance evidence; never run a provider or DB.

This checks pinned evidence and acceptance conditions. It does not independently establish
semantic correctness: the runtime/workload-bound native proof receipts remain required.
Functional qualification and synthetic timing are deliberately separate from Alpen performance.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "scripts/learning_host_qualification.json"


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def evaluate(contract: dict[str, Any], proof: dict[str, Any], runtime_root: Path) -> list[str]:
    """Qualify one matched complete operation, never a sum of selected helper benchmarks."""
    errors: list[str] = []

    def evidence(ref: Any, label: str) -> dict[str, Any] | None:
        try:
            if not isinstance(ref, dict) or set(ref) != {"path", "sha256"}:
                raise ValueError("expected a pinned path and sha256")
            path = Path(ref["path"])
            if _digest(path) != ref["sha256"]:
                raise ValueError("evidence digest mismatch")
            data = json.loads(path.read_text())
            if not isinstance(data, dict):
                raise ValueError("evidence is not an object")
            return data
        except (OSError, TypeError, ValueError, KeyError) as error:
            errors.append(f"{label}: {error}")
            return None

    def seconds(value: Any, label: str) -> float | None:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            errors.append(f"{label}: missing finite nonnegative seconds")
            return None
        if not math.isfinite(value) or value < 0:
            errors.append(f"{label}: missing finite nonnegative seconds")
            return None
        return float(value)

    if proof.get("version") != 1:
        errors.append("unsupported or missing evidence version")
    runs = proof.get("runs", {})
    if not isinstance(runs, dict):
        return [*errors, "runs must contain baseline, candidate and control"]
    measured: dict[str, float] = {}
    manifests: dict[str, dict[str, Any]] = {}
    for role in ("baseline", "candidate", "control"):
        run = runs.get(role)
        if not isinstance(run, dict):
            errors.append(f"{role}: missing complete-operation comparison run")
            continue
        for key in ("operation_id", "scope", "boundary"):
            if run.get(key) != contract[key]:
                errors.append(f"{role}: {key} is not the declared complete retained operation")
        if run.get("transaction_semantics") != "committed":
            errors.append(
                f"{role}: rollback/read-only evidence cannot prove committed save/handoff"
            )
        manifest = evidence(run.get("runtime_manifest"), role + " runtime manifest")
        if manifest is not None:
            manifests[role] = manifest
        evidence(run.get("workload"), role + " workload")
        evidence(run.get("outcome"), role + " outcome")
        for key in ("workload", "outcome"):
            if (run.get(key) or {}).get("sha256") != contract[f"expected_{key}_sha256"]:
                errors.append(f"{role}: {key} is not the pinned retained case")
        completion = evidence(run.get("completion"), role + " completion")
        if completion is not None and not all(
            completion.get(key) is True
            for key in ("target_completed", "first_and_later_exact", "original_publications_exact")
        ):
            errors.append(f"{role}: durable endpoint or preserved original/sibling did not pass")
        timing = evidence(run.get("timing"), role + " timing")
        if timing is None:
            continue
        host = seconds(timing.get("full_host_wall_seconds"), role + " full host")
        total = seconds(timing.get("total_app_and_native_wall_seconds"), role + " total")
        if timing.get("failure") is not None:
            errors.append(f"{role}: the measured operation failed")
        if host is None or total is None:
            continue
        measured[role] = host
        if host > total:
            errors.append(f"{role}: host exceeds total wall time")
        stages = run.get("stages", {})
        if not isinstance(stages, dict):
            stages = {}
        parts = []
        for stage in contract["required_stages"]:
            if stages.get(stage) is None:
                errors.append(f"{role}: missing stage {stage}")
            else:
                part = seconds(stages[stage], f"{role} {stage}")
                if part is not None:
                    if part == 0:
                        errors.append(f"{role}: missing stage work for {stage}")
                    parts.append(part)
        unknown = seconds(run.get("unattributed_host_seconds"), role + " unattributed host")
        if unknown is not None:
            if unknown > contract["max_unattributed_host_seconds"]:
                errors.append(f"{role}: unprofiled host time {unknown:.3f}s exceeds allowance")
            if abs(sum(parts) + unknown - host) > 0.05:
                errors.append(f"{role}: stage attribution does not reconcile full host wall time")

    candidate = runs.get("candidate")
    if not isinstance(candidate, dict):
        return errors
    for role in ("baseline", "control"):
        compared = runs.get(role)
        if not isinstance(compared, dict):
            continue
        for key in ("workload", "outcome"):
            if (candidate.get(key) or {}).get("sha256") != (compared.get(key) or {}).get("sha256"):
                errors.append(f"{role}: {key} differs from candidate; comparison is unmatched")
        if role in measured and "candidate" in measured and measured["candidate"] >= measured[role]:
            errors.append(f"candidate: complete operation is not faster than {role}")
    if "candidate" in measured and measured["candidate"] > contract["max_host_seconds"]:
        errors.append(
            f"candidate: full host budget exceeded ({measured['candidate']:.3f}s > "
            f"{contract['max_host_seconds']:.3f}s)"
        )
    before, control = runs.get("baseline"), runs.get("control")
    if (
        isinstance(before, dict)
        and isinstance(control, dict)
        and (
            (before.get("runtime_manifest") or {}).get("sha256")
            != (control.get("runtime_manifest") or {}).get("sha256")
        )
    ):
        errors.append("control: baseline runtime differs; control is not a matched old-path run")
    files = manifests.get("candidate", {}).get("files")
    if not isinstance(files, dict) or not files:
        errors.append("candidate: no pinned runtime files")
    else:
        root = runtime_root.resolve()
        for name, expected in files.items():
            path = (root / name).resolve()
            if not path.is_relative_to(root) or not path.is_file() or _digest(path) != expected:
                errors.append(f"candidate: actual runtime differs at {name}")

    checks = proof.get("checks", {})
    for name in contract["required_checks"]:
        if not isinstance(checks, dict) or name not in checks:
            errors.append(f"{name}: missing candidate/workload-bound native proof")
            continue
        check = evidence(checks.get(name) if isinstance(checks, dict) else None, name)
        if check is None:
            continue
        if check.get("passed") is not True:
            errors.append(f"{name}: native proof did not pass")
        for key, source in (
            ("runtime_manifest_sha256", "runtime_manifest"),
            ("workload_sha256", "workload"),
        ):
            if check.get(key) != (candidate.get(source) or {}).get("sha256"):
                errors.append(f"{name}: proof is not bound to candidate {source}")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--runtime-root", type=Path, default=ROOT)
    args = parser.parse_args()
    try:
        contract = json.loads(CONTRACT.read_text())
        proof = json.loads(args.evidence.read_text())
        errors = evaluate(contract, proof, args.runtime_root)
    except (OSError, ValueError, KeyError, TypeError) as error:
        errors = ["Invalid qualification evidence: " + str(error)]
    print(json.dumps({"performance_qualified": not errors, "failures": errors}, indent=2))
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
