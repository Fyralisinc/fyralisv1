"""Staff-selected record links preserve independent source rows and exact revisions."""

import csv
import io
import json
from pathlib import Path

import pytest

from fyralis.app.work_artifacts import WorkArtifactService
from fyralis.connectors.operations.local_formats import CSV
from fyralis.foundation import AccessLabel
from fyralis.tools import ToolContext, ToolInvocation, ToolRejected
from tests.tools.test_dispatch import P, setup


def test_comparable_period_identities_are_unique_within_each_group(tmp_path):
    from fyralis.connectors.operations.workflow_records import (
        RECORDS_CHECK,
        RecordResult,
        workflow_record_bindings,
    )

    corpus = Path(__file__).parents[1] / "fixtures/staff_taught_workflows/six_cases.json"
    case = next(case for case in json.loads(corpus.read_text()) if case["id"] == "lost_sales")
    periods = case["fresh"]["outlet-months.csv"]
    store = WorkArtifactService(
        {"records": (tmp_path, AccessLabel(tenant_id=P.tenant_id))},
        authorize=lambda principal, resource: principal == P,
    )

    def upload(rows, command_id, expected_revision=None):
        data = io.StringIO(newline="")
        csv.writer(data).writerows(rows)
        return store.put(
            P,
            command_id,
            "records",
            "periods",
            data.getvalue().encode(),
            CSV,
            expected_revision=expected_revision,
        ).model_dump(mode="json")

    dispatcher, state, _ = setup()
    check, *_ = workflow_record_bindings(state["connection"].connection_id, store)
    dispatcher.register(check)
    state["grant"] = state["grant"].model_copy(
        update={"tool": RECORDS_CHECK, "resource_ids": frozenset({"records"})}
    )

    def invoke(ref, baseline_override):
        sources = [dict(op, source=ref) for op in case["mechanics"]["sources"]]
        for source in sources:
            source.pop("file")
        sources[0].update(baseline_override)
        reply = dispatcher.invoke(
            P,
            ToolInvocation(
                command_id="compare-periods",
                tool=RECORDS_CHECK,
                arguments_json=json.dumps(
                    {
                        "sources": sources,
                        "operation": "difference",
                        "comparison": "le",
                        "threshold": "0",
                    }
                ),
            ),
        )
        assert reply.status == "completed", reply.feedback
        return RecordResult.model_validate_json(reply.data_json)

    original = upload(periods, "initial-periods")
    ambiguous = invoke(original, {})
    assert [row.status for row in ambiguous.rows] == ["unknown", "unknown"]
    scoped = {"aggregate": "average", "row_id_scope": "group", "expected_rows": 6, "weight": "0.75"}
    corrected = invoke(original, scoped)
    assert corrected.complete
    assert [(r.key, r.operands, r.value, r.status) for r in corrected.rows] == [
        (("Aster", "South"), ("48", "48"), "-12", "met"),
        (("Oriel", "North"), ("84", "51"), "12", "unmet"),
    ]
    assert corrected.rows[1].source_rows == (tuple(range(2, 8)), (8,))

    amended = upload([*periods[:-1], periods[8], periods[-1]], "duplicate", 1)
    duplicate = invoke(amended, scoped)
    assert [row.status for row in duplicate.rows] == ["unknown", "unmet"]
    assert "identity" in duplicate.rows[0].reason

    amended = upload([*periods[:13], periods[-1]], "incomplete", 2)
    missing = invoke(amended, scoped)
    assert [row.status for row in missing.rows] == ["unknown", "unmet"]
    assert "6" in missing.rows[0].reason

    recurring_periods = [list(row) for row in periods[:8]]
    for row in recurring_periods[1:]:
        row[3] = "0"
    recurring_periods[1][3] = recurring_periods[-1][3] = "1"
    amended = upload(recurring_periods, "recurring-average", 3)
    recurring = invoke(amended, {**scoped, "weight": "6"})
    assert [(row.value, row.status) for row in recurring.rows] == [("0", "met")]


