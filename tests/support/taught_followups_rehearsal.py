"""Source-bind a native Ask journey before admitting the exact synthetic model turns."""

import argparse
import json
import os
import shutil
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from threading import Lock
from unittest.mock import patch
from xml.etree.ElementTree import ParseError

import pytest

import fyralis
from fyralis.providers import CodexCliConfig, CodexCliProvider
from scripts.serve_company_preview import AskCalls
from tests.product import test_dealer_sales_teaching as dealer_sales
from tests.product import test_taught_procurement_rules as procurement_rules
from tests.product import test_taught_sales_rules as sales_rules
from tests.product import test_remaining_analytics_workflows as remaining_workflows
from tests.product import test_management_brief_ask as management_brief
from tests.product.test_taught_followups import MODEL_MESSAGES, PLUGIN
from tests.support.jagadamba_model import MODEL, REASONING_EFFORT
from tests.support.jagadamba_photo_rehearsal import _deny_remote, _one_pass, _save, _sha

ROOT = Path(__file__).resolve().parents[2]
TEST = "tests/product/test_taught_followups.py::test_signed_ask_teaches_two_followup_methods"
_POPEN = subprocess.Popen
TIMEOUT_SECONDS = 120
FINANCIAL_TEST = "tests/product/test_remaining_analytics_workflows.py::test_signed_ask_teaches_remaining_analytics_workflows"


@dataclass(frozen=True)
class Contact:
    message: str
    domain: str
    required_preset: str | None = None
    absent_preset: str | None = None
    domains: tuple[str, ...] = ()


@dataclass(frozen=True)
class Journey:
    test: str
    plugin: str
    contacts: tuple[Contact, ...]
    fixtures: tuple[str, ...] = ()
    requires_witness: bool = False


JOURNEYS = {
    "cash-and-transfer": Journey(
        TEST,
        PLUGIN,
        tuple(Contact(message, domain) for message, domain in MODEL_MESSAGES.items()),
        (
            "tests/fixtures/jagadamba_analytics/inventory.csv",
            "tests/fixtures/jagadamba_analytics/inventory-stale.csv",
        ),
    ),
    "dealer-sales": Journey(
        "tests/product/test_dealer_sales_teaching.py::test_dealer_sales_teaching_with_and_without_installed_signal",
        dealer_sales.PLUGIN,
        (
            Contact(dealer_sales.TEACH, dealer_sales.DOMAIN, absent_preset=dealer_sales.PRESET),
            Contact(dealer_sales.TEACH, dealer_sales.DOMAIN, required_preset=dealer_sales.PRESET),
            Contact(dealer_sales.NOTE, dealer_sales.DOMAIN, required_preset=dealer_sales.PRESET),
        ),
    ),
    "sales-rules": Journey(
        "tests/product/test_taught_sales_rules.py::test_signed_ask_teaches_validates_and_runs_sales_rule",
        sales_rules.PLUGIN,
        tuple(
            Contact(message, domain, required_preset=sales_rules.PRESET)
            for message, domain in sales_rules.MODEL_MESSAGES.items()
        ),
    ),
    **{
        domain: Journey(
            f"{FINANCIAL_TEST}[{domain}]",
            remaining_workflows.PLUGIN,
            tuple(
                Contact(message, domain, required_preset=preset)
                for message in (
                    remaining_workflows.TEACH[domain],
                    *(
                        [remaining_workflows.AMBIGUOUS_EXPENSE_NOTE]
                        if domain == "expense_audit"
                        else []
                    ),
                    remaining_workflows.STAFF_NOTES[domain],
                    remaining_workflows.CONTACT_NOTES[domain],
                )
            ),
            ("tests/product/expense_audit_fixture.py",),
            requires_witness=True,
        )
        for domain, preset in remaining_workflows.PRESETS.items()
    },
    "management-brief": Journey(
        "tests/product/test_management_brief_ask.py::test_signed_ask_management_reports_and_hands_off_exact_finding",
        management_brief.PLUGIN,
        (
            Contact(management_brief.TEACH, "management", domains=management_brief.DOMAINS),
            *(
                Contact(message, "inventory", required_preset="overdue_transfer")
                for message in (
                    management_brief.TEACH_TRANSFER,
                    management_brief.AMBIGUOUS_TRANSFER_NOTE,
                    management_brief.TRANSFER_NOTE,
                    management_brief.TRANSFER_CONTACT,
                )
            ),
        ),
        (
            "tests/fixtures/jagadamba_analytics/inventory.csv",
            "tests/fixtures/jagadamba_analytics/inventory-stale.csv",
        ),
        requires_witness=True,
    ),
    "procurement-rules": Journey(
        "tests/product/test_taught_procurement_rules.py::test_signed_ask_teaches_and_runs_procurement_price_variance",
        procurement_rules.PLUGIN,
        tuple(
            Contact(message, domain, required_preset=procurement_rules.PRESET)
            for message, domain in procurement_rules.MODEL_MESSAGES.items()
        ),
    ),
}


