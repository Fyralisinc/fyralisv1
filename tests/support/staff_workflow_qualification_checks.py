"""Private evidence shapes for the six signed qualifications."""

import json
from copy import deepcopy
from datetime import datetime
from decimal import Decimal

from fyralis.connectors.operations.workflow_records import RecordCheck, RecordResult


def primary_sources(case):
    sources = deepcopy(case["mechanics"]["sources"])
    if case["id"] == "lost_sales":
        # The frozen report is the margin to the 75% trigger, not the full decline.
        sources[0].update(aggregate="average", expected_rows=6, row_id_scope="group", weight="0.75")
    return sources


def native_measures(case, refs):
    """Propose ordinary calculations only in the provider-free model fixture."""
    name = case["id"]

    def selector(file, keys, value, **config):
        return {"source": refs[file], "keys": keys, "value": value, **config}

    def check(operation, *sources, products=()):
        return RecordCheck.model_validate_json(
            json.dumps(
                {
                    "sources": [
                        {**source, "source": source["source"].model_dump(mode="json")}
                        for source in sources
                    ],
                    "operation": operation,
                    "comparison": "ge",
                    "threshold": "0",
                    "products": products,
                }
            )
        )

    if name in {"orders", "dispatch"}:
        signed = primary_sources(case)[2]
        source = list(refs)[signed.pop("file")]
        signed.pop("value")
        arrival = "arrived_bags" if name == "orders" else "unloaded"
        return (check("sum", selector(source, **signed, value=arrival)),)
    if name == "lost_sales":
        sources = primary_sources(case)
        for source in sources:
            source["source"] = list(refs.values())[source.pop("file")]
        sources[0]["weight"] = "1"
        contribution = selector(
            "later-trading.csv",
            ("outlet", "territory"),
            "actual_tonnes",
            aggregate="sum",
            row_id="posting",
            multiply_by="margin_per_tonne",
        )
        return (check("difference", *sources), check("sum", contribution))
    if name == "management":

        def bill(period, value, **config):
            return selector("meter-bills.csv", ("site",), value, where={"period": period}, **config)

        prior_kwh, current_kwh = bill("prior", "kwh"), bill("current", "kwh")
        prior_bill, current_bill = (
            bill("prior", "billed_rupees", weight="-1"),
            bill("current", "billed_rupees"),
        )
        prior_tariff = bill("prior", "tariff_per_kwh")
        current_tariff = bill("current", "tariff_per_kwh")
        return (
            check(
                "ratio",
                prior_kwh,
                selector("plant-output.csv", ("site",), "posted_tonnes", where={"period": "prior"}),
            ),
            check("sum", current_bill, prior_bill),
            check(
                "sum_products",
                current_kwh,
                current_tariff,
                {**prior_tariff, "weight": "-1"},
                products=((0, 1), (0, 2)),
            ),
            check(
                "sum_products",
                current_bill,
                prior_bill,
                current_kwh,
                {**current_tariff, "weight": "-1"},
                prior_tariff,
                products=((0,), (1,), (2, 3), (2, 4)),
            ),
        )
    return ()


def measured_rows(data, key, current_sources):
    """Keep only the case row and bind each cited physical row to its current original."""
    allowed = set(current_sources.values())
    measurements = []
    for body in data:
        for raw in body["results"]:
            result = RecordResult.model_validate_json(json.dumps(raw))
            (row,) = [row for row in result.rows if row.key == tuple(key)]
            assert row.status in {"met", "unmet"} and all(row.source_rows), raw
            assert set(result.sources) <= allowed, raw
            assert all(ref.evidence_id and ref.payload_digest for ref in result.sources), raw
            measurements.append(
                {
                    "sources": [source.model_dump(mode="json") for source in result.sources],
                    "row": row.model_dump(mode="json"),
                }
            )
    return measurements


