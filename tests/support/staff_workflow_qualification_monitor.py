"""Confirm and inspect the same signed subscription, then import changed evidence."""

import json
from copy import deepcopy
from datetime import UTC, datetime
from decimal import Decimal

from fyralis.app.staff_subscription_plans import plan_subscription
from fyralis.execution.staff_subscription import StaffSubscriptionDraft
from fyralis.tools import ArtifactRef
from tests.support.staff_workflow_qualification_checks import primary_sources


def native_plan(case, fresh, values, context, originals):
    """Generic test fixture maps labelled fields to the actually issued native table numbers."""
    sources = []
    for cfg in primary_sources(case):
        ref = list(fresh.values())[cfg.pop("file")]
        table = next(t["table"] for t in context["tables"] if t["artifact"] == ref.artifact_id)
        cfg["where"] = [{"column": k, "equals": v} for k, v in cfg.get("where", {}).items()]
        sources.append({"table": table, **cfg})
    check = {"sources": sources, "operation": case["mechanics"]["operation"], "threshold": "0"}
    opening = {**check, "comparison": "gt"}
    settlement = {**check, "comparison": "le"}
    if case["id"] == "collections":
        opening = {
            **opening,
            "threshold": "100000",
            "sources": [
                {
                    **sources[0],
                    "where_numeric": [
                        {"column": "days_late", "comparison": "ge", "threshold": "15"}
                    ],
                },
                *sources[1:],
            ],
        }
    if "recovery_source" in case["mechanics"]:
        follow = case["mechanics"]["recovery_source"]
        ref = fresh[follow["name"]]
        table = next(t["table"] for t in context["tables"] if t["artifact"] == ref.artifact_id)
        settlement = {
            **settlement,
            "sources": [
                sources[0],
                {
                    "table": table,
                    "keys": sources[0]["keys"],
                    "value": follow["value"],
                    "aggregate": "sum",
                    "row_id": follow["row_id"],
                },
            ],
        }
    slots, reference_slots, fixed = [], [], []
    fresh_by_original = {
        old.artifact_id: fresh[name].artifact_id for name, old in originals.items()
    }
    positions = {}
    for which, rule in (("settlement", settlement), ("opening", opening)):
        for i, operand in enumerate(rule["sources"]):
            item = next(t for t in context["tables"] if t["table"] == operand["table"])
            positions[item["artifact"]] = (which, i)
    for name, v in values.items():
        if name in ("case", "work_id") or name.startswith("question"):
            continue
        if name.startswith("revision") or name.startswith("artifact"):
            field = "logical_revision" if name.startswith("revision") else "artifact_id"
            suffix = name.removeprefix("revision" if field == "logical_revision" else "artifact")
            which, i = positions[fresh_by_original[values["artifact" + suffix]]]
            slots.append({"slot": name, "check": which, "index": i, "field": field})
        elif isinstance(v, dict) and "native_id" in v:
            target = next(
                r["reference"] for r in context["references"] if r["identity"] == v["native_id"]
            )
            reference_slots.append({"slot": name, "reference": target})
        else:
            fixed.append({"slot": name, "value": v})
    return StaffSubscriptionDraft.model_validate_json(
        json.dumps(
            {
                "opening": opening,
                "settlement": settlement,
                "source_slots": slots,
                "fixed_slots": fixed,
                "reference_slots": reference_slots,
                "case_slot": "case",
                **{k: case["mechanics"][k] for k in ("progress_source",) if k in case["mechanics"]},
                "duration_seconds": 86400 * 20,
                "follow_up_seconds": 86400,
                "max_cases": 10,
                "max_runs": 25,
                "text_slots": [
                    {"slot": name, "template": "Please check {key_0}, remaining {value}. " + value}
                    for name, value in values.items()
                    if name.startswith("question")
                ],
            }
        )
    )


