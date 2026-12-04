"""Synthetic Monday handoffs and the matched bank revision for Tuesday's operating meeting."""

import json
from urllib.parse import urlencode

from tests.support.shaurya_brief_morning import EXPORTS
from tests.support.staff_workflow_qualification_journey import records


async def prepare_follow_up_requests(host):
    ceo = await host.session(host.owner, shaurya_workspace=True, shaurya_follow_up_issuer=True)
    sales = await host.session("sales", shaurya_workspace=True)
    base = "/api/workspace/follow-ups"
    tasks = (
        (
            "collections",
            ["Reed", "F-71"],
            "sales",
            "2026-12-09",
            "Speak to Reed about the NPR 275,000 overdue and record any payment commitment.",
        ),
        (
            "daily",
            ["Rewa", "D8"],
            "stores",
            "2026-12-07",
            "Verify the missing Rewa D8 physical count by end of day and report the result.",
        ),
    )
    paths = {}
    for workflow, key, owner, due_date, instruction in tasks:
        page, _ = await ceo("GET", "/api/work/staff-cases/workspace/" + workflow)
        (record,) = [row for row in page["domain"]["records"] if row["key"] == key]
        selection = dict(
            workflow=workflow, subscription_id=page["subscription_id"], case_id=record["id"]
        )
        context, _ = await ceo("GET", base + "/record?" + urlencode(selection))
        request, _ = await ceo(
            "POST",
            base + "/record",
            {
                **selection,
                "snapshot_id": context["snapshot_id"],
                "owner_id": owner,
                "due_date": due_date,
                "instruction": instruction,
                "command_id": "sample-" + workflow,
            },
        )
        paths[owner] = base + "/" + request["id"]
    await sales("POST", paths["sales"] + "/accept", {})
    await sales(
        "POST",
        paths["sales"] + "/updates",
        {
            "command_id": "reed-callback",
            "text": (
                "Reed's accounts clerk will call back Tuesday. "
                "No payment amount or date was promised."
            ),
        },
    )


def advance_follow_up_morning(host, source):
    """Publish Tuesday's reviewed inputs after the caller advances the scenario clock."""
    cases = json.loads(EXPORTS.read_text())
    files = next(case["fresh"] for case in cases if case["id"] == "collections")
    aged = records(files["aged-bills.csv"])
    for row in aged:
        row["days_late"] = str(int(row["days_late"]) + 1)
    postings = records(files["bank-allocations.csv"])
    postings.append(
        {
            "account": "Reed",
            "bill": "F-71",
            "posting": "BANK-R71-0801",
            "allocated_rupees": "75000",
            "currency": "NPR",
        }
    )
    host.source(source, "aged-bills.csv", aged, expected_revision=1)
    host.source(source, "bank-allocations.csv", postings, expected_revision=1)
    host.work.staff_cases.poll(host.principals[host.owner])