def test_batched_measures_preserve_strict_filters_and_current_row_evidence(tmp_path):
    from fyralis.connectors.operations.workflow_records import (
        MEASURE_RECORDS,
        RecordMeasurementsResult,
        workflow_record_bindings,
    )

    scopes = ("operations", "finance")
    for scope in scopes:
        (tmp_path / scope).mkdir()
    store = WorkArtifactService(
        {scope: (tmp_path / scope, AccessLabel(tenant_id=P.tenant_id)) for scope in scopes},
        authorize=lambda principal, resource: principal == P,
    )
    orders = store.put(
        P,
        "open",
        "operations",
        "orders",
        b"key,total,days\nA,100001,15\nB,100000,20\nC,100001,14\n",
        CSV,
    )
    posted = store.put(
        P,
        "settled",
        "finance",
        "posted",
        b"key,posting,qty,rate\nA,r1,24,28\nA,r2,40,26\n",
        CSV,
    )
    meter = store.put(
        P,
        "meter",
        "finance",
        "bills",
        b"key,period,kwh,tariff,bill\nA,old,4800,8,38400\nA,new,6160,9,55440\n",
        CSV,
    )

    def source(ref, value, **options):
        return {"source": ref.model_dump(mode="json"), "keys": ["key"], "value": value, **options}

    thresholded = source(
        orders,
        "total",
        where_numeric=[
            {"column": "total", "comparison": "gt", "threshold": "100000"},
            {"column": "days", "comparison": "ge", "threshold": "15"},
        ],
    )
    contributions = source(posted, "qty", aggregate="sum", row_id="posting", multiply_by="rate")
    residual = [
        source(meter, "bill", where={"period": "new"}),
        source(meter, "bill", where={"period": "old"}, weight="-1"),
        source(meter, "kwh", where={"period": "new"}),
        source(meter, "tariff", where={"period": "new"}, weight="-1"),
        source(meter, "tariff", where={"period": "old"}),
    ]
    invocation = ToolInvocation(
        command_id="measure-actuals",
        tool=MEASURE_RECORDS,
        arguments_json=json.dumps(
            {
                "checks": [
                    {
                        "sources": [thresholded],
                        "operation": "sum",
                        "comparison": "gt",
                        "threshold": "0",
                    },
                    {
                        "sources": [contributions],
                        "operation": "sum",
                        "comparison": "gt",
                        "threshold": "0",
                    },
                    {
                        "sources": residual,
                        "operation": "sum_products",
                        "products": [[0], [1], [2, 3], [2, 4]],
                        "comparison": "gt",
                        "threshold": "0",
                    },
                ]
            }
        ),
    )

    dispatcher, state, _ = setup()
    *_, measure = workflow_record_bindings(state["connection"].connection_id, store)
    dispatcher.register(measure)
    grant = state["grant"].model_copy(update={"tool": MEASURE_RECORDS})
    state["grant"] = grant.model_copy(update={"resource_ids": frozenset({"operations"})})
    assert dispatcher.invoke(P, invocation).feedback.code == "resource_denied"
    state["grant"] = grant.model_copy(update={"resource_ids": frozenset(scopes)})
    reply = dispatcher.invoke(P, invocation)
    assert reply.status == "completed", reply.feedback
    measured = RecordMeasurementsResult.model_validate_json(reply.data_json)
    assert measured.complete
    assert [result.sources for result in measured.results] == [(orders,), (posted,), (meter,) * 5]
    values = [[(row.key, row.value, row.source_rows) for row in r.rows] for r in measured.results]
    assert values == [
        [(("A",), "100001", ((2,),))],
        [(("A",), "1712", ((2, 3),))],
        [(("A",), "10880", ((3,), (2,), (3,), (3,), (2,)))],
    ]
    assert dispatcher.result_is_current(P, invocation, reply, require_source_freshness=True)

    store.put(
        P,
        "amended",
        "finance",
        "posted",
        b"key,posting,qty,rate\nA,r1,24,28\nA,r2,40,27\n",
        CSV,
        expected_revision=1,
    )
    assert not dispatcher.result_is_current(P, invocation, reply, require_source_freshness=True)
    state["grant"] = grant.model_copy(update={"resource_ids": frozenset({"operations"})})
    with pytest.raises(PermissionError):
        dispatcher.result_is_current(P, invocation, reply, require_source_freshness=True)