def independent_business_review(case, checkpoints, questions, measures, revision_measures):
    expected = case["expected"]
    name = case["id"]
    history = [checkpoints[0], *checkpoints[1 : 1 + 2 * len(case["revisions"]) : 2]]
    observed = {
        "required_roles": sorted({q["recipient"] for q in questions}),
        "tracked_dates": [],
        "tracked_amounts": [],
        "verified_values": [],
    }
    facts = {}
    fresh_values = [Decimal(m["row"]["value"]) for m in measures]

    def require(label, actual, *values):
        if isinstance(actual, list):
            actual = tuple(actual)
        if actual not in values:
            missing[label] = {"actual": actual, "expected": values}
        else:
            facts[label] = actual

    def has_value(label, value, measurements=fresh_values):
        require(label, Decimal(value) in measurements, True)

    def numeric(values):
        return tuple(format(Decimal(value).normalize(), "f") for value in values)

    missing = {}
    for role in case["business_checks"]["required_roles"]:
        delivered = [q for q in questions if q["recipient"] == role]
        require("attributed_" + role, len(delivered), 1)
        if delivered:
            require(
                "reply_history_" + role,
                tuple(reply["text"] for reply in delivered[0]["replies"]),
                tuple(text for actor, text in case["replies"] if actor == role),
            )
    expected_roles = tuple(case["business_checks"]["required_roles"])
    if len(expected_roles) > 1:
        ordered = sorted(
            questions, key=lambda q: datetime.fromisoformat(q["replies"][0]["received_at"])
        )
        require(
            "department_handoffs",
            tuple(q["recipient"] for q in ordered if q["recipient"] in expected_roles),
            expected_roles,
        )
    require("same_case_history", len({c["case_id"] for c in checkpoints}), 1)
    require(
        "out_of_scope_excluded",
        tuple(sorted({k for c in checkpoints for k in c["unexpected_open"]})),
        (),
    )

    if name == "collections":
        promises = checkpoints[-1]["commitments"]
        observed["tracked_amounts"] = sorted(p["promised"] for p in promises)
        observed["tracked_dates"] = sorted(p["due_at"][:10] for p in promises)
        reported = history[0]["reported_only_commitments"]
        require("reported_cash_not_posted", tuple(p["posted"] for p in reported), ("0", "0"))
        require(
            "due_and_reversal",
            tuple(sorted((p["due_at"][:10], p["posted"], p["status"]) for p in promises)),
            (("2026-12-09", "25000", "missed"), ("2026-12-15", "0", "pending")),
        )
        require(
            "preserved_due_correction",
            tuple(sorted(p["due_at"][:10] for p in reported)),
            tuple(expected["due"]),
        )
    elif name in {"orders", "dispatch"}:
        names = (
            ("requested", "cleared", "accepted_initial", "arrived_initial")
            if name == "orders"
            else ("sent", "sent", "accepted", "arrived")
        )
        want = numeric(expected[k] for k in names)
        require("physical_operands", numeric(history[0]["evidence"]["operands"]), want[:3])
        has_value("signed_arrival", str(want[3]))
        require("units", tuple(history[0]["evidence"]["units"]), (expected["unit"],) * 3)
        require("partial_stays_open", history[1]["status"], "open")
        if name == "orders":
            require(
                "unallocated_demand_preserved",
                history[-1]["quantity_components"][4],
                expected["cancelled"],
            )
        else:
            require("verified_on_full_acceptance", history[-1]["status"], "verified")
    elif name == "lost_sales":
        matching = [
            m["row"] for m in measures if Decimal(m["row"]["value"]) == Decimal(expected["decline"])
        ]
        require(
            "full_decline_operands",
            tuple(numeric(m["operands"]) for m in matching),
            (numeric(expected[k] for k in ("baseline", "observed")),),
        )
        require("six_comparable_months", tuple(len(m["source_rows"][0]) for m in matching), (6,))
        require(
            "later_posted_volume",
            numeric(c["evidence"]["operands"][1] for c in history[1:]),
            numeric(expected[k] for k in ("after_first", "after_second")),
        )
        has_value(
            "later_posted_contribution",
            expected["contribution"],
            [Decimal(m["row"]["value"]) for m in revision_measures],
        )
    elif name == "management":
        for k in (
            "prior_intensity",
            "spend_change",
            "tariff_effect_at_current_use",
            "remaining_bill_effect",
        ):
            has_value(k, expected[k])
        require("current_intensity", history[0]["evidence"]["value"], expected["current_intensity"])
        require("pending_without_signed_test", history[-1]["status"], "open")
        require(
            "engineering_hypothesis_attributed",
            any(
                expected["attributed_option_cost"] in r["text"].replace(",", "")
                for q in questions
                if q["recipient"] == "engineering"
                for r in q["replies"]
            ),
            True,
        )
    else:
        require(
            "yard_and_cutoff_operands",
            tuple(history[0]["evidence"]["operands"]),
            (expected["expected_stock"], expected["counted"]),
        )
        require("partial_stays_open", history[1]["status"], "open")
        require("verified_on_full_transfer", history[-1]["status"], "verified")

    verified = set()
    for checkpoint in history:
        verified.update(
            v
            for v in [checkpoint["evidence"]["value"], *checkpoint["evidence"]["operands"]]
            if v is not None
        )
    for measure in [*measures, *revision_measures]:
        verified.update(
            v for v in [measure["row"]["value"], *measure["row"]["operands"]] if v is not None
        )
    observed["verified_values"] = sorted(verified)
    for kind, needs in case["business_checks"].items():
        absent = sorted(set(needs) - set(observed[kind]))
        if absent:
            missing[kind] = absent
    return observed, facts, missing
