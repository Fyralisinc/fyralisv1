"""Source-bound replay of the signed synthetic collections week and its two receipt photos."""

import argparse
import os
import shutil
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

import pytest

from fyralis.app.media_reading import CliMediaReader
from fyralis.app.receivables_case_evidence import SOURCE
from fyralis.providers import CodexCliConfig, CodexCliProvider, CodexMediaTransport
from scripts.serve_company_preview import AskCalls
from tests.product.test_noisy_collections_week import (
    CASE_PROOF_PLUGIN,
    PHOTOS,
    PLUGIN,
    TEXT_MESSAGES,
)
from tests.support.jagadamba_model import MODEL, REASONING_EFFORT
from tests.support.jagadamba_photo_rehearsal import _deny_remote, _one_pass, _save, _sha
from tests.support.taught_followups_rehearsal import (
    ROOT,
    Contact,
    Journey,
    LiveAsk,
    require_proof,
    scope,
)

JOURNEY = Journey(
    "tests/product/test_noisy_collections_week.py::test_noisy_signed_collections_week",
    PLUGIN,
    tuple(
        Contact(message, "receivables", required_preset="overdue_receivable")
        for message in TEXT_MESSAGES
    ),
    (
        "tests/product/test_taught_followups.py",
        "tests/support/jagadamba_collections_week.py",
        *(str(path.relative_to(ROOT)) for path in PHOTOS),
    ),
    requires_witness=True,
)
TIMEOUT = 120
ASSIMILATION_REVISIONS = 3
CONTACTS_PER_REVISION = 4
_POPEN = subprocess.Popen