def scope(executable, journey):
    if Path(fyralis.__file__).resolve() != ROOT / "src/fyralis/__init__.py":
        raise PermissionError("Use the Fyralis source from this rehearsal checkout.")
    files = {
        path
        for directory in ("src/fyralis", "migrations", "tests/support")
        for path in (ROOT / directory).rglob("*")
        if path.is_file() and path.suffix in {".py", ".sql"}
    }
    files.update(
        ROOT / name
        for name in (
            "pyproject.toml",
            "uv.lock",
            "migrations/manifest.json",
            journey.test.split("::", 1)[0],
            "tests/conftest.py",
            "tests/product/test_local_preview_session.py",
            "scripts/serve_company_preview.py",
            "scripts/jagadamba_release.py",
            *journey.fixtures,
        )
    )
    return {
        "root": str(ROOT),
        "test": journey.test,
        "contacts": [{**asdict(turn), "domains": list(turn.domains)} for turn in journey.contacts],
        "source": {str(path.relative_to(ROOT)): _sha(path.read_bytes()) for path in sorted(files)},
        "cli": str(executable),
        "cli_sha256": _sha(executable.read_bytes()),
        "model": MODEL,
        "effort": REASONING_EFFORT,
        "timeout_seconds": TIMEOUT_SECONDS,
        "maximum_contacts": len(journey.contacts),
    }


def require_proof(path, executable, journey):
    try:
        raw = path.read_bytes()
        proof = json.loads(raw)
        junit = path.with_name("pytest.xml")
        if (
            proof["kind"] != "native-taught-follow-ups-v1"
            or type(proof["contacts"]) is not int
            or proof["contacts"] != 0
            or proof["scope"] != scope(executable, journey)
            or proof["junit"] != _sha(junit.read_bytes())
            or not _one_pass(junit)
        ):
            raise ValueError("Native proof mismatch")
    except (OSError, ValueError, TypeError, KeyError, ParseError) as error:
        raise PermissionError("Missing, failed, stale, or foreign native Ask proof.") from error
    return _sha(raw)


class LiveAsk:
    def __init__(self, proof, executable, output, journey):
        self.proof, self.executable, self.output = proof, executable, output
        self.journey = journey
        self.digest = require_proof(proof, executable, journey)
        self.seen = set()
        self.lock = Lock()
        self.calls = AskCalls(
            output / "model", calls=len(journey.contacts), before_contact=self.check
        )
        self.model = CodexCliProvider(
            CodexCliConfig(
                executable=str(executable),
                model=MODEL,
                reasoning_effort=REASONING_EFFORT,
                timeout_seconds=TIMEOUT_SECONDS,
            ),
            runner=self.calls.invoke,
        )

    def check(self):
        if require_proof(self.proof, self.executable, self.journey) != self.digest:
            raise PermissionError("The admitted native Ask proof changed.")

    def interpret(self, *, message, context):
        self.check()
        scope = context.get("follow_up", {})
        presets = scope.get("presets", {})
        candidates = [
            item
            for item in self.journey.contacts
            if item.message == message
            and item.domain == scope.get("domain")
            and (item.required_preset is None or item.required_preset in presets)
            and item.absent_preset not in presets
        ]
        return self._contact(
            candidates, lambda: self.model.interpret_ask_turn(message=message, context=context)
        )

    def draft_management_brief(self, *, message, domains):
        self.check()
        candidates = [
            item
            for item in self.journey.contacts
            if item.message == message and item.domain == "management" and item.domains == domains
        ]
        return self._contact(
            candidates, lambda: self.model.draft_management_brief(message=message, domains=domains)
        )

    def _contact(self, candidates, invoke):
        with self.lock:
            if len(candidates) != 1 or candidates[0] in self.seen:
                raise PermissionError("Only one contact per admitted synthetic message is allowed.")
            self.seen.add(candidates[0])
            launched = False

            def launch(command, *args, **kwargs):
                nonlocal launched
                self.check()
                if launched or tuple(command[:2]) != (str(self.executable), "exec"):
                    raise PermissionError("Only the admitted Ask interpreter may start.")
                launched = True
                return _POPEN(command, *args, **kwargs)

            with patch.object(subprocess, "Popen", launch):
                result = invoke()
            _save(
                self.output / f"decision-{len(self.seen):02d}.json", result.model_dump(mode="json")
            )
            return result

    def save_witness(self, value):
        _save(self.output / "witness.json", value)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--proof", type=Path)
    parser.add_argument("--journey", choices=JOURNEYS, default="cash-and-transfer")
    args = parser.parse_args()
    journey = JOURNEYS[args.journey]
    available = shutil.which(CodexCliConfig().executable)
    if available is None:
        raise FileNotFoundError("The configured model CLI is unavailable.")
    executable = Path(available).resolve(strict=True)
    start = scope(executable, journey)
    if args.proof:
        require_proof(args.proof, executable, journey)
    else:
        sys.addaudithook(_deny_remote)
    os.umask(0o077)
    args.output.mkdir(mode=0o700, parents=True, exist_ok=False)
    live = LiveAsk(args.proof, executable, args.output, journey) if args.proof else None

    class Registration:
        @staticmethod
        def pytest_configure(config):
            if live is not None:
                config.pluginmanager.register(live, journey.plugin)

    junit = args.output.resolve() / "pytest.xml"
    try:
        result = pytest.main(
            [journey.test, "--tb=short", "-p", "no:cacheprovider", f"--junitxml={junit}"],
            plugins=[Registration()],
        )
    finally:
        if live is not None:
            usage = live.calls.budget.snapshot()
            live.calls.close()
    passed = result == 0 and _one_pass(junit) and scope(executable, journey) == start
    contacts = 0 if live is None else usage["physical_calls"]
    if live is not None:
        passed = (
            passed
            and contacts == len(journey.contacts)
            and usage["unknown_input_calls"] == 0
            and len(list(args.output.glob("decision-*.json"))) == len(journey.contacts)
            and (not journey.requires_witness or (args.output / "witness.json").is_file())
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
        require_proof(proof, executable, journey)
    _save(
        args.output / "result.json",
        {
            "status": "passed" if passed else "failed",
            "physical_model_calls": contacts,
        },
    )
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
