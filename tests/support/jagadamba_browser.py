"""Exercise the three-invoice qualification through installed signed browser controls."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import time
from urllib.parse import quote, urlencode

from tests.support.jagadamba_fixtures import (
    CASE_TIME,
    CORRECT,
    CREATE,
    EXPECTED,
    EXPECTED_TOTALS,
    INTERMEDIATE,
    METHOD_NAME,
    invoice_csv,
    invoice_id,
)
from tests.support.packaged_pilot.browser.pilot_journey import click, contains
from tests.support.packaged_pilot.pilot_host import Session


def _input(name, value):
    return {"do": "type", "role": "textbox", "name": name, "value": value}


def _endpoint(workflow):
    return f"/api/workflows/authoring/{quote(workflow, safe='')}"


def _wire(observation, *, operation=None, message=None, expected=(200,)):
    matches = [
        row
        for row in observation["wires"]
        if row["method"] == "POST"
        and row["code"] in expected
        and isinstance(row["input"], dict)
        and (
            row["input"].get("operation") == operation and row["path"].endswith("/commands")
            if operation
            else row["input"].get("message_text") == message and row["path"] == "/api/ask"
        )
    ]
    assert len(matches) == 1, [(r["path"], r["method"], r["code"]) for r in observation["wires"]]
    return matches[0]


def _binding(work):
    request = work["request"]
    return request["capability_id"], request["capability_version"]


class InvoiceJourney:
    def __init__(self, browser, host, provider, checkpoint):
        self.browser, self.host, self.provider = browser, host, provider
        self.checkpoint = checkpoint
        self.sessions = {role: Session(host, role) for role in host.credentials}
        self.steps = {}
        self.accepted = {}
        self.reports = {}
        self.commands = {}
        self.checks = {}
        self.open_ask = set()
        self.aid = None

    def phase(self, name, steps, *, role="operator", fresh_session=False):
        result = self.browser.perform(
            name,
            steps,
            role=role,
            fresh_session=fresh_session,
            release_id=self.host.release.release_id,
            timeout=145,
        )
        assert not result["errors"], result["errors"]
        assert all(request["code"] < 500 for request in result["network"]), result["network"]
        self.steps[name] = {"url": result["url"], "screenshot": result["screenshot"]}
        self.checkpoint(name)
        return result

    def login(self, role, *, fresh=False):
        result = self.phase(
            ("fresh-" if fresh else "login-") + role,
            [{"do": "login"}, contains("Home")],
            role=role,
            fresh_session=fresh,
        )
        assert result["session"]["principal"] == self.sessions[role].identity["principal_id"]
        self.open_ask.discard(role)

    def ask(self, name, message, *, role="operator", new_conversation=False):
        opening = []
        if new_conversation:
            opening.extend([click("Conversations"), click("New conversation")])
        elif role not in self.open_ask:
            opening.append(click("Ask Fyralis", exact=False))
        steps = [
            *opening,
            _input("Ask Fyralis", message),
            click("Send to Fyralis"),
            {"do": "answer", "message": message, "timeout": 130000},
        ]
        result = self.phase(name, steps, role=role)
        self.open_ask.add(role)
        admitted = _wire(result, message=message, expected=(200, 201, 202))
        assert any(
            row["path"] == admitted["path"] and row["method"] == "POST" and row["contextSent"]
            for row in result["network"]
        )
        conversation = admitted["receipt"]["conversation_id"]
        answer = next(
            row["receipt"]
            for row in result["wires"]
            if row["receipt"].get("conversation_id") == conversation
            and row["receipt"].get("status") not in ("pending", "running")
        )
        self.commands[name] = {"input": admitted["input"], "conversation": conversation}
        return {**answer, **(answer.get("message_receipt") or {})}

    def command(self, name, operation, button, *, prior=(), subsequent=(), expected=(200,)):
        result = self.phase(
            name,
            [
                *prior,
                {**click(button), "within": ".workflow-review"},
                {"do": "workflow-command", "operation": operation, "timeout": 130000},
                *subsequent,
            ],
        )
        command = _wire(result, operation=operation, expected=expected)
        assert any(
            row["path"] == command["path"] and row["method"] == "POST" and row["contextSent"]
            for row in result["network"]
        )
        self.commands[name] = command["input"]
        return command["receipt"].get("workflow")

    def list_invoices(self, role="operator"):
        return self.sessions[role].request("GET", "/api/invoices")["invoices"]

    def import_invoice(self, case):
        source = self.host.directory / ("invoice-" + case + ".csv")
        source.write_bytes(invoice_csv(case))
        browser = self.phase(
            "signed-import-" + case.lower(),
            [
                click("Invoices"),
                {"do": "file", "name": "ERP export", "path": str(source)},
                _input("Control total (t)", EXPECTED_TOTALS[case]),
                click("Import export"),
                {"do": "submitted", "path": "/api/invoices/import"},
                contains("ERP export accepted as revision"),
            ],
            role="importer",
        )
        matches = [
            row
            for row in browser["wires"]
            if row["path"] == "/api/invoices/import"
            and row["method"] == "POST"
            and 200 <= row["code"] < 300
        ]
        assert len(matches) == 1, browser["network"]
        self.commands["import-" + case] = matches[0]
        selected = next(
            item for item in self.list_invoices() if item["invoice_id"] == invoice_id(case)
        )
        self.accepted[case] = selected
        self.checkpoint("accepted-invoice-" + case.lower())
        return selected

    def workflow(self, authoring_id=None, *, role="operator"):
        return self.sessions[role].request("GET", _endpoint(authoring_id or self.aid))["workflow"]

    def work(self, work_id, role):
        return self.sessions[role].request("GET", f"/api/work/{quote(work_id, safe='')}")["work"]

    def completed(self, work_id, *, role="operator"):
        deadline = time.monotonic() + 600
        while time.monotonic() < deadline:
            frame = self.work(work_id, role)
            if frame["status"] == "completed":
                return frame
            assert frame["status"] not in ("failed", "cancelled", "needs_attention", "waiting"), (
                frame
            )
            time.sleep(0.25)
        raise TimeoutError(f"Work did not complete within its rehearsal window: {work_id}")

    def report(self, key, frame, *, role="operator"):
        results = [
            result
            for result in frame["results"]
            if result["tool"]["tool_id"] in ("invoice.report", "invoice.verify")
            and result["status"] == "completed"
            and result["command_id"] not in frame.get("invalidated_commands", [])
        ]
        assert len(results) == 2, results
        assert results[0]["tool"]["tool_id"] == "invoice.report"
        assert results[1]["tool"]["tool_id"] == "invoice.verify"
        write, verify = (json.loads(value["data_json"]) for value in results)
        assert verify["valid"] is True
        assert results[1]["command_id"] in frame["completion_commands"]
        (ref,) = write["artifacts"]
        resource = quote(ref["resource_id"], safe="")
        identifier = quote(ref["artifact_id"], safe="")
        reopened = self.sessions[role].request(
            "GET",
            f"/api/artifacts/{resource}/{identifier}?revision={ref['logical_revision']}&download=1",
        )
        expected = key if key in EXPECTED else "c-reused"
        assert reopened == EXPECTED[expected], (reopened, EXPECTED[expected])
        self.reports[key] = {
            "ref": ref,
            "rows": reopened,
            "work_id": frame["request"]["command_id"],
            "commands": [r["command_id"] for r in results],
        }

    def matching_catalog(self):
        listing = self.sessions["operator"].request(
            "GET", f"/api/capabilities?provider_object_id={quote(self.provider, safe='')}"
        )
        return [
            item for item in listing["items"] if item["record"]["definition"]["name"] == METHOD_NAME
        ]

    def c_sources(self, selected):
        revision = selected["revision"]
        query = urlencode({"as_of": CASE_TIME, "revision": revision["logical_revision"]})
        source = self.sessions["operator"].request(
            "GET",
            "/api/invoices/" + quote(revision["artifact_id"], safe="") + "?" + query,
        )
        assert source["invoice_key"] == selected["key"] and source["revision"] == revision
        original = source["source"]["original"]
        resource = quote(original["resource_id"], safe="")
        identifier = quote(original["artifact_id"], safe="")
        raw = self.sessions["operator"].request(
            "GET",
            f"/api/artifacts/{resource}/{identifier}?revision={original['logical_revision']}&download=1",
            raw_response=True,
        )
        assert hashlib.sha256(raw).hexdigest() == original["sha256"]
        physical_rows = dict(enumerate(csv.DictReader(io.StringIO(raw.decode())), start=2))
        facts = {line["line_id"]: line for line in source["lines"]}
        saved = self.reports["c-reused"]
        for report_line in saved["rows"]:
            fact = facts[report_line["line_id"]]
            assert report_line["gap"] == fact["gap"] and report_line["unit"] == fact["unit"]
            for receipt in report_line["receipt_ids"]:
                real_row = physical_rows[fact["receipt_rows"][receipt]]
                assert real_row["invoice_id"] == selected["invoice_id"], real_row
                assert real_row["receipt_id"] == receipt and real_row["line_id"] == fact["line_id"]
        saved["original"] = original

    def approve(self, phase, evidence):
        reviewed = self.command(phase, "approve_trial", "Run this plan")
        assert reviewed and reviewed["trial_work_id"], reviewed
        work = self.completed(reviewed["trial_work_id"])
        self.report(evidence, work)
        return work

    def revise(self, name, instruction, output):
        feedback = self.ask(
            name, f"{instruction} Apply this to review {self.aid}. Use output_id={output}."
        )
        assert feedback["workflow"]["authoring_id"] == self.aid, feedback
        self.phase(name + "-review", [{"do": "workflow-review"}])
        current = self.workflow()
        assert current["phase"] == "review", current
        return current

    def qualify(self, candidate, *, name, expected):
        initial = [
            {"do": "click", "text": "Set up an independent case"},
            {
                "do": "select",
                "role": "combobox",
                "name": "Independent invoice",
                "value": candidate["key"],
            },
            _input("Expected invoice line", "B-overdue"),
            _input("Expected quantity", "2"),
            _input("Expected unit", "t"),
            _input("Expected receipt IDs", "RECEIPT-B-103"),
        ]
        report = self.command(
            name,
            "qualify_case",
            "Run independent case",
            prior=[{**step, "within": ".workflow-review"} for step in initial],
            expected=expected,
        )
        return report

    def reuse(self, candidate, role, label, output):
        result = self.ask(
            label,
            f"Run my saved {METHOD_NAME} on invoice={candidate['revision']['artifact_id']} "
            f"at {CASE_TIME} with output_id={output}. "
            "Read from ERP invoices and save in Invoice reports.",
            role=role,
            new_conversation=role == "operator",
        )
        selected = result.get("workflow")
        if selected and not selected.get("trial_work_id"):
            self.phase(label + "-select", [{"do": "workflow-selection"}], role=role)
            selected = self.workflow(selected["authoring_id"], role=role)
        work = result.get("work") or (selected or {}).get("trial_work")
        work_id = (work or {}).get("request", {}).get("command_id") or (
            (selected or {}).get("trial_work_id")
        )
        assert work_id, result
        return self.completed(work_id, role=role)

    def execute(self):
        for role in ("operator", "reviewer", "importer", "use-only"):
            self.login(role)
        assert len({s.identity["principal_id"] for s in self.sessions.values()}) == 4
        assert self.matching_catalog() == []
        self.checks["catalog_initially_absent"] = True
        assert self.list_invoices() == []

        a = self.import_invoice("A")
        initial = self.ask(
            "teach-a",
            f"{CREATE} Trial invoice={a['revision']['artifact_id']} at {CASE_TIME} "
            "and use output_id=a-initial.json.",
        )
        self.aid = initial["workflow"]["authoring_id"]
        self.checks["signed_ask"] = True
        self.phase("propose-a", [{"do": "workflow-review"}])
        current = self.workflow()
        assert current["phase"] == "review" and current["method"] is None, current
        self.approve("run-a-positive-lines", "a-initial")
        reviewed_a = self.revise("correct-a-intermediate", INTERMEDIATE, "a-reviewed.json")
        self.approve("rerun-a-intermediate", "a-reviewed")
        self.checks["a_rule_corrected"] = True

        b = self.import_invoice("B")
        assert b["key"] != a["key"]
        # Use a signed direct command to prove the lower boundary still rejects A
        # even when a client bypasses the case picker's filtering.
        current = self.workflow()
        binding = current["invoice_qualification"]
        rejected = {
            "command_id": "qa-same-invoice-a-as-b",
            "expected_revision": current["revision"],
            "target_digest": current["review_digest"],
            "operation": "qualify_case",
            "payload": {
                "invoice_revision": a["revision"]["logical_revision"],
                "values": {
                    binding["invoice_slot"]: a["revision"]["artifact_id"],
                    binding["output_slot"]: "same-a.json",
                },
                "expected_artifacts": [
                    {
                        "resource_id": binding["resource_id"],
                        "artifact_id": "same-a.json",
                        "format": "json",
                        "expected_json": json.dumps(EXPECTED["a-reviewed"]),
                    }
                ],
            },
        }
        denial = self.sessions["operator"].request(
            "POST", _endpoint(self.aid) + "/commands", rejected, status=(409, 422)
        )
        assert "invoice" in denial["detail"].casefold(), denial
        assert self.workflow().get("qualification_trial_id") is None
        self.checks["same_invoice_rejected"] = True
        failed_b = self.qualify(b, name="owner-enters-b", expected=(200,))
        expectation = failed_b["qualification_expectation"]
        assert (
            expectation["rows"] == EXPECTED["b-reviewed"] and expectation["invoice_key"] == b["key"]
        )
        bad_work = self.completed(failed_b["qualification_trial_id"])
        self.report("b-failed", bad_work)
        self.checks["b_expectation_submitted"] = True
        failed_save = self.command(
            "reject-b-publication",
            "save_method",
            "Use this method next time",
            subsequent=(
                {
                    "do": "visible",
                    "role": "region",
                    "name": "Independent case comparison",
                    "within": ".workflow-review",
                },
                contains("B-boundary"),
            ),
        )
        assert failed_save["qualification_differences"] == [
            {"line_id": "B-boundary", "expected": None, "actual": EXPECTED["b-failed"][0]}
        ]
        assert failed_save["method"] is None and self.matching_catalog() == []
        self.checks["b_failed_save"] = True

        corrected_a = self.revise("correct-method-after-b", CORRECT, "a-corrected.json")
        assert reviewed_a["draft"]["digest"] != corrected_a["draft"]["digest"]
        assert next(item for item in self.list_invoices() if item["key"] == a["key"]) == a
        self.approve("rerun-a-corrected", "a-reviewed")
        self.phase("read-corrected-a", [{**click("Refresh method"), "within": ".workflow-review"}])
        corrected_b = self.command(
            "rerun-b-preserved-expectation", "qualify_case", "Rerun independent case"
        )
        assert self.commands["rerun-b-preserved-expectation"]["payload"] == {}
        reissued_expectation = corrected_b["qualification_expectation"]
        assert reissued_expectation == expectation
        assert corrected_b["qualification_trial_id"] != failed_b["qualification_trial_id"]
        self.report("b-reviewed", self.completed(corrected_b["qualification_trial_id"]))
        self.checks["b_corrected"] = True
        assert self.matching_catalog() == []
        published = self.command(
            "publish-corrected-version",
            "save_method",
            "Use this method next time",
            subsequent=(contains("is available for future invoice requests."),),
        )
        assert published["method"] is not None and published["phase"] == "reusable"
        method = published["method"]
        assert self.matching_catalog()

        assert invoice_id("C") not in {item["invoice_id"] for item in self.list_invoices()}
        c = self.import_invoice("C")
        self.checks["c_imported_after_publish"] = True
        self.login("operator", fresh=True)
        c_work = self.reuse(c, "operator", "reuse-c-owner", "c-owner.json")
        assert (
            self.commands["reuse-c-owner"]["input"]["thread_id"]
            != self.commands["teach-a"]["input"]["thread_id"]
        )
        assert _binding(c_work) == (method["capability_id"], method["capability_version"])
        self.report("c-reused", c_work)
        self.c_sources(c)
        self.checks["c_exact_readback"] = True

        colleague = self.reuse(c, "use-only", "reuse-c-colleague", "c-colleague.json")
        assert _binding(colleague) == _binding(c_work)
        self.report("c-colleague", colleague, role="use-only")
        self.sessions["use-only"].request(
            "POST",
            _endpoint(self.aid) + "/commands",
            {
                "command_id": "qa-colleague-publish-denied",
                "expected_revision": published["revision"],
                "target_digest": published["review_digest"],
                "operation": "save_method",
                "payload": {"scope": published["draft"]["limits"]["scope"]},
            },
            status=(403, 404),
        )
        self.checks["use_only_restricted"] = True
        return {
            "invoice_keys": [item["key"] for item in self.accepted.values()],
            "source_revisions": [item["revision"]["sha256"] for item in self.accepted.values()],
            "expectation_id": expectation["evidence_id"],
            "corrected_expectation_id": reissued_expectation["evidence_id"],
            "expectation_sha256": expectation["digest"],
            "corrected_expectation_sha256": reissued_expectation["digest"],
            "intermediate_work_id": failed_b["qualification_trial_id"],
            "corrected_work_id": corrected_b["qualification_trial_id"],
            "published_version": f"{method['capability_id']}:{method['capability_version']}",
            "reuse_version": f"{_binding(c_work)[0]}:{_binding(c_work)[1]}",
            "checks": self.checks,
            "browser": self.steps,
            "accepted": self.accepted,
            "reports": self.reports,
            "signed_commands": self.commands,
        }