def test_staff_record_mapping_links_payments_by_exact_identity(tmp_path):
    from fyralis.connectors.operations.workflow_records import (
        RECORDS_CHECK,
        RECORDS_REPORT,
        VERIFY_RECORDS,
        RecordCheck,
        RecordReport,
        RecordVerification,
        workflow_record_bindings,
    )

    scopes = ("orders", "payments", "workflow-reports")
    for name in scopes:
        (tmp_path / name).mkdir()
    permitted = set(scopes)
    store = WorkArtifactService(
        {name: (tmp_path / name, AccessLabel(tenant_id=P.tenant_id)) for name in scopes},
        authorize=lambda p, name: p == P and name in permitted,
    )
    invoices = store.put(
        P,
        "export-a",
        "orders",
        "aging",
        (b"account,invoice,target,currency\nA,001,100,NPR\nB,001,20,NPR\n"),
        CSV,
    )
    postings = store.put(
        P,
        "export-b",
        "payments",
        "posted",
        (
            b"dealer,inv,cash,ccy,id,kind\nA,001,60,NPR,C1,paid\n"
            b"\nA,001,40,NPR,C2,paid\nB,001,20,NPR,C3,pending\n"
        ),
        CSV,
    )

    def request(ref, value="cash"):
        return RecordCheck.model_validate_json(
            json.dumps(
                {
                    "sources": [
                        {
                            "source": invoices.model_dump(mode="json"),
                            "keys": ["account", "invoice"],
                            "value": "target",
                            "unit": "currency",
                        },
                        {
                            "source": ref.model_dump(mode="json"),
                            "keys": ["dealer", "inv"],
                            "value": value,
                            "unit": "ccy",
                            "aggregate": "sum",
                            "row_id": "id",
                            "where": {"kind": "paid"},
                        },
                    ],
                    "operation": "difference",
                    "comparison": "le",
                    "threshold": "0",
                }
            )
        )

    dispatcher, state, _ = setup()
    ctx = ToolContext(P, "save-payment-report", state["connection"])
    check, report, verify, _ = workflow_record_bindings(ctx.connection.connection_id, store)
    assert (check.ref, report.ref, verify.ref) == (RECORDS_CHECK, RECORDS_REPORT, VERIFY_RECORDS)
    dispatcher.register(check)

    def invoke(mapping):
        return dispatcher.invoke(
            P,
            ToolInvocation(
                command_id="check-rows",
                tool=RECORDS_CHECK,
                arguments_json=mapping.model_dump_json(),
            ),
        )

    grant = state["grant"].model_copy(update={"tool": RECORDS_CHECK})
    state["grant"] = grant.model_copy(update={"resource_ids": frozenset({"orders"})})
    assert invoke(request(postings)).feedback.code == "resource_denied"
    state["grant"] = grant.model_copy(update={"resource_ids": frozenset(scopes[:2])})
    invalid = invoke(request(postings, value="amount_typo"))
    assert invalid.feedback.code == "invalid_record_mapping"
    assert "amount_typo" in invalid.feedback.message
    rule = request(postings)
    restricted, restricted_report, *_ = workflow_record_bindings(
        ctx.connection.connection_id, store, source_resources=frozenset({"orders"})
    )
    with pytest.raises(ToolRejected, match="approved source"):
        restricted.resolve(ctx, rule)
    with pytest.raises(ToolRejected, match="approved source"):
        restricted_report.resolve(ctx, RecordReport(request=rule, output_id="excluded"))
    confirmed = invoke(rule)
    assert confirmed.status == "completed"
    actual = check.output_type.model_validate_json(confirmed.data_json)
    assert actual.sources == (invoices, postings)
    paid, missing = actual.rows
    assert (paid.key, paid.status, paid.value, paid.operands) == (
        ("A", "001"),
        "met",
        "0",
        ("100", "100"),
    )
    assert paid.source_rows == ((2,), (2, 4))
    assert paid.units == ("NPR", "NPR")
    assert missing.units == ("NPR", None)
    assert (missing.key, missing.status, missing.value) == (("B", "001"), "unknown", None)
    assert not actual.complete
    command = RecordReport(request=rule, output_id="check")
    resolved = report.resolve(ctx, command)
    assert {(r.role, r.resource_id) for r in resolved} == {
        ("input", "orders"),
        ("input", "payments"),
        ("destination", "workflow-reports"),
    }
    saved = report.invoke(ctx, command).artifacts[0]
    assert saved.resource_id == "workflow-reports"
    assert saved.media_type == CSV
    assert store.read(P, saved) == b"key_1,key_2,value,status\nA,001,0,met\nB,001,,unknown\n"
    assert report.reconcile(ctx, command).output.artifacts == (saved,)
    proof = RecordVerification(request=rule, report=saved)
    assert verify.invoke(ctx, proof).model_dump() == {
        "valid": True,
        "complete": False,
        "met": False,
    }
    forged = store.put(
        P,
        "fake",
        saved.resource_id,
        "fake",
        b"key_1,key_2,value,status\nA,001,0,met\n",
        CSV,
        sources=(invoices, postings),
    )
    assert not verify.invoke(ctx, RecordVerification(request=rule, report=forged)).valid
    next_postings = store.put(
        P,
        "corrected",
        "payments",
        "posted",
        b"dealer,inv,cash,ccy,id,kind\nA,001,60,NPR,C1,paid\nB,001,0,NPR,C3,paid\n",
        CSV,
        expected_revision=1,
    )
    assert not verify.invoke(ctx, proof).valid
    corrected = check.invoke(ctx, request(next_postings))
    assert corrected.complete
    assert [(r.value, r.status) for r in corrected.rows] == [("40", "unmet"), ("20", "unmet")]
    permitted.remove("payments")
    with pytest.raises(PermissionError):
        verify.resolve(ctx, proof)


