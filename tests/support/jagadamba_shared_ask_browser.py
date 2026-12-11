"""Signed browser acceptance of the same model-owned Ask entry across product scopes."""

import csv
import io
import re
from base64 import b64encode

from tests.support.analytics_fixtures import FIXTURES
from tests.support.jagadamba_browser import _input, _wire
from tests.support.jagadamba_host import SHARED_GOAL
from tests.support.jagadamba_text_browser import InvoiceTextJourney
from tests.support.packaged_pilot.browser.pilot_journey import click, contains, open_url, route

ANALYTICS_ASKS = (
    "Which inventory transfers are overdue?",
    "Why are these inventory transfers overdue?",
    "What does this mean for what we should do next?",
)
WORK_ASK = "What is the current status of this work, and how can I tell?"
GOAL_ASK = "Show me the saved goal itself, please."
COMPANY_ASK = "What does ERP stand for?"
SHARED_CHECKS = {"company", "analytics", "work", "goals", "workflows", "reopen"}


class SharedAskJourney(InvoiceTextJourney):
    def ask_in(self, name, text, opening=()):
        observed = self.phase(
            name,
            [
                *opening,
                _input("Ask Fyralis", text),
                click("Send to Fyralis"),
                {"do": "answer", "message": text, "timeout": 130_000},
            ],
        )
        sent = _wire(observed, message=text, expected=(200, 201, 202))
        request_id = sent["receipt"]["conversation_id"]
        reply = next(
            item["receipt"]
            for item in observed["wires"]
            if item["receipt"].get("conversation_id") == request_id
            and item["receipt"]["status"] not in {"pending", "running"}
        )
        assert reply["status"] == "completed" and reply["answer"], reply
        self.commands[name] = {"input": sent["input"], "conversation": request_id}
        return sent["input"], reply

    def execute(self):
        for role in ("operator", "importer"):
            self.login(role)
        self.import_invoice("A")
        draft = self.ask(
            "shared-workflow-teach",
            "Create a reusable receiving exception workflow that includes every positive gap "
            "on invoice A.",
        )["workflow"]
        self.aid = draft["authoring_id"]
        assert draft["phase"] == "review"
        advice = self.ask("shared-workflow-advice", "Should we run the plan now?")
        assert advice["answer"] and not advice["workflow"]["trial_work_id"]
        trial = self.ask("shared-workflow-run", "Run this plan.")["workflow"]["trial_work_id"]
        assert trial
        self.report("a-initial", self.completed(trial))
        _, result = self.ask_in(
            "shared-workflow-explain", "What exactly did you do? Explain simply."
        )
        assert "A-overdue" in result["answer"] and "A-future" in result["answer"], result
        self.checks["workflows"] = True

        work, answer = self.ask_in(
            "shared-work",
            WORK_ASK,
            [
                open_url(route(view="work", work=trial)),
                click("Ask about this work"),
            ],
        )
        assert work["work_id"] == trial
        assert answer["message_work_id"] == trial
        assert answer["work_status"] == "completed"
        assert re.search(r"\b(?:complete|completed|finished)\b", answer["answer"], re.I), answer
        assert re.search(r"\b(?:verified|verification|verifier)\b", answer["answer"], re.I), answer
        assert not re.search(
            r"\b(?:not complete|not completed|status unknown)\b", answer["answer"], re.I
        )
        self.checks["work"] = True

        goals = self.sessions["operator"].request("GET", "/api/goals")["goals"]
        goal = next(item for item in goals if item["desired_state"] == SHARED_GOAL)
        asked_goal, reply = self.ask_in(
            "shared-goal",
            GOAL_ASK,
            [
                open_url(route(view="company", goal=goal["goal_id"])),
                click("Ask Fyralis about", exact=False),
            ],
        )
        assert asked_goal["goal_id"] == goal["goal_id"] and reply["goal_id"] == goal["goal_id"]
        assert SHARED_GOAL.rstrip(".") in reply["answer"], reply
        self.checks["goals"] = True

        source = (FIXTURES / "inventory.csv").read_bytes()
        self.sessions["importer"].request(
            "POST",
            "/api/analytics/inventory/import",
            {
                "command_id": "shared-ask-inventory",
                "content_base64": b64encode(source).decode(),
                "media_type": "text/csv",
                "as_of": "2026-12-02T12:00:00Z",
                "expected_rows": sum(1 for _ in csv.DictReader(io.StringIO(source.decode()))),
            },
            status=201,
        )
        first, first_answer = self.ask_in(
            "shared-analytics-which",
            ANALYTICS_ASKS[0],
            [
                open_url("/"),
                click("Analytics"),
                click("Inventory"),
                click("Ask about this view"),
            ],
        )
        second, second_answer = self.ask_in("shared-analytics-why", ANALYTICS_ASKS[1])
        third, third_answer = self.ask_in("shared-analytics-next", ANALYTICS_ASKS[2])
        assert first["analytics_context"]["domain"] == "inventory"
        assert second["parent_request_id"] == first_answer["conversation_id"]
        assert third["parent_request_id"] == second_answer["conversation_id"]
        replies = [first_answer, second_answer, third_answer]
        assert len({item["answer"] for item in replies}) == 3
        assert 11 in first_answer["analytics_answer"]["referenced_rows"], first_answer
        assert not ({3, 4} & set(first_answer["analytics_answer"]["referenced_rows"]))
        assert all(
            item["analytics_answer"]["original"] == first_answer["analytics_answer"]["original"]
            for item in replies
        )
        assert "TR-OVERDUE-1" in first_answer["answer"] and "7" in first_answer["answer"], (
            first_answer
        )
        assert re.search(r"expected|deadline|due|receipt", second_answer["answer"], re.I), (
            second_answer
        )
        assert re.search(r"check|verify|confirm|review|follow", third_answer["answer"], re.I), (
            third_answer
        )
        self.checks["analytics"] = True

        company, company_answer = self.ask_in("shared-company", COMPANY_ASK)
        assert company["parent_request_id"] == third_answer["conversation_id"]
        assert "enterprise resource planning" in company_answer["answer"].casefold(), company_answer
        assert "analytics_answer" not in company_answer
        self.checks["company"] = True

        saved = self.sessions["operator"].request(
            "GET", "/api/ask/" + company_answer["conversation_id"]
        )
        assert saved["answer"] == company_answer["answer"]
        assert self.sessions["operator"].request("POST", "/api/ask", company) == saved
        self.phase(
            "shared-reopen",
            [
                open_url(route(thread=first["thread_id"])),
                contains(COMPANY_ASK),
                contains(ANALYTICS_ASKS[2]),
            ],
        )
        self.checks["reopen"] = True
        assert self.checks.keys() == SHARED_CHECKS
        return {
            "interaction": "shared_ask",
            "checks": self.checks,
            "signed_commands": self.commands,
            "reports": self.reports,
            "browser": self.steps,
            "work": trial,
        }
