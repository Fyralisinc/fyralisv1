"""Run the thirty-query simulated analytics gate on an installed Jagadamba release."""

import argparse
import hashlib
import json
import os
import re
import sys
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from urllib.parse import quote, urlencode
from zoneinfo import ZoneInfo

import fyralis
from tests.support.analytics_fixtures import (
    FIXTURES,
    AnalyticsCase,
    AnalyticsExport,
    benchmark_exports,
)
from tests.support.packaged_pilot.browser.browser_probe import PilotBrowser

KATHMANDU = ZoneInfo("Asia/Kathmandu")
FILTER_LABELS = {
    "currency": "Currency",
    "dealer_id": "Dealer ID",
    "from_warehouse": "From warehouse",
    "grade": "Grade",
    "invoice_id": "Invoice ID",
    "material_id": "Material ID",
    "month": "Month",
    "plant_id": "Plant ID",
    "price_threshold_pct": "Price change threshold (%)",
    "sku": "SKU",
    "supplier_id": "Supplier ID",
    "to_warehouse": "To warehouse",
    "transfer_id": "Transfer ID",
    "volume_threshold_pct": "Volume change threshold (%)",
    "warehouse_id": "Warehouse ID",
}


class AnalyticsBrowser(PilotBrowser):
    def perform(self, name, steps, *, role="executive-1", **checks):
        return super().perform(name, steps, role=role, **checks)


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _cutoff(value: str) -> str:
    return datetime.fromisoformat(value).astimezone(KATHMANDU).strftime("%Y-%m-%dT%H:%M")


def _click(name: str, *, role="button") -> dict:
    return {"do": "click", "role": role, "name": name}


def _contains(value: str) -> dict:
    return {"do": "contains", "value": value}


def _type(name: str, value: str, *, role="textbox") -> dict:
    return {"do": "type", "role": role, "name": name, "value": value}


def _field(selector: str, value: str) -> dict:
    return {"do": "type", "css": selector, "value": value}


def _path(data: object, name: str) -> object:
    value = data
    for key in name.split("."):
        if isinstance(value, list):
            value = value[int(key)]
        elif isinstance(value, dict):
            value = value[key]
        else:
            raise TypeError(f"The projected path {name} stopped at {key}")
    return value


def _source_rows(value: object) -> set[int]:
    if isinstance(value, list):
        return set().union(*(_source_rows(item) for item in value))
    if not isinstance(value, dict):
        return set()
    rows: set[int] = set()
    for key, field in value.items():
        if key in {"sources", "source_rows", "physical_rows"} and isinstance(field, list):
            rows.update(row for row in field if type(row) is int and row > 1)
        if key in {"source_row", "physical_row"} and type(field) is int and field > 1:
            rows.add(field)
        rows.update(_source_rows(field))
    return rows


def _amount_tokens(text: str) -> set[Decimal]:
    return {
        Decimal(token.replace(",", ""))
        for token in re.findall(
            r"(?<![\w.-])-?\d+(?:,\d{3})*(?:\.\d+)?(?![\w.-])",
            text,
        )
    }


def _check_oracle(case: AnalyticsCase, answer: dict) -> dict:
    view = answer["analytics_answer"]
    data = view["data"]
    amounts = _amount_tokens(answer["answer"])
    expected_values = {}
    for path, expected in case.expected.items():
        actual = _path(data, path)
        if actual != expected or type(actual) is not type(expected):
            raise AssertionError(f"{case.id} {path}: expected {expected!r}, received {actual!r}")
        expected_values[path] = actual
        numeric = type(expected) is int or (
            isinstance(expected, str) and re.fullmatch(r"-?\d+(?:\.\d+)?", expected)
        )
        if numeric and Decimal(expected) not in amounts:
            raise AssertionError(f"{case.id} did not release {path} amount {expected} in Ask")
    missing_rows = set(case.expected_source_rows) - _source_rows(data)
    if missing_rows:
        raise AssertionError(f"{case.id} omitted source rows {sorted(missing_rows)}")
    abstains = case.disposition in {"abstention", "no_authoritative_rows"}
    expected_disposition = "abstention" if abstains else "answer"
    if view["disposition"] != expected_disposition:
        raise AssertionError(f"{case.id}: expected {expected_disposition}, received {view!r}")
    # Missing covered quantities stay absent rather than being rendered as fabricated zeros.
    if case.disposition == "limited_coverage" and not answer["coverage_statement"].strip():
        raise AssertionError(f"{case.id} omitted the coverage warning")
    if abstains and amounts:
        raise AssertionError(f"{case.id} released amounts despite abstaining: {amounts}")
    return expected_values


