"""Verify the text-driven invoice workflow with the existing signed browser and Work runner."""

import re
from urllib.parse import quote

from tests.support.jagadamba_browser import InvoiceJourney
from tests.support.jagadamba_fixtures import EXPECTED, invoice_id
from tests.support.packaged_pilot.browser.pilot_journey import contains


class InvoiceTextJourney(InvoiceJourney):
    bounded_live = False

    def phase(self, *args, **kwargs):
        result = super().phase(*args, **kwargs)
        assert not any(
            entry["method"] == "POST" and entry["path"].startswith("/api/workflows/authoring/")
            for entry in result["network"]
        ), "The browser used a workflow button instead of the Ask composer"
        return result

    def catalog_versions(self):
        listing = self.sessions["operator"].request(
            "GET", f"/api/capabilities?provider_object_id={quote(self.provider, safe='')}"
        )
        return {
            (entry["record"]["capability_id"], entry["record"]["version"])
            for entry in listing["items"]
        }

    def reuse_in_ask(self, name, message, *, role, title, new_conversation=False):
        asked = self.ask(name, message, role=role, new_conversation=new_conversation)
        workflow = asked.get("workflow")
        if not workflow or not workflow["trial_work_id"]:
            asked = self.ask(name + "-clarify", f"Run the saved {title} on invoice C.", role=role)
            workflow = asked.get("workflow")
        assert workflow and workflow["trial_work_id"], asked.get("answer") or (
            workflow and workflow["message"]
        )
        return self.completed(workflow["trial_work_id"], role=role)

    def execute(self):
        for role in ("operator", "reviewer", "importer", "use-only"):
            self.login(role)
        initial_catalog = self.catalog_versions()
        assert not self.list_invoices()
        self.import_invoice("A")
        created = self.ask(
            "text-teach-a",
            "Create a reusable receiving exception workflow that includes every positive gap "
            "on invoice A.",
        )
        self.aid = created["workflow"]["authoring_id"]
        assert created["workflow"]["phase"] == "review"
        if not self.bounded_live:
            advice = self.ask("advice-before-approval", "Should we run the plan now?")
            assert "approve" in advice["answer"].casefold()
            assert not advice["workflow"]["trial_work_id"]
            assert advice["workflow"]["revision"] == created["workflow"]["revision"]
        primary = self.ask("text-run-a", "Run this plan.")["workflow"]["trial_work_id"]
        self.report("a-initial", self.completed(primary))
        self.phase("inline-a", [contains("A-overdue · 1.5 t")])

        explanation = self.ask("explain-a", "what exactly did you do? explain simply")
        answer = explanation["answer"]
        assert "A-future" in answer and "A-overdue" in answer, answer
        assert re.search(r"\b1(?:\.0)?\s*(?:t\b|tonnes?\b)", answer)
        assert re.search(r"\b1\.5\s*(?:t\b|tonnes?\b)", answer)
        assert "grace" in answer.casefold(), answer
        assert explanation["workflow"]["trial_work_id"] == primary
        assert not explanation["workflow"]["qualification_trial_id"]
        self.phase("explanation-visible", [contains("what exactly did you do? explain simply")])

        next_step = self.ask("next-after-a", "what does this mean for what we should do next?")
        assert re.search(
            r"another invoice|different invoice|second invoice|invoice b", next_step["answer"], re.I
        ), next_step["answer"]
        assert next_step["answer"] != explanation["answer"]
        assert next_step["workflow"]["trial_work_id"] == primary
        assert not next_step["workflow"]["qualification_trial_id"]

        if not self.bounded_live:
            missing = self.ask("text-ask-for-invoice-id", "Validate on invoice")
            assert "Which invoice should I validate?" in (missing.get("answer") or ""), missing
            assert missing["workflow"]["trial_work_id"] == primary
            assert not missing["workflow"]["qualification_trial_id"]
            self.ask("text-refine-a", "Include positive-gap lines at or after the grace deadline.")
            primary = self.ask("text-rerun-a", "Run this plan.")["workflow"]["trial_work_id"]
            self.report("a-reviewed", self.completed(primary))
        b = self.import_invoice("B")
        if not self.bounded_live:
            wrong = self.ask(
                "text-deny-same-invoice",
                "Validate on invoice A. Expect A-overdue, 1.5 t, receipt RECEIPT-A-101.",
            )
            assert "different ERP invoice" in wrong["answer"]
            assert not self.workflow()["qualification_trial_id"]
            self.checks["same_invoice_rejected"] = True
        guided = self.ask("text-prompt-b", "Can we try it on B?")
        assert "B-overdue is short 2 t (receipts RECEIPT-B-103)" in guided["answer"]
        assert "Still at the grace deadline: B-boundary is short 1 t" in guided["answer"]
        assert "Should the test expect only the overdue lines?" in guided["answer"]
        assert not self.workflow()["qualification_trial_id"]
        assert not self.workflow()["qualification_expectation"]
        self.phase(
            "preview-after-reload",
            [
                {"do": "reload"},
                {**contains("Should the test expect only the overdue lines?"), "timeout": 75000},
            ],
        )
        if not self.bounded_live:
            failed = self.ask(
                "read-failure-with-b-pending", "Could you explain why those lines appeared?"
            )
            assert "send it again" in failed["answer"].casefold()
            assert not failed["workflow"]["qualification_trial_id"]
            assert not failed["workflow"]["qualification_expectation"]
        preview_explanation = self.ask("explain-pending-b", "What did you do so far?")
        assert re.search(r"confirm|expect|wait", preview_explanation["answer"], re.I)
        assert not preview_explanation["workflow"]["qualification_trial_id"]
        assert not preview_explanation["workflow"]["qualification_expectation"]
        if not self.bounded_live:
            ordinary = self.ask("unrelated-company-question", "What does ERP stand for?")
            assert "enterprise resource planning" in ordinary["answer"].casefold(), ordinary
            assert not ordinary.get("workflow")
        bad = self.ask("text-validate-b", "Yes, please.")["workflow"]
        expectation = bad["qualification_expectation"]
        assert expectation["invoice_key"] == b["key"]
        assert expectation["rows"] == EXPECTED["b-reviewed"]
        confirm_replay = self.sessions["operator"].request(
            "POST",
            "/api/ask",
            self.commands["text-validate-b"]["input"],
        )
        assert (
            confirm_replay["message_receipt"]["workflow"]["qualification_trial_id"]
            == bad["qualification_trial_id"]
        )
        bad_work = self.completed(bad["qualification_trial_id"])
        assert "B-overdue" not in str(bad_work["request"])
        assert "RECEIPT-B-103" not in str(bad_work["request"])
        self.report("b-failed", bad_work)
        self.phase(
            "inline-b-mismatch",
            [contains("ERP-INVOICE-B didn\u2019t match"), contains("Found 1 t")],
        )
        if not self.bounded_live:
            advice = self.ask("advice-after-mismatch", "Should we save the workflow now?")
            assert "correct" in advice["answer"].casefold()
            assert not advice["workflow"]["method"]
            assert self.catalog_versions() == initial_catalog
        refused = self.ask("text-block-save", "Save this method for future invoices.")["workflow"]
        assert refused["method"] is None and self.catalog_versions() == initial_catalog
        assert refused["qualification_differences"][0]["line_id"] == "B-boundary"

        strict = self.ask(
            "text-correct",
            "Next time, leave out lines that are still at the deadline. "
            "Show only lines already overdue.",
        )
        assert strict["workflow"]["phase"] == "review", strict["answer"]
        primary = self.ask("text-run-corrected-a", "Go ahead and run the revised version.")[
            "workflow"
        ]["trial_work_id"]
        self.report("a-reviewed", self.completed(primary))
        corrected = self.ask("text-rerun-b", "Can we check that against the same invoice again?")[
            "workflow"
        ]
        if not corrected["qualification_trial_id"]:
            assert corrected["qualification_expectation"] == expectation
            corrected = self.ask("text-confirm-rerun-b", "Please run the independent check again.")[
                "workflow"
            ]
        assert corrected["qualification_expectation"] == expectation
        assert corrected["qualification_trial_id"], corrected
        assert corrected["qualification_trial_id"] != bad["qualification_trial_id"]
        self.report("b-reviewed", self.completed(corrected["qualification_trial_id"]))
        self.phase(
            "inline-b-pass",
            [contains("ERP-INVOICE-B · Passed validation"), contains("B-overdue · 2 t")],
        )
        if not self.bounded_live:
            advice = self.ask("advice-after-validation", "What should we do after this?")
            assert "save" in advice["answer"].casefold()
            assert not advice["workflow"]["method"]
        saved = self.ask("text-publish", "Save this for next time.")["workflow"]
        method = saved["method"]
        assert saved["phase"] == "reusable" and method, saved["phase"]
        method_version = (method["capability_id"], method["capability_version"])
        assert method_version not in initial_catalog
        assert self.catalog_versions() == initial_catalog | {method_version}
        replay = self.sessions["operator"].request(
            "POST",
            "/api/ask",
            self.commands["text-publish"]["input"],
        )
        assert replay["message_receipt"]["workflow"]["method"] == method
        assert self.catalog_versions() == initial_catalog | {method_version}

        assert invoice_id("C") not in {item["invoice_id"] for item in self.list_invoices()}
        c = self.import_invoice("C")
        self.login("operator", fresh=True)
        title = saved["draft"]["name"]
        frame = self.reuse_in_ask(
            "text-reuse-c",
            "Use what we saved on invoice C.",
            role="operator",
            title=title,
            new_conversation=True,
        )
        assert frame["request"]["capability_id"] == method["capability_id"]
        assert frame["request"]["capability_version"] == method["capability_version"]
        self.report("c-reused", frame)
        self.c_sources(c)
        self.phase(
            "inline-c",
            [
                contains("C-overdue · 0.25 t"),
                contains("RECEIPT-C-105"),
                contains("Download original ERP export"),
            ],
        )
        if not self.bounded_live:
            colleague = self.reuse_in_ask(
                "text-colleague-reuse-c",
                "Run the saved method on invoice C.",
                role="use-only",
                title=title,
            )
            colleague_request = colleague["request"]
            assert (
                colleague_request["capability_id"],
                colleague_request["capability_version"],
            ) == method_version
            self.report("c-colleague", colleague, role="use-only")
            denied = self.ask(
                "text-colleague-cannot-publish",
                "Save this method for future invoices.",
                role="use-only",
            )
            assert "cannot validate or publish" in denied["answer"]
            assert self.catalog_versions() == initial_catalog | {method_version}

            self.checks["use_only_restricted"] = True

        self.checks.update(
            signed_ask=True,
            a_rule_corrected=True,
            b_expectation_submitted=True,
            b_failed_save=True,
            b_corrected=True,
            catalog_initially_absent=True,
            c_imported_after_publish=True,
            c_exact_readback=True,
        )
        reused = frame["request"]
        return {
            "interaction": "text",
            "invoice_keys": [item["key"] for item in self.accepted.values()],
            "source_revisions": [item["revision"]["sha256"] for item in self.accepted.values()],
            "reports": self.reports,
            "expectation_id": expectation["evidence_id"],
            "expectation_sha256": expectation["digest"],
            "corrected_expectation_id": corrected["qualification_expectation"]["evidence_id"],
            "corrected_expectation_sha256": corrected["qualification_expectation"]["digest"],
            "intermediate_work_id": bad["qualification_trial_id"],
            "corrected_work_id": corrected["qualification_trial_id"],
            "published_version": f"{method['capability_id']}:{method['capability_version']}",
            "reuse_version": f"{reused['capability_id']}:{reused['capability_version']}",
            "checks": self.checks,
            "browser": self.steps,
            "signed_commands": self.commands,
        }


class InvoiceLiveTextJourney(InvoiceTextJourney):
    """Exercise the end-to-end real route within the existing metered allowance."""

    bounded_live = True