class LiveWeek:
    def __init__(self, proof, executable, output):
        self.ask = LiveAsk(proof, executable, output, JOURNEY)
        self.executable = executable
        self.output = output
        self.photos = {}
        self.observations = set()
        self.active_observation = None
        self.assimilation_calls = AskCalls(
            output / "assimilation-model",
            calls=ASSIMILATION_REVISIONS * CONTACTS_PER_REVISION,
            before_contact=self.ask.check,
        )
        self.assimilation_model = CodexCliProvider(
            CodexCliConfig(
                executable=str(executable),
                model=MODEL,
                reasoning_effort=REASONING_EFFORT,
                timeout_seconds=TIMEOUT,
            ),
            runner=self._assimilate,
            tool_runner=self._assimilate,
        )

    @contextmanager
    def assimilation_observation(self, evidence):
        self.ask.check()
        candidate = evidence.candidate
        identifier = str(evidence.evidence_id)
        if (
            self.active_observation is not None
            or identifier in self.observations
            or len(self.observations) >= ASSIMILATION_REVISIONS
            or str(candidate.tenant_id) != "jagadamba-analytics-qa"
            or candidate.source_instance_id != SOURCE
            or ":observation:" not in candidate.source_item_key
        ):
            raise PermissionError("Only the sealed synthetic invoice observations are admitted.")
        self.observations.add(identifier)
        self.active_observation = identifier
        self.remaining_turns = CONTACTS_PER_REVISION
        try:
            yield
        finally:
            self.active_observation = None

    def _assimilate(self, command, prompt, workspace, timeout, environment=None, abort=None):
        self.ask.check()
        if self.active_observation is None or self.remaining_turns == 0:
            raise PermissionError("Assimilation has no active source allowance.")
        if tuple(command[:2]) != (str(self.executable), "exec"):
            raise PermissionError("Only the native Assimilation provider may contact the model.")
        self.remaining_turns -= 1
        launched = False

        def launch(arguments, *args, **kwargs):
            nonlocal launched
            self.ask.check()
            if launched or tuple(arguments) != tuple(command):
                raise PermissionError("Only one admitted provider process may start per turn.")
            launched = True
            return _POPEN(arguments, *args, **kwargs)

        with patch.object(subprocess, "Popen", launch):
            return self.assimilation_calls.invoke(
                command, prompt, workspace, timeout, environment, abort
            )

    def photo(self, occurrence, content, index):
        self.ask.check()
        if index not in (0, 1) or index in self.photos or content != PHOTOS[index].read_bytes():
            raise PermissionError("Only the two sealed synthetic receipt photos are admitted.")
        started = launched = False

        def before_turn():
            nonlocal started
            self.ask.check()
            if started:
                raise PermissionError("A receipt photo allows one contact.")
            started = True
            self.photos[index] = _sha(content)
            _save(
                self.output / f"vision-{index}-start.json",
                {"sha256": self.photos[index], "model": MODEL},
            )

        def launch(command, *args, **kwargs):
            nonlocal launched
            self.ask.check()
            if launched or tuple(command[:3]) != (str(self.executable), "app-server", "--stdio"):
                raise PermissionError("Only the admitted receipt reader may start.")
            launched = True
            return _POPEN(command, *args, **kwargs)

        transport = CodexMediaTransport(
            CodexCliConfig(
                executable=str(self.executable),
                model=MODEL,
                reasoning_effort=REASONING_EFFORT,
                timeout_seconds=TIMEOUT,
            ),
            before_model_turn=before_turn,
        )
        reader = CliMediaReader(
            transport=transport,
            receipt_sink=lambda raw: (self.output / f"vision-{index}-provider.json").write_bytes(
                raw
            ),
        )
        with patch.object(subprocess, "Popen", launch):
            result = reader.read(occurrence, content)
        _save(self.output / f"vision-{index}-reading.json", result.model_dump(mode="json"))
        return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--proof", type=Path)
    args = parser.parse_args()
    available = shutil.which(CodexCliConfig().executable)
    if not available:
        parser.error("The configured model CLI is unavailable.")
    executable = Path(available).resolve(strict=True)
    start = scope(executable, JOURNEY)
    if args.proof:
        require_proof(args.proof, executable, JOURNEY)
    else:
        sys.addaudithook(_deny_remote)
    os.umask(0o077)
    args.output.mkdir(mode=0o700, parents=True, exist_ok=False)
    live = LiveWeek(args.proof, executable, args.output) if args.proof else None

    class CaseWitness:
        @staticmethod
        def save(value):
            _save(args.output / "case-evidence.json", value)

    class Registration:
        @staticmethod
        def pytest_configure(config):
            config.pluginmanager.register(CaseWitness(), CASE_PROOF_PLUGIN)
            if live is not None:
                config.pluginmanager.register(live, PLUGIN)

    junit = args.output.resolve() / "pytest.xml"
    try:
        result = pytest.main(
            [JOURNEY.test, "--tb=short", "-p", "no:cacheprovider", f"--junitxml={junit}"],
            plugins=[Registration()],
        )
    finally:
        if live is not None:
            usage = live.ask.calls.budget.snapshot()
            live.ask.calls.close()
            assimilation_usage = live.assimilation_calls.budget.snapshot()
            live.assimilation_calls.close()
    passed = (
        result == 0
        and _one_pass(junit)
        and scope(executable, JOURNEY) == start
        and (args.output / "case-evidence.json").is_file()
    )
    text_calls, photo_calls = (
        (0, 0) if live is None else (usage["physical_calls"], len(live.photos))
    )
    if live is None and passed:
        proof = args.output / "proof.json"
        _save(
            proof,
            {
                "kind": "native-taught-follow-ups-v1",
                "contacts": 0,
                "scope": start,
                "junit": _sha(junit.read_bytes()),
            },
        )
        require_proof(proof, executable, JOURNEY)
    if live is not None:
        passed = (
            passed
            and text_calls == len(TEXT_MESSAGES)
            and usage["unknown_input_calls"] == 0
            and photo_calls == len(PHOTOS)
            and (args.output / "witness.json").is_file()
            and len(live.observations) == ASSIMILATION_REVISIONS
            and assimilation_usage["physical_calls"] >= ASSIMILATION_REVISIONS
            and assimilation_usage["unknown_input_calls"] == 0
        )
    _save(
        args.output / "result.json",
        {
            "status": "passed" if passed else "failed",
            "text_calls": text_calls,
            "photo_calls": photo_calls,
            "assimilation_calls": assimilation_usage["physical_calls"] if live is not None else 0,
        },
    )
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