async def monitor(host, importer, case, live, frame, fresh, execute, clock, originals):
    from tests.support.staff_workflow_qualification_journey import REPORT_INSTRUCTIONS, records

    def propose(*, instruction, context):
        if live:
            return live.activation.propose_staff_subscription(
                instruction=instruction, context=context
            )
        return native_plan(case, fresh, frame["values"], context, originals)

    service = host.runtime.workflow_authoring
    host.case_planner = lambda p, aid, instruction: plan_subscription(
        service, p, aid, instruction, propose
    )
    owner = await host.session(host.owner)
    instruction = (
        "For the next twenty days keep using this approved method on the fresh sources. "
        "Check daily and whenever the evidence changes. Contact the responsible staff if "
        "a case opens. Use "
        + ", ".join(ref.artifact_id for ref in fresh.values())
        + ". "
        + case["teach"]
        + " "
        + case["correction"]
        + " "
        + REPORT_INSTRUCTIONS[case["id"]]
    )
    review, _ = await owner(
        "POST",
        "/api/work/staff-cases/preview",
        {"request_id": "review", "authoring_id": frame["authoring_id"], "instruction": instruction},
    )
    assert review["method"] == frame["method"]
    accepted, _ = await owner("POST", "/api/work/staff-cases/confirm", {"token": review["token"]})
    assert accepted["method"] == frame["method"]
    sid = accepted["subscription_id"]
    body = deepcopy(case["fresh"])
    refs = dict(fresh)
    checkpoints = []

    async def snapshot(*, record=True):
        host.work.staff_cases.poll(host.principals[host.owner])
        response, _ = await owner("GET", "/api/work/staff-cases/" + sid)
        matches = [r for r in response["cases"] if r["key"] == case["expected"]["key"]]
        assert len(matches) == 1, response
        row = matches[0]
        assert row["work_ids"] and all(r["evidence_id"] for r in row["sources"])
        assert all(row["settlement"]["source_rows"]), row
        unwanted = set(case["expected"].get("unmatched", []))
        assert {ArtifactRef.model_validate(r) for r in row["sources"]} == set(refs.values()), row
        opened = {
            component
            for item in response["cases"]
            if item["status"] == "open"
            for component in item["key"]
        }
        if record:
            checkpoints.append(
                {
                    "case_id": row["case_id"],
                    "key": row["key"],
                    "status": row["status"],
                    "value": row["value"],
                    "evidence": row["settlement"],
                    "sources": row["sources"],
                    "work_ids": row["work_ids"],
                    "unexpected_open": sorted(unwanted & opened),
                    "progress": row.get("progress"),
                    "commitments": row.get("commitments", []),
                }
            )
        return row

    first = await snapshot()
    expect = case["mechanics"].get(
        "monitored_values",
        [
            case["mechanics"]["fresh_value"],
            *[
                case["expected"][k]
                for k in ("after_first", "after_second")
                if k in case["expected"]
            ],
        ],
    )
    assert first["value"] == expect[0] and first["status"] == "open", first
    reviews = {
        tuple(case["replies"][review["reply_index"]]): review for review in case.get("reviews", [])
    }
    reports = []

    async def review_latest(question, reply):
        review = reviews.get((question["recipient"], reply["text"]))
        if review is None:
            return
        detail = {k: review[k] for k in ("due_at", "amount", "reason")}
        if case["id"] == "collections":
            detail.pop("amount")
            detail["installments"] = [
                {
                    "commitment_id": "second" if review["reply_index"] == 0 else "first",
                    "amount": review["amount"],
                    "due_at": review["due_at"],
                }
            ]
            if review["reply_index"] == 0:
                correction = case["reviews"][1]
                detail["installments"].append(
                    {
                        "commitment_id": "first",
                        "amount": correction["amount"],
                        "due_at": "2026-12-08T09:00:00Z",
                    }
                )
        reviewed, _ = await owner(
            "POST",
            "/api/work/staff-cases/" + sid + "/" + first["case_id"] + "/reply-review",
            {
                **detail,
                "question_id": question["question_id"],
                "message_id": reply["message_id"],
            },
        )
        reports[:] = reviewed["case"]["reports"]
        assert any(
            r["message_id"] == reply["message_id"] and r["text"] == reply["text"] for r in reports
        )

    _, messages, _, measures = await execute(
        first["work_ids"][-1],
        case["replies"],
        fresh,
        on_reply=review_latest,
        method=frame["method"],
    )
    question_list, _ = await owner(
        "GET", "/api/work/staff-cases/" + sid + "/" + first["case_id"] + "/questions"
    )
    sent = [q for q in question_list["questions"] if q["question_id"] in messages]
    assert sent and all(q["replies"] for q in sent)
    assert {text for _, text in reviews} <= {report["text"] for report in reports}
    if case["id"] == "collections":
        after_reply = await snapshot(record=False)
        checkpoints[0]["reported_only_commitments"] = after_reply.get("commitments", [])
    for i, (filename, movement) in enumerate(case["revisions"], 1):
        body[filename].append(movement)
        previous = refs[filename]
        req = host.source_payload(
            previous.resource_id,
            previous.artifact_id,
            records(body[filename]),
            previous.logical_revision,
        )
        posted, _ = await importer(
            "POST", "/api/artifacts", req.model_dump(mode="json"), status=201
        )
        refs[filename] = ArtifactRef.model_validate(posted["artifact"])
        assert refs[filename].logical_revision == previous.logical_revision + 1
        updated = await snapshot()
        assert updated["value"] == expect[i], updated
        if i == 1 and case["id"] in {"orders", "dispatch"}:
            replay, _ = await importer(
                "POST", "/api/artifacts", req.model_dump(mode="json"), status=201
            )
            assert replay["artifact"] == posted["artifact"]
        before = updated["work_ids"]
        repeat = await snapshot()
        assert repeat == updated and repeat["work_ids"] == before
    if "physical_history" in case["mechanics"]:
        physical = case["mechanics"]["physical_history"]
        for checkpoint, expected in zip(
            [checkpoints[0], *checkpoints[1::2]], physical, strict=True
        ):
            ordered, released, received = map(Decimal, checkpoint["evidence"]["operands"])
            observed = [
                ordered,
                released,
                received,
                released - received,
                ordered - released,
                Decimal(checkpoint["value"]),
            ]
            assert observed == list(map(Decimal, expected)), (observed, expected)
            assert observed[-1] == ordered - received
            checkpoint["quantity_components"] = list(map(str, observed))
    if case["id"] == "collections":
        clock._instant = datetime(2026, 12, 9, 10, tzinfo=UTC)
        await snapshot()
    return sid, checkpoints, sent, reports, measures, refs