class AnalyticsJourney:
    def __init__(self, browser, host, installation, directory: Path, progress):
        from tests.support.packaged_pilot.pilot_host import Session

        self.browser, self.host, self.installation = browser, host, installation
        self.directory, self.progress = directory, progress
        self.executive = "executive-1"
        self.sessions = {role: Session(host, role) for role, _, _ in installation.roles}
        self.latest = {}
        self.answers = {}
        self.threads = set()

    def phase(self, name: str, steps: list[dict], *, role: str | None = None):
        result = self.browser.perform(name.lower(), steps, role=role or self.executive)
        expected_role = self.sessions[role or self.executive].identity["principal_id"]
        assert result["session"]["release"] == self.host.release.release_id
        assert result["session"]["principal"] == expected_role
        assert not result["errors"], result["errors"]
        failures = [entry for entry in result["network"] if entry["code"] >= 500]
        assert not failures, failures
        return result

    def login(self):
        for role in ("importer", self.executive):
            self.phase(f"login-{role}", [{"do": "login"}, _contains("Home")], role=role)

    @staticmethod
    def domain_steps(domain: str) -> list[dict]:
        return [
            {"do": "open", "url": "/"},
            _click("Analytics"),
            _click(domain.title()),
        ]

    @staticmethod
    def endpoint(domain: str, suffix: str = "", **params) -> str:
        query = urlencode(params)
        return f"/api/analytics/{domain}{suffix}" + (f"?{query}" if query else "")

    def query(self, domain: str, **params) -> dict:
        return self.sessions[self.executive].request(
            "GET",
            self.endpoint(domain, **params),
        )

    def browser_import(self, export: AnalyticsExport, *, number: int) -> int:
        source = self.directory / export.name
        source.write_bytes(export.content)
        steps = self.domain_steps(export.domain)
        prior = self.latest.get(export.domain)
        revision_label = (
            f"Replace accepted revision {prior['snapshot']['logical_revision']}"
            if prior is not None
            else "Accept the first revision"
        )
        steps.extend(
            [
                {"do": "click", "text": "Import an ERP export"},
                _contains(revision_label),
                {"do": "file", "name": "ERP export", "path": str(source)},
                _field(
                    ".analytics-import input[type=datetime-local]", _cutoff(export.source_as_of)
                ),
                _type("Expected rows", str(export.expected_rows), role="spinbutton"),
            ]
        )
        if isinstance(export.expected_total, dict):
            for index, (currency, amount) in enumerate(export.expected_total.items()):
                if index:
                    steps.append(_click("Add currency total"))
                steps.extend(
                    [
                        _field(f'.analytics-import input[name="currency-{index}"]', currency),
                        _field(f'.analytics-import input[name="total-{index}"]', amount),
                    ]
                )
        elif export.expected_total is not None:
            steps.append(_type("Control total", export.expected_total))
        steps.append(_click("Import export"))
        steps.append(_contains("ERP export accepted as revision"))
        observed = self.phase(f"accept-{export.domain}-{number}", steps, role="importer")
        endpoint = self.endpoint(export.domain, "/import")
        assert any(
            row["method"] == "POST"
            and row["path"] == endpoint
            and row["code"] == 201
            and row["contextSent"]
            and row["responseBoundToRequest"]
            for row in observed["network"]
        ), observed["network"]
        result = self.query(export.domain, as_of=export.source_as_of)
        revision = result["snapshot"]["logical_revision"]
        assert revision == (prior["snapshot"]["logical_revision"] + 1 if prior else 1)
        raw = self.sessions[self.executive].request(
            "GET",
            self.endpoint(export.domain, "/original", revision=revision),
            raw_response=True,
        )
        assert raw == export.content, (export.name, revision)
        self.latest[export.domain] = result
        self.progress("accept-" + export.name, snapshot=result["snapshot"])
        return revision

    @staticmethod
    def filter_steps(case: AnalyticsCase) -> list[dict]:
        steps = [_field(".analytics-filters input[type=datetime-local]", _cutoff(case.as_of))]
        if any(key != "view" for key in case.filters):
            steps.append({"do": "click", "text": "More filters"})
        for key, value in case.filters.items():
            if key == "view":
                steps.append({"do": "select", "role": "combobox", "name": "View", "value": value})
            elif key == "month":
                steps.append(_field(".analytics-filters input[type=month]", value))
            else:
                steps.append(_type(FILTER_LABELS[key], value))
        steps.append(_click("Apply filters"))
        return steps

    def browser_ask(self, export: AnalyticsExport, case: AnalyticsCase, revision: int) -> dict:
        observation = self.phase(
            case.id,
            [
                *self.domain_steps(export.domain),
                *self.filter_steps(case),
                _click("Ask about this view"),
                _type("Ask Fyralis", case.question),
                _click("Send to Fyralis"),
                {"do": "answer", "message": case.question, "timeout": 15_000},
            ],
        )
        submitted = [
            row
            for row in observation["wires"]
            if row["path"] == "/api/ask"
            and row["method"] == "POST"
            and row["input"].get("message_text") == case.question
        ]
        assert len(submitted) == 1, submitted
        admission = submitted[0]
        assert admission["code"] in {200, 201, 202}, admission
        thread_id = admission["input"]["thread_id"]
        assert not admission["input"].get("parent_request_id"), admission["input"]
        assert thread_id not in self.threads, f"{case.id} reused the earlier dashboard Ask thread"
        self.threads.add(thread_id)
        assert any(
            row["path"] == "/api/ask"
            and row["method"] == "POST"
            and row["contextSent"]
            and row["responseBoundToRequest"]
            for row in observation["network"]
        ), observation["network"]
        request_id = admission["receipt"]["conversation_id"]
        answer = next(
            row["receipt"]
            for row in observation["wires"]
            if row["receipt"].get("conversation_id") == request_id
            and row["receipt"].get("status") == "completed"
        )
        assert answer["semantic_calls"] == 0, answer
        view = answer["analytics_answer"]
        context = view["context"]
        assert context["domain"] == export.domain and context["revision"] == revision, context
        assert datetime.fromisoformat(context["as_of"]) == datetime.fromisoformat(case.as_of)
        for key, value in case.filters.items():
            assert context["filters"][key] == value, context
        assert view["original"]["sha256"] == export.sha256, view["original"]
        expected = _check_oracle(case, answer)
        visible = [line for line in answer["answer"].splitlines() if line]
        visible_steps = [_contains(line) for line in visible]
        opened_source = case == export.cases[0]
        if opened_source:
            visible_steps.extend(
                [
                    {**_click("Download the original ERP export"), "within": ".conversation-note"},
                    {
                        "do": "visible",
                        "within": ".conversation-note",
                        "css": 'button.artifact-download[aria-busy="false"]',
                    },
                ]
            )
        readback = self.phase(f"visible-{case.id}", visible_steps)
        if opened_source:
            assert any(
                entry["method"] == "GET"
                and entry["path"] == self.endpoint(export.domain, "/original")
                and entry["code"] == 200
                and entry["contextSent"]
                and entry["responseBoundToRequest"]
                for entry in readback["network"]
            ), readback["network"]
        self.answers[case.id] = answer
        record = {
            "id": case.id,
            "question": case.question,
            "context": context,
            "expected": expected,
            "observed": answer["answer"],
            "coverage": answer["coverage_statement"],
            "original": view["original"],
            "request_id": request_id,
            "thread_id": thread_id,
            "disposition": view["disposition"],
            "opened_source_in_browser": opened_source,
        }
        self.progress(case.id, answer=record)
        return record

    def signed_checks(self, latest: dict[str, AnalyticsExport]) -> dict:
        """Inspect signed native recovery and grant controls after the browser proves the rows."""
        reader = self.sessions[self.executive]
        importer = self.sessions["importer"]
        limited = self.sessions["limited"]
        other = self.sessions["foreign"]
        stale = next(
            answer
            for answer in self.answers.values()
            if answer["analytics_answer"]["context"]["filters"].get("transfer_id") == "TR-LATE-1"
        )
        stale_view = stale["analytics_answer"]
        historic_path = "/api/ask/" + quote(stale["conversation_id"], safe="")
        fresh = self.query(
            "inventory",
            as_of=stale_view["context"]["as_of"],
            view="transfer_reconciliation",
            transfer_id="TR-LATE-1",
        )
        assert fresh["data"]["rows"][0]["gap"] == "0"
        assert fresh["data"]["rows"][0]["status"] == "reconciled"
        assert reader.request("GET", historic_path)["analytics_answer"] == stale_view
        question = "Which transfer receipts were recorded by that cutoff?"
        ask = {
            "request_id": "qa-inventory-scope-follow-up",
            "thread_id": stale["thread_id"],
            "parent_request_id": stale["conversation_id"],
            "question": question,
            "message_text": question,
            "mode": "auto",
            "analytics_context": stale_view["context"],
        }
        conflict = reader.request(
            "POST",
            "/api/ask",
            {
                **ask,
                "analytics_context": {
                    **stale_view["context"],
                    "revision": fresh["snapshot"]["logical_revision"],
                },
            },
            status=409,
        )
        assert conflict["error"] == "analytics_scope_changed"
        followup = reader.request("POST", "/api/ask", ask)
        assert followup["analytics_answer"] == stale_view
        assert limited.request("GET", "/api/analytics/inventory")["domain"] == "inventory"
        for denied in (limited, other):
            denied.request("GET", "/api/analytics/procurement", status=(403, 404))
            denied.request("GET", "/api/analytics/procurement/original", status=(403, 404))
            denied.request("GET", historic_path, status=(403, 404))

        export = latest["inventory"]
        prior = fresh["snapshot"]["logical_revision"]
        reader.request(
            "POST",
            "/api/analytics/inventory/import",
            export.payload(
                "qa-unauthorized",
                expected_revision=prior,
            ),
            status=403,
        )
        command = "qa-inventory-complete-export-replay"
        cutoff = datetime.fromisoformat(export.source_as_of) + timedelta(minutes=1)
        valid = export.payload(command, expected_revision=prior, as_of=cutoff.isoformat())
        incomplete = {**valid, "expected_rows": export.expected_rows + 1}
        importer.request("POST", "/api/analytics/inventory/import", incomplete, status=422)
        assert self.query("inventory")["snapshot"]["logical_revision"] == prior
        accepted = importer.request("POST", "/api/analytics/inventory/import", valid, status=201)
        replay = importer.request("POST", "/api/analytics/inventory/import", valid, status=201)
        assert accepted["snapshot"] == replay["snapshot"]
        assert accepted["snapshot"]["logical_revision"] == prior + 1
        assert self.query("inventory")["snapshot"] == accepted["snapshot"]
        assert reader.request("GET", historic_path)["analytics_answer"] == stale_view

        unsupported = {
            "request_id": "qa-no-analytics-write",
            "question": "Approve and send payment for this inventory transfer.",
            "message_text": "Approve and send payment for this inventory transfer.",
            "mode": "auto",
            "analytics_context": stale_view["context"],
        }
        reader.request("POST", "/api/ask", unsupported, status=422)
        self.installation.set_access(self.executive, "inventory", granted=False)
        try:
            reader.request("GET", "/api/analytics/inventory", status=(403, 404))
            reader.request("GET", "/api/analytics/inventory/original", status=(403, 404))
            reader.request("GET", historic_path, status=(403, 404))
        finally:
            self.installation.set_access(self.executive, "inventory", granted=True)
        assert reader.request("GET", historic_path)["analytics_answer"] == stale_view
        preferences = self._personal_preferences(reader, limited)
        return {
            "source_withdrawal_and_restore": True,
            "same_tenant_without_scope_denied": True,
            "foreign_tenant_denied": True,
            "unauthorized_import_denied": True,
            "partial_export_rejected_without_overwrite": True,
            "complete_revision_and_duplicate_replay": accepted["snapshot"],
            "stale_transfer_open_and_fresh_revision_reconciled": True,
            "prior_ask_keeps_stale_transfer": True,
            "signed_followup_inherits_exact_scope": True,
            "changed_followup_scope_rejected_then_corrected": True,
            "write_shaped_ask_clarifies_without_dispatch": True,
            "historical_request": historic_path,
            "personal_preferences": preferences,
        }

    def _personal_preferences(self, reader, limited) -> dict:
        path = self.endpoint("inventory", "/preferences")
        report = self.query("inventory")
        overdue = next(
            finding
            for finding in report["findings"]
            if finding["category"] == "overdue_transfer"
            and finding["status"] == "open"
            and finding.get("unit") == "t"
            and Decimal(finding["amount"]) >= 5
        )
        finding = overdue["finding_id"]
        preferences = reader.request("GET", path)

        def edit(operation, **body):
            nonlocal preferences
            command = {
                "operation": operation,
                "expected_revision": preferences["revision"],
                "command_id": f"qa-analytics-personal-{operation}",
                **body,
            }
            preferences = reader.request("POST", path, command)
            return preferences

        watch = edit("watch", preset="overdue_transfer", threshold="5", unit="t")["watchlist"][0]
        assert watch["unit"] == "t" and finding in watch["matching_findings"]
        note = "Synthetic transfer reviewed by the signed executive."
        assert edit("note", finding_id=finding, note=note)["findings"][0]["note"] == note
        now = datetime.now(UTC)
        reminder = edit(
            "remind",
            finding_id=finding,
            at=(now - timedelta(minutes=1)).isoformat(),
        )["findings"][0]
        assert reminder["due"] is True
        snoozed = edit("snooze", finding_id=finding, until=(now + timedelta(hours=1)).isoformat())
        assert snoozed["findings"][0]["due"] is False
        assert finding not in snoozed["watchlist"][0]["matching_findings"]
        assert limited.request("GET", path)["watchlist"] == []
        assert limited.request("GET", path)["findings"] == []
        return {"finding_id": finding, "revision": snoozed["revision"], "personal_scope": True}