def test_ratio_needs_comparable_units_and_distinct_counted_rows(tmp_path):
    from fyralis.connectors.operations.workflow_records import (
        RecordCheck,
        RecordSource,
        evaluate_records,
    )

    store = WorkArtifactService(
        {"data": (tmp_path, AccessLabel(tenant_id=P.tenant_id))},
        authorize=lambda principal, resource: principal == P,
    )
    actual = store.put(
        P,
        "a",
        "data",
        "actual",
        (b"key,qty,unit\nA,1,NPR\nB,4,NPR\nC,0,NPR\nD,5,NPR\nE,2,NPR\n"),
        CSV,
    )
    baseline = store.put(
        P,
        "b",
        "data",
        "baseline",
        (b"key,qty,unit,id\nA,3,NPR,1\nB,2,USD,2\nC,0,NPR,3\nD,5,NPR,4\nE,2,NPR,4\n"),
        CSV,
    )
    source1 = RecordSource(source=actual, keys=("key",), value="qty", unit="unit")
    source2 = RecordSource(
        source=baseline, keys=("key",), value="qty", unit="unit", aggregate="sum", row_id="id"
    )
    check = RecordCheck(
        sources=(source1, source2),
        operation="ratio",
        comparison="gt",
        threshold="0.3333333333333333333333333333333333",
    )
    result = evaluate_records(store, P, check)
    valid, wrong_unit, zero, repeated1, repeated2 = result.rows
    assert (valid.value, valid.status) == ("0.3333333333333333333333333333333333", "met")
    assert (wrong_unit.status, wrong_unit.value) == ("unknown", None)
    assert zero.status == "unknown" and "zero" in zero.reason
    assert repeated1.status == repeated2.status == "unknown"
    assert "identity" in repeated1.reason and "identity" in repeated2.reason


def test_partial_quantity_measures_share_one_progress_model(tmp_path):
    from fyralis.connectors.operations.workflow_records import (
        RecordCheck,
        RecordSource,
        evaluate_records,
    )

    store = WorkArtifactService(
        {"source": (tmp_path, AccessLabel(tenant_id=P.tenant_id))},
        authorize=lambda principal, resource: principal == P,
    )
    base = store.put(
        P,
        "commercial",
        "source",
        "lines",
        b"line,requested,approved,unit\nA,80,65,bag\nB,60,60,bag\nC,10,11,bag\n",
        CSV,
    )
    raw = (
        b"line,receipt,signed,unloaded,unit\nA,r1,30,40,bag\nA,r2,20,25,bag\n"
        b"B,r3,61,61,bag\nC,r4,10,10,bag\n"
    )
    physical = store.put(P, "warehouse", "source", "signed", raw, CSV)
    left = RecordSource(source=base, keys=("line",), value="requested", unit="unit")
    middle = RecordSource(source=base, keys=("line",), value="approved", unit="unit")

    def measure(ref, operation):
        right = RecordSource(
            source=ref,
            keys=("line",),
            value="signed",
            unit="unit",
            aggregate="sum",
            row_id="receipt",
        )
        check = RecordCheck(
            sources=(left, middle, right), operation=operation, comparison="eq", threshold="0"
        )
        return evaluate_records(store, P, check)

    def values(ref):
        results = [measure(ref, op) for op in ("accepted_pending", "unallocated", "unfulfilled")]
        for result in results:
            assert result.sources == (base, base, ref)
            a, excess_receipt, excess_acceptance = result.rows
            assert a.key == ("A",) and a.source_rows[0] == a.source_rows[1] == (2,)
            assert excess_receipt.value is None and excess_receipt.status == "unknown"
            assert excess_acceptance.value is None and excess_acceptance.status == "unknown"
        return tuple((r.rows[0].value, r.rows[0].status) for r in results)

    assert values(physical) == (("15", "unmet"), ("15", "unmet"), ("30", "unmet"))
    revised = store.put(
        P,
        "last-receipt",
        "source",
        "signed",
        raw + b"A,r5,15,15,bag\n",
        CSV,
        expected_revision=1,
    )
    assert values(revised) == (("0", "met"), ("15", "unmet"), ("15", "unmet"))
    assert measure(revised, "accepted_pending").rows[0].source_rows[2] == (2, 3, 6)
