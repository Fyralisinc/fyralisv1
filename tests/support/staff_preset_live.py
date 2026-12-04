"""Prove signed staff routing natively, then admit six read-only model contacts once."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from collections.abc import Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from xml.etree import ElementTree as ET

from tests.support.staff_workflow_qualification import (
    PAID_ROOT,
    digest,
    provider_identity,
    write_json,
)

ROOT = Path(__file__).resolve().parents[2]
# The revised routing trial has its own receipts and allowance. The earlier ledger stays closed.
OUTPUT = PAID_ROOT / "builtin-routing-revised"
CORPUS = ROOT / "tests/fixtures/staff_taught_workflows/six_cases.json"
TEST_FILE = "tests/product/test_staff_workflow_preset_routing.py"
TEST_NAME = "test_signed_ordinary_ask_activates_installed_staff_presets"
LIVE_PROOF_ENV = "FYRALIS_JAGADAMBA_BUILTIN_ROUTING_PROOF"
MESSAGES = {
    "collections": (
        "Please set up follow-up for overdue dealer invoices and their payment promises."
    ),
    "orders": "Can we start tracking dealer requests that we haven't supplied in full?",
    "lost_sales": (
        "Set up follow-up for outlets whose sales have fallen and check when they recover."
    ),
    "dispatch": (
        "Set up a check for truckloads where the receiver hasn't signed "
        "for all the bags we shipped."
    ),
    "management": (
        "Please open the investigation into why our electricity bill and power per tonne went up."
    ),
    "daily": "Can we begin reconciling the yard ledger with today's physical finished-stock count?",
}
CALL_LIMIT = len(MESSAGES)
SOURCE_PATHS = (
    "src/fyralis",
    "scripts",
    "deploy/jagadamba",
    "migrations",
    "pyproject.toml",
    "tests/conftest.py",
    "tests/retrieval/conftest.py",
    "tests/support",
    "tests/fixtures/staff_taught_workflows",
    TEST_FILE,
)


@dataclass(frozen=True)
class RoutingTrial:
    output: Path
    test_file: str
    test_name: str
    messages: Mapping[str, str]
    property_name: str = "activated_presets"
    model_receipt: str = "activated.json"
    witness_sources: tuple[str, ...] = ()


ROUTING = RoutingTrial(OUTPUT, TEST_FILE, TEST_NAME, MESSAGES)


def _source_digest(trial: RoutingTrial = ROUTING):
    from fyralis import __file__ as installed_module

    if Path(installed_module).resolve() != ROOT / "src/fyralis/__init__.py":
        raise PermissionError("Use the candidate checkout as the runtime")
    command = ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"]
    indexed = subprocess.check_output(
        [*command, "--", *SOURCE_PATHS, trial.test_file, *trial.witness_sources], cwd=ROOT
    )
    names = sorted(os.fsdecode(name) for name in set(indexed.split(b"\0")) if name)
    # Include newly added source files and deletions, with unambiguous name and content boundaries.
    rows = []
    for name in names:
        path = ROOT / name
        rows.append((name, digest(path) if path.is_file() and not path.is_symlink() else None))
    return hashlib.sha256(json.dumps(rows).encode()).hexdigest()


def _junit_identity(junit, trial: RoutingTrial = ROUTING):
    if junit.resolve(strict=True) != junit:
        raise ValueError("Foreign native JUnit")
    (case,) = ET.parse(junit).findall(".//testcase")
    if (
        case.get("name") != trial.test_name
        or case.get("classname") != trial.test_file.removesuffix(".py").replace("/", ".")
        or any(case.find(kind) is not None for kind in ("error", "failure", "skipped"))
    ):
        raise ValueError("Expected the passing signed native routing test")
    properties = {row.get("name"): row.get("value") for row in case.findall("properties/property")}
    if properties != {trial.property_name: ",".join(trial.messages)}:
        raise ValueError("Native routing did not pass all of the exact trial cases")
    return digest(junit)


def _proof_identity(junit, trial: RoutingTrial = ROUTING):
    return {
        "status": "passed",
        "checkout": str(ROOT),
        "source_sha256": _source_digest(trial),
        "junit_sha256": _junit_identity(junit, trial),
        "provider": provider_identity(),
    }


def require_native_proof(proof, trial: RoutingTrial = ROUTING):
    try:
        if (
            proof.resolve(strict=True) != proof
            or proof.parent.parent != trial.output
            or not proof.parent.name.startswith("native-")
            or proof.name != "proof.json"
        ):
            raise ValueError("Use the canonical private native routing proof")
        record = json.loads(proof.read_bytes())
        if record != _proof_identity(proof.parent / "native.xml", trial) or not record["provider"]:
            raise ValueError("Native routing proof, source or model identity changed")
        return record
    except (OSError, ValueError, TypeError, ET.ParseError) as error:
        raise PermissionError(f"Native preset routing proof denied: {error}") from error


@contextmanager
def routing_model(native, trial: RoutingTrial = ROUTING):
    names = tuple(trial.messages)
    messages = tuple(trial.messages.values())
    call_limit = len(names)
    if not (proof_arg := os.getenv(LIVE_PROOF_ENV)):
        yield native, lambda name, method: None
        if native.seen != list(names):
            raise AssertionError("Each signed native utterance must invoke the interpreter once")
        return

    from fyralis.providers.codex_cli import CodexCliConfig
    from fyralis.providers.product_ask_cli import ProductAskCliProvider
    from fyralis.providers.pursuit_dispatch import (
        PursuitDispatch,
        one_provider_contact,
        pursuit_dispatch,
    )
    from scripts.serve_company_preview import AskCalls
    from tests.support.jagadamba_model import CONTACT_TIMEOUT_SECONDS, RUN_WINDOW

    proof = Path(proof_arg)
    admitted = require_native_proof(proof, trial)
    admitted_sha256 = digest(proof)
    provider = admitted["provider"]
    deadline = datetime.now(UTC) + RUN_WINDOW
    completed = {}

    def guard():
        if (
            datetime.now(UTC) >= deadline
            or digest(proof) != admitted_sha256
            or require_native_proof(proof, trial) != admitted
        ):
            raise PermissionError("The routing deadline or admitted proof changed")

    calls = AskCalls(trial.output / "ledger", calls=call_limit, before_contact=guard)
    try:
        config = CodexCliConfig(
            executable=provider["path"],
            model=provider["model"],
            reasoning_effort=provider["effort"],
            timeout_seconds=CONTACT_TIMEOUT_SECONDS,
        )
        calls.configure_pursuits(config, guard)
        calls.save(
            "provider.json",
            {**provider, "proof_sha256": admitted_sha256, "call_limit": call_limit},
        )
        transport = calls.pursuit_transport.runner("ask")

        def invoke(command, prompt, workspace, timeout):
            guard()
            ordinal = len(completed)
            _, separator, data = prompt.partition('\n{"message":')
            if (
                not (workspace / "ask-turn-response.schema.json").is_file()
                or ordinal >= call_limit
                or calls.budget.snapshot()["physical_calls"] != ordinal
                or not separator
                or json.loads('{"message":' + data)["message"] != messages[ordinal]
            ):
                raise PermissionError("Only one interpreter contact per next exact signed case")
            pending = set()

            def reserve(command_id, kind):
                if kind != "model" or pending:
                    raise PermissionError("Only one inference with no model tools is admitted")
                pending.add(command_id)

            def settle(command_id, *, known, receipt=None):
                if known:
                    pending.remove(command_id)

            def allowance():
                return SimpleNamespace(
                    deadline=deadline,
                    model_limit=call_limit,
                    model_calls=calls.budget.snapshot()["physical_calls"],
                    tool_limit=0,
                    tool_calls=0,
                    unsettled=tuple(pending),
                )

            scope = PursuitDispatch(
                "jagadamba-staff-routing-" + names[ordinal],
                reserve,
                settle,
                allowance,
                False,
                guard,
                allow_model_tools=False,
            )
            with pursuit_dispatch(scope), one_provider_contact():
                return transport(command, prompt, workspace, timeout)

        def observed(name, method):
            if name != names[len(completed)] or (
                calls.budget.snapshot()["physical_calls"] != len(completed) + 1
            ):
                raise AssertionError("The signed case must account for one physical contact")
            completed[name] = method
            calls.save(trial.model_receipt, completed)
            print(f"Live signed routing result for {name}: {method}", flush=True)

        yield (
            ProductAskCliProvider(
                config, runner=invoke, tool_runner=invoke, stage_preflight=calls.stage_preflight
            ),
            observed,
        )
        if len(completed) != call_limit:
            raise AssertionError("The real Ask trial did not consume its exact case sequence")
    finally:
        calls.close()


def main(trial: RoutingTrial = ROUTING):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("native", "live"))
    parser.add_argument("--proof", type=Path)
    args = parser.parse_args()
    if (args.mode == "live") != (args.proof is not None):
        parser.error("--proof is required for live and forbidden for native")
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(map(str, (ROOT / "src", ROOT)))}
    env.pop(LIVE_PROOF_ENV, None)
    env.pop("FYRALIS_STAFF_TRIAL_MODE", None)
    env.pop("PYTEST_ADDOPTS", None)
    command = [
        sys.executable,
        "-m",
        "pytest",
        "-s",
        "-o",
        "junit_family=legacy",
        f"{trial.test_file}::{trial.test_name}",
    ]
    if args.mode == "live":
        require_native_proof(args.proof, trial)
        junit = trial.output / "live.xml"
        if (trial.output / "ledger").exists() or junit.exists():
            raise PermissionError("The routing allowance cannot be reopened")
        env[LIVE_PROOF_ENV] = str(args.proof)
        subprocess.run([*command, "--junitxml", str(junit)], cwd=ROOT, env=env, check=True)
        return

    trial.output.mkdir(mode=0o700, exist_ok=True)
    if trial.output.resolve(strict=True) != trial.output or trial.output.stat().st_mode & 0o077:
        raise PermissionError("Use the original private routing directory")
    directory = Path(tempfile.mkdtemp(prefix="native-", dir=trial.output))
    junit = directory / "native.xml"
    source = _source_digest(trial)
    provider = provider_identity()
    env["FYRALIS_STAFF_TRIAL_MODE"] = "native"
    plugin = "tests.support.staff_workflow_qualification_models"
    subprocess.run(
        [*command, "-p", plugin, "--junitxml", str(junit)],
        cwd=ROOT,
        env=env,
        check=True,
    )
    proof = _proof_identity(junit, trial)
    if proof["source_sha256"] != source or proof["provider"] != provider:
        raise PermissionError("Candidate source or provider changed during native routing")
    receipt = directory / "proof.json"
    write_json(receipt, proof)
    print(receipt, flush=True)


if __name__ == "__main__":
    main()