def run(release_root: Path, directory: Path) -> None:
    from scripts.company_release import verify_release
    from tests.support.analytics_host import AnalyticsHost, mount
    from tests.support.jagadamba_rehearsal import _guard_deterministic
    from tests.support.packaged_pilot.database import owned
    from tests.support.packaged_pilot.pilot_host import Session

    manifest = release_root / "release.json"
    release = verify_release(manifest, static_root=release_root / "plugins/web/client/dist")
    if release.profile != "jagadamba":
        raise ValueError("Use a reduced Jagadamba release")
    exports = benchmark_exports()
    latest = {export.domain: export for export in exports}
    directory.mkdir(mode=0o700, parents=True, exist_ok=False)
    os.umask(0o077)
    verified_sources = (
        Path(__file__),
        Path(__file__).with_name("analytics_host.py"),
        Path(__file__).with_name("analytics_fixtures.py"),
        Path(__file__).with_name("jagadamba_rehearsal.py"),
        Path(__file__).with_name("jagadamba_procurement_fixtures.py"),
        Path(__file__).with_name("jagadamba_receivables_fixtures.py"),
        Path(__file__).parent / "packaged_pilot/database.py",
        Path(__file__).parent / "packaged_pilot/pilot_host.py",
        Path(__file__).parent / "packaged_pilot/browser/browser.mjs",
        Path(__file__).parent / "packaged_pilot/browser/browser_probe.py",
        FIXTURES / "inventory-benchmark.json",
    )
    receipt = {
        "release_id": release.release_id,
        "manifest_sha256": _sha(manifest),
        "runner_sha256": {str(path): _sha(path) for path in verified_sources},
        "fixture_sha256": {export.name: export.sha256 for export in exports},
        "status": "running",
        "answers": [],
        "imports": {},
    }

    def checkpoint(name, *, snapshot=None, answer=None):
        receipt["phase"] = name
        if answer is not None:
            receipt["answers"].append(answer)
        if snapshot is not None:
            receipt["imports"][name] = snapshot
        path = directory / "result.json"
        partial = path.with_suffix(".part")
        partial.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n")
        partial.replace(path)

    checkpoint("preflight")
    _guard_deterministic()
    try:
        with owned(directory) as connect:
            installation = mount(connect, directory)
            roles = tuple(role for role, _, _ in installation.roles)
            host = AnalyticsHost(directory, release, release_root, roles=roles)
            try:
                host.start(installation)
                browser = AnalyticsBrowser(
                    directory / "browser",
                    {
                        "origin": host.origin,
                        "roles": roles,
                        **{
                            role: {"credential_file": str(host.credentials[role])} for role in roles
                        },
                    },
                )
                try:
                    journey = AnalyticsJourney(browser, host, installation, directory, checkpoint)
                    journey.login()
                    for index, export in enumerate(exports, start=1):
                        revision = journey.browser_import(export, number=index)
                        for case in export.cases:
                            journey.browser_ask(export, case, revision)
                    checks = journey.signed_checks(latest)
                finally:
                    browser.close()
            finally:
                host.stop()

            restored = mount(connect, directory, seed=False)
            host.reserve(0)
            try:
                host.start(restored)
                reopened = Session(host, journey.executive).request(
                    "GET", checks["historical_request"]
                )
                historic = journey.answers["I-10"]
                assert reopened["analytics_answer"] == historic["analytics_answer"]
                checks["cold_host_reopened_original_scope"] = True
            finally:
                host.stop()
            assert installation.model_calls + restored.model_calls == 0
            receipt["semantic_provider_calls"] = 0
            receipt["signed_checks"] = checks
        answers = receipt["answers"]
        distinct = len({item["request_id"] for item in answers})
        direct = sum(item["disposition"] == "answer" for item in answers)
        assert len(answers) == distinct == 30 and direct >= 27, (len(answers), distinct, direct)
        assert _sha(manifest) == receipt["manifest_sha256"]
        assert all(_sha(path) == receipt["runner_sha256"][str(path)] for path in verified_sources)
    except BaseException as error:
        receipt.update(status="failed", detail=str(error))
        checkpoint(receipt["phase"])
        raise
    receipt.update(status="passed", correct_first_answers=direct, bounded_abstentions=30 - direct)
    checkpoint("complete")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("release", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    release = args.release.resolve()
    if Path(fyralis.__file__).resolve() != release / "src/fyralis/__init__.py":
        parser.error("Set PYTHONPATH to the installed release src followed by the test checkout")
    sys.path.insert(0, str(release))
    run(release, args.output.resolve())


if __name__ == "__main__":
    main()
