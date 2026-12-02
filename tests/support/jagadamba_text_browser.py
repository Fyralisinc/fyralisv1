"""Verify the text-driven invoice workflow with the existing signed browser and Work runner."""

from tests.support.jagadamba_browser import InvoiceJourney
from tests.support.jagadamba_fixtures import invoice_id
from tests.support.packaged_pilot.browser.pilot_journey import contains


class InvoiceTextJourney(InvoiceJourney):
    def phase(self, *args, **kwargs):
        result = super().phase(*args, **kwargs)
        assert not any(
            entry["method"] == "POST" and entry["path"].startswith("/api/workflows/authoring/")
            for entry in result["network"]
        ), "The browser used a workflow button instead of the Ask composer"
        return result

    def execute(self):
        for role in ("operator", "reviewer", "importer", "use-only"):
            self.login(role)
        assert not self.matching_catalog() and not self.list_invoices()
        self.import_invoice("A")
        created = self.ask("text-teach-a", "Create a receiving exception workflow on invoice A.")
        self.aid = created["workflow"]["authoring_id"]
        assert created["workflow"]["phase"] == "review"
        primary = self.ask("text-run-a", "Run this plan.")["workflow"]["trial_work_id"]
        self.report("a-initial", self.completed(primary))
        self.phase("inline-a", [contains("A-overdue · 1.5 t")])

        missing = self.ask("text-ask-for-invoice-id", "Validate on invoice")
        assert "Which invoice should I validate?" in (missing.get("answer") or ""), missing
        assert missing["workflow"]["trial_work_id"] == primary
        assert not missing["workflow"]["qualification_trial_id"]

        self.ask("text-refine-a", "Include positive-gap lines at or after the grace deadline.")
        primary = self.ask("text-rerun-a", "Run this plan.")["workflow"]["trial_work_id"]
        self.report("a-reviewed", self.completed(primary))
        b = self.import_invoice("B")
        wrong = self.ask(
            "text-deny-same-invoice",
            "Validate on invoice A. Expect A-overdue, 1.5 t, receipt RECEIPT-A-101.",
        )
        assert "different ERP invoice" in wrong["answer"]
        assert not self.workflow()["qualification_trial_id"]

        guided = self.ask("text-prompt-b", "Validate on invoice B.")
        assert "Expect" in guided["answer"] and not self.workflow()["qualification_trial_id"]
        bad = self.ask(
            "text-validate-b",
            "Validate on invoice B. Expect B-overdue, 2 t, receipt RECEIPT-B-103.",
        )["workflow"]
        expectation = bad["qualification_expectation"]
        assert expectation["invoice_key"] == b["key"]
        self.report("b-failed", self.completed(bad["qualification_trial_id"]))
        self.phase(
            "inline-b-mismatch",
            [contains("ERP-INVOICE-B didn\u2019t match"), contains("Found 1 t")],
        )
        refused = self.ask("text-block-save", "Save this method for future invoices.")["workflow"]
        assert refused["method"] is None and not self.matching_catalog()
        assert refused["qualification_differences"][0]["line_id"] == "B-boundary"

        strict = self.ask(
            "text-correct", "Include positive-gap lines strictly after the grace deadline."
        )
        assert strict["workflow"]["phase"] == "review", strict["answer"]
        primary = self.ask("text-run-corrected-a", "Run this plan.")["workflow"]["trial_work_id"]
        self.report("a-reviewed", self.completed(primary))
        corrected = self.ask("text-rerun-b", "Rerun validation.")["workflow"]
        assert corrected["qualification_expectation"] == expectation
        assert corrected["qualification_trial_id"] != bad["qualification_trial_id"]
        self.report("b-reviewed", self.completed(corrected["qualification_trial_id"]))
        self.phase(
            "inline-b-pass",
            [contains("ERP-INVOICE-B · Passed validation"), contains("B-overdue · 2 t")],
        )
        saved = self.ask("text-publish", "Save this method for future invoices.")["workflow"]
        method = saved["method"]
        assert saved["phase"] == "reusable" and method and self.matching_catalog()
        replay = self.sessions["operator"].request(
            "POST",
            "/api/ask",
            self.commands["text-publish"]["input"],
        )
        assert replay["message_receipt"]["workflow"]["method"] == method
        assert len(self.matching_catalog()) == 1

        assert invoice_id("C") not in {item["invoice_id"] for item in self.list_invoices()}
        c = self.import_invoice("C")
        self.login("operator", fresh=True)
        used = self.ask(
            "text-reuse-c", "Run the saved method on invoice C.", new_conversation=True
        )["workflow"]
        frame = self.completed(used["trial_work_id"])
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
        colleague = self.ask(
            "text-colleague-reuse-c",
            "Run the saved method on invoice C.",
            role="use-only",
        )["workflow"]
        self.report(
            "c-colleague",
            self.completed(colleague["trial_work_id"], role="use-only"),
            role="use-only",
        )
        denied = self.ask(
            "text-colleague-cannot-publish",
            "Save this method for future invoices.",
            role="use-only",
        )
        assert (
            "cannot validate or publish" in denied["answer"] and len(self.matching_catalog()) == 1
        )

        self.checks.update(
            signed_ask=True,
            a_rule_corrected=True,
            same_invoice_rejected=True,
            b_expectation_submitted=True,
            b_failed_save=True,
            b_corrected=True,
            catalog_initially_absent=True,
            c_imported_after_publish=True,
            c_exact_readback=True,
            use_only_restricted=True,
            exact_save_replayed=True,
        )
        reused = frame["request"]
        return {
            "interaction": "text",
            "invoice_keys": [item["key"] for item in self.accepted.values()],
            "source_revisions": [item["revision"]["sha256"] for item in self.accepted.values()],
            "reports": self.reports,
            "expected_b": expectation,
            "corrected_expectation": corrected["qualification_expectation"],
            "published_version": f"{method['capability_id']}:{method['capability_version']}",
            "reuse_version": f"{reused['capability_id']}:{reused['capability_version']}",
            "checks": self.checks,
            "browser": self.steps,
            "signed_commands": self.commands,
        }
