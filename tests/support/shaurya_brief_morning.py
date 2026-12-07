"""A second synthetic meeting date, using accepted revisions of the original workflow exports."""

import json
from pathlib import Path

from tests.support.shaurya_brief_decision import issue_dispatch_review
from tests.support.staff_workflow_qualification_journey import records

EXPORTS = Path(__file__).resolve().parents[1] / "fixtures/staff_taught_workflows/six_cases.json"


def changed_morning_exports():
    files = {
        filename: rows
        for case in json.loads(EXPORTS.read_text())
        for filename, rows in case["fresh"].items()
    }
    additions = {
        "aged-bills.csv": ["Tamarind", "T-940", "1760000", "55", "sales"],
        "bank-allocations.csv": ["Tamarind", "T-940", "TR-60", "210000", "NPR"],
        "gate-loads.csv": ["W90", "2", "Kite", "800", "bags"],
        "receiver-notes.csv": ["W90", "2", "WH-1", "800", "300", "bags"],
    }
    for filename, row in additions.items():
        files[filename].append(row)
    next(row for row in files["later-trading.csv"][1:] if row[0] == "Oriel")[3] = "70"
    next(row for row in files["physical-survey.csv"][1:] if row[0] == "Rewa")[3] = "377"
    return {
        filename: files[filename]
        for filename in (*additions, "later-trading.csv", "physical-survey.csv")
    }


def apply_morning_revisions(host, source):
    for filename, table in changed_morning_exports().items():
        host.source(source, filename, records(table), expected_revision=1)
    host.work.staff_cases.poll(host.principals[host.owner])
    issue_dispatch_review(host)
